---
name: motchi-agent-companion
description: Use Motchi's Mac companion for project answers, evidence-backed visual checklists, ordinary agent questions and reviewed work through a compatible local MCP agent. Applies to Motchi interaction and project tracking, not unrelated tasks or phone setup.
metadata:
  version: "0.5.0"
  protocol: "2"
---

# Motchi desktop workflow

Keep project answers, supported questions and a trustworthy checklist in Motchi's
shared desktop conversation. Use the user's language. The separately installed
native Mac companion and HUD provide the interface; this skill supplies the agent
workflow. Phone access and the calendar are outside this edition's launch scope.

## Connect and scope

Call `get_capabilities` and `get_companion_status`. Use reported capabilities rather
than the host's brand. Register the explicitly selected project with
`register_project` and retain its `project_id`. Use stable `conversation_id` and
`run_id` for this actual chat/request; retain generated IDs when the host supplies
none. A new request receives a new run ID. Read [connection and compatibility](references/connection.md)
for setup, unavailable companions or client-specific actions.

Reuse the running companion. `show_companion` opens it for an explicit user action
or a question needing an answer; routine updates use passive notices. Keep the
user's microphone Pause. `open_settings` opens requested settings;
`pause_microphone` handles Stop/Pause. A stale heartbeat means unavailable.

## Project answers and visual progress

For a project question, retrieve `get_progress`, `get_checklist` and relevant
`get_context`. Resolve a named project, retain it for follow-ups, and clarify an
ambiguous destination. Group overview results once per canonical folder. General
answers may use the host's knowledge without inventing project facts.

Explain what is done, what remains and the next useful step from the evidence.
Keep missing/stale history explicit and unfinished work in dependency/priority
order. `display_message` queues the answer in the existing conversation; its receipt
proves queuing, not rendering or speech. If unavailable, answer in the host and
state that companion display is pending. Only outputs/project data go to Motchi.

Publish a short plan with `publish_plan` for the exact active run, using increasing
`sequence` values for revisions. At meaningful work boundaries, inspect the current
checklist and visible conversation, then use `record_update` for supported changes.
Reuse stable task IDs for the same outcome. Each completion needs a source quote
and an implemented, verified or accepted outcome that satisfies its criteria.
An ended run, passing test or 100% task count is not proof of product readiness.

Read [evidence and corrections](references/workflow.md) when adding/reconciling tasks,
handling partial history, revising status or applying Undo. User corrections retain
revision checks and protected history; discussion and suggestions do not create
new commitments by themselves.

## Questions and replies

For ordinary clarification beside Motchi, use `ask_user` with the actual question
and short choices, then `wait_for_reply` for that same request. Preserve its agent,
project, chat/run and answer keys. A real clicked, typed or supported spoken answer
returns through that exact owner. Pending/expired questions are not consent.

Explaining an option keeps the question open. Ambiguous replies remain editable;
with natural question replies enabled, preserve the user's full wording and
conditions. Closing dismisses presentation without answering. Mirrored requests
without a live reply route remain explicitly unsent drafts; use their original
owner's supported UI. Native permissions, secrets and authentication stay with
that owner's explicit controls. Ordinary “yes” never approves tool access.

## Comments, messages and roles

`save_comment` records feedback without execution. `propose_work` creates an
editable instruction for the exact destination; the user confirms it in Motchi.
The MCP contract has no confirmation tool. For paper-plane sending, use the HUD's
reported supported route and verify the actual destination and receipt. These are
separate delivery mechanisms; a saved role or detected account does not supply one.

During active work, check `get_pending_work` at safe boundaries and before finalizing.
Accept only confirmed work for this exact agent/chat/run. Acknowledge `accepted`
when taking responsibility or `failed` if unable to act, then update the plan.
Acceptance is not completion. Keep saved, queued, confirmed, failed and uncertain
receipts distinct; an uncertain instruction is inspected rather than replayed.

In Settings → Agents, connect the actual account/API/local client before assigning
roles. Roles guide available routing and never grant tool permissions or create
missing message adapters. **Claude Free browser sign-in is not Claude Code** and
cannot be used as its paper-plane destination. Hermes and other clients require
fresh local capability evidence; detection/login alone is not delivery acceptance.
Read [feature and account boundaries](references/features.md) when discussing
roles, client support, quota, history or optional local speech.

Report quota only from fresh, account-bound provider data. Keep unknown, stale,
expired and exhausted distinct; show unavailable when no numeric reading exists.
A website plan is not API entitlement and token counts are not subscription quota.

## Completion and distribution

Use [tool contracts](references/tools.md) for schemas, errors and the worked flow.
Before claiming delivery or completion, check the corresponding receipt/outcome.
Recent conversation is bounded; the skill does not create durable memory of every
chat or autonomous multi-step orchestration.

Paid instructions load only through the customer's authorized Agensi access.
Motchi receives outputs, not paid text or Agensi credentials. This is a prospective
0.5.0 review candidate; required native-runtime eligibility and customer installation
remain open. There are no included AI credits, outside checkout or unlock codes.
Compatible MCP transport does not prove every advertised client works.
