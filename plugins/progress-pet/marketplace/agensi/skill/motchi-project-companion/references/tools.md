# Motchi tool contract, protocol 1

Inspect the runtime's actual tool schemas. Supported agent IDs in the prototype are `codex`, `claude-code`, and `cursor`; a schema's presence does not establish live host acceptance.

The runtime exposes 13 tools. Host-specific prefixes may be added to their names.

| Tool | Purpose / required identity |
| --- | --- |
| `get_capabilities` | Protocol, available agent functions and limits; no arguments |
| `register_project` | `project_path` already approved in Motchi; optional `project_name`; retain the returned `id` |
| `list_projects` | Registered projects, grouped once per canonical folder; no arguments |
| `get_progress` | `project_id`; returns separate `progress` (current display scope), `overall`, tasks, runs and source coverage |
| `get_checklist` | `project_id`; unfinished tasks by default; `include_completed: true` only when needed |
| `get_context` | `project_id`; bounded visible messages with their exact source identity |
| `publish_plan` | Exact source identity, `event_id`, `sequence`, `steps`; optional run `status` |
| `record_update` | Exact source identity, `event_id`, visible `messages`; optional `tasks` and `coverage` |
| `propose_work` | Exact destination identity, stable `operation_id`, `instruction`; creates an editable draft only |
| `get_pending_work` | Exact destination identity; offers confirmed work once |
| `acknowledge_work` | Exact destination identity, `operation_id`, `status: accepted` or `failed` |
| `ask_user` | An ordinary `question`, actual project identity and optional choices; no permission approval |
| `wait_for_reply` | Original `question_id`; up to 45 seconds per call, nine minutes total |

When an invocation has only supplied context and an output schema, return that
schema rather than attempting this tool workflow. There are no public tools for
launching the dog, changing microphone/settings, confirming a draft, injecting
into an arbitrary chat, saving private comments or answering native permission
cards. Confirmation and manual correction/Undo are companion UI actions.

Every `publish_plan` / `record_update` event carries `project_id`, `agent_id`, `conversation_id`, `run_id`, and `event_id`. These identify one exact source. Repeated IDs with changed payloads are rejected.

`publish_plan` also takes a monotonically increasing integer `sequence`, `status` (`active`, `finished`, `failed`, `interrupted`) and `steps`: objects with stable `id`, concrete `title` and `status` (`pending`, `in_progress`, `completed`, `blocked`). Do not publish another run's plan or use plan IDs to edit overall tasks. A terminal run cannot be silently reopened.

The current runtime treats an active plan without an update for five minutes as
stale. Refresh at safe work boundaries; do not claim continuous tracking after
the agent stops supplying events. A later snapshot gets a new `event_id` and
higher `sequence`; only retries reuse the original ID and identical payload.

`record_update` takes `messages`: `{id, role, text}` with visible `user`/`assistant` messages, plus optional `tasks` and `coverage`. Each task has:

```json
{
  "title": "Build the export flow",
  "acceptance": "A user can export the agreed CSV columns",
  "status": "pending",
  "priority": "normal",
  "dependencies": [],
  "evidence": {"message_id": "real-source-message-id", "quote": "exact source text"}
}
```

Add `id` only to update a real existing overall task. Equivalent outcomes reuse that ID. New task IDs are assigned by Motchi. Completion requires an assistant source plus `evidence.outcome` (`implemented`, `verified`, `accepted`) and an exact quote in a message from that same project/run. Do not describe a requested action as a completed outcome. Reopening needs `reopen: true` and fresh supporting evidence. Protected manual edits are not overwritten.

Task statuses are `pending`, `in_progress`, `completed`, `blocked`; priorities
are `critical`, `high`, `normal`, `low`. On an existing-task update, send its
preserved title, acceptance and dependencies, plus a supported priority, unless
fresh evidence justifies changing them. Omitting dependencies can clear them.
Dependencies reference actual overall-task IDs. An exact quote check proves
source attribution, not that the entire acceptance was satisfied: the agent
must evaluate that before proposing completion. Never write a fictitious
assistant outcome to turn an unsupported completion into an accepted event.

`get_context(project_id)` returns the latest supplied visible messages, exact source identities and coverage, bounded to 60 messages / 60,000 characters. It never reads missing agent chats. Background review reconciles newly supplied history when configured; failed review remains pending.

Context message rows use `id`, `role`, `body`, `agent`, `conversation`, `run` and
recording timestamps. `record_update.messages` uses `text` when writing. Keep
those input/output shapes distinct and retain original message identity.

Coverage is factual metadata such as `{ "source": "current visible conversation", "partial": true }`. It is not a claim that hidden or remote history was reviewed.

`propose_work` takes the exact destination, a stable `operation_id` and `instruction`. It only creates a draft. User confirmation happens in the companion. `get_pending_work` uses the exact destination and offers confirmed work once; `acknowledge_work` uses that destination plus operation ID and `accepted` or `failed`. If pickup may have occurred, lost receipts remain uncertain and cannot be replayed blindly.

`ask_user` accepts `project_id`, or approved `project_path` with `project_name`, plus `question` and up to six options. `wait_for_reply` uses the returned `question_id`; `waitingForReply` is not a response. The total question lifetime is nine minutes.
