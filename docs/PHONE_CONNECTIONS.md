# Phone connections: Agent HUD and Motchi

Verified against the pinned Agent HUD source and current Motchi clients on
2026-11-16. These are two separate pairing protocols.

| Connection | Same reachable Wi-Fi/LAN | Away from that network | Current capabilities |
| --- | --- | --- | --- |
| Agent HUD iPhone pairing | Direct HTTPS; Tailscale is not required | Needs a reachable route, such as Tailscale/VPN | Read-only shared records |
| Motchi Android APK | Currently uses private Tailscale HTTPS | Uses the same private Tailscale route | Status, scoped conversation/replies and explicit reviewed task sends |
| Motchi Android/iPhone home-screen app | Currently uses private Tailscale HTTPS | Uses the same private Tailscale route | Scoped conversation/control and phone audio transcribed locally on the Mac |

Agent HUD's QR code carries a server address, the SHA-256 fingerprint of its TLS
certificate, a one-use invitation token and device identity. Invitations expire
after five minutes. The phone pins that certificate and exchanges the invitation
for its own revocable bearer token at `/v1/pair`. It then reads `/v1/snapshot`,
`/v1/changes` and `/v1/events`. The server prefers its LAN address and can include
Tailscale addresses as alternatives. A QR code does not itself provide remote
network access. Paired readers cannot send tasks or answer questions.

An Android native client can implement this same protocol without Tailscale on a
reachable local network. The existing Motchi APK does not yet consume Agent HUD's
`agenthud://pair` QR; it uses Motchi's separate `/api` conversation service. A direct
LAN version should retain certificate pinning, revocable device credentials and
separate status/control grants. Agent HUD read-only pairing must not silently
become permission to send messages or control agents.

A native pinned-certificate client is the straightforward LAN option. The web
home-screen app cannot bypass browser certificate validation for Agent HUD's
self-signed certificate. Mobile-data access would still need a VPN or a separately
designed authenticated relay. No such LAN control adapter or relay was installed
by this investigation; existing Tailscale settings and paired-device scopes remain.

Source references in the prepared pinned checkout: `docs/local-network.md`,
`src/crates/lan/src/server/pairing.rs`, `addresses.rs`, `connection.rs` and
`src/crates/host/src/phones.rs`. The checkout is generated under
`work/motchi-agent-hud/`; it is not a separately published Motchi phone product.
See [current Motchi phone setup](../plugins/progress-pet/hud-companion/PHONE_APP.md)
for installation, voice limits and physical-device acceptance still outstanding.
