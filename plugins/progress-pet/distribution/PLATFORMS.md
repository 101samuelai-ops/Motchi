# Mac, Windows and Linux

Motchi **0.23.0** · developer preview. The Windows share installer is
qualified only when its accompanying `windows/verification.json` records a
successful native CI installation check. Source-only exports omit that installer.

## Can I use this folder on my computer?

| Component | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Offline guide and Markdown skill | Yes | Yes | Yes |
| Shared MCP core | Extracted source tested on Mac | Frozen server checked when matching Windows CI evidence is included | Portable Python source; no native Linux acceptance |
| Motchi + Hub interface | Existing Apple Silicon development setup; 0.23.0 requires a new paired source build | Windows 10/11 x64 text preview, installed native WebView2 tested on CI when verification is included | Not qualified or supplied as a GUI |
| Prebuilt installer | No portable Mac installer in this kit | `windows/Motchi-Hub-Setup.exe` when included; unsigned preview | None |
| Voice | Optional local Mac setup; models/consent separate, human quality acceptance open | Not implemented | Not implemented |
| Physical customer device | New-account acceptance still needed | User selected CI; physical hardware and real-account GUI acceptance remain open | Not tested |

The Windows app uses the current native HUD, shared cards/settings and animated
husky. It includes project progress, original-owner supported questions, editable
instructions, cooperative paper planes, agent updates and independent text enquiries.
It does not substitute the older Electron prototype. Intel Mac qualification is open.

Enquiries require the user's separately installed and signed-in Codex CLI. CI
verifies the missing-provider path and retained question; actual enquiry inference
was separately verified on Mac. Quota readers and native client hooks remain
provider/OS dependent. The portable cooperative MCP route is available to compatible
local tool hosts; website-only sign-in does not enable it.

Windows verification covers an installed NSIS package, actual WebView2 rendering,
repeated husky opening, saved drafts after reload, a retained enquiry failure,
an exact-owner question/answer, an edited paper-plane round trip and its reply in
Motchi's central overview. The 0.23 check also covers roles inside Agents, routed
task delivery and plan-backed monitoring/finished announcements. It also checks the packaged MCP server, including
Unicode paths. The current source exposes 32 tools. Browser fixtures separately cover safe question rejection,
uncertain-answer retention and drafts edited during an outstanding request.
The build's screenshots and exact commit travel in `windows/verification.json` and
adjacent evidence. No fixture is described as a real customer account test.

## What the linked Agent HUD repository actually offers

| Product / package | macOS | Windows | Linux |
| --- | --- | --- | --- |
| Agent HUD 0.6.6 release | macOS 14+, Apple Silicon and Intel downloads; main release | Unsigned x64 test installer | Unsigned x86_64 AppImage and amd64 DEB test packages |
| Agent HUD qualification | macOS is the established platform | Preview; Windows acceptance remains distinct from CI compilation | Release notes explicitly say packages have not been tested on a real Linux desktop |
| Source builds | Matching host/toolchain required | Matching host/toolchain required | Matching host/toolchain and Tauri/GTK dependencies required |
| Motchi 0.23.0 | Native Swift companion + pinned HUD with local changes | Native HUD/text workbench preview + frozen MCP | Portable MCP source; GUI unqualified |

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

## Remaining platform work

Production signing/update delivery, a portable Mac customer installer, Linux GUI,
physical Windows acceptance and broader native account/adapters still need their
own checks. Windows voice is absent. The personal installed Mac apps contain local
paths and are deliberately excluded from the share kit. Use the recipient build
instructions instead; do not forward a personal app bundle.

## Reference sources

- [Agent HUD README at reviewed revision](https://github.com/jazzenchen/agent-hud-open/blob/f847cb771179e2fe546c54a5c5d634daef9ba5a2/README.md)
- [Agent HUD 0.6.6 release and actual downloads](https://github.com/jazzenchen/agent-hud-open/releases/tag/v0.6.6)
- [Agent HUD platform guide, documented for 0.6.5](https://github.com/jazzenchen/agent-hud-open/blob/f847cb771179e2fe546c54a5c5d634daef9ba5a2/docs/platforms.md)
- [Agent HUD platform build limits](https://github.com/jazzenchen/agent-hud-open/blob/f847cb771179e2fe546c54a5c5d634daef9ba5a2/docs/platform-builds.md)

The reference's introduction, pictures, install path and per-agent tables informed
this guide's structure. Its marketing, feature claims and installers are not
rebranded as Motchi's.
