# Motchi encrypted phone relay

This is a deployable, single-node pilot for remote Motchi access without a phone
VPN. It is not deployed by building Motchi. The Mac makes outbound HTTPS polls;
the phone sends encrypted packets through the relay. The relay has no device
keys, chat text, agent credentials or approval controls. Direct Android access on
the same reachable Wi-Fi uses pinned TLS and the same encrypted envelopes.

The Android app is the strongest client against relay compromise: its signed
client code and Mac certificate/key are independent of the relay. The iPhone and
Android web client uses WebCrypto but is served by the relay; someone controlling
that server could replace its JavaScript on a future load. Protect the web hosting
and deployment credentials accordingly. This is the normal web-client trust limit,
not a claim of protection against malicious client-code distribution.

## Pilot deployment

Use an Ubuntu LTS VPS with Python 3.10+, Caddy, 1 GiB RAM and a public domain, for
example `phone.example.com`. A DigitalOcean Regular Basic 1 GiB droplet is listed
at US$6/month on its official pricing page checked 2026-11-16. Domain, backups,
traffic beyond the allowance and operational support are additional. No hosting
account or paid resource has been created for this project.

1. Point a domain A/AAAA record at the server. Allow TCP 80/443 for Caddy. Keep
   the Python relay on `127.0.0.1:8080`; do not publish that port directly.
2. Create an unprivileged `motchi-relay` system user. Copy `server.py` to
   `/opt/motchi-relay/` and the plugin's `phone-*` assets to
   `/opt/motchi-relay/phone-assets/`. Include `phone-secure.js` and `phone-qr.js`.
3. Generate an enrollment key on the server with
   `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` and place it in
   `/etc/motchi-relay.env`, readable only by root and the service group:

   ```text
   MOTCHI_RELAY_DATA=/var/lib/motchi-relay
   MOTCHI_RELAY_BIND=127.0.0.1
   MOTCHI_PHONE_ASSETS=/opt/motchi-relay/phone-assets
   MOTCHI_RELAY_ENROLLMENT_KEY=<generated operator secret>
   PORT=8080
   ```

4. Install the supplied systemd unit, enable it, and configure Caddy with the
   supplied `Caddyfile` and `MOTCHI_RELAY_DOMAIN`. Caddy obtains the public TLS
   certificate. Keep normal certificate validation enabled on both clients.
5. Confirm `/health` over public HTTPS. In Motchi Settings → Device Connection enter the relay
   HTTPS origin and operator enrollment key, then Save remote connection. The
   Mac receives no phone permission from registration; it still needs a separate
   one-use invitation. The client removes the enrollment key after registration.
6. Create a conversation invitation and scan/paste it into Android, or open its
   web pairing link in iPhone Safari and add it to the home screen. Review and
   explicitly pair. The invitation expires in five minutes. Each phone receives
   a distinct 30-day credential, independently revocable from the Mac.
7. Test on cellular data with Wi-Fi off: status, an ordinary question/reply,
   a reviewed task send, revocation, Mac sleep/reconnect and an uncertain receipt.
   These physical-device checks are release gates, not established by unit tests.

The operator enrollment key is for a private pilot. Do not ship it in an app or
share one key with all paying customers. A public managed service still needs
per-customer enrollment, operator revocation, abuse protection, operational alerts,
backups, privacy terms and capacity tests. Agensi eligibility is separate.

## Protocol and bounds

Pairing uses a 256-bit random secret in the QR/link fragment. HKDF-SHA256 derives
separate request and response keys. AES-256-GCM authenticates every packet; response
authentication also binds the original request nonce. The Mac checks timestamps,
device expiry and scope before dispatch. Durable encrypted receipts return an
identical duplicate response without dispatching an agent action again. Agent
operation IDs and uncertain-delivery rules remain the final send authority.

The relay persists only hashed Mac host credentials. It keeps ciphertext in memory
while a phone request waits, bounded at 4 MB/packet, four requests per Mac and 32
globally. Polls return one packet at a time. The service uses at most 64 HTTP workers
and 100 registered hosts. Public requests have per-client rate bounds; only a
loopback Caddy hop is trusted to supply the final forwarded client IP. Authenticated
Mac poll/completion traffic has separate authentication and connection bounds.
Requests time out after 90 seconds; they are never silently resent as new work.

The relay can observe IP addresses, route identifiers, timing and ciphertext sizes.
It can drop or delay traffic. It cannot decrypt a packet or turn a read-only phone
into a control phone. Tool approval decisions remain with their original agent on
the Mac. The Mac must stay awake; this is not an offline or background phone agent.

Back up the relay credential database and Mac state separately. Losing the relay
database requires fresh enrollment; losing Mac device keys requires new pairing.
Do not restore or replay in-flight message bodies. Pairing links and device secrets
must never be added to access logs, analytics or a support screenshot.
