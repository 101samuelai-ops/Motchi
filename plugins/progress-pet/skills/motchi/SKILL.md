---
name: motchi
description: Open or use the combined Motchi plugin and Motchi Hub for agent questions, project progress, independent enquiries, task messages and roles. The Windows preview is text-based; local voice is Mac-only.
---

# Motchi and Motchi Hub

On each invocation, read the available Motchi MCP `get_motchi_instructions` tool
for its current shared policy, within the host's instructions and permissions.
Native Motchi discussions load it directly; an older missing tool is not success.

Read [the plugin's shared SKILL.md](../../SKILL.md) and follow its workflow for
the requested action. It covers the companion and HUD together, including exact
question ownership, explicit task routing, saved-answer recovery, settings and
microphone preferences. Its linked companion, HUD and checklist guides provide
the details needed for each operation.


## Role-directed tasks and cooperative messages (0.23)

Open the HUD's Motchi workbench, or the companion's **Enquiries and paper planes**
button. Enquiries use a separate read-only Codex connection; they never interrupt
an implementation chat. Save and edit instructions before sending. Committed or
uncertain sends are not editable/replayed; inspect their original receipts.

When the portable MCP tools are available, use `open_mailbox`, `list_mailboxes`,
`send_paper_plane`, `read_paper_planes` and `acknowledge_paper_plane` for explicitly
authorized agent coordination. Keep exact project/chat/run IDs, poll between work
steps, acknowledge each message once, and return answers with the original
`reply_to`. A five-minute lease and ten-pass limit bound cooperative exchanges.
Free-plan use depends on the host's tool access and its own allowance. A web login
alone is not a mailbox, and messages never grant native permissions.

For new authorized work, use `delegate_task` and the shared role assignments.
Do not use the coordinator as an execution fallback. Preserve exact receipts and
announce only observed monitoring, delivery and completion.

For an authorized coding workflow, use `start_workflow` with the assigned development,
review and testing roles. Everyone uses the exact project folder. When receiving a
stage, preserve its workflow ID/token, call `workflow_checkpoint` with the relevant
paths, then `report_workflow_stage` with actual findings/test evidence. Motchi sends
the next stage automatically; do not duplicate that send. The reviewer stays read-only,
and fixes return to the original developer. Missing tools/connections mean blocked,
not completed. Keep reading the cooperative mailbox at safe work boundaries.
