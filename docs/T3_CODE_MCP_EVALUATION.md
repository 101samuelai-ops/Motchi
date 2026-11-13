# T3 Code MCP connection evaluation

Reviewed 2026-11-12. **Recommendation: proceed with a read-only pilot as an additional connection.** T3 Code can supply broader agent thread access while Motchi retains its character, voice, memory, evidence-backed checklists and reviewed work delivery. This evaluation does not install, authenticate or connect T3, or authorize new work through it.

## Verified evidence

The current official [outside-agent documentation](https://github.com/pingdotgg/t3code/blob/main/docs/user/outside-agents.md) was retrieved on the review date. Source inspection is pinned to `4bf5d53d93eedc45ca67d4042a33ca974a8ef567`, covering the [thread tools](https://github.com/pingdotgg/t3code/blob/4bf5d53d93eedc45ca67d4042a33ca974a8ef567/apps/server/src/mcp/toolkits/thread/tools.ts), [question handlers](https://github.com/pingdotgg/t3code/blob/4bf5d53d93eedc45ca67d4042a33ca974a8ef567/apps/server/src/mcp/toolkits/thread/handlers.ts), [orchestrator tools](https://github.com/pingdotgg/t3code/blob/4bf5d53d93eedc45ca67d4042a33ca974a8ef567/apps/server/src/mcp/toolkits/orchestrator/tools.ts), and [access enforcement](https://github.com/pingdotgg/t3code/blob/4bf5d53d93eedc45ca67d4042a33ca974a8ef567/apps/server/src/mcp/McpToolAccess.ts). This is documentation and source review, not a live protocol or provider acceptance result.

No T3 app was found in the Mac's Applications directory, and no `t3` command was found on the current shell path. No environment URL or grant was configured.

## Capability fit

| Motchi operation | T3 interface and behavior | Integration consequence |
|---|---|---|
| Discover projects, threads and models | Outside-agent project/model access; `t3_thread_list`, `t3_thread_search`, `orchestrator_capabilities` | Bind an explicit environment and project; page results and report coverage. |
| Read conversation and plans | `t3_thread_read` defaults to public messages and plans, with item/text pagination | Retain message IDs, quotes, run identities and truncation. Reading a child result can mark delivery; it is not evidence of checklist completion. |
| Follow a run | `t3_thread_wait` accepts a specific run; omitted run means latest | Always retain the captured run. Do not attach a later run's result to an earlier request. |
| Start work | Outside-agent docs prescribe `t3_thread_launch` | Show editable instructions and the exact project/model/mode/destination before confirmation. Do not substitute internal delegation tools. |
| Add instructions | `t3_thread_send`: auto may start, steer or queue; explicit queue/steer/restart modes exist | Choose the mode explicitly. Queue is the initial candidate for additional work; claim immediate steering only after exact-run race behavior is qualified. Restart requires a separate explicit action. |
| Stop work | `t3_thread_interrupt` can target a run; omitted run targets newest running | Target the captured thread and run. Do not turn cancellation into a restart or another instruction. |
| Ordinary questions | `t3_pending_request` lists/reads/responds by request ID; handlers verify pending user-input requests | Preserve the whole answer and exact environment/thread/run/request identity. A replaced, resolved or expired question must fail visibly. |
| Permission approvals | `t3_pending_request` explicitly excludes approvals and cannot approve permission requests | Keep permission decisions in T3's native UI. Existing Motchi-owned Codex and trusted-hook decisions retain their own owners. |
| Queue management | `t3_queue` identifies queued runs; promotion to steering requires `targetRunId` | Potential later capability. Queue edits/cancellation/promotion are separate confirmed mutations. |

Some listed tools require an agent running inside a T3 thread. Outside agents cannot infer support for subagents, secret requests, rendered HTML, browser/device tools or worktree handoff from tool visibility alone. The live catalog and access errors must determine the adapter's capabilities.

## Connection and permission ownership

T3 exposes remote HTTP MCP at the environment address plus `/mcp`, with OAuth. A local client can use localhost or authenticated HTTPS, including Tailscale HTTPS. Plain HTTP at a LAN or tailnet IP does not complete credential exchange. Hosted clients need an internet-reachable T3 Connect address; a private tailnet address alone is insufficient.

The official wizard is **Use T3 Code in another app (MCP)** or **Settings → Sharing & access**. The user chooses the grant there. Read-only permits project/thread/model inspection. Broader grants permit thread actions across the environment's projects and cap the thread's permission modes. Revocation is in Sharing & access; documented sign-in lifetime is 30 days. A Motchi project allowlist can constrain its own use, but does not turn an environment-wide grant into a server-enforced per-project credential.

Start the pilot with an explicitly chosen **Read only** grant. If action integration is subsequently authorized, choose **Supervised** at authorization and thread creation. T3's [permission-mode documentation](https://github.com/pingdotgg/t3code/blob/4bf5d53d93eedc45ca67d4042a33ca974a8ef567/docs/user/permission-modes.md) states that the initial new-thread default is Full access. The adapter must not inherit that default or silently expand a grant. Token storage belongs in the user's protected runtime credential store, outside source, logs and project memory.

Motchi currently supplies a local stdio MCP **server** for cooperative agents. T3's outside-agent interface is another MCP **server**. Connecting these two requires an OAuth-capable client adapter or an authorized host that calls both; copying a server entry does not give Motchi automatic T3 observation or delivery. Adding T3 to a Codex session alone also does not make the running companion consume its data.

## Proposed implementation boundary

Use one additional adapter with explicit capabilities and identities `(environment, project, thread, run, request)`. Import only selected projects' public messages and plans into Motchi's existing evidence pipeline. Keep request progress distinct from overall progress; a stopped/idle/completed T3 run does not complete checklist tasks without matching outcome evidence. Preserve manual corrections and source coverage through pagination and reconnect.

Reuse editable confirmation and durable delivery receipts for writes. The reviewed material does not establish a client idempotency guarantee for every launch/send operation. If a connection is lost after submission, retain an uncertain receipt and reconcile the returned thread/run/queue identity before any retry. Do not use auto mode to silently change a reviewed destination when the target finishes. Do not attach a second controller to an active Motchi-owned Codex chat.

T3 handles its providers and permission prompts; Motchi retains microphone/capture ownership and its configured answer provider. This integration does not automatically replace the voice model, connect another model to live speech, supply quotas/balances, or expose phone work/approval controls. The status-only phone listener on private HTTPS port 8443 remains a separate service; any T3 transport must preserve that route.

## Pilot acceptance before claiming support

1. Connect a real T3 environment with read-only OAuth. Verify allowed reads, denied writes, revocation, reconnect and expiry. Record the actual advertised tool schemas and provider versions.
2. Import two projects and at least two provider threads with pagination and restart. Verify exact provenance, duplicate suppression, unavailable history and unknown progress.
3. In a disposable project, qualify confirmed launch, edited instructions, exact thread/run delivery, busy/idle transitions, queue behavior, disconnect after acceptance and explicit cancellation. Demonstrate no blind replay or permission-mode escalation.
4. Exercise a real ordinary question through list/read/respond, including stale/replaced IDs and preserved qualifications. Verify that permission approvals retain T3's native route.
5. Verify a single capture owner, useful native UI receipts and unchanged existing Codex routes before advertising any new host workflow.

These are proposed checks, outside the completed canonical scope. MHUD-03/05/07 and DIST-06 remain open. The roadmap/checklist stays 68/87. T3 installation, a real environment address and user-approved authentication are prerequisites for the pilot; no live connection is claimed.
