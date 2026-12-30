//! Cross-platform PhoneCrypto in pure Rust (`ring`: X25519 + HKDF-SHA256 + AES-256-GCM).
//! Replaces macOS-only `PhoneCrypto.swift` so Mac, Windows, and Linux share identical
//! encrypted pairing and thin mobile task-allocation / progress-check transport.
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use ring::aead::{Aad, LessSafeKey, Nonce, UnboundKey, AES_256_GCM};
use ring::agreement::{self, EphemeralPrivateKey, UnparsedPublicKey, X25519};
use ring::hkdf::{Salt, HKDF_SHA256};
use ring::rand::{SecureRandom, SystemRandom};
use serde_json::{json, Value};

pub struct KeyPair {
    pub private: EphemeralPrivateKey,
    pub public_b64: String,
}

pub fn generate_x25519_keypair() -> Result<KeyPair, String> {
    let rng = SystemRandom::new();
    let private = EphemeralPrivateKey::generate(&X25519, &rng)
        .map_err(|_| "X25519 keygen failed".to_owned())?;
    let public = private
        .compute_public_key()
        .map_err(|_| "Public key computation failed".to_owned())?;
    Ok(KeyPair {
        private,
        public_b64: B64.encode(public.as_ref()),
    })
}

pub fn derive_shared_key(private: EphemeralPrivateKey, peer_pub_b64: &str) -> Result<[u8; 32], String> {
    let peer_bytes = B64
        .decode(peer_pub_b64.trim())
        .map_err(|_| "Invalid base64 peer public key".to_owned())?;
    let peer = UnparsedPublicKey::new(&X25519, peer_bytes);
    agreement::agree_ephemeral(private, &peer, |shared| {
        let salt = Salt::new(HKDF_SHA256, b"motchi-hub-phone-v2");
        let prk = salt.extract(shared);
        let mut out = [0u8; 32];
        let info = [b"aes-256-gcm-key".as_slice()];
        if let Ok(okm) = prk.expand(&info, ring::hkdf::HKDF_SHA256) {
            let _ = okm.fill(&mut out);
        }
        out
    })
    .map_err(|_| "ECDH key agreement failed".to_owned())
}

pub fn encrypt_json(key_bytes: &[u8; 32], payload: &Value) -> Result<Value, String> {
    let rng = SystemRandom::new();
    let mut nonce_bytes = [0u8; 12];
    rng.fill(&mut nonce_bytes)
        .map_err(|_| "RNG failed".to_owned())?;
    let unbound = UnboundKey::new(&AES_256_GCM, key_bytes)
        .map_err(|_| "Invalid AES-256 key".to_owned())?;
    let key = LessSafeKey::new(unbound);
    let mut in_out = serde_json::to_vec(payload).map_err(|e| e.to_string())?;
    key.seal_in_place_append_tag(Nonce::assume_unique_for_key(nonce_bytes), Aad::empty(), &mut in_out)
        .map_err(|_| "AES-GCM encrypt failed".to_owned())?;
    Ok(json!({
        "v": 2,
        "nonce": B64.encode(nonce_bytes),
        "ciphertext": B64.encode(in_out),
    }))
}

pub fn decrypt_json(key_bytes: &[u8; 32], envelope: &Value) -> Result<Value, String> {
    let nonce_b64 = envelope["nonce"]
        .as_str()
        .ok_or("Missing nonce")?;
    let ct_b64 = envelope["ciphertext"]
        .as_str()
        .ok_or("Missing ciphertext")?;
    let nonce_raw = B64.decode(nonce_b64).map_err(|_| "Bad nonce base64")?;
    let nonce_arr: [u8; 12] = nonce_raw
        .try_into()
        .map_err(|_| "Nonce must be 12 bytes")?;
    let mut in_out = B64.decode(ct_b64).map_err(|_| "Bad ciphertext base64")?;
    let unbound = UnboundKey::new(&AES_256_GCM, key_bytes)
        .map_err(|_| "Invalid AES-256 key".to_owned())?;
    let key = LessSafeKey::new(unbound);
    let plain = key
        .open_in_place(Nonce::assume_unique_for_key(nonce_arr), Aad::empty(), &mut in_out)
        .map_err(|_| "AES-GCM authentication failed")?;
    serde_json::from_slice(plain).map_err(|e| format!("Invalid decrypted JSON: {e}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn x25519_aes_gcm_roundtrip() {
        let a = generate_x25519_keypair().unwrap();
        let b = generate_x25519_keypair().unwrap();
        let pub_a = a.public_b64.clone();
        let pub_b = b.public_b64.clone();
        let key_a = derive_shared_key(a.private, &pub_b).unwrap();
        let key_b = derive_shared_key(b.private, &pub_a).unwrap();
        assert_eq!(key_a, key_b);
        let msg = json!({"op": "allocate_task", "project": "p1", "text": "Fix login bug"});
        let enc = encrypt_json(&key_a, &msg).unwrap();
        let dec = decrypt_json(&key_b, &enc).unwrap();
        assert_eq!(dec, msg);
    }
}
