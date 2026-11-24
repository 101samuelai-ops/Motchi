# Project checkpoints

| Project | File location | Last confirmed checkpoint | Next action |
| --- | --- | --- | --- |
| Motchi Hub | [Motchi checkout root](../) | 2026-11-23. Both Mac apps are on 0.23.1. The 0.23.1 Windows installer launched WebView2, then failed on an enquiry with no host sessions. The fix at `5ac7b69` passed the Windows WebView2 smoke suite with a replacement workbench in the installed copy. | Build and smoke-test a Windows installer that includes the corrected workbench. |
| Gemini agy | [HUD companion overlay](../plugins/progress-pet/hud-companion/upstream-overlay/) | 2026-11-24. Uncommitted changes on `codex/windows-release` at `5ac7b69`. The signed Mac update adds a saved Enabled toggle. Browser tests verified the Off label and that toggling hides and restores the HUD mark. The installed app restarted and reports Gemini agy enabled. A macOS capture error interrupted the live Settings check. | Connect a Gemini agy task route before assigning it work. |
| Kimi Desktop | [Paper Plane routes](PAPER_PLANE_ROUTES.md) | 2026-11-24. Motchi checkout `codex/windows-release` at `5ac7b69` with the Kimi Desktop connector in local changes. Signed-in Kimi Work 3.2.18 showed no MCP tab. Custom Plugin did not open the builder, and a Work task given `/plugin builder` reported it could not find it. The cached official 3.2.28 package matched Moonshot's checksum. The update log shows insufficient space during extraction. Static inspection of 3.2.28 still found an MCP capability check for showing the tab. Motchi had zero live Kimi Desktop mailboxes and zero Kimi Desktop Paper Planes. Both native mailbox flight-event tests passed earlier. Live delivery and the visible animation remain unverified. | Retry the official update after freeing disk space. If local MCP setup becomes available, load the project connector in an isolated Work task and verify the mailbox, receipt, and folding and flight animation. |

The local 0.23.1 Hub build now starts independently. The ChatGPT watcher
launched Hub, and the live process check confirmed Progress Dog stayed stopped.

2026-11-24 account controls on `codex/windows-release` at `5ac7b69`:
Gemini agy verifies account access through the enabled macOS HTTPS proxy and
offers the official client sign-out flow. Codex client and isolated ChatGPT
account controls, plus website quota sign-in states, were tested. The signed
Hub and companion updates were installed. Live Settings showed Gemini agy
as signed in with a Sign out button. The next account check is a live
sign-out and sign-in round trip when the user chooses to switch accounts.

Claude Desktop's 20:50 Shanghai-time quota limit had cleared at the live check.
The focused tooltip test covers that deadline. Live verification still needs
a visible Free-limit banner and Motchi's macOS Accessibility access.

The prior Paper Plane checkpoint records 378 passing Hub Python tests, including the expired Claude Desktop mailbox case. Compound requests that add work to the current task and ask Claude Desktop to review it still need implementation and regression coverage.

The November 21 Codex and Claude Desktop round trip is confirmed by both receipts in the isolated acceptance test project. On November 22, that chat's mailbox lease had expired and Claude Desktop showed a Free message limit until 20:50 local time. A fresh round trip is pending. The real Motchi resume check also needs a mailbox scoped to this checkout and read access to `AGENTS.md` and this ledger. The configured file connector denied both reads.
