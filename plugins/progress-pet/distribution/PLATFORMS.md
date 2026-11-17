# Mac, Windows and Linux

Checked **17 November 2026** against Motchi **0.21.1**, Agent HUD's current README,
platform guide and **0.6.6 release notes**. Platform support belongs to a particular
product/version; using part of Agent HUD does not give Motchi all its latest ports.

## Can I use this folder on my computer?

| Component | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Offline guide and Markdown skill | Yes | Yes | Yes |
| Shared Python MCP core | Available; extracted core tested on Mac | Portable source; this kit has not had a native Windows acceptance run | Portable source; this kit has not had a native Linux acceptance run |
| Full Motchi husky + HUD interface | Tested existing Apple Silicon development setup; source build instructions included | Not included as a working integrated GUI | Not included as a working integrated GUI |
| Full app on a clean recipient account | Still needs acceptance | Not available | Not available |
| Prebuilt installer in this kit | None | None | None |
| Local voice through this kit | Optional Mac setup, separate models and consent; human quality acceptance open | No integrated Motchi voice release | No integrated Motchi voice release |

**Use the current kit for developer evaluation.** The MCP core can keep scoped
project plans, checklists and supplied context without a GUI. Visual notifications,
Motchi question presentation and voice need the running native companion. Do not
expect the husky to appear after configuring only MCP on Windows or Linux.
Intel Mac GUI qualification is also open. The older Electron prototype is not the
current integrated product and is not included as a replacement.

## What the linked Agent HUD repository actually offers

| Product / package | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Agent HUD 0.6.6 release | macOS 14+, Apple Silicon and Intel downloads; main release | Unsigned x64 test installer | Unsigned x86_64 AppImage and amd64 DEB test packages |
| Agent HUD qualification | macOS is the established platform | Preview; Windows acceptance remains distinct from CI compilation | Release notes explicitly say packages have not been tested on a real Linux desktop |
| Source builds | Matching host/toolchain required | Matching host/toolchain required | Matching host/toolchain and Tauri/GTK dependencies required |
| Motchi 0.21.1 | Native Swift companion + pinned HUD with local changes | Portable MCP only | Portable MCP only |

Agent HUD's Linux edge HUD requires gtk-layer-shell; on Wayland it requires a
compositor supporting wlr-layer-shell, which GNOME does not offer. Its Windows and
Linux previews have additional account, navigation and update limitations. Even
upstream does not promise that every feature works on every OS or distribution.

Agent HUD's public **source** and its **downloaded release** also differ: its README
says source builds do not install client hooks, so approvals, questions and most
replies remain in the originating client. Its release's broader feature table is
not evidence for a plain source build or for Motchi's older pinned overlay.

Motchi stays pinned at `d14bc43fe117f2f5d4e9143d5ebcf92c62225a66` with its existing
repairs. This guide does not upgrade that dependency. The latest upstream README
lists twelve messaging clients; Motchi's delivery enum contains four. Hermes task
launch/result collection is a separate Motchi route. See the agent checklist.

## What still needs building for a universal Motchi app

A portable companion host, OS-specific window/credential/agent adapters, an included
runtime, first-run setup, and platform-specific installers are needed. Then each
platform needs real installation, question/reply, messaging, quota, quit/relaunch
and update tests. The existing personal Mac apps contain local paths and cannot
serve as portable customer installers.

This folder is complete for its **skill + runtime + source preview** scope. It is
not a complete binary app distribution. A one-click installer for every computer
remains unfinished; packaging source into a ZIP does not complete that work.

## Reference sources

- [Agent HUD README at reviewed revision](https://github.com/jazzenchen/agent-hud-open/blob/f847cb771179e2fe546c54a5c5d634daef9ba5a2/README.md)
- [Agent HUD 0.6.6 release and actual downloads](https://github.com/jazzenchen/agent-hud-open/releases/tag/v0.6.6)
- [Agent HUD platform guide, documented for 0.6.5](https://github.com/jazzenchen/agent-hud-open/blob/f847cb771179e2fe546c54a5c5d634daef9ba5a2/docs/platforms.md)
- [Agent HUD platform build limits](https://github.com/jazzenchen/agent-hud-open/blob/f847cb771179e2fe546c54a5c5d634daef9ba5a2/docs/platform-builds.md)

The reference's introduction, pictures, install path and per-agent tables informed
this guide's structure. Its marketing, feature claims and installers are not
rebranded as Motchi's.
