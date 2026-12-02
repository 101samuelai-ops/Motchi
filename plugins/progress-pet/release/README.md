# Motchi Hub releases

The Mac Hub bundles its conversation service. Use the [Hub source guide](../../../motchi-hub/SOURCE.md)
for the build entry points and the [installation guide](../distribution/INSTALL.md)
for supported packages. The Hub, agent skill, and Calendar have separate releases.

The installed development apps are not customer installers. They contain a local
launch configuration, depend on a local Python/Codex installation and have ad-hoc
signatures. Do not zip them for customers. Stable production identity, portable
first-run setup, Python/dependency provisioning and a clean-Mac install/upgrade
acceptance test remain required. No production signing identity or download feed
is configured. The HUD's Updates page tells users that clearly.

The current customer target is one desktop Motchi experience for questions/replies,
project answers, visual checklists, supported messages, roles and truthful account
limits. Phone/remote work is paused and outside the launch claim. See
[READINESS.md](READINESS.md) and [PORTABLE_INSTALL.md](PORTABLE_INSTALL.md) for
the historical installation audit and production qualification gaps.

## Creator update procedure

1. Build from the pinned upstream and the Motchi overlay. Run unit, socket,
   built-UI, native signature, and interaction checks on the candidate.
2. Replace the installed Hub when the user has finished active work. Keep a
   rollback copy and verify the bundle, its conversation service, and existing
   settings after launch.
3. Qualify first-run setup on a clean Mac and obtain production signing and
   notarization before publishing a customer release.

A future in-app updater needs a pinned signed-manifest key, HTTPS feed, architecture
and version validation, package hash, Apple publisher verification, the same safe
preflight and rollback journal. Until those gates are complete, Updates offers
no download.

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
