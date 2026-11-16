# Motchi on Android and iPhone

Motchi has two phone clients in the HUD plugin, separate from the smart digital
calendar. Both use the existing Mac conversation owner and private Tailscale
connection. This is a development preview, not an App Store release.

Agent HUD's separate iPhone QR pairing can work directly over the local network
without Tailscale, but currently shares read-only records. See
[phone connection comparison](../../../docs/PHONE_CONNECTIONS.md) for the Android
LAN option and the difference from Motchi's conversation pairing below.

| Client | Installation | Voice input | Minimum target |
| --- | --- | --- | --- |
| Android APK | Install the separately signed Motchi Phone APK | Android on-device recognizer, when installed and supported | Android 8+ for text; Android 12+ for offline recognition |
| Home-screen app | Android Chrome menu or iPhone Safari → Share → Add to Home Screen | Phone records; the Mac's installed offline Qwen model transcribes | Current Chrome; iOS/iPadOS 16+ Safari target |

The Honor Magic7 can use the Android APK or home-screen app. Its installed speech
engine/language availability still needs checking on the physical phone. The web
app supplies a local Mac transcription option when a phone has no compatible
on-device recognizer. Older browsers retain text where supported; voice requires
HTTPS, getUserMedia, AudioContext and AudioWorklet. These are compatibility targets,
not a claim that every phone or OS release has been tested. No native iPhone IPA,
TestFlight build, watch client or background push service is included.

## Pair and install

1. Keep Motchi and Motchi HUD open on the Mac. Connect official Tailscale on the
   Mac and phone to the same tailnet. Keep the Mac awake.
2. In the shared Motchi Settings → Connections, choose **Create phone conversation
   link**. This explicitly creates a control code, valid once for five minutes.
   **Create private phone link** still creates a read-only status code.
3. For the web app, open the displayed HTTPS URL ending in `/phone/` in Chrome or
   Safari. Add it to the home screen. Open the home-screen app and pair using the
   eight-digit conversation code. Some browsers isolate installed-app cookies;
   if necessary create another code rather than copying browser credentials.
4. For the Android APK, enter the base HTTPS URL without `/phone/` and its own
   fresh conversation code. Each client is an independently revocable device.
5. Revoke a phone from the Mac's Connections page when finished. Credentials expire
   after 30 days. Existing status-only phones retain their scope and token.

No client changes Tailscale's public/private settings, automatically pairs another
phone, upgrades an old status credential, or enables the Mac microphone.

## Conversation and delivery

The home-screen app offers All chats discussion, exact agent/chat selection, the
latest available replies, original ordinary questions and choices, explicit new
chats where the agent offers them, project checklist status, reported model limits,
and Motchi's notice history. All chats is read-only Motchi discussion. Task dispatch
uses Send to agent or a question's Reply action, followed by a review dialog that
names the destination and includes the complete message.

Supported existing-agent additions use the original HUD queue; running work is not
interrupted. Tool permissions stay with their original owner on the Mac. An absent
reply connection is displayed honestly. A missing destination never silently moves
an existing draft into another chat.

Operations are stored before posting and use durable IDs. A reload or connection
loss checks the same receipt without replaying the message. Looking up a missing
operation closes that ID before a delayed POST can execute. Uncertain deliveries
remain visible until explicitly reviewed. Recent receipt metadata stays on that
browser; message drafts stay in session storage. A draft can be lost if the browser
session is discarded; this is not permanent conversation memory. Expired pairing
can be recovered after reviewing the old receipt, without resending it.

## Local voice and privacy

Tap Record, finish when ready, review the editable transcript, then explicitly
Ask Motchi, Send or Reply. Recording is capped at 60 seconds. Cancel, leaving the
page or locking/backgrounding the browser stops phone capture and discards the
recording. If transcription already reached the Mac, it may finish locally; the
result is discarded and its temporary audio is removed. Browser microphone permission belongs to this phone and private origin.
There is no automatic wake microphone on the phone and no browser cloud-recognition
fallback. This client does not provide automatic spoken responses.

Audio travels through the private Tailscale HTTPS service to the Mac's already
installed Qwen model. The Mac uses offline model loading, checks revocation while
recognizing, and removes its private temporary WAV after inference. The transport
accepts only bounded mono 16 kHz PCM WAVs; it permits one transcription at a time
and six recordings per device per minute. It never uses a selected cloud speech
provider, starts an agent task, or changes the saved desktop microphone Pause.
Cold local transcription can take longer; text always remains available.

Browser control uses a separate Secure, HttpOnly, SameSite=Strict cookie scoped to
`/api`; no bearer token is exposed to web JavaScript or localStorage. APK bearer
support remains intact. Requests require the private Host/Origin, same-origin
header and a fresh control device. Microphone permission is enabled only for the
phone page. A strict CSP limits resources to the same origin. The service worker
caches neither private responses nor messages; there is no offline send queue.

## Verification

Isolated tests cover cookie/bearer compatibility, status/control separation,
revocation during transcription, cross-origin rejection, bounded/truncated audio,
no capture or agent dispatch from transcription, original question IDs, explicit
new chats, reload/uncertain receipts, stale destinations, expired-pair recovery,
editable voice/cancel and layouts from 320 to 768 pixels. No test consumes model
quota, sends a real agent message or records a microphone.

Real Honor/iPhone pairing, mobile-data access, microphone permission, local speech
quality, background/sleep recovery and human question delivery remain physical
device acceptance work. Keep the app visible for live updates. Mac sleep and a
lost Tailscale connection stop new responses; neither client is an offline agent.

Product sources: `skills/completion-pet/scripts/phone-*` and `phone_control.py` /
`phone_status.py`; native Android: `hud-companion/android/`. The home-screen icons
are raster exports of the shared husky renderer in `motion/motchi-pet.js`.
