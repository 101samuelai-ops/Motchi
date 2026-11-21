---
name: motchi
description: Use Motchi with Motchi Hub for agent questions, project progress, independent text enquiries, explicit task messages and roles on the supported desktop setup; local voice remains Mac-only. Use when the user asks to open, operate or configure the Motchi plugin or its HUD.
---

# Motchi plugin and Motchi Hub

Each Motchi invocation uses the shared versioned policy: read
`get_motchi_instructions` when Motchi MCP is available. Native discussions load the
same policy directly. Keep the host's original agent identity and permissions;
missing policy tools indicate an older runtime, not a successfully loaded policy.

This plugin includes the native Motchi companion and `hud-companion/`, its pinned
Agent HUD host and Motchi overlay. They share one conversation. The separate smart
digital calendar client lives at repository root in `smart-digital-calendar/`;
running the Mac plugin does not require a calendar or phone pairing. Phone work is
paused and excluded from the current desktop launch claim. Read the
[desktop quickstart](DESKTOP_QUICKSTART.md) for installation status and user workflows.

## Open and connect

On Windows, open the installed native Motchi Hub and follow
[the recipient guide](distribution/INSTALL.md). Its text workbench and frozen MCP
are separate from the Mac-only launch and speech helpers below.

For the Mac companion, read [the companion workflow](skills/completion-pet/SKILL.md) before launch,
microphone changes or interaction with a running companion. Reuse the running
hub and inspect its actual connections. Preserve microphone Pause and live task,
question and approval owners; a source update is not permission to disconnect them.

For first setup or a source build, read
[HUD setup and verified limits](hud-companion/NATIVE_HOST.md). The companion's
build entry point is `skills/completion-pet/scripts/completion_pet.py`; `--hud`
selects its island presentation. The full HUD host is prepared with
`hud-companion/prepare_upstream.py` and built with `hud-companion/build_upstream.py`.
Both are source-build operations; check existing apps before installation.
Never run a historical one-time rollout script as an installer.

## One conversation for the user and agents

- Present supported incoming questions through Motchi, naming the agent and chat.
  Return the user's literal answer to the exact live question and offered answer
  keys. Explaining a question does not answer it or approve access.
- Keep saved, submitted, queued, confirmed, failed and uncertain delivery distinct.
  For a historical saved answer, Review follow-up prepares an editable **new**
  message to the same reachable chat. Only Send follow-up sends it. Preserve the
  old answer/receipt and never automatically replay an uncertain send.
- For new user-authorized tasks, read the shared role policy and use `delegate_task`
  when Motchi MCP is available. The exact recipient overrides its role; otherwise
  route to the assigned execution agent. An unavailable/ambiguous route stays
  unsent and needs clarification. The coordinator does not silently execute it.
  Native Motchi task entry uses the same policy and original delivery owner.
  Follow [the portable skill](distribution/skill/SKILL.md) for mailbox routing.
- Keep real permission decisions with the original supported owner and explicit
  controls. Disconnected or unsupported native approvals cannot be synthesized.
- Show routine completion/monitoring events as passive bubbles with the agent
  icon/name and project. Open the conversation for a needed answer or explicit user
  action. Respect the separate task-finished and monitoring notification switches.
- Report progress and quota only from available evidence. A completed agent turn
  does not establish project completion; unavailable limits remain unknown.

## Settings and voice

Coordinator/model and roles are inside **Agents**, alongside each connection.
Notification preferences, character and conversation controls are in Hub settings. Saving a role does not connect an agent,
send work or grant access. The original HUD supplies available sessions, usage,
quota, requests and paper-plane events; capabilities vary by agent. Claude Free browser sign-in does not provide Claude
Code access or its paper-plane destination. For Hermes or another local client,
check fresh readiness and the exact available route before claiming delivery.

Preserve the user's voice preferences. Local speech uses the configured local
Qwen/MLX and Smart Turn components; the text conversation uses the configured
Codex provider. A paid cloud voice API needs the user's explicit choice. Capturing
audio, wake readiness and passing synthetic fixtures do not establish human wake
accuracy or smooth conversation. See the companion workflow for exact voice-target
binding, pause, cancellation and follow-up behavior.

## Project records and source

Use [the progress workflow](skills/progress-pet/SKILL.md) when maintaining project
checklists. Preserve their stable task IDs and evidence. Runtime state, model
downloads, credentials and built apps stay outside source packages.

[Plugin README](README.md) describes this distribution and the source map;
[HUD README](hud-companion/README.md) describes the host integration and remaining
qualification. Exported Codex/agent editions in `editions/` have their own scoped
entry points; a text-only skill export does not contain a prebuilt HUD application.


## Independent enquiries and cooperative paper planes (0.22)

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

For an authorized coding workflow, use `start_workflow` with the assigned development,
review and testing roles. Everyone uses the exact project folder. When receiving a
stage, preserve its workflow ID/token, call `workflow_checkpoint` with the relevant
paths, then `report_workflow_stage` with actual findings/test evidence. Motchi sends
the next stage automatically; do not duplicate that send. The reviewer stays read-only,
and fixes return to the original developer. Missing tools/connections mean blocked,
not completed. Keep reading the cooperative mailbox at safe work boundaries.
