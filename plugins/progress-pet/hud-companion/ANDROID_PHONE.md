# Android phone status

The desktop edition offers an optional read-only phone dashboard through private
Tailscale Serve. It works with Android Chrome at home or on mobile data while the
Mac is awake and both devices are connected to the same tailnet. It does not
require changing the calendar APK or sharing its pairing credential.

## Setup

1. Install official Tailscale on the Mac and Android. Sign into the same account
   and complete any operating-system network approval yourself.
2. Open Motchi Settings → Connections → **Create private phone link**. Complete
   Tailscale HTTPS setup if prompted, then retry. This uses private Serve, not
   public Funnel.
3. Open the displayed HTTPS link in Android Chrome with Tailscale connected.
   Enter the eight-digit Mac code within five minutes. Each code works once;
   creating another link replaces the pending code without revoking paired phones.
4. Check project cards, current-request versus overall counts, unknown progress
   and unfinished tasks. Switch the phone off Wi-Fi to verify mobile-data access.
   Chrome → Add to Home screen provides easy access to this dashboard.
5. Revoke the phone in Motchi Settings when access is no longer wanted. A phone
   cookie expires after 30 days and then needs pairing again.

The dashboard shows project names, activity, checklist counts and task titles.
It has no conversation history, filesystem paths, comments, voice recording,
work submission or permission controls. Connection loss keeps the last rendered
cards visible and labels them disconnected; it is not an offline application.
Mac sleep stops live updates. Reconnect Tailscale and wake the Mac to resume.

## Transport and isolation

The Python listener binds only `127.0.0.1:47839`. Tailscale terminates HTTPS on
tailnet port 8443. Motchi refuses configured public Funnel and will not replace
an unrelated service on that port. Other Serve routes remain intact. Existing
Tailscale permissions still determine which tailnet devices can reach the page;
Motchi pairing additionally gates all project data.

Pairing codes expire after 300 seconds, are single-use and rate limited. Separate
mode-0600 SQLite storage holds hashed phone tokens; the browser receives a Secure,
HttpOnly, SameSite=Strict cookie. Host/Origin checks, CSP and denied browser
microphone/camera permissions constrain the page. The listener resumes only after
successful opt-in; it is not enabled just by starting the Codex desktop edition.

## Verification status

Pairing/replay/expiry/revocation, loopback binding, cross-origin/work rejection,
private data projection, enabled-only restart and Serve/Funnel preservation pass
fixtures. A 390-pixel mobile layout shows task cards and unknown progress without
horizontal overflow. The installed desktop contains all four dashboard assets.

The official signed/notarized Tailscale Mac package is installed. Actual account
sign-in, Android pairing, mobile-data access and sleep/reconnection remain pending
under MHUD-08. Fixture tests do not prove remote device acceptance.

## Existing Android/calendar app and Agent HUD

The existing signed Android app in `../../../smart-digital-calendar/android/` remains the richer local
project/conversation client for the calendar/combined edition. It uses its own
pinned certificate, pairing and device credentials. Its microphone and work
controls are not exposed through this read-only dashboard.

Agent HUD Open has a separate opt-in Local Network protocol for quota snapshots
and changes. Its credentials are not interchangeable with either Motchi service.
The public source does not include the private iPhone/Watch/iCloud product.
Successful phone status pairing does not imply remote agent approval or control.

## Optional Android conversation app — 2026-11-15 preview

The original status link above remains read-only. The separate
[Motchi Phone Android app](android/README.md) adds explicit phone conversation
pairing through the same private Tailscale service. Choose **Create phone
conversation link** in Connections; ordinary status codes cannot enable control.
The migration keeps existing devices, codes and tunnel settings, defaulting old
credentials to `status`. Control is individually revocable.

The preview supports choosing an existing agent chat, starting an offered new
chat, editable on-device speech, explicit messages, ordinary supported question
replies, Motchi discussion, foreground results/notices, reported limits and local
read-aloud. It shares the existing HUD owners and delivery receipts. Unknown
sends are never replayed; missing queue entries are closed before a late POST can
execute. Native tool permissions keep their original owner. Android 12+ with an
available offline recognizer is needed for local voice; typing works on Android 8+.

The reference [Jazzen Chen video](https://www.xiaohongshu.com/explore/6ae717450000000026027051)
uses a watch to record, an iPhone to transcribe/choose an agent and the Mac to
execute and return replies. The public [Agent HUD repository](https://github.com/jazzenchen/agent-hud-open)
contains the Mac side, not the private iPhone/watch/iCloud apps. Motchi's Android
source is in this HUD plugin, separate from the digital calendar. It does not claim
background push, Wear OS support or parity with the paid Agent HUD Remote product.
Physical phone acceptance remains pending; keep the app open for updates.

## Android and iPhone home-screen conversation

See [PHONE_APP.md](PHONE_APP.md) for the separate `/phone/` conversation surface,
scoped browser pairing, private Mac transcription and current compatibility
targets. The original `/` dashboard and its existing paired devices stay read-only.
