# Agent integration and capability matrix

Protocol version: **1**. MCP connection success proves transport compatibility only. Host-specific acceptance is recorded separately.

| Capability | Official SDK fixture | Codex new runtime | Claude Code | Cursor |
| --- | --- | --- | --- | --- |
| Initialize, tools/list, local calls | Verified | Host acceptance pending | Host acceptance pending | Host acceptance pending |
| Approved project registration, plan/history/evidence updates | Verified store/protocol | Adapter ready; host acceptance pending | Adapter ready; host acceptance pending | Adapter ready; host acceptance pending |
| Ordinary questions and replies in the dog | Verified store/protocol | Host acceptance pending | Host acceptance pending | Host acceptance pending |
| Confirmed work pickup in the exact running chat | Verified store | Cooperative pickup only | Cooperative pickup only | Cooperative pickup only |
| Inject into an idle/unmanaged chat | Unavailable | Unavailable here | Unavailable | Unavailable |
| Native tool/filesystem/network approval replies | Unavailable | Unavailable here | Unavailable | Unavailable |

The existing native Mac app retains separately verified Codex-controlled-chat steering and synchronous trusted PermissionRequest-hook approvals. Those routes are not automatically inherited by this Electron runtime. No host is marketed as fully supported until its demonstration passes.

## Connect

Export the configuration from Motchi Settings → Connections. The export contains only a local executable, arguments and state path—no AI/Agensi keys. Use it in the host’s supported local MCP configuration interface:

- **Codex:** add a stdio server using `codex mcp add motchi -- <exported command> <exported args>`, or its documented MCP settings UI.
- **Claude Code:** use its supported local stdio MCP registration. For a CLI version with `claude mcp add`, use `claude mcp add --transport stdio motchi -- <command> <args>`; check that installed version’s help before applying.
- **Cursor:** import the exported `mcpServers` entry through its MCP configuration UI. Check its current local stdio support.

Instructions describe target adapters; they are not evidence of completed host testing. Do not change approvals, trust, hooks or unrelated settings while registering MCP.

## Reporting workflow

The skill describes the project-management decisions. The companion owns state and UI. On each run the agent:

1. Calls `get_capabilities`; registers the exact user-approved project folder and retains its returned ID.
2. Uses an exact `agent_id` (`codex`, `claude-code`, `cursor`), stable conversation ID, new run ID and unique stable event IDs. A retried event must have identical content. Synthetic IDs must be labelled if the host exposes no native identity.
3. Publishes its short current-request plan before work, with monotonic `sequence` snapshots. Plan steps and overall checklist tasks have different identities.
4. Records only user-visible messages through `record_update`. Never send hidden reasoning, tool secrets, credentials or unavailable histories. Include source coverage; match existing task outcome/acceptance and reuse its ID. A completed task requires a recorded assistant quote with an outcome.
5. Publishes plan updates and an exact terminal status. A finished run cannot reopen; a new run uses a new ID. If updates stop for five minutes, request progress becomes stale/unknown.
6. Checks `get_pending_work` at safe conversational boundaries. Only explicit Motchi confirmation queues work. Validate exact run identity, acknowledge acceptance or failure, and integrate accepted instructions into the run’s plan before executing. MCP does not push into arbitrary host chats. If the host turn has ended, leave the draft for an explicit handoff/new supported conversation.

`get_context` returns at most 60 supplied messages / 60,000 characters for one project, with sources and limits. It does not inspect the host’s entire history. Automatic review follows only newly supplied history; no new events means no new knowledge. The agent can also supply its own evidence-backed task changes directly.

`ask_user` and `wait_for_reply` preserve ordinary clarification support. Questions expire after nine minutes. No answer, dismissal or timeout grants permission. A response here is not a native host approval token.

## Work delivery guarantees

`propose_work` creates a draft; it does not start work. Confirmation requires the unchanged draft digest and exact destination. Editing remains visible until confirmation. Exact duplicate instructions reuse a pending operation; users can select an existing checklist item for related scope. An offered instruction becomes uncertain until an exact-host receipt arrives. Reconnect never silently replays it. For uncertain delivery, inspect the agent before deliberately making a new operation.

Stable event IDs prevent duplicate application, not malicious same-user local access. The stdio bridge runs as the logged-in OS user. MCP clients are trusted local applications; project folders still require explicit companion selection. No public HTTP preview or unauthenticated network service is exposed.
