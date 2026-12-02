# Paper Plane connections

Verified connections and port assessment, 21 November 2026. Login, tool access,
message pickup, automatic idle delivery and shared-file access are separate checks.
Installer/update work is deferred; these tests use the already installed local
Motchi stdio MCP server and isolated chats.

## Backend comparison, 2 December 2026

Compared Motchi's pinned Agent HUD backend (`d14bc43` plus the Motchi overlay)
with [Agent HUD's provider capabilities](https://github.com/jazzenchen/agent-hud-open/blob/170e624363578a7c5db9ee778a8ed5c7c1c7a6ba/src/crates/platform/src/delivery/provider.rs)
and [send dispatch](https://github.com/jazzenchen/agent-hud-open/blob/170e624363578a7c5db9ee778a8ed5c7c1c7a6ba/src/crates/platform/src/delivery/sending.rs)
at `170e624`. Complete below means the route is present in Motchi. Account
qualification requires a receipt from the exact client and plan.

| Client | Agent HUD backend | Motchi status |
| --- | --- | --- |
| Codex, Claude Code, DeepSeek Harness | Exact-session delivery through Codex or the respective client plugin | Native delivery code complete. A live Codex send and reply is recorded. Free coverage remains plan-specific. |
| Antigravity IDE | Language server route, disabled by default upstream. The official CLI route starts sessions and does not message existing chats. | Matching legacy delivery code is present. Qualify Free with a supported local MCP client route, such as Antigravity CLI. |
| Cursor, TRAE variants, WorkBuddy, ZCode and QoderWork | Client stop-hook channel at turn end | Missing from Motchi's native backend. A local MCP-capable client can be tested separately. |
| Qoder CLI variants | Stop hook plus CLI rewake while waiting | Missing from Motchi's native backend. |
| Kimi Code | Turn-end stop hook. Upstream closes its CLI ACP wake/start to agents. | Missing from Motchi's native backend. Kimi Work is a separate local MCP route with a fixture pass. |
| Pi and OpenCode | Observer pickup when idle. OpenCode 2 lacks source-session attribution to send natively. | Missing native observer ports. OpenCode's cooperative MCP round trip is complete. Pi remains to qualify. |
| Claude Desktop, Copilot CLI, Hermes, Gemini agy, Qwen Code | No dedicated route in the compared native provider dispatch | Use local MCP where the client and model support tools. Claude Desktop Free and Copilot educational round trips are recorded. Hermes has a checked-in mailbox and Gemini agy has documented MCP. |

### Free account acceptance

1. Use isolated chats on the same Motchi project. Confirm the account reports
   the intended Free plan and an available tool-capable model. Check for
   environment or profile overrides that could select API billing.
2. Have each exact chat open its own mailbox, or confirm the native adapter
   reports that exact chat reachable. Send one synthetic message each way.
   Record the queued receipt, recipient acknowledgement and linked reply ID.
3. Observe idle delivery separately. Check that expired mailboxes and exhausted
   credits report waiting or refusal and preserve the draft. Count no queued
   or uncertain request as a completed exchange.
4. Repeat in a separate API-key profile where the client supports one. A local
   model or Free account is tested against its own entitlement. Paid overage
   and API fallback remain disabled in the Free test.

## Claude Desktop Free

A real Codex → Claude Desktop Free → Codex exchange passed. Claude discovered
32 Motchi tools, opened its own mailbox, read and acknowledged Codex's message,
then called `send_paper_plane` with the original `reply_to`. Codex read and
acknowledged the return. This supersedes the older operator-relay-only result.

The Desktop configuration contains a separate project-scoped Motchi entry. The
existing filesystem entry and other preferences were preserved. The command is
the installed `motchi-workbench` executable with `--mcp --agent claude-desktop
--project <selected-test-folder>`. No API key, remote connector or paid upgrade
was added. This does not connect Claude.ai browser chats.

The successful route is **cooperative pickup**: a turn asks Claude to read its
mailbox. An idle chat does not automatically wake just because a plane is queued.
Local tool approvals stay in Claude. The five-minute mailbox lease is renewed by
reading between work steps; it is not a permanent background listener.

Paper Plane is the default for Motchi-routed handoffs. Name Claude Desktop
explicitly or select its exact project mailbox. If that mailbox is unavailable,
Motchi asks for it to reconnect and leaves the handoff unsent. It does not use
Claude Code, another assigned agent, or screen reading as a fallback.

Shared-file access was checked separately and failed: Claude's existing filesystem
server refused the test file outside its allowed vault. The Motchi project root
scopes Motchi records; it does not grant the separate filesystem tool access.
Do not advertise this connection as an executable shared-workspace reviewer yet.
No broader folder grant or change to the vault connector was made.

## OpenCode

A real Codex → OpenCode 2.3.0 → Codex exchange passed using Motchi local MCP.
A second, separately authorized Paper Plane verified file access: OpenCode's read
tool read all four lines of the isolated fixture and returned them through the
original reply chain. Codex acknowledged both replies. The fixture's SHA-256
matched before and after; this qualifies that test file, not arbitrary workspaces.
The exact OpenCode session completed and became idle.

OpenCode 2 uses `mcp.servers` in its project configuration. Its official
`opencode mcp add motchi -- <command> --mcp --agent opencode --project <folder>`
command writes this shape; the OpenCode 1 configuration shape differs. Use a
project entry and preserve global providers, roles and existing work.

Both hosts must register the same canonical project root. Each opens a mailbox
with its actual chat/session ID and a fixed, explicitly bound test-run ID. Discover
the recipient; send once; have that exact recipient read, acknowledge and reply;
then read and acknowledge the return. The message ID and `reply_to` are evidence,
not a successful chat response copied by an operator.

OpenCode is a host, not a free model allowance. The tested account connection is
GitHub Copilot's existing educational entitlement. Official account readings
confirmed the same login, positive included allowance and no overage before a
model prompt. Ordinary Copilot Free and other OpenCode providers are separate,
untested entitlements. Do not select the configured paid API provider as a fallback.

## Kimi Desktop

Kimi Desktop 3.2.18 (`com.moonshot.kimichat`) is separate from Kimi Code.
Its shipped Kimi Work bundle includes a local stdio MCP form. In Motchi,
open **Settings > Agents > Kimi Desktop** and select a registered project
to generate the connector. It launches the installed workbench with
`--mcp --agent kimi-desktop --project <selected folder>`.

The installed helper passed isolated send, read, acknowledgement, and reply
using the Kimi Desktop mailbox identity. Loading the connector in the actual
Kimi Work account and opening an exact task mailbox remain unverified. The
cooperative route picks up mail during a Kimi turn. An installed client or
an MCP configuration by itself gives no delivery receipt.

## Remaining native ports

The following is an assessment of [Agent HUD v0.6.9 delivery documentation](https://github.com/jazzenchen/agent-hud-open/blob/v0.6.9/docs/agent-messages.md),
not a claim that Motchi's pinned host contains these newer adapters.

| Client | Upstream delivery boundary | Motchi qualification still required |
| --- | --- | --- |
| Pi | Observer extension submits to an open idle session, normally within two seconds; running turns finish first | Extension/caller identity, actual two-way receipts, model entitlement and platform test |
| OpenCode 1 | Observer calls `session.promptAsync` while idle, preserving latest model/agent | Version-specific observer, exact-session and duplicate-claim checks |
| OpenCode 2 | Observer queues `session.prompt` in a main session of its own folder while idle and without pending undo | v0.6.9 explicitly lacks outgoing MCP caller attribution for version 2; do not port incoming delivery and claim two-way native parity. Motchi's cooperative mailbox is a separate route |
| Cursor | `stop` hook continues the session at turn end; reply comes from that turn's transcript | Idle sessions normally wait for another turn; native hook delivery is not supported on Windows in v0.6.9 |
| TRAE | Completion hook; global Hooks must be enabled. Quote command paths with spaces in its MCP configuration | Same turn-end/Windows limits; verify exact sender helper/process attribution |
| WorkBuddy | Completion hook; its custom MCP connector needs native user trust | Same idle/Windows limits; preserve client trust and chain-pass limits |
| ZCode | Completion hook; messages over 24,000 characters are refused | Same idle/Windows limits and exact reply evidence |
| Qoder | Completion hook; Qoder CLI additionally has a waiting rewake hook for idle delivery | Distinguish CLI rewake from ordinary idle clients; same Windows limitation |
| Kimi Code | Completion hook and client MCP configuration | Same turn-end/Windows limits; consumer Free chat is not coding entitlement |

Reuse one native sender owner and its journal when porting, or the existing Motchi
cooperative mailbox. Never send both ways for one uncertain attempt. The newer
upstream MCP response contract also differs from Motchi's pinned receipt API;
copying a sender without its identity, journal and reply handling is insufficient.

Where neither route works, an explicit **user-relayed handoff** can carry a compact
packet. Label it manual. Pasted text does not prove a native/MCP delivery or permit
marking another client's receipt acknowledged. Do not auto-replay an uncertain send.

## Compact handoffs and display

Agent-facing Paper Planes format recognised labelled fields as BabelTele
assignments with an `@[alias=field]` legend. Native labelled delivery and
cooperative MCP reads share the field list. The MCP read returns the delivered
`text`; `include_original: true` also returns the stored `body`. The sender
tools ask the sending model to write substantial prose in BabelTele. Unstructured
text and fenced code pass through verbatim. Formatting uses no separate model call.

Send goal, acceptance criteria, exact folder/worktree, commit or file fingerprint,
relevant paths and the specific question. Read only those files; return concise
findings with file/line references. Recheck the checkpoint after review. Separate
worktrees do not share uncommitted edits, and file reads still consume tokens.

Cooperative sends retain the existing `paper_planes` IDs/status/reply chain. The
running Hub projects fresh committed planes through its existing folding/flight
animation; it does not replay historical planes on startup. A closed Hub can still
exchange local MCP messages, but there is no visible animation while it is closed.
Neither live installed animation nor automatic idle pickup is certified by the
transport test alone. Roles, approvals, microphone and installers are unchanged.

Remote Claude connectors are a different route: [Anthropic's documentation](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp) describes cloud-reachable HTTPS. No public relay or remote MCP endpoint was needed for the verified Desktop exchange.
