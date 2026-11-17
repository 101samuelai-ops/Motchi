# What works in this preview

Product source: 0.21.1. Share skill: 1.0.1. Guide revision: 2. Shared MCP protocol: 2.

See the [complete agent/free-plan checklist](AGENT-COMPATIBILITY.md) and
[platform comparison](PLATFORMS.md) for per-agent and per-OS details.

| Feature | Current boundary |
| --- | --- |
| One Motchi conversation | Supported agent questions, project discussion and completed results share the Mac companion; unsupported native approvals stay with their original owner |
| Notifications | Passive completion/monitoring notices with agent/project attribution; separate switches; dismissing a question leaves it unanswered |
| Visual progress | Current run plan and overall project checklist, with evidence, unknown/stale states and corrections |
| Paper-plane messages | Codex round trip verified. Existing Claude Code, Antigravity and DeepSeek Harness routes require a supported reachable client; sign-in alone is insufficient |
| Agent roles | Assign responsibilities and task categories; clear explicit tasks can route when enabled and supported; ambiguous destinations need clarification |
| Account limits | Provider-returned limits and resets where readable; Copilot educational account quota verified; Claude Free numeric quota remains unavailable on the tested setup |
| Hermes desktop | Existing configured desktop setup can launch a task and return its completed answer; arbitrary running-session messaging and native approval replies are not universal |
| Voice | Optional local speech on the native Mac setup; models and microphone consent are separate; broad wake/latency acceptance remains open |
| Any AI agent | Vendor-neutral skill plus standard local MCP. Host support and permission are required; no automatic link to arbitrary websites or inaccessible chats |
| Computers | Shared Python MCP core targets macOS, Windows and Linux. Integrated Motchi/HUD GUI is currently qualified on macOS; there is no common installer for all three |

Recent experiments: Claude Free answered via visible desktop UI and its result was
relayed to Codex. The official Copilot SDK answered using an existing educational
GitHub account and reported quota. These routes are not included as new production
paper-plane adapters. The extra Copilot-to-Claude return was not submitted because
screen control could not populate the composer. Ordinary Copilot Free is untested.

This share kit contains only Motchi/HUD source, the connection runtime, skill and
guide. It excludes the digital calendar, Android app, repository history, private
state, accounts, credentials, downloaded speech models and compiled personal apps.
Some native internal phone-related modules remain as build dependencies; phone
setup is paused and is not part of this offer. No Agensi submission or production
installer qualification is implied.
