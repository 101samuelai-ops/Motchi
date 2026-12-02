# Motchi Hub releases

The Mac Hub bundles its conversation service. Use the [Hub source guide](../../../motchi-hub/SOURCE.md)
for the build entry points and the [installation guide](../distribution/INSTALL.md)
for supported packages. The Hub, agent skill, and Calendar have separate releases.

Use the desktop release workflow to package the app and bundled Workbench for
distribution. The beta channel publishes desktop binaries to the separate
[Motchi Hub downloads repository](https://github.com/101samuelai-ops/Motchi-Hub-Downloads).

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

**Settings → Updates** checks the invite-only downloads repository.
Click **Update** to download and verify the Tauri-signed package, install
it, and restart Motchi. Testers accept a GitHub repository invitation and
sign in through GitHub CLI once per device. Existing installations need one manual
install to receive the updater and its verification key. Linux updates
replace the installed AppImage, which must be writable.

The [desktop release workflow](../../../.github/workflows/motchi-release.yml)
builds and checks three desktop packages. The macOS Apple Silicon ZIP contains
the ad-hoc-signed beta app. Windows x64 ships an NSIS setup executable. Linux
x64 ships an AppImage. The Mac update payload is a separate signed archive.
Publication requires a fresh tag matching the version in `plugin.json`, all
three builds, valid updater signatures, and a manifest linking to the exact
GitHub assets. An existing tag with a published preview retains its original
assets.

Set repository variable `MOTCHI_UPDATER_PUBLIC_KEY` to the Tauri signing public
key and store its private key and optional password in the GitHub Actions
secrets `TAURI_SIGNING_PRIVATE_KEY` and `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`.
For notarized Mac builds, set `MOTCHI_MAC_NOTARIZE` to `true` and configure
the base64 Developer ID certificate and password, Apple ID and app-specific
password in the workflow's Apple secrets. Set `APPLE_TEAM_ID` and
`APPLE_SIGNING_IDENTITY` as repository variables.

A matching source version tag builds the signed beta packages. To publish
automatically, set `MOTCHI_DOWNLOADS_PUBLISH` to `true` and add a
`MOTCHI_DOWNLOADS_TOKEN` Actions secret with Contents write access only to
the downloads repository. The release job stages the packages as a draft,
checks all asset uploads, then makes the version available to testers.
Invite testers to the downloads repository. It only hosts the beta
instructions, installers, and update feed.
See [desktop beta installation](DESKTOP_BETA.md) for platform steps.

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
