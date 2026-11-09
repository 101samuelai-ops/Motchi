# Evidence and discussion workflow

## Plans versus project checklist

Publish one plan per active agent/chat/run. Use stable step IDs and increasing
sequence numbers. A heartbeat/plan refresh is appropriate during real ongoing
work; plans older than five minutes display unknown current progress until updated.
End the run with finished, failed or interrupted as applicable. The overall
checklist persists independently and counts each canonical project folder once.

On new visible conversation, inspect existing tasks and acceptance criteria before
adding anything. Reuse an ID when the outcome is the same, expand only when the
accepted scope grew, and keep materially different outcomes separate. Retain a
short match reason in evidence. Do not merge distinct requirements simply because
their titles share words. Unknown details stay unknown; do not ask routine duplicate
questions. Repeated identical events must reuse their event ID and identical payload.

Supply only visible user/assistant text. Never upload hidden reasoning, secrets,
private files or unrelated chat histories. Reference the exact message ID and a
verbatim quote from this same project/agent/chat/run. Completion requires an
assistant outcome and an explicit implemented, verified or accepted label. The
server checks quote integrity; the agent remains responsible for judging whether
the outcome satisfies acceptance. Passing a test is not user acceptance or release
readiness. Keep unmet portions unfinished, even when the current request ends.

A deliberate review with no changes uses `tasks: []` and
`coverage: {"reviewed": true, "scope": "actual visible portion reviewed"}`.
Never say full history was reviewed if only recent turns were available. Updates
arrive when the active agent calls tools; an idle/unconnected agent is not watched
magically. The native Codex observer is a separate supported path.

## Corrections and progress

`set_checklist_status` is for an explicit user correction, with the latest revision.
`undo_checklist_change` restores the latest revision and protects changed values.
On a revision conflict, reread and explain the newer state; do not overwrite it.
AI inference uses `record_update` and cannot silently override protected corrections.
Imported `.progress-pet.json` is read-only. Unchanged imported items do not reset
newer agent outcomes when a different source task changes.

Default checklist results contain only unfinished work, sorted by dependency
readiness and recorded priority. Totals still count completed tasks. Explain
unresolved dependencies and propose an appropriate next step without silently
rewriting priority. Do not display 0% for an absent checklist or call 100% shippable.

## A useful answer

For “How is the project doing?”, combine the recorded plan, overall checklist and
available history into a practical answer such as:

> Export is implemented and its unit tests pass. The browser check is still open,
> so that is the next useful step. This assessment covers the supplied chat only.

For “What remains?”, omit completed tasks and prioritize blockers and high-priority
unfinished tasks. For a general question, answer the question directly; do not force
every response into a progress report. For a project overview, compare each folder
once and identify where user input matters. Preserve project selection on follow-up;
ask for a project choice when there is no reliable match.

Display concise answers in the dog bubble using stable message operation IDs. A
helpful bounded processing message may also use `display_message` during long work,
but never invent progress or flood the conversation. Native voice intake and its
processing indicator already live inside that same bubble.

## Confirmed work

A saved comment does not change the plan. A draft does not send instructions.
`propose_work` creates an editable draft tied to the exact active destination.
The user confirms in Motchi; `get_pending_work` then offers it once. Record a receipt
when accepting responsibility. If delivery might have occurred, preserve uncertain
state and reconcile with the host instead of resending. If a run ended, keep its
draft and propose a newly targeted one after clarification; never silently retarget.
Update a matching checklist ID rather than adding a second item for the same
user-confirmed work. Acknowledgement alone never checks off that task.
