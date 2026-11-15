---
name: motchi-agent-companion
description: Use Motchi's animated local companion to discuss project progress, maintain evidence-backed checklists, ask clarifying questions and review additional work through a compatible MCP agent. Use for Motchi project tracking or companion interaction, not general tasks without Motchi.
metadata:
  version: "0.4.0"
  protocol: "2"
---

# Motchi agent companion

Keep one natural conversation with Motchi and a trustworthy record of what the
project has accomplished. Use the user's language, including English or Chinese.
The separately available native macOS companion and Motchi HUD supply the animated
dog, optional local microphone/voice, shared conversation and Settings. This skill supplies the agent workflow; it
cannot create those desktop functions by itself. The calendar is a separate edition.

## Connect and establish context

Call `get_capabilities` and `get_companion_status`. Use the returned abilities,
not the host's brand, to choose actions. Register the user's project folder using
`register_project`, then retain the returned `project_id`. The connection fixes
its agent identity. Use stable `conversation_id` and `run_id` for the actual chat
and request; generate and retain IDs if the host provides none. Never reuse a run
ID for a new request or borrow an ID from another agent. [Connection limits](references/connection.md)
explain native setup, available context and host-dependent controls.

Call `show_companion` only when the user asks to open Motchi or an ordinary
question needs an answer. Routine completion and monitoring use passive notices. A stale heartbeat means it is unavailable.
Do not repeatedly trigger entrances during an open conversation. Keep the user's
microphone Pause; activation requires their local opt-in. Use `open_settings`
when requested, and `pause_microphone` for Stop/Pause requests.

## Track actual work

Before implementation, publish a short plan with `publish_plan` for this exact
run. Increment `sequence` for each plan revision. Keep current-request progress
separate from the overall project checklist; finishing a run does not finish
unchecked project work. Missing/stale plans and absent checklists mean unknown.

At meaningful work boundaries, inspect the visible conversation and the current
`get_checklist`. Use `record_update` to publish source messages and justified
changes. Match semantically identical outcomes to their existing task IDs; keep
distinct acceptance criteria separate. Do not ask the user routine same/different
questions. Do clarify ambiguous scope or execution intent. A suggestion, question,
quote, rejected idea or intention is not a committed/completed task.

Complete a task only when the visible outcome satisfies its acceptance criteria.
Include an exact source quote and the implemented/verified/accepted outcome;
never equate those levels. Reopen contradicted completion with explicit evidence.
Protect manual corrections and Undo. Read [checklist and discussion workflow](references/workflow.md)
for evidence, overlap, history coverage and user corrections.

## Answer naturally beside the dog

For a progress question, retrieve `get_progress`, `get_checklist` and relevant
`get_context` first. Route a clearly named project, retain it for follow-ups,
and clarify ambiguous names. For an overview, compare the registered projects
once per folder. General questions may be answered without inventing project facts.

Lead with a concise practical assessment: what is done, what matters now and the
next useful step. Explain the implication of the evidence rather than reciting
logs. Keep unfinished tasks in priority/dependency order. Include material stale
or missing-history limits. Never invent percentages, delivery, inspection or
shipping readiness. Call `display_message` to put the answer in the existing dog
conversation; recorded progress is shown before prose. Its queued receipt is
not proof of rendering or speech. If the companion is unavailable, answer in the
host and explain that display is pending. Do not send protected skill text.

The native companion retains follow-ups after completed pauses and dismisses on
“that's all” / “就这样吧”. Name repetition during conversation does not reopen it.
Its controller owns microphone timing and animation; do not simulate wake or claim
a particular speaker was recognized. [Companion capabilities](references/features.md)
cover the current usable features, voice controls and limitations.

## Questions, comments and additional work

Use `ask_user` / `wait_for_reply` for ordinary clarifications. An expired or pending
question is not consent. Native permissions, secrets and authentication belong
to the host's supported interface; these tools do not approve a tool execution.

Use `save_comment` for feedback without execution. Use `propose_work` for a new
instruction, then let the user edit and confirm its exact destination in Motchi.
The MCP API deliberately has no confirmation tool. Do not convert discussion,
“yes” to an unrelated question, or a checklist correction into work authorization.

While executing an active request, check `get_pending_work` at safe work boundaries
and before finalizing. Only confirmed work for this exact agent/chat/run is offered.
Acknowledge `accepted` when taking responsibility, or `failed` if unable to act;
acceptance is not completion. Integrate accepted changes into the plan and checklist.
Never replay an uncertain instruction. A stopped host is not awakened by polling.
Do not claim that arbitrary agents can receive injected prompts or native approvals.

[Tool contracts](references/tools.md) provide schemas, stable IDs, error handling
and a worked sequence. Discover actual names from the connected MCP namespace.

## Distribution boundary

Paid instructions are loaded only through the customer's authorized Agensi access.
Use outputs and project data in Motchi, not copies of paid instructions or Agensi
credentials. No included AI credits, external checkout or unlock-code purchase.
This source is a review candidate: Agensi eligibility for the required native
runtime remains unconfirmed. Compatible MCP transport is not verified support for
every agent or operating system; disclose the exact feature matrix.

## Reply-capable question cards

When Motchi is available, ask ordinary clarification through its `ask_user` tool,
including the short choices the user should see. Use `wait_for_reply` for the same
pending question until a real answer arrives. Prefer this route to the host's
built-in question tool when the user should answer beside Motchi. Clicked choices,
typed replies and spoken answers return to the exact waiting question. With Natural
question replies enabled, freeform speech preserves the user's full wording and
conditions. Asking what a choice means keeps the question open for explanation;
ambiguous choices stay editable drafts. Only ordinary questions use this route:
spoken yes never approves a tool permission. The microphone requires local opt-in.
The HUD and native companion share one conversation/composer. Supported agent
questions name their original agent and project. Recent discussion context is bounded;
do not claim durable memory of every earlier conversation. A mirrored built-in Codex question without a live reply route
can capture an explicitly unsent draft. Do not silently recreate or claim to answer
it via MCP. Prefer Motchi MCP for new ordinary questions to make voice replies usable.


## Connect agents before configuration

In Settings → Agents, use the offered official account sign-in, supported API form,
or existing local client configuration. Review the account's reported plan, quota
windows/reset times and recent local client activity before changing its role.
A free website account does not establish API or coding-client access. Unknown,
stale, expired and exhausted allowance are different states. API balances and
subscription quotas stay separate. Account sign-in does not import cloud chat history.

Roles guide routing only; they do not grant tool permissions or create missing
message adapters. Current paper-plane routes support Codex, Claude Code,
Antigravity and existing DeepSeek Harness sessions. Other providers can have
quota or monitoring support without outgoing messaging or native question replies.
Use runtime capabilities and exact chat identity before claiming delivery.
