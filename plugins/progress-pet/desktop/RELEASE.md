# Release gates and update channels

The new companion is version **0.1.0**, protocol **1**, development status. Existing app/calendar releases remain independent.

## Marketplace eligibility — blocking

Obtain an explicit written answer to [SELLER_REVIEW.md](../marketplace/agensi/SELLER_REVIEW.md) before publication. Agensi permits skills using external servers but excludes installed plugins. This companion-dependent skill is therefore not assumed eligible. Also confirm the custom OAuth host, in-memory protected-skill use and one-active-client account policy. No seller message, listing submission or purchase has been performed by the build scripts.

Official rules checked: [what you can sell](https://www.agensi.io/docs/what-you-can-sell), [packaging](https://www.agensi.io/docs/packaging), [protected work](https://www.agensi.io/docs/protect-your-work), [MCP](https://www.agensi.io/docs/mcp-server), [updates](https://www.agensi.io/docs/updates).

## Platform acceptance — blocking

- [ ] Apple Silicon: real wake once, English/Chinese transcription, answer, immediate follow-up, progress/unfinished checklist, confirmed cooperative work pickup, goodbye; measure ASR, pause and answer time separately.
- [ ] Windows 11 x64: native build/install, transparent popup, tray/shortcut, microphone consent/pause/restart, bilingual keyword + whisper.cpp, OS voices and the same full demonstration.
- [ ] Each claimed host: actual project events, coverage, questions/replies, safe work pickup/receipt. Transport fixtures alone do not complete this.
- [ ] Noise, microphone denial, interrupted/unfinished speech, repeated names, stale provider response, process crash and uncertain delivery.
- [ ] Reconnect/upgrade with existing data; verify project isolation and no automatic replay.

Tests provide controller/protocol evidence, not a recognition score or speaker identity. Avoid full-duplex claims. Recognition/model-loading and endpoint latencies remain separate from the customer’s answer provider.

## Production installers — blocking

Build natively on each supported architecture. The Mac build must use Developer ID Application, hardened runtime, microphone entitlements and Apple notarization/stapling. Windows must use a trusted Authenticode certificate with a verified publisher. Configure certificates through protected build secrets, never repository files. Include applicable Electron, SDK, Python and model/runtime license notices. No speech weights or paid instructions are embedded.

`electron-builder` packages ARM64 DMG and x64 NSIS targets. Local unsigned/ad-hoc builds are review artifacts only. Review generated signing diagnostics; a successful build is not notarization. Keep the same application ID and user-data directory across updates. Do not erase data, trust records or microphone preferences. SQLite migrations are additive in this prototype; new incompatible schemas require explicit migration/backup tests.

Provide an official HTTPS download page with architecture, version, release notes, protocol range, SHA-256, signed installers and rollback/support instructions. An official download domain/feed is not configured yet. Do not replace it with a private-repository token embedded in the app.

## Two update channels

**Skill:** edit the source under `marketplace/agensi/skill`, bump skill metadata/changelog, validate and run `package.py`. Upload the reviewed text-only ZIP to Agensi using its supported creator interface. Its approval/version process controls delivery; buyers get the approved update on their next load. A GitHub commit does not update Agensi. Protected purchased instructions stay in invocation memory and are never written into installers, renderer state, caches or export files.

**Companion:** use a signed installer from the official HTTPS channel. The updater manifest contract is implemented in `lib/updates.cjs`; it requires a build-pinned Ed25519 public key, HTTPS artifact, matching platform, SHA-256 and protocol range before presenting a download. No automatic install/restart occurs. OS signing verification is a separate production gate. Until the official signing identity/feed exists, update checks report “not configured” and do not download anything. Never silently update the skill from GitHub or replay uncertain work after an upgrade.

The existing private GitHub repository remains the source of truth with preserved history. Tag validated versions; keep installers, models, credentials and private project state out of Git. A future public download location can host approved signed binaries without exposing source. Choose pricing only after eligibility, both platform demonstrations and per-host compatibility are established.
