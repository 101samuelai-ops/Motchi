# Motchi on Android and iPhone — 0.21

The phone source now connects without requiring Tailscale. Android 0.2.0 can reach
the Mac directly over the same network or through a configured relay. The web app,
including iPhone, uses the relay only. **No remote relay is currently deployed.**
This is a development release, not a public customer installer or App Store release.
The smart digital calendar remains a separate product.

The paired 0.21.0 development apps are installed on the creator Mac, including
verified HUD-only startup. Android 0.2.0 is a locally signed candidate; that fact
does not establish physical-phone installation or network/speech acceptance.

| Client | Connection | Voice | Compatibility target |
| --- | --- | --- | --- |
| Motchi Android 0.2.0 APK | Direct pinned HTTPS; encrypted relay fallback when configured | Installed Android on-device recognizer and optional offline read-aloud | Android 8+ text; Android 12+ with a supported offline recognizer for speech |
| Home-screen web app | Configured relay over public browser-trusted HTTPS, even when nearby | Explicit phone recording, transcribed on the Mac's installed offline Qwen model | Current Android Chrome; iOS/iPadOS 16+ Safari target |

The Honor Magic7 can use the APK; its speech engine/languages and network behavior
still require a physical trial. The web client needs a deployed relay before it
can be used. It cannot pin or bypass the Mac's self-signed certificate in Safari.
There is no IPA, TestFlight release, watch app or background push service.

## Android nearby setup

1. Use the matched Motchi 0.21 Mac pair and the separately signed Android 0.2.0 APK.
   Open Motchi HUD and check that the companion connection is available. Keep the
   Mac awake and both devices on the same reachable network.
2. In Settings → **Device Connection**, choose **Phone connection** or **Tablet / iPad connection**, then select **Android phone** / **Android tablet** and generate **Create conversation pairing link**, or **Create read-only invitation** for status alone. Step 1's shareable installation QR (when configured) carries zero pairing secrets; Step 2's pairing invitation lasts five minutes and can be used once. Creating a link never pairs a device automatically.
3. Scan the **Android app** QR with the phone's camera and choose Motchi, or paste
   the complete `motchi://pair#…` link into the app. Tap **Review pairing link**.
   Inspect the Mac address, relay (if configured) and scope, then choose **Pair**.
4. The app checks the exact Mac certificate fingerprint from that invitation.
   This does not change Android's global certificate trust. A certificate mismatch
   is an error, not a reason to disable verification.
5. Revoke the device in Mac Connections when appropriate. Each device key lasts
   thirty days and retains its original status/control scope.

Nearby Android pairing does not need a hosted service. It does not satisfy the
required remote-access acceptance gate by itself.

## Remote and iPhone setup

The operator first deploys the [included relay](relay/README.md) behind public HTTPS
on a controlled domain. Recommended initial host: Ubuntu LTS, 1 GiB RAM, Caddy and
the existing Python server. No deployment or hosting account is supplied by a QR.

1. In Mac **Device Connection**, enter the operator's **Remote relay HTTPS address** and
   **Relay enrollment key**, then choose **Save remote connection**. Use a real
   deployed origin, without a path or query. Confirm the remote connection state.
2. Under **iPhone** or **iPad**, use Step 1's shareable Safari install QR (`<relayUrl>/phone/`, zero secrets) to open the page in Safari and choose **Share → Add to Home Screen** (Apple / PWA source lives in `https://github.com/101samuelai-ops/Motchi`; no native TestFlight/App Store release is configured). On wide iPad viewports the Home Screen app shows a persistent sidebar; on iPhone and narrow viewports it uses a slide-over drawer and top destination island.
3. Create a fresh one-use pairing invitation in Step 2 after installing to the Home Screen.
   Android's invitation now includes the relay. Its failed direct attempt can use
   that route with exactly the same encrypted request, preserving duplicate guards.
4. For iPhone or iPad, open the installed Home Screen app and tap **Scan pairing QR**
   (which decodes a camera/photo QR locally on-device with zero upload) or paste Step 2's
   one-use **iPhone / web** pairing link inside that installed app. Review and explicitly pair;
   merely decoding or opening the URL does not send an agent task.
5. A browser tab and its installed home-screen app keep separate storage on iOS/iPadOS. Pair
   the intended surface using a fresh invitation rather than copying device keys.
6. Test away from home with Wi-Fi off only after deployment. Record the actual
   phone, network, revocation and sleep/reconnect results before claiming acceptance.

An Android device paired before a relay was configured needs a fresh invitation
to receive that route; changing the Mac configuration does not rewrite a phone's
saved connection. Reconcile pending/uncertain sends before replacing pairing.
The Mac must stay awake and online. Neither client is an offline agent.

## Conversation and delivery

The clients retain Motchi discussion, exact agent/chat selection, supported ordinary
questions and choices, offered new chats, project progress, reported model limits
and updates. All-chats discussion does not dispatch work. Send or Reply reviews the
complete message and exact destination. Native tool permissions retain their owner.
A missing reply connection or unavailable destination stays visible.

Operations are saved before posting and use durable IDs. Network loss or reload
checks the original receipt; it never blindly resends. Looking up an operation that
never arrived closes that ID before a delayed POST can execute. Unknown delivery
remains uncertain. Recent browser receipt metadata is local; drafts use session
storage and can be lost when the browser session is discarded. This is not permanent
chat memory. Legacy credentials, drafts and receipts are retained, but require a
fresh encrypted pairing rather than a silent scope or key migration.

## Voice and privacy

In the web client, Record → Finish → review the editable transcript → explicitly
Ask Motchi, Send or Reply. Recording is capped at sixty seconds. Cancel or
backgrounding stops capture and discards the recording. If an upload has already
reached the Mac, local inference may finish, but cancellation discards its result
and removes temporary audio. Phone permission never enables the Mac microphone.

The recorded mono 16 kHz PCM travels inside an authenticated encrypted packet
through the relay to the Mac's installed offline Qwen recognizer. The service checks
revocation, allows one transcription at a time and limits per-device attempts.
There is no cloud speech fallback or automatic browser spoken response. Cold local
model loading adds latency; typing remains available. The APK's on-device speech
and offline read-aloud are separate Android capabilities.

AES-256-GCM packets use separate HKDF-SHA256 direction keys and bind responses to
the request nonce and ID. Invitations contain high-entropy secrets in URL fragments.
Browser device keys are nonextractable CryptoKeys stored in IndexedDB; Android
stores its connection under Keystore encryption. The new web transport does not
use the old cookie/bearer pairing as its encryption credential. The service worker
caches no private responses or messages and has no offline send queue.

The relay protocol carries ciphertext and routing metadata, not plaintext chat,
audio or agent credentials. It can observe traffic timing/size and deny service.
The browser also trusts the JavaScript served by that origin; nonextractable keys
do not protect against malicious replacement of the client code. Signed native
client distribution is a separate production-signing gate.

## Verification limits

Local checks cover crypto interoperability, wrong keys/AAD/request binding, expiry,
revocation, duplicate and restart receipts, pinned TLS, bounded concurrency/audio,
relay authorization, scopes, malformed links, fallback with an unchanged packet,
phone layouts and reviewed sends. These checks use isolated fixtures.

Physical Honor Magic7/iPhone pairing, cellular/Wi-Fi transitions, phone microphone
permission and local speech quality, home-screen behavior, sleep/background recovery
and real agent delivery remain open. No deployed relay, real task/answer, microphone
capture or production signing is established by this document. See the full
[connection comparison](../../../docs/PHONE_CONNECTIONS.md) and
[customer release gates](../release/READINESS.md).
