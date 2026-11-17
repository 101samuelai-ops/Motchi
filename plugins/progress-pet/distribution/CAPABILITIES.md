# What works in this preview

Product source: 0.22.0. Share skill: 1.1.0. Guide revision: 3. Shared MCP protocol: 2.

See the [complete agent/free-plan checklist](AGENT-COMPATIBILITY.md) and
[platform comparison](PLATFORMS.md) for per-agent and per-OS details.

| Feature | Current boundary |
| --- | --- |
| One Motchi conversation | Supported agent questions, project discussion and completed results share the Mac companion; unsupported native approvals stay with their original owner |
| Notifications | Passive completion/monitoring notices with agent/project attribution; separate switches; dismissing a question leaves it unanswered |
| Visual progress | Current run plan and overall project checklist, with evidence, unknown/stale states and corrections |
| Independent enquiries and drafts | Separate read-only Codex chats discuss progress without interrupting agent work. Save/edit instructions before sending; uncertain sends are never automatically replayed |
| Paper-plane messages | Native Codex and cooperative Codex ↔ educational Copilot round trips verified. The shared MCP mailbox requires both hosts to connect and poll. Existing Claude Code, Antigravity and DeepSeek Harness routes require a supported reachable client; sign-in alone is insufficient |
| Agent roles | Assign responsibilities. Mac supports configured clear-task routing through its existing adapters; Windows roles guide enquiries/MCP recommendations and its workbench sends reviewed drafts. Ambiguous destinations need clarification |
| Account limits | Provider-returned limits and resets where readable; Copilot educational account quota verified; Claude Free numeric quota remains unavailable on the tested setup |
| Hermes desktop | Existing configured desktop setup can launch a task and return its completed answer; arbitrary running-session messaging and native approval replies are not universal |
| Voice | Optional local speech on the native Mac setup; models and microphone consent are separate; broad wake/latency acceptance remains open |
| Any AI agent | Vendor-neutral skill plus standard local MCP. Host support and permission are required; no automatic link to arbitrary websites or inaccessible chats |
| Computers | Shared Python MCP core targets macOS, Windows and Linux. Mac paired developer build and Windows native text preview; included Windows CI evidence determines installer qualification. Linux GUI and a common all-OS installer remain open |

Live evidence: a Copilot educational account read, acknowledged and returned a
cooperative paper plane using its official SDK and existing GitHub login. The
local transport ships in the MCP core; an always-running Copilot host is not
bundled. Ordinary Copilot Free and other free-plan hosts remain untested. Earlier
Claude Free UI-assisted relay is not a production adapter; VPN-dependent tests
were skipped this turn. An independent read-only Codex enquiry also returned its
actual answer after the launcher correction.

This share kit contains Motchi/HUD source, the connection runtime, skill, guide
and, when supplied, the verified unsigned Windows installer. It excludes the digital calendar, Android app, repository history, private
state, accounts, credentials, downloaded speech models and compiled personal apps.
Some native internal phone-related modules remain as build dependencies; phone
setup is paused and is not part of this offer. No Agensi submission or production
installer qualification is implied.
