# Motchi Hub conversation and coordination

Motchi uses the versioned [shared policy](../plugins/progress-pet/skills/completion-pet/scripts/motchi_prompt.py)
for native general/project/voice discussions, portable enquiries and its cooperative
MCP entry. History and model-generated memory are separate data, never policy.
External hosts keep their own identity and permissions; reconnect their MCP client
to discover newly added tools. The installed increment is recorded in MEMORY.md.

## Conversation

- General conversation remains separate from work already running in an agent.
- Above 2,000 o200k BPE conversation tokens, the connected text model merges older
  rounds into a requirements / done / remaining memo. The frontend keeps the memo
  and latest four rounds (normally eight messages). Older originals stay in a
  private local SQLite archive and can be inspected through Local history.
- The threshold is a compression trigger, not a maximum total prompt size. Four
  recent rounds are retained even when long. Custom-provider token counts are an
  explicitly named estimate. Each summary reads at most one bounded batch; a failed
  summary preserves the previous memo/originals and exposes the coverage issue.
- The local HTTP conversation endpoint uses POST/fetch SSE. The Mac WebKit bridge
  carries the same events, and Workbench receives incremental updates through
  Tauri IPC. A short activity status precedes the answer. The stream contains
  user-facing answer text.
- With local Qwen selected on Mac, captions update during speech from successive
  audio snapshots. These captions can change while Qwen hears more words. The
  finalized utterance becomes the user's chat message.
- Send changes to Stop during a generation. Stop interrupts the exact answer,
  rejects late chunks and retains the partial marked `【已停止】`. The latest
  independent answer can be regenerated. Regeneration cannot replay a task send,
  question answer, approval or another committed action.
- Calling Motchi / 莫奇 and supported nearby pronunciations interrupts the answer.
  Local Mac playback now shares a voice-processing audio engine with capture for
  acoustic echo cancellation. If this route is unavailable, raw capture remains
  available and interruption during unreferenced playback is suppressed to avoid
  self-wake. Microphone Pause is always respected. Physical wake/AEC acceptance
  remains separate from automated checks; no paid speech API was enabled.

## Development → review → original developer fixes → verification

Coding tasks use the loop when the coding, dedicated review and testing roles have
unambiguous reachable destinations. Explicit `start_workflow` can start it too.
Both existing chats and offered native new-chat destinations use the same loop.
Missing/ambiguous roles or unsupported connections remain visible rather than
silently substituting the coordinator. User settings are preserved.

1. Motchi pins each participant and the exact project folder. The developer owns
   edits and reports a stable checkpoint with all changed/reviewed file paths.
2. The assigned reviewer reads those files without editing and returns concise
   findings and file/line references. A reviewer must be a different agent.
3. Findings return to the **original developer/chat**, including a newly created
   chat bound from its original start receipt. Up to three repair rounds are
   allowed before Motchi pauses for user review.
4. A reviewer pass goes to verification. Completion requires a version-bound
   verification report with evidence. Idle, turn-ended or delivery-confirmed alone
   never means project completion.

All routed inter-agent handoffs use existing native/cooperative **Paper Plane**,
with the same durable receipts and folding-flight event pipeline. Sends outside
Motchi are outside its control. Every handoff carries the goal, acceptance criteria,
exact folder, checkpoint, relevant paths and specific next action. Handoffs are
bounded; full saved task/findings remain available through `get_workflows`.

Cooperative recipients call `workflow_checkpoint` then `report_workflow_stage`.
Native recipients without those new tools can return the structured
`MOTCHI_STAGE_REPORT` described in their handoff. It is accepted only from the
exact attested destination/turn and original message receipt. A missing/malformed
report leaves the workflow waiting with an issue; it does not infer success or
replay delivery. Cancel stops future handoffs; already claimed/delivered agent
work keeps its original owner. File changes invalidate review and return it to
the original developer for reconciliation. A late report cannot revive cancellation.

Enquiries do not stop work. Additional instructions use the original task's
supported queue/steering/cooperative boundary. Review checkpoints must be renewed
when those additions change files. Native approvals remain native approvals.

## Task progress

Handoffs ask compatible receiving agents to publish their checklist at the start
and update it as steps change. Cooperative agents use `publish_plan` with the
exact chat/run and acknowledged delivery ID. The conversation and Workbench
show completed steps as a ring and list remaining steps. Every task card has an
ETA line.

- A current agent estimate uses its reported range and basis. Motchi drops it
  when the upper bound passes or the plan is five minutes old.
- Motchi records elapsed time between observed in-progress and completed step
  updates. With at least three comparable successful runs in the last 45 days,
  it sums the observed low and high times for the remaining steps. Samples must
  match the project, agent, and normalized step title. These intervals measure
  the time between updates, so agents should report transitions promptly.
- While history is sparse, Motchi uses a low-confidence range of 1 to 8 minutes
  per remaining step. Observed work without a checklist starts with a 5 to 30
  minute range and asks for an update after that window. Estimates based on an
  overdue plan are labeled as coming from the last plan.
- Queued or blocked tasks show their waiting state. A reported finished run
  shows zero remaining time. An ended turn with no completion report keeps
  its separate status. The ring counts checklist steps.

## Shared files and token usage

[Agent HUD describes message transfer between independent agents](https://github.com/jazzenchen/agent-hud-open#let-your-agents-talk-to-each-other).
Agents see the same changes **when they actually use the same folder and have the
appropriate access**. Agent HUD does not create shared model memory or synchronize
uncommitted edits across separate worktrees.

For this project, use the existing canonical Motchi checkout. The developer writes;
reviewers read the relevant files at the pinned checkpoint. No new global shared
folder or broad permissions are needed. Sending less context and reading only the
relevant files saves tokens; file reads themselves still consume tokens.

Browser-only Claude Free login is not an executable file-review connection.
No upstream adapter upgrade was performed. Automatic quota transfer/resume remains
separate pending work; see [quota recovery](QUOTA_RECOVERY.md).

Targeted 21 November checks established real cooperative Paper Plane replies from Claude Desktop Free and OpenCode. This does not establish automatic idle-chat delivery or grant filesystem access; see [connection evidence and port limits](PAPER_PLANE_ROUTES.md).
