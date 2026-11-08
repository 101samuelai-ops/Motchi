# Motchi tool contract, protocol 1

Inspect the runtime's actual tool schemas. Supported agent IDs in the prototype are `codex`, `claude-code`, and `cursor`; a schema's presence does not establish live host acceptance.

Every `publish_plan` / `record_update` event carries `project_id`, `agent_id`, `conversation_id`, `run_id`, and `event_id`. These identify one exact source. Repeated IDs with changed payloads are rejected.

`publish_plan` also takes a monotonically increasing integer `sequence`, `status` (`active`, `finished`, `failed`, `interrupted`) and `steps`: objects with stable `id`, concrete `title` and `status` (`pending`, `in_progress`, `completed`, `blocked`). Do not publish another run's plan or use plan IDs to edit overall tasks. A terminal run cannot be silently reopened.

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

`get_context(project_id)` returns the latest supplied visible messages, exact source identities and coverage, bounded to 60 messages / 60,000 characters. It never reads missing agent chats. Background review reconciles newly supplied history when configured; failed review remains pending.

Coverage is factual metadata such as `{ "source": "current visible conversation", "partial": true }`. It is not a claim that hidden or remote history was reviewed.

`propose_work` takes the exact destination, a stable `operation_id` and `instruction`. It only creates a draft. User confirmation happens in the companion. `get_pending_work` uses the exact destination and offers confirmed work once; `acknowledge_work` uses that destination plus operation ID and `accepted` or `failed`. If pickup may have occurred, lost receipts remain uncertain and cannot be replayed blindly.

`ask_user` accepts `project_id`, or approved `project_path` with `project_name`, plus `question` and up to six options. `wait_for_reply` uses the returned `question_id`; `waitingForReply` is not a response. The total question lifetime is nine minutes.
