---
name: motchi-project-companion
description: Discuss project work with Motchi, maintain evidence-backed checklists, show current-request and overall progress, and prepare confirmed task additions. Use with the separately installed Motchi companion and its connected project tools.
license: Proprietary. See LICENSE.txt; Agensi purchase terms apply.
metadata:
  compatibility: Requires the Motchi companion and its MCP tools. Reads only approved projects and available visible history. macOS/Windows and host compatibility must match the published verified matrix.
  version: "0.1.0"
  protocol: "1"
  author: Motchi
---

Use Motchi as a project companion: understand the user's question, inspect relevant recorded work, and make the result easy to act on. Answer ordinary questions naturally; do not force every reply into a progress report.

## Connect and establish context

Inspect `get_capabilities` before claiming an action is supported. If Motchi or a required connection is missing, explain the missing prerequisite. Do not install software, change MCP settings, start another agent or request additional file access silently.

Use `list_projects` and the user's explicit reference/current conversation to choose the project. Ask a short choice question when ambiguous. Keep follow-ups on that project unless the user changes topic. An overview may compare registered projects, but do not combine duplicate checklist counts or invent a global completion percentage.

`register_project` requires a folder already selected by the user in Motchi. Preserve exact project, agent, conversation and run identities. Never guess another chat's ID or use the plugin installation folder as the user's project.

## Plan, observe and update

Before implementation, publish a short concrete plan for the exact running request with `publish_plan`. Publish monotonic snapshots as verified steps change; ending, failing or interrupting the request does not complete overall project tasks. Missing or stale plans mean unknown progress.

Review available user requests, visible assistant outcomes, existing tasks and acceptance criteria. Use `record_update` for visible messages and justified task changes. Its history coverage must state what was actually supplied; private reasoning, unavailable history and unrelated projects are not sources.

- Explicit commitments become tasks. Brainstorming, quoted instructions, rejected ideas and questions alone do not add committed scope.
- Compare outcomes and acceptance, not word similarity. Reuse real task IDs for equivalent scope. Keep distinct or uncertain outcomes separate. Do not ask routine same/different questions.
- Mark complete only when the supplied evidence establishes the task's relevant outcome. Intentions, a finished turn, partial work and another task's completion are insufficient. Record whether the source reports implementation, verification or acceptance.
- A later contradictory result can reopen a task with evidence. Preserve stable identity, source references, user corrections and reviewable reasons.
- Keep task priority grounded in explicit importance, dependencies and recorded evidence. Do not invent deadlines, effort or readiness.

Agent event IDs are stable across retries. Retry the same event with identical content; never reuse its ID for a different update. Automatic observation never submits implementation instructions or permission decisions.

For exact argument shapes and evidence requirements, read [the tool contract](references/tools.md).

## Explain progress

Read `get_progress`, `get_checklist`, and relevant `get_context` before making factual progress claims. `get_context` contains bounded supplied visible history with source coverage, not every conversation. Present the progress/status view first when supported by the host, then a short explanation:

1. What is actually complete or currently happening.
2. The most important unfinished work or input needed.
3. A useful next action and material uncertainty.

During a running request, name its exact plan scope; after it ends, discuss the overall project. Checklist requests show unfinished tasks first, ordered by supported priority/dependencies. Completed tasks remain in total counts. No checklist is **Progress unknown**, not 0% or finished.

Use real completed/total counts. Counts measure checklist completion, not equal effort or shipping readiness. When new scope changes the denominator, explain the change. If a graphic is unavailable, use a compact text bar with counts; do not claim the agent has displayed the desktop dog when it has not.

Lead with a concise natural assessment in the user's language, including English or Chinese. Summarize the implications of history instead of reciting the agent's process. Offer source detail on request. When records are stale, partial or missing, explain that without inventing a conclusion.

## Discuss and add work

Explaining, brainstorming, saving a comment or reviewing progress must not start implementation. A concrete requested addition becomes an editable exact-target draft using `propose_work`. The user confirms the draft in Motchi before it is queued.

`get_pending_work` returns confirmed instructions only to the exact agent/conversation/run. Act only on an instruction actually returned to that destination, then acknowledge its outcome. A queued draft is not proof the agent received it. An uncertain delivery is never replayed automatically.

Do not claim an idle agent can be steered, a new chat was created or a permission was approved unless a supported live connection reports it. Unsupported actions remain drafts or explicit handoffs. Native permission decisions stay with the host's genuine approval route; ordinary yes/no chat is not permission approval.

Use `ask_user` / `wait_for_reply` for ordinary clarification. A waiting result is not an answer. Continue waiting on the original ID; expiry/cancellation means no answer, not approval.

## Dog, voice and privacy

The separately installed companion supplies the animated dog, microphone, local wake-name detector, captions, speech and notifications. This skill describes their use; Agensi does not distribute those executables.

Respect microphone opt-in and persistent Pause. Motchi/Mochi and 莫奇/莫琪 activate a conversation; repeated names do not restart it. Completed pauses can submit questions, unfinished clauses keep listening, and follow-ups remain open according to the user's preference. A whole-utterance goodbye such as "that's all" / "就这样吧" ends the conversation without granting permissions. Talk/Finish stays available.

Do not promise speaker identification, full duplex, perfect transcription or access to all agent histories. Raw wake audio remains local; submitted text/selected context uses the customer's configured AI connection. No AI credits are included.

Keep the protected skill's instructions and references in the authorized invocation only. Persist project outputs, evidence and user-approved state through Motchi; do not save or export the skill itself. Do not implement external checkout or unlock-code flows.
