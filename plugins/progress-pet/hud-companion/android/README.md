# Motchi Phone · Android 0.2.0 preview

An independent Android package (`io.motchi.phone`) inside the Motchi HUD plugin.
It does not replace the smart digital calendar. The public Agent HUD repository
contains the Mac host, not the author's private iOS/watch/iCloud applications.
This app uses Motchi's existing HUD messages and ordinary-question owners.

## Use

1. Install the locally signed APK on Android 8 or newer. Keep the Mac awake. Nearby
   use works over the same reachable network; no VPN app is required on the phone.
2. In Motchi HUD → Settings → Connections, choose **Create phone conversation link**.
   Scan its QR code with the phone's camera and choose Motchi, or paste the complete
   `motchi://pair#…` link. Tap **Review pairing link**, inspect the Mac address,
   optional relay and access scope, then choose **Pair**. Opening a link never pairs
   automatically. Invitations are one-use and expire after five minutes.
   Existing status-only pairings cannot send messages and are never silently upgraded.
3. Choose an existing chat or an offered **New … chat** destination. Type, or tap
   **Talk · on-device**, finish speaking and review the transcript. Send confirms
   the exact destination. Existing tasks use the original queue rather than being
   interrupted. Motchi discussion is read-only; Send and Reply are explicit actions.
4. Results/questions appear while the app is open. **Read latest reply aloud** uses
   an installed offline voice. Model limits and Motchi's update history are available.

On-device speech needs Android 12+ and an installed supported recognition service/
language. Typing works on older devices. There is no silent cloud recognition or
speech synthesis fallback. Mac microphone Pause remains independent and unchanged.
The app pauses recording and playback when backgrounded. No background push,
Wear OS companion, iCloud bridge or watch parity is claimed in this preview.

Only supported ordinary HUD questions can be answered; native tool permissions
retain their original owner. Durable phone operations and original HUD receipts
prevent duplicate sends. Uncertain delivery is retained rather than retried.
Revoke a phone in Mac settings. Connection metadata and device keys are Android
Keystore encrypted. Nearby HTTPS checks the exact leaf certificate fingerprint
from the reviewed pairing link and certificate validity. This changes no global
Android trust setting. Requests and responses also use AES-256-GCM with separate
HKDF-SHA256 direction keys; responses bind to the original request nonce and ID.

Away-from-home use needs a separately deployed HTTPS relay configured on the Mac
before pairing. The invitation shows that relay. A failed nearby connection can
use the relay with the **same encrypted packet**, so the Mac's cached receipt
prevents a second dispatch. The relay never gets device keys or message plaintext.
Without a configured relay the app clearly reports nearby-only access; this preview
does not supply hosting. Relay HTTPS uses Android's normal certificate validation.

Upgrades retain legacy tokens, drafts and operation receipts. Legacy connections
are marked as needing a new encrypted pairing; they are not silently converted.
An unresolved delivery blocks changing pairing or disconnecting until its original
receipt is reconciled on the Mac. Network failures keep that operation ID and do
not silently resubmit. The host never accepts an arbitrary agent command or model
credential from the phone.

## Build

Use JDK 17+, Android SDK 35, and the pinned Gradle wrapper. Set `JAVA_HOME` and
`ANDROID_HOME`, then run `python3 build.py --create-key --output /chosen/Motchi-Phone.apk`.
The separate signing key remains in private application support. Keep that key for
future updates with increasing `versionCode`; install upgrades without clearing app
storage to retain pairing. Do not commit keys or built APKs. This is a local test
release; Play Store distribution and physical-phone speech/network acceptance are
still separate work. Version 0.2.0 uses `versionCode 2` and the existing signing key.

Pure JVM checks use `python3 tests/run.py --java-home /path/to/jdk --json-jar
/path/to/json-20240303.jar`. The JSON jar is test-only (`org.json:json:20240303` from
Maven Central); the APK uses Android's JSON and cryptography libraries with no new
runtime dependency. The suite generates temporary local TLS certificates and tests
HKDF/AES-GCM, rejected malformed links, scope preservation, exact-packet fallback,
response binding, valid/mismatched/expired certificate pins and unchanged relay
trust. It never contacts a real Mac, relay or agent. The printed synthetic crypto
vector is available for the Mac implementation's independent verification.

## iPhone and phones without offline recognition

The [home-screen app](../PHONE_APP.md) works alongside this APK on Android and
iPhone. It can transcribe explicit phone recordings on the Mac’s installed local
Qwen engine. It needs its own conversation pairing; credentials are never copied
between the APK and browser. This Android update preserves the APK signing identity;
iPhone browser installation and physical-phone acceptance remain separate checks.
