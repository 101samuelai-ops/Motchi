# Phone connections in Motchi 0.21

Motchi 0.21 source replaces the phone's Tailscale dependency with encrypted direct
and relay transports. Android 0.2.0 supports both routes. The Android/iPhone web
client uses the relay only. **No relay is deployed or hosting account configured by
this source update.** Building or installing the apps does not create remote access.

The matched 0.21.0 development Mac pair is installed with resource/state checks and
HUD-only startup verified. The physical phone and remote-service checks below are
still separate open acceptance work.

| Client/protocol | Nearby network | Away from the Mac | Scope |
| --- | --- | --- | --- |
| Motchi Android 0.2.0 APK | Direct HTTPS pinned to the certificate in the reviewed invitation; encrypted packets | Configured public HTTPS relay; same encrypted packet on fallback | Separately granted status or conversation/control |
| Motchi Android/iPhone home-screen web app | Uses the configured relay, including when nearby | Same relay; public browser-trusted HTTPS required | Separate conversation/control pairing; explicit phone audio can be transcribed locally on the Mac |
| Agent HUD's own iPhone protocol | Its separate direct pinned HTTPS connection | A reachable route must be supplied separately | Read-only shared records; not Motchi conversation/control |
| Smart digital calendar | Its own paired local-network service | Not provided by this phone increment | Separate calendar product and credentials |

## One Motchi device protocol, Phone & Tablet/iPad routes

In Motchi HUD → Settings → **Device Connection**, choose **Phone connection** (`Android phone` or `iPhone`) or **Tablet / iPad connection** (`Android tablet` or `iPad`). Step 1 exposes a **shareable installation QR** (zero secrets, never containing `#fragment` keys); when no Android APK download URL is configured, Step 1 hides unavailable APK links accurately. For iPhone and iPad, Step 1 uses the installable Safari Home Screen web app over trusted HTTPS (`<relayUrl>/phone/`) with no native App Store or TestFlight release configured, and links to the Apple / PWA source at `https://github.com/101samuelai-ops/Motchi`.

Separately after installation, Step 2's **Create read-only invitation** or
**Create conversation pairing link** action creates a one-use invitation valid for
five minutes. The Android QR uses `motchi://pair#…`; the web QR appears only when a
relay is configured and uses its `/phone/#…` page. Inside the installed iPhone/iPad Home Screen web app, **Scan pairing QR** decodes a photo of the desktop QR locally (via camera capture input and pinned `jsQR 1.4.0`, with zero image upload and a paste fallback) because the system Camera opens Safari outside the Home Screen app's IndexedDB storage. Review the connection before
pairing. An invitation contains a random 256-bit secret, exact Mac identity and
certificate fingerprint, scope and the configured relay; it is never embedded in a
public installation QR, GitHub link, or log. Each successful pairing receives its own revocable 30-day device key.

Android checks the exact Mac TLS certificate and its validity. Its trust override
is limited to that connection; relay HTTPS retains normal certificate validation.
A failed direct connection may use the relay with the identical sealed request,
so fallback does not manufacture a second work instruction. Android does not
consume Agent HUD's `agenthud://pair` links.

The web client uses WebCrypto and stores nonextractable direction keys in IndexedDB.
It must run on the exact relay origin in its invitation. It does not bypass iPhone
certificate validation or connect directly to the Mac's self-signed LAN endpoint.
There is no native iPhone or watch app in this release. A web client also trusts
JavaScript served by its origin; do not claim protection against a compromised
server that replaces that client code.

Requests use AES-256-GCM with separate HKDF-SHA256 request/response keys. Responses
bind the original request nonce and ID. The Mac enforces expiry, revocation and
scope; durable encrypted receipts and original operation IDs prevent duplicate
agent dispatch. A relay cannot upgrade status access or approve native agent tools.
It can observe routing metadata and timing or delay/drop traffic. Original agents
remain the owners of questions, permissions and actual work.

## Required remote service

Remote access is a release requirement, not an optional future feature. The source
includes a Python relay, systemd unit and Caddy configuration under
[`hud-companion/relay/`](../plugins/progress-pet/hud-companion/relay/README.md).
The Mac polls outward; no home-router port forwarding or VPN app is required.
The relay handles bounded ciphertext queues and does not run the Mac's agents or
speech models. The Mac must stay awake and online.

Recommended pilot: an Ubuntu LTS DigitalOcean Regular Basic 1 GiB / 1 vCPU VPS,
listed at **US$6/month**, plus a domain and Caddy. This is a starting estimate,
not a capacity/availability promise; domain, optional backups, tax, excess transfer
and support are additional. No hosting has been bought, provisioned or deployed.
See [release evidence and official sources](../plugins/progress-pet/release/READINESS.md)
before making a customer availability claim.

## Existing connections and acceptance

The update preserves saved device records and original scopes, drafts and delivery
receipts. Legacy tokens are not silently converted into new encryption keys or
upgraded to control. Existing phone clients need a fresh encrypted invitation;
resolve uncertain sends with their original owner before changing that connection.
Stored Tailscale settings are not an instruction to reconfigure or remove its service.
Do not assume an earlier phone URL remains compatible with the new transport.

Agent HUD's separate read-only protocol remains distinct: its pinned source uses
`/v1/pair`, `/v1/snapshot`, `/v1/changes` and `/v1/events` with one-use invitations.
Those credentials never become Motchi control authorization. The calendar and its
pairing remain separate too.

Fixture checks cover encryption, pinned TLS, replay/restart receipts, scope,
revocation and relay routing. They do not establish physical Honor Magic7/iPhone,
cellular access, local speech, background/sleep recovery or customer installation.
See [phone setup and limits](../plugins/progress-pet/hud-companion/PHONE_APP.md).
