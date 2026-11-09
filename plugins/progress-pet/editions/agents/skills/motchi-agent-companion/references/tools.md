# MCP tool contracts — protocol 2, source 0.3.0

Discover the server's namespace and actual schemas through MCP. Tools below have
unprefixed names. Every event/draft/question carries `project_id`, `conversation_id`
and `run_id`; agent identity is fixed at connection setup, never supplied as a tool
argument. IDs are nonempty strings up to 200 characters. Persist stable event and
operation IDs for retries. Reusing an ID with changed content fails.

| Tool | Inputs and behavior |
| --- | --- |
| `get_capabilities` | No args. Actual tools/platform/voice/history/control limits. |
| `get_companion_status` | No args. Native heartbeat, microphone state and Settings; not permission to record. |
| `register_project` | `project_path`, optional `project_name`; within configured roots; returns canonical ID. |
| `list_projects` | No args. Only permitted registered projects; grouped once per folder. |
| `get_progress` | `project_id`; overall and active-run counts, freshness, tasks, coverage. |
| `get_checklist` | `project_id`, optional `include_completed` (default false); revision and prioritized tasks. |
| `get_context` | `project_id`; up to 60 supplied visible messages / 60,000 characters, source coverage and comments. |
| `publish_plan` | Context IDs, `event_id`, increasing integer `sequence`, `steps`; optional `status` active/finished/failed/interrupted. Steps have id/title/status pending/in_progress/completed/blocked. |
| `record_update` | Context IDs, `event_id`, `messages`, optional `tasks` and `coverage`; atomic evidence update. |
| `set_checklist_status` | `project_id`, `task_id`, `status`, current `revision`; explicit protected user correction. |
| `undo_checklist_change` | `project_id`, current `revision`; explicit user Undo. |
| `save_comment` | Context IDs, `operation_id`, `text` (8,000 chars max); private timestamped record. |
| `display_message` | Same inputs as comment; queues text in the existing native bubble, returns queued-for-display. |
| `propose_work` | Context IDs, `operation_id`, `instruction` (3,000 chars max); creates draft only. |
| `get_pending_work` | Context IDs; offers confirmed instructions once for this active run. |
| `acknowledge_work` | Context IDs, `operation_id`, `status` accepted/failed; exact offered instruction only. |
| `ask_user` | Context IDs, `operation_id`, `question`, optional up to six `options`; ordinary clarification, nine-minute expiry. |
| `wait_for_reply` | Context IDs, `question_id`; waits up to 45 seconds; answered/waitingForReply/expired. |
| `show_companion` | Optional `project_id`; requests running native popup, does not enable mic. |
| `open_settings` | Optional `project_id`; requests native Settings. |
| `pause_microphone` | No args; requests persistent Pause; no inverse enabling tool. |

A message for `record_update` has `id`, `role` (user/assistant), `text` (20,000 chars
max). Supply up to 100 messages and 200 tasks per event. A task has `title`,
`acceptance`, `status`, `evidence`; optional existing `id`, `priority`
(critical/high/normal/low), `dependencies`, `reopen`. Omit `id` only for a new task.
Evidence has `message_id`, verbatim `quote`, optional `reason`; completion also
requires `outcome` implemented/verified/accepted and an assistant message. The quote
must occur in a recorded message in the same project/agent/chat/run. A user
instruction or “I will…” is not a completion outcome even if schema-valid.

Example after a visible completed outcome (substitute real IDs and source):

```json
{
  "project_id": "registered-id",
  "conversation_id": "current-chat",
  "run_id": "current-request",
  "event_id": "export-outcome-1",
  "messages": [{"id": "public-result-1", "role": "assistant", "text": "CSV export is implemented; all export tests pass."}],
  "tasks": [{"id": "existing-export-task", "title": "CSV export", "acceptance": "CSV export works and tests pass", "status": "completed", "evidence": {"message_id": "public-result-1", "quote": "CSV export is implemented; all export tests pass.", "outcome": "verified"}}],
  "coverage": {"reviewed": true, "scope": "visible current request"}
}
```

Re-read on stale revision/run errors. Inspect an existing operation before retrying
uncertain delivery. Never generate a new ID merely to bypass duplicate detection.
Native controls return requested/queued, not proof of visual completion. No MCP
approve/deny, confirmation, native steering, microphone-enable or auth-secret tool
is provided. Do not fabricate unavailable methods.
