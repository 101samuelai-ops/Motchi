# Motchi HUD edition

Status: approved 2026-11-11. Native Mac island prototype implemented; full Agent HUD host migration remains open. See plugins/progress-pet/hud-companion/README.md for verified scope.

The user wants Agent HUD's graphic design, desktop bar and capabilities, with
Motchi emerging from the bar when called, answering naturally and acting through
a stronger Codex connection. Reuse the stronger upstream components and workflow
instructions where they overlap. Preserve Motchi's existing project reasoning,
voice preferences and confirmation-before-work behavior.

## Product experience

- A persistent Dynamic Island-style bar can move freely across the screen and
  connected displays. Position persists; Hide/Show is separate from microphone
  Pause. Dragging to the left/right edge docks the long axis vertically; top/bottom
  stays horizontal. Dragging away restores floating placement, with an inward
  conversation. Motchi lies down while resting. Agent HUD informs the spacing, compact
  controls, activity presentation, request cards and settings conventions. Quota
  rings/statistics remain an integration target, separate from project progress.
- Motchi has a resting place on the bar. Saying “Motchi” or “莫奇”, or clicking
  the character, animates it out of that exact place and opens an attached bubble.
- A minimal Apple-style conversation bubble attaches to the island. It shows live
  words, Motchi's processing feedback and answers. Progress appears before the
  explanation only when relevant. Codex questions use Motchi's voice and show
  their exact options/destination. Answer after a pause and retain follow-ups.
- Agent questions and permissions have a separate Reply to agent area with exact
  destination, options and supported reply actions. Voice targeting stays explicit.
- Follow-ups retain the conversation. A repeated wake name does not replay the
  entrance. While thinking, ordinary room speech stays ignored; a new wake call
  may interrupt and cancel the old answer. Goodbye returns Motchi to the bar.
- The persistent microphone Pause and recording indicators remain visible. The
  current Motchi/Shiba/Husky/cat choices, tones and speaking-speed control remain.
- Quota use and project completion are distinct, explicitly labelled measures.

## Ownership and architecture

Use the Apache-2.0 Rust/Tauri/React source as the proposed shared desktop host.
Retain the tested Python Motchi services behind a versioned private local channel.
Begin the implementation in `plugins/progress-pet/hud-companion/`; preserve the
native Mac, Electron prototype and calendar entry points during verification.

Agent HUD owns imported agent discovery, normalized activity/usage, session
indexing, desktop windows and verified delivery adapters. Motchi owns project
memory, task identity and completion evidence, discussion context, editable work
drafts, character identity and voice interaction. The new host is the single
desktop UI owner; a single voice service owns capture and playback. Each external
agent request has one approval owner and each instruction one delivery owner.

Upstream `ProductExtension` provides snapshot observation, conversation feeds,
native setup and shared delivery. Extend the React renderer and approved control
catalog for Motchi; the existing customization MCP does not admit an arbitrary
dog, microphone, external data source or custom JavaScript widget.

Maintain a pinned upstream revision, original license/notices and a narrow patch
set. Add Motchi components through the extension seam where possible so upstream
fixes can be reviewed and merged without repeatedly rewriting the integration.


Implementation staging: the first native Mac island reuses the existing Swift /
WebKit host and Python service. Fetching the Tauri dependencies exhausted the
Mac's free disk space; only this attempt's generated dependency/build directories
were removed. The reference checkout remains pinned for the later host migration.
No upstream runtime/adapters are represented as shipped by this prototype. The
new discussion uses the installed Codex app-server schema and scoped dynamic
read tools; it is not a replacement for the external-agent MCP server. Configured
Codex API providers remain available; a new universal API-key form is not shipped.
Natural model-recognized endings complement the immediate bilingual goodbye path.

## What changes in the intelligence connection

Motchi already has 21 shared-agent MCP tools and a Codex app-server control path
for owned tasks. Its ordinary rich-answer path in `dog_bridge.py` currently uses
ephemeral `codex exec`, a structured result and a short supplied discussion
history; `isolated_config_flags` disables configured MCP/plugins for that request.
Simple recorded-status replies intentionally use a faster factual path.

The proposal is a persistent Codex-backed discussion controller with selected
MCP tools, streaming and explicit project context:

1. The voice/text UI submits to a Motchi discussion session, distinct from the
   coding chat currently executing a task. A project switch deliberately switches
   context; an overview conversation has its own context across permitted projects.
2. The discussion model can retrieve current plans, project memory, relevant
   public history, recorded outcomes, pending questions and usage data. It can
   inspect approved project files when that materially answers the question.
3. It chooses the needed reads, explains its conclusion concisely, asks when
   scope is ambiguous and creates a work draft when requested. It can also answer
   general questions without turning them into progress reports.
4. The model cannot self-confirm its draft. A user confirmation binds the exact
   instruction, project, chat and applicable run before the action service sends
   it. Changes to the draft or destination require renewed review.
5. Stream answer text independently of validated progress/action metadata. Keep
   quick factual reports available without a model call when they suffice.

MCP supplies tools/context, not intelligence or automatic control of existing
Codex chats. Use a supported Codex session interface for the reasoning connection,
building on the existing app-server client after checking the installed protocol.
Do not open a second writer for an existing coding thread. Read-only discussion
exposes an allowlist; it does not enable every installed MCP server or recursively
call Motchi's own answer endpoint. Bound tool loops, context, time and resource use.

Live OpenAI documentation retrieval returned HTTP 403 during proposal preparation.
The above current-state findings come from Motchi's checked source. Exact supported
session/tool schemas and streaming behavior must be verified before implementation.

## Implementation sequence and acceptance

### MHUD-01 — Reference behavior and capability baseline

Build a ledger covering the reference bar, motion, hover/drag/focus, multiple
displays, requests, sessions, quotas/costs, statistics, messaging, settings,
customization and remote surfaces. Record upstream revision, source/release
differences, routes, platform qualification and visual references.

Use source tracing for available code. Use runtime observation or REA only where
the installed reference's behavior is needed to resolve a gap. No binary analysis
is necessary merely to reproduce available licensed source.

Done when each reference feature has an owner, an implementation route, an
acceptance check and an explicit gap where source does not supply the feature.

### MHUD-02 — Working visual prototype

Build the desktop bar with sample data in a separate development app. Retain the
reference's visual design and introduce Motchi's resting point, emergence/return,
attached bubble, progress card, live captions and distinct agent-reply view. Port
the character variants and Reduce Motion. Support light/dark, dragging, multiple
displays, typing focus and Chinese input.

Done when the actual Mac prototype matches agreed reference captures and a full
idle → activation → listening → processing → answering → follow-up → goodbye
sequence runs without duplicate windows or repeated entrance. This first visual
review precedes migration of the working installation.

### MHUD-03 — Agent data and trustworthy progress

Connect snapshot/session paging and incremental conversation updates to Motchi.
Canonical folder identity groups projects; agent/session/run/source-message IDs
retain provenance. Import public conversation/outcome evidence and structured
plans; do not import private reasoning as discussion context. Honor history
coverage, sequence, revision and cursor resets. Exclude duplicated source events.

Use the active request's plan for in-flight progress and the overall checklist
after it ends. Explicit checklist questions show prioritized unfinished work.
An idle session, finished turn, elapsed time or token total never completes a task.

Done when two agents in one project and a separate second project retain correct
plans, task evidence and history coverage through updates and restart, with no
duplicate tasks or cross-project leakage.

### MHUD-04 — Persistent discussion with tools

Introduce the selected-tool Codex discussion controller described above. Reuse
existing MCP state/actions and source adapters rather than creating competing
checklists. Refresh obsolete facts on follow-ups. Keep concise speech and optional
expandable sources/details. Explain blocked/authentication/model failures visibly.

Done when factual, why/how, recommendation, general-chat, cross-project and
follow-up questions retrieve appropriate evidence and produce useful responses;
reconnect and cancellation do not lose context or show stale answers. Questions
alone must not start implementation work.

### MHUD-05 — Confirmed actions and native replies

Start with Codex and Claude Code, then verify other adapters separately. Use
Agent HUD's shared delivery/receipts where they add capability. Distinguish queue
for next turn from supported active-turn steering. Preserve stable operation IDs,
uncertain delivery and recovery without automatic resend. An independent Motchi
user action needs a legitimate host delivery path; do not forge an MCP sender.

Keep existing trusted/native approval routes until replacements pass real checks.
Do not register two hooks to answer one request. Ordinary question answers,
implementation authorization and tool approval are separate actions.

Done when exact-destination drafts, edits, cancellation, confirmation, voice
question replies and supported approval decisions survive offline/restart/stale
request tests. Queued/delivered/accepted/completed remain distinct.

### MHUD-06 — Voice continuity and response speed

Connect the current wake, ASR, caller and speech workers to the new UI. Improve
latency independently of the HUD migration: avoid repeated process/model startup,
use incremental relevant context, stream useful answer text and begin validated
speech at sentence/chunk boundaries where supported. Cancel text, audio and late
callbacks by the same turn generation. Warm workers within a measured RAM budget;
do not duplicate the existing model workers on the user's Mac.

Measure capture, final recognition, pause-to-submission, evidence retrieval,
model-first-text and first-audible-speech separately. Proposed goals include
immediate visual wake feedback and roughly 0.7–1.2 seconds to submit after a clear
completed pause, with longer holds for unfinished clauses. These are test targets,
not guarantees for every utterance/model/device. Provider delay remains visible.

Done when real English/Chinese conversations handle short pauses, incomplete
sentences, immediate follow-ups, wake-only interruption and goodbye; two-person
filtering and human perceived latency are accepted on the installed prototype.

### MHUD-07 — Skill, settings and rollout

Adapt upstream's customization workflow: inspect → draft → screenshot → user Save.
Add Motchi's project discussion, evidence and confirmed-work instructions. Skills
describe allowed behavior; runtime checks enforce it. Group settings into General,
Voice & conversation, Characters, Projects & checklists, Agents & connections,
Appearance, Notifications and Privacy, carrying existing preferences forward.

Package one desktop host with its background services, versioned state migration,
backup/rollback and an explicit capability report. Establish a fixed installed
hook owner and normal host trust flow. Qualify Mac first, then Windows/Linux.
Keep calendar transport separate and test its client after the desktop contract
stabilizes. Preserve upstream attribution and review patches on every update.

Done when fresh installation, upgrade/rollback, permissions, source compatibility,
memory/checklist migration and agreed agent/platform acceptance checks pass.

## Full capability target and release boundaries

The target includes reference desktop visuals, usage/statistics, activity, agent
requests, navigation, messages and customization, plus Motchi's wakeable companion.
Source support is not evidence that every host works. Current upstream monitoring
covers more agents than its four-agent messaging route; its ordinary messaging
tool queues rather than steers. Windows/Linux remain separately qualified.

The source app does not provide the full official distribution's hook installation
by default. Its host needs a delegated fixed executable. The official iPhone/Watch,
iCloud and subscription integrations also require separate implementation/licensing
scope; record these as later parity work, not silently complete or included in the
first desktop prototype. Android calendar remains Motchi's existing product path.

Apache-2.0 code can be commercially reused with the required notices and modification
disclosures. Use Motchi-owned character artwork; upstream's Clawd sprites are
explicitly outside its code license. Signed distribution and Agensi eligibility
remain separate release gates. A skill file alone does not install this desktop UI.

## First deliverable

A runnable Mac prototype using the reference bar design. Motchi emerges from the
bar on a real wake call, answers a project question using actual Codex context and
tools, accepts a follow-up, presents a task draft for confirmation and returns to
the bar on goodbye. Show the exact plan/progress evidence and real delivery receipt.
It becomes the migration candidate only after visual and live interaction checks.

References: prior source review in `work/research/agent-hud-review.md`; upstream
`src/crates/host/src/extension.rs`, `src/crates/core/src/conversation_feed.rs`,
`src/apps/mcp/src/index.ts`, `docs/agent-messages.md`, `docs/client-hooks.md` and
`src/crates/platform/src/hud_tools/customize-agent-hud.md` at revision `d14bc43`.
Motchi findings: `agent_mcp.py`, `codex_control.py`, `dog_bridge.py` and
`project_discussion.py` under `plugins/progress-pet/skills/completion-pet/scripts/`.
