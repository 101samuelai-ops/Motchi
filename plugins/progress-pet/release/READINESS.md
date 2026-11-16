# Customer release evidence — 2026-11-16

**Not ready for customer payments.** The requested product is one Motchi experience
including its HUD, with encrypted local and remote phone access without requiring
Tailscale. Remote access is required; a local-only release does not meet this scope.
The calendar remains a separate product. Product source is now 0.21.0, Android is
0.2.0 and the unchanged Agensi workflow is 0.4.0 / protocol 2. Android implements
direct pinned LAN access and encrypted relay fallback. The iPhone/web client uses
the relay only, including when nearby. No relay is deployed; fixtures and locally
signed development builds do not establish customer availability.

The paired 0.21.0 development apps are installed on the creator Mac. The rollout
records verify 92 resources, signatures, preserved settings/drafts/device scopes
and HUD-only startup. This is acceptance for this existing installation, not
portable customer installation, production signing or remote-phone acceptance.
Live UI inspection verifies the unified Phone & connections page, removal of the
legacy Local Network page and one sleeping husky. Native conversation-bubble
inspection remains unavailable because the inspection tool times out; that visual
check remains open. A fresh Claude account reading is connected but has no numeric
quota window or browser observation metadata, so quota acceptance remains open.

## Distribution boundaries

| Artifact | What it actually provides | Customer status |
| --- | --- | --- |
| Six-file Agensi ZIP | Protected workflow instructions and references for the authorized MCP agent | Review candidate; runtime eligibility unresolved |
| Shared-agent source ZIP | Allowlisted native/MCP source, launcher and three phone PNGs; creator builds locally | Developer material; not a full Motchi HUD installer |
| `package_native.py` ZIP | Production-signed, matched companion/HUD bundles and integrity manifest | Paired artifact packaging; no portable first-run installer or customer acceptance implied |
| Installed development apps | This creator Mac's running product and private configuration | Not distributable; personal launch paths and ad-hoc identity |
| Relay source and deployment recipe | Server implementation and operator instructions | No deployed service, domain or availability commitment implied |

No artifact in this table can substitute for a different row. In particular,
Agensi does not deliver apps, install plugins or host the relay.

## Exact qualification still required

Record observations for the final signed artifact hashes, not a general `ready=true`
flag. Keep private test logs separately; publish only sanitized results.

| Gate | Evidence that closes it | Current disposition |
| --- | --- | --- |
| One customer launch | A fresh account opens one Motchi entry point; exactly one HUD/companion owner appears; second launch, quit, crash and relaunch preserve state | Safe HUD auto-start/reuse and Reconnect Motchi are implemented; HUD-only startup verified on the creator installation. Fresh-customer acceptance remains open |
| Portable runtime | Launch from a moved `/Applications` bundle with no repository, Codex development tools, global Python or Swift compiler; provision required dependencies/models with explicit consent and useful failure recovery | Open |
| Production identity | Stable bundle IDs, same Developer ID team, hardened runtime, appropriate entitlements, notarization/stapling and Gatekeeper approval for the exact final pair | Open; ad-hoc development signatures do not pass |
| Clean install and upgrade | Fresh supported Mac installation plus old-to-new upgrade, interrupted update and rollback; settings, drafts, receipts, pairings, original request owners and paused microphone preserved | Open |
| Local phone encryption | Physical Android joins over the same LAN without Tailscale; trusted identity/pairing, interception rejection, revocation, read-only/control separation, reconnect and exact receipt behavior verified | Pinned-TLS/envelope fixtures pass; physical Android acceptance remains open. Web/iPhone has no direct LAN transport |
| Required remote service | Operator-owned domain and public HTTPS endpoint; production relay deployed; Mac and phone on different networks with Tailscale absent; encrypted request/result roundtrip and original-owner rules verified | Python relay, Caddy and systemd source prepared; no hosting account or deployed endpoint |
| Relay operations/security | End-to-end key verification, tamper/replay/wrong-device rejection, bounded concurrency/queues/payloads/expiry, proxy timeouts, abuse controls, certificate renewal, restart/outage and logging review; measured pilot load on the chosen host | Isolated transport/crypto checks pass; production capacity, operations and per-customer enrollment/entitlements remain open |
| Real phone compatibility | Honor Magic7 and physical iPhone: pairing, cellular/Wi-Fi transition, home-screen launch, microphone permission, local transcription, sleep/background recovery, revoke and uncertain delivery | Open; desktop WebKit and synthetic PCM are insufficient |
| Advertised agents and speech | Fresh supported account/client setup, real normal question and reviewed exact-chat work for every advertised route; bilingual voice/turn-taking and measured latency on supported hardware | Open for the advertised customer scope |
| Downloads and maintenance | Public HTTPS signed-artifact/checksum channel, published compatibility policy and safe paired update/rollback procedure; signed feed if advertising automatic updates | No production download/feed |
| Rights, privacy and support | Final dependency/model/license inventory, Apache/MIT notices, original character rights, excluded restricted sprites, provider-mark use, support contact, retention/deletion policy and remote-service terms | Creator sign-off required |
| Agensi eligibility and delivery | Written decision on the required native+remote arrangement, then real authorized protected skill/reference loading and approved listing | Seller question prepared; not sent |

The Mac must be awake and online for agent work and local speech. Remote access
does not run the Mac's models or agents in the cloud. Phone compatibility is not
a native iPhone/watch release. Account linking is not universal task permission.
The public service cannot be sold as complete merely because nearby Android works.

## Why the existing pair is not portable

The source launcher `skills/completion-pet/scripts/completion_pet.py` builds using
Swift and writes project, Python, lock and log paths into bundled `launch.json`.
`CompletionPet.swift` exits with `Missing --project` when that configuration and
launch arguments are absent. The HUD's `upstream-overlay/motchi.rs` reads the local
support-directory companion configuration. A development auto-start repair can
improve this Mac's experience without solving a new customer's installation.

Deleting `launch.json`, renaming a bundle or nesting the pair is therefore not a
portable-runtime fix. The release packager correctly refuses the installed pair
before producing an archive. Its component fingerprints and repeated verification
after copying bind the actual packaged files; they cannot certify human acceptance.
Extended metadata is covered by Apple verification and the final archive hash;
`treeSha256` specifically covers names, file modes, links and file bytes.

## Hosting recommendation

Use one small Ubuntu LTS VPS for the current Python relay, with Caddy terminating public
HTTPS and the Python service reachable only on loopback. Keep one relay codebase.
For a measured initial pilot, DigitalOcean's Regular Basic **1 GiB / 1 vCPU / 25 GiB
SSD / 1,000 GiB transfer** option is **US$6/month** at the checked official price.
This is a starting capacity, not a concurrency or availability guarantee. Budget
separately for a domain, backups if used, tax and excess transfer. Choose the region
only after measuring the owner's intended Mac/phone networks, including cellular.

Caddy provisions and renews public certificates with correct DNS and reachable
ports 80/443. The native Android client pins the Mac's direct TLS certificate from
the reviewed invitation. The browser uses the public relay and does not ask iPhone
users to bypass or install trust for that self-signed LAN certificate.
Application-level encryption must be verified separately from HTTPS. A browser
client delivered by the relay also trusts that origin's JavaScript; do not promise
protection from a malicious origin unless the client/key-verification design provides it.

Cloudflare Workers starts at $5/month but uses a different execution model.
Converting this Python long-poll relay into Worker/Durable Object code is not part
of this recommendation. No server, account, domain, credential, firewall change or
paid service was created by this audit.

The [relay guide](../hud-companion/relay/README.md) contains the deployment recipe.
Its operator enrollment secret is for a private pilot. A paying multi-user service
needs individual enrollment, operator revocation, monitoring and an approved
entitlement design; one shared enrollment key must not ship to every customer.

## Pricing decision prepared for the owner

If Agensi approves the complete arrangement, test **$9/month** as a launch hypothesis,
with remote access included rather than a separate unlock fee. Do not promise
lifetime remote hosting for a one-time skill payment. At the official 70% creator
share, $9 yields $6.30 before the creator's taxes, refunds, operations and support;
ten subscribers yield $63/month before those costs. These are arithmetic examples,
not demand, profit or capacity forecasts. Billing/relay entitlement enforcement is
not established by choosing a price. Avoid a yearly commitment until operations are proven.

Agensi minimums are $1 one-time (card payments from $5) or $5/month subscription.
It keeps 30% of the net price excluding VAT and covers payment fees from that share.
Outside paid checkout links, upsells, unlock codes and custom refund terms are
prohibited in the listing. If Agensi rejects the runtime arrangement, choose a
separate native-software sales channel; do not mislabel the app as a skill.

Official sources checked with verified HTTPS on 2026-11-16:
[Agensi eligibility](https://www.agensi.io/docs/what-you-can-sell),
[packaging](https://www.agensi.io/docs/packaging),
[pricing](https://www.agensi.io/docs/pricing-your-skill),
[payouts](https://www.agensi.io/docs/earnings-and-payouts),
[listing restrictions](https://www.agensi.io/docs/protect-your-work),
[DigitalOcean](https://www.digitalocean.com/pricing/droplets),
[Caddy HTTPS](https://caddyserver.com/docs/automatic-https),
[Cloudflare](https://developers.cloudflare.com/workers/platform/pricing/).
[Apple enrollment](https://developer.apple.com/programs/enroll/) is US$99 per
membership year, with regional pricing; enrollment alone is not signing acceptance.
