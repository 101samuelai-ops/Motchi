# Paired native releases

Motchi HUD and the native companion share plugin source release **0.21.0**. The Agensi
workflow skill has its own **0.5.0** version and shared-agent protocol **2**.
Phone work is paused and excluded from the current desktop launch. The preserved
phone APK candidate is 0.2.0; the calendar and Electron prototype remain separate.

The installed development apps are not customer installers. They contain a local
launch configuration, depend on a local Python/Codex installation and have ad-hoc
signatures. Do not zip them for customers. Stable production identity, portable
first-run setup, Python/dependency provisioning and a clean-Mac install/upgrade
acceptance test remain required. No production signing identity or download feed
is configured. The HUD's Updates page tells users that clearly.

The current customer target is one desktop Motchi experience for questions/replies,
project answers, visual checklists, supported messages, roles and truthful account
limits. Phone/remote work is paused and outside the launch claim. See
[READINESS.md](READINESS.md) for qualification and [PORTABLE_INSTALL.md](PORTABLE_INSTALL.md)
for the concrete installation blockers. Moving two apps into one ZIP does not
resolve runtime provisioning, first launch or permissions.

## Creator update procedure

1. Make changes in `plugins/progress-pet/`; preserve the pinned HUD receipt/ownership
   repairs. Bump both plugin manifests and `scripts/release_version.py`. The HUD
   builder stamps its plist/Tauri version from the manifest; the native builder
   stamps its plist from `release_version.py`.
2. Run unit, socket, built-UI, native build/signature and interaction tests. Build
   both candidates. Preserve installed apps until the pair passes. Keep microphone
   Pause, project state, accounts, roles, layouts, drafts and uncertain receipts.
3. For production, resolve portable first-run setup, sign both apps with the same
   Developer ID, stable `io.motchi.companion` / `io.motchi.hud` identities, hardened
   runtime/appropriate entitlements, then notarize and staple.
   Run `package_native.py --companion /path/Mochi.app --hud '/path/Motchi HUD.app'
   --output /release/motchi-VERSION-macos-arm64.zip`. It fails closed on personal
   launch data, mismatched versions/publisher, invalid/ad-hoc signatures or missing
   notarization. It creates one paired archive and SHA-256/component manifest;
   it does not install apps or implement an updater. Each component's `treeSha256`
   binds paths, file modes, symlink targets and file contents. The copied bundles
   are verified again before archiving; existing archives/manifests are never
   intentionally replaced. The manifest says `customerInstaller: false`: this
   operation establishes package integrity, not clean-customer acceptance.
4. Commit/push source to private GitHub. Tag a production release only after its
   customer gates pass. Serve the signed pair, release notes and checksum from an
   approved public HTTPS download channel; never put private GitHub tokens in apps.
5. Apply the **whole pair** at a safe boundary: no active owned work, live question/
   approval, pending/uncertain send retry or unsaved composer. Make a rollback copy
   of both bundles and user state; atomically stage replacements, verify signatures,
   then launch and verify ownership leases/resources/settings. Roll back the pair
   if startup fails. Never reconstruct old live request IDs or replay receipts.

A future in-app updater needs a pinned signed-manifest key, HTTPS feed, architecture
and version validation, package hash, Apple publisher verification, the same safe
preflight and rollback journal. This is **not implemented** by the Electron prototype's
independent updater. A filesystem-local install script from development is also not
a customer updater. Until those gates are complete, Updates offers no download.

## Agensi update procedure

Edit `editions/agents/skills/motchi-agent-companion/`, bump its metadata and packager
version, validate and export a new text-only ZIP. Upload to the existing listing in
Creator Studio → Skills with a higher numeric/dotted version and changelog (maximum
2,000 characters; subscriptions require at least 5). The current live version stays
available during review. Buyers get the newest approved skill on their next load at
no new charge. A GitHub push does not publish to Agensi or update installed apps.
Do not place paid skill instructions or Agensi credentials in runtime downloads.

## Production status

Prepared for review, not approved for sale. Agensi currently excludes installed
plugins/apps and permits disclosed external-MCP workflow skills; the required local
runtime arrangement needs its decision. See the creator handoff in
`../marketplace/agensi/agents/CREATOR-REVIEW-2026-11-16.md`. No submission, sale, publisher
identity, pricing or successful clean-customer installation is implied.

The [2026-11-16 creator review](../marketplace/agensi/agents/CREATOR-REVIEW-2026-11-16.md)
supersedes the older handoff's offer/dependency assumptions. The earlier sealed
creator archive remains historical evidence. The revised desktop skill is a prospective 0.5.0 candidate, not a published or
approved listing. Earlier 0.4.0 packages are preserved.
