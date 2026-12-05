# Android phone access — Motchi 0.21

Use the [Motchi Android 0.2.0 app](android/README.md) for direct encrypted access
on the same reachable network. It needs no VPN app. Away-from-home access requires
the separately deployed HTTPS relay; **no relay is currently deployed**.
The [Android/iPhone home-screen app](PHONE_APP.md) is a separate relay-only client.
Neither phone client replaces the smart digital calendar.

## Choose the access scope

In Motchi HUD → Settings → Device Connection:

- **Create read-only invitation** grants the Android app project status only.
- **Create conversation pairing link** grants supported Motchi discussion, reviewed
  task messages and ordinary question replies. It never grants native tool approval.

Scan the Android QR with the phone camera or paste its complete `motchi://pair#…`
link into Motchi. Choose **Review pairing link**, inspect the Mac address, configured
relay and scope, then **Pair**. Invitations last five minutes and are one-use. Opening
a QR does not automatically pair or send work. Each phone gets an independently
revocable thirty-day credential. Old status access never silently becomes control.

Nearby TLS pins the exact Mac certificate from the invitation. Remote requests use
normal public HTTPS plus the same authenticated encryption envelope. A failed direct
attempt can use the configured relay with the same request ID and encrypted packet.
Durable receipts prevent fallback from submitting the same instruction twice.

## Phone behavior

The APK supports exact chat selection, offered new-chat destinations, editable
on-device speech, explicitly reviewed sends/replies, Motchi discussion, reported
limits, foreground results/notices and optional offline read-aloud. Android 8+
supports typing. On-device speech needs Android 12+ and a compatible installed
recognizer/language. Backgrounding stops recording/playback. No cloud speech
fallback, Wear OS companion or background push is included.

Keep the Mac awake. Nearby use requires a reachable LAN; remote use requires the
operator's functioning relay and internet on both devices. The relay does not run
agents or speech models. The user-selected agent and original permission owner
remain authoritative. Uncertain delivery stays visible and is not replayed.

For setup and hosting steps use [PHONE_APP.md](PHONE_APP.md) and the
[relay guide](relay/README.md). For an initial pilot, the documented recommendation
is a DigitalOcean Ubuntu LTS 1 GiB VPS at US$6/month, plus a domain/Caddy and any
additional usage, backup, tax or support costs. This is an estimate, not a deployed
service or a tested capacity claim.

## Upgrade and acceptance

The new APK retains legacy tokens, drafts and operation receipts. Legacy connections
are marked as requiring a fresh encrypted invitation; they are not silently converted.
Pending delivery blocks replacement pairing/disconnect until its original receipt is
reconciled. Saved Mac device records keep their original scope. Earlier Tailscale
setup instructions are historical; they are not required for the new phone protocol,
and this guide does not authorize changing existing tunnel configuration.

Fixture tests and the locally signed APK are development evidence. Physical Honor
Magic7 installation, nearby/cellular transitions, microphone/language behavior,
Mac sleep/reconnection and real reviewed question/task delivery remain unverified.
The iPhone web app requires a deployed relay and its own physical-device acceptance.
Production Mac signing, portable installation and Agensi eligibility remain separate
[release gates](../release/READINESS.md).

Agent HUD's own read-only iPhone sharing and the calendar's local pinned transport
use different credentials and do not confer Motchi phone control. See
[PHONE_CONNECTIONS.md](../../../docs/PHONE_CONNECTIONS.md).
