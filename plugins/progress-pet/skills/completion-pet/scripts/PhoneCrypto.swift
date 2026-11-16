import Foundation
import CryptoKit
import AppKit

// Small stdin/stdout adapter to Apple's maintained cryptography. No keys in argv.
func bytes(_ value: Any?) throws -> Data {
    guard let text = value as? String, let data = Data(base64Encoded: text) else {
        throw NSError(domain: "MotchiPhone", code: 1)
    }
    return data
}
do {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard input.count <= 5_000_000,
          let row = try JSONSerialization.jsonObject(with: input) as? [String: Any] else { throw NSError(domain: "MotchiPhone", code: 1) }
    if row["action"] as? String == "qr" {
        guard let value = row["value"] as? String, value.utf8.count < 2500,
              let filter = CIFilter(name: "CIQRCodeGenerator") else { throw NSError(domain: "MotchiPhone", code: 1) }
        filter.setValue(Data(value.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let image = filter.outputImage?.transformed(by: CGAffineTransform(scaleX: 6, y: 6)),
              let cg = CIContext().createCGImage(image, from: image.extent),
              let png = NSBitmapImageRep(cgImage: cg).representation(using: .png, properties: [:]) else { throw NSError(domain: "MotchiPhone", code: 1) }
        print(png.base64EncodedString()); exit(0)
    }
    guard
          let direction = row["direction"] as? String,
          ["request", "response"].contains(direction) else { throw NSError(domain: "MotchiPhone", code: 1) }
    let secret = try bytes(row["key"])
    guard secret.count == 32 else { throw NSError(domain: "MotchiPhone", code: 1) }
    let key = HKDF<SHA256>.deriveKey(inputKeyMaterial: SymmetricKey(data: secret),
        salt: Data("motchi-phone-v1".utf8), info: Data(direction.utf8), outputByteCount: 32)
    let nonce = try AES.GCM.Nonce(data: bytes(row["nonce"]))
    let payload = try bytes(row["payload"]), aad = try bytes(row["aad"])
    let result: Data
    if row["action"] as? String == "seal" {
        let box = try AES.GCM.seal(payload, using: key, nonce: nonce, authenticating: aad)
        result = box.ciphertext + box.tag
    } else {
        guard row["action"] as? String == "open", payload.count >= 16 else { throw NSError(domain: "MotchiPhone", code: 1) }
        let box = try AES.GCM.SealedBox(nonce: nonce, ciphertext: payload.dropLast(16), tag: payload.suffix(16))
        result = try AES.GCM.open(box, using: key, authenticating: aad)
    }
    print(result.base64EncodedString())
} catch {
    FileHandle.standardError.write(Data("Encrypted phone message could not be verified.\n".utf8))
    exit(1)
}
