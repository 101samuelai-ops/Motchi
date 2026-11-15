# Motchi Phone · Android preview

An independent Android package (`io.motchi.phone`) inside the Motchi HUD plugin.
It does not replace the smart digital calendar. The public Agent HUD repository
contains the Mac host, not the author's private iOS/watch/iCloud applications.
This app uses Motchi's existing HUD messages and ordinary-question owners.

## Use

1. Install the locally signed APK on Android 8 or newer. Keep Tailscale signed into
   the same private network on the Mac and phone; keep the Mac awake.
2. In Motchi HUD → Settings → Connections, choose **Create phone conversation link**.
   Enter its HTTPS URL and five-minute code in the phone app. Existing status-only
   pairings cannot send messages and are never silently upgraded.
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
Revoke a phone in Mac settings. Tokens are Android Keystore encrypted; traffic is
HTTPS inside Tailscale, with cross-origin checks and no public Funnel. The host
never accepts an arbitrary agent command or model credential from the phone.

## Build

Use JDK 17+, Android SDK 35, and the pinned Gradle wrapper. Set `JAVA_HOME` and
`ANDROID_HOME`, then run `python3 build.py --create-key --output /chosen/Motchi-Phone.apk`.
The separate signing key remains in private application support. Keep that key for
future updates with increasing `versionCode`; install upgrades without clearing app
storage to retain pairing. Do not commit keys or built APKs. This is a local test
release; Play Store distribution and physical-phone speech/network acceptance are
still separate work.

## iPhone and phones without offline recognition

The [home-screen app](../PHONE_APP.md) works alongside this APK on Android and
iPhone. It can transcribe explicit phone recordings on the Mac’s installed local
Qwen engine. It needs its own conversation pairing; credentials are never copied
between the APK and browser. The APK and its signing identity are unchanged.
