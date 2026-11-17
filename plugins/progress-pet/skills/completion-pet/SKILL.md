---
name: completion-pet
description: Use Motchi's local Mac dog companion for project discussion, visual progress, voice conversations, clarification replies and supported live Codex approvals. Use when opening or interacting with the desktop companion.
---

## Runtime and launch

The existing companion requires macOS, Python 3.9+ and Apple's Swift tools for its first build. Discovery and answers use the installed Codex CLI and the user's existing configured provider. The character picker offers Motchi, Shiba, Husky and cat; character selection does not change project or permission routing.

Resolve the actual project directory and maintain its `.progress-pet.json` using the sibling `progress-pet` skill. Prepare the native app:

```sh
python3 /absolute/skill/scripts/completion_pet.py --project /absolute/project --prepare-app --replace --report-on-start
```

Open the exact returned app using a native launcher. One hub handles local projects. Confirm `Progress Dog hub watching:` and `Local project and chat bridge started.` in its sibling `events.log` before retrying an uncertain launch. Reuse the running app where possible. Restart/update disconnects live owned tasks and approvals; finish or stop those tasks first. Preserve the microphone preference.

Technical IDs such as `mochi`, `progress-pet` and existing storage paths remain for compatibility. Display branding is Motchi. The separate Electron/Agensi edition is under development; do not imply installation or universal compatibility.

## Optional native island

The Husky choice uses the shared shaded, articulated character in the native companion and Motchi Hub. It lies down at rest, stirs on hover/focus and stands on click/keyboard activation or addressed conversation. Follow-up pauses retain standing; ending the conversation returns to rest. Incoming questions and completion gestures do not by themselves establish engagement. Reduce Motion is respected. These presentation states never submit work or answer an approval. Updated files do not replace an already-loaded companion view: finish its owned task and resolve live requests before a safe restart. Other characters retain their existing artwork.

Add `--hud` when preparing the Mac app to use the movable island. The character
lies down while resting; drag the agent icon to move it across connected displays.
The resting island shows only the dog and up to three tracked-agent icons
from Agent HUD; names remain available on hover. Hover for all names/counts. These use real chat/MCP metadata;
an icon does not imply new monitoring, task delivery or approval support.
Release near the left/right edge to dock vertically or top/bottom to dock
horizontally. Drag away to float again. The conversation opens into the screen,
and General settings can reset the saved position and docking edge.
Hide/Show is available from the dog menu and General settings. Hiding returns to
wake listening; Pause stops capture. Position and hidden state persist. Calling
the name opens the existing conversation once; another name call interrupts the
current answer without replaying the entrance. Close or a direct goodbye returns
to the island. Unfamiliar direct goodbyes may use the answer model; do not promise
instant model interpretation or speaker authentication.

The island uses the same project state, exact question options, voice-targeted
replies, confirmed work drafts and permission routes below. Progress cards appear
only for relevant status/checklist answers. General chat and ordinary agent
questions share one bubble with one composer and an exact selected destination. The native HUD uses a separate persistent Codex app-server
discussion with two scoped public-context read tools. External agents retain the
existing Motchi MCP tools. Keys/providers remain configured in Codex; do not claim
an arbitrary API key alone is a supported connection. A separately installed
Motchi Hub host supplies the pinned public Agent HUD runtime, statistics, sessions
and supported delivery controls. Check its connection and each agent's actual
capabilities before claiming support. Usage/activity context is read-only and
cannot establish task completion. Extra host hook questions retain their native
controls until their voice route is verified.

## One conversation, visual progress

Double right-click opens the transparent dog at the primary screen's top right. Wake-name activation opens the same popup. The dog enters before the connected chat bubble; listening/thinking/speaking follow real states and Reduce Motion. Repeated wake names during conversation update it in place without replaying entrance or discarding a question.

Typed/voiced turns, processing feedback and actionable requests share one conversation. Progress appears first; project/checklist tools collapse below. Routine completion, monitoring and review updates use a compact Agent HUD-style text bubble with the actual agent icon/name, project and result excerpt. The bubble does not open the conversation or activate capture. It lasts eight seconds, pauses on hover, and offers Dismiss or an explicit Open conversation action. Questions/approvals that need a response and explicit user click/wake actions can open the full conversation. Late answers do not reopen a dismissed conversation. Full results remain available there. Outside click, Close and Escape dismiss the conversation without answering pending requests.

An active request uses only its exact AI plan. Missing/stale plans remain unknown. After the turn, use overall checklist counts and grounded next priorities. Checklist answers show unfinished overall tasks in priority/dependency order while retaining completed tasks in full counts. Never edit an overall task using a request-plan step ID.

## Voice and Settings

New installations require microphone opt-in. Enabled app-owned capture can continue with popup/preview closed. Persistent Pause blocks paired-device reactivation; explicit Resume restores capture. Quitting stops capture. Show truthful recording/readiness indicators.

Wake names are Motchi/Mochi and 莫奇/莫琪; do not broaden to ordinary similar-sounding words. Addressed speech uses the configured recognizer. Complete pauses submit a question; unfinished clauses retain listening. Manual Talk/Finish remains available. Follow-ups can stay open until End, Pause or a whole-utterance goodbye such as "that's all" / "就这样吧". Goodbye dismisses without disabling wake listening or deciding pending requests. Quotes, negations, simple thanks and task-completion statements do not dismiss.

Caller matching defaults to Relaxed to tolerate more vocal variation; Balanced
remains available in Voice & conversation. Relaxed may admit more background
voices. The temporary reference clears on goodbye and is not identity verification.

Show the meter/captions and processing feedback in the dog conversation. Separate provider latency from endpoint latency. Existing output suppression is not full duplex or speaker identity. Broad real bilingual accuracy and turn-taking acceptance remain open; do not claim Doubao parity.

Settings categories: General, Voice & conversation, Character, Projects, Connections, Appearance and Privacy. Shared controls include continued follow-ups, Natural/Patient pause, auto/English/Chinese recognition, spoken replies, concise/balanced answers and checklist filtering/order. Visual settings are UI-specific. Describe only available controls; recent Mac changes do not imply calendar deployment.

## History-backed questions and work

Questions can discuss projects or general topics. Named projects route to available matching context; ambiguous references need a choice. Keep follow-ups/drafts/replies attached to the exact project. Incremental visible-history review exposes coverage, freshness, sources and failures. Missing history stays missing; do not claim every agent/chat is accessible.

Automatic matching compares outcomes/acceptance and preserves distinct scope. Routine duplicate questions are superseded. Completion requires evidence; protect manual corrections/Undo. See `progress-pet` for checklist semantics.

With automatic task sending enabled in Agents, a clear literal user task uses its
assigned role or explicit recipient in the exact project. The coordinator and
selected chat are not fallback recipients for new tasks.
An ambiguous destination retains the original task and asks for a choice. Questions,
quoted suggestions and the read-only answer model cannot send work. Explain-question
actions never resolve a pending task choice. No reachable route uses the existing
editable fallback; creating a fresh connected chat still needs its explicit action.
Manual paper-plane messages also use an editable exact-target draft. These paths
share the original HUD queue/receipts, preserve uncertain sends and never replay them.

The existing connected-task draft routes remain available:

- A controlled active Codex chat receives confirmed steering with its exact `expectedTurnId`; rejection never falls back to another turn.
- An owned idle/disconnected chat can explicitly resume/start its follow-up.
- Tracked-only chats require confirmation to start a new connected chat in that project. Never imply the original tracked chat received the instruction.

Drafts, questions, comments and inference send no work. Resolve pending questions/approvals before delivery. Stable receipts prevent duplicates; confirmed unsent work may offer retry, but uncertain delivery must be checked and never replayed blindly. Stop interrupts the exact turn and invalidates its pending decisions.

## Clarification through MCP

Use available `mochi.ask_user` for ordinary clarification. Supply real absolute `project_path`, descriptive `project_name`, question and optional short choices. Include `thread_id` only when its actual UUID is known. The reply returns to the calling run.

`waitingForReply` requires `mochi.wait_for_reply` with that exact `question_id`. It is not an answer. Do not duplicate questions, guess responses or continue dependent work. Individual waits are bounded; total expiry is nine minutes. Cancellation/expiry is explicit. Closing the popup hides it without answering. If unavailable, use the host's normal question interface.

## Real approvals

Tasks explicitly started through Motchi have a live Codex app-server connection that can display captured scope/command with offered Allow/Deny choices and a separate read-only explanation action. Decisions bind to original connection, RPC, chat, turn and item. Stale/disconnected requests cannot grant access. Typed yes, clarification, dismissal and explanations never approve. No always-allow policy is added.

Existing chats may use a trusted synchronous user `PermissionRequest` hook invoking `dog_bridge.py --permission-hook` with a 600-second Codex timeout. It waits up to nine minutes and returns the original documented `hookSpecificOutput` decision only after an explicit button choice. The exact hook needs user review/trust in `/hooks`; never write trust records or bypass review. Enabling it cannot take over a card already displayed.

Core native `request_permissions` and separate desktop filesystem/network cards may bypass the hook. They remain Review in Codex unless a supported live RPC supplies a reply route. Observer/log-only alerts provide attention, not synthetic Allow/Deny buttons. Authentication and unsupported/secret prompts stay native.

Request IDs expire on disconnect, cancellation or task end. Restart cannot restore them or automatically resume work. Preserve requested scope and offered choices. Never change global approval policy, manufacture trust, treat general chat as authorization or promise universal interception.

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
The HUD uses one bubble/composer for discussion and the selected question, without
history tabs. It shows the current exchange; source history remains available to
the answer service. A mirrored built-in Codex question without a live reply route
can capture an explicitly unsent draft. Do not silently recreate or claim to answer
it via MCP. Prefer Motchi MCP for new ordinary questions to make voice replies usable.


The installed native Motchi Hub can also project supported ordinary agent questions
into this same Motchi conversation, including a live Codex desktop async-question
route. The original agent retains delivery ownership. Only acknowledged imported
questions move out of the HUD; loss of the connection restores its original UI.
Saved partial answers, submitted answers and confirmed delivery are distinct;
uncertain delivery must never be replayed automatically. Unsupported cards still
need their original interface. Completed agent results also appear through Motchi
with agent/project attribution; a completed turn is not verified project completion.
Historical saved answers stay in Motchi. Review follow-up opens an editable new
message to the same reachable agent chat, using the original HUD paper-plane queue.
Only Send follow-up sends it; it does not replay or confirm the old question receipt.
Existing drafts and unresolved deliveries are preserved. A disconnected chat waits
for its exact connection, and pending questions/approvals must be resolved first.
Agent roles and the coordinator/model are editable together in Hub Settings → Agents
and control task routing through the shared policy. Saving a role alone sends no work. General settings independently
control task-finished and monitoring-start notices. Turn completion does not prove
project completion. Usage answers show fresh provider readings when available;
missing quota or balance is unavailable, never an inferred token allowance.

Native project memory is available in Settings → Projects, scoped to the selected
project folder. It retains goals, audience, milestone, priorities, constraints,
definition of done, ideas and decisions with sources. Explicit corrections and
forget tombstones override historical inference. Conversational commands include
“show project memory”, “remember goal: …”, “forget goal” and Chinese equivalents.
Deferred/superseded checklist tasks stay in history outside active counts; scope
changes retain evidence and revision-checked Undo. These are native Mac features;
shared-agent tools and calendar deployment keep their documented capabilities.

Short ordinary discussion replies retain the preceding question's context. Project
clarifications offer exact choice buttons or spoken names/numbers and resume the
original question. After Motchi asks a question, a short answer may complete after
a stable pause; explicit follow-ups such as “Why?” and “继续” also work in an ongoing
conversation. These do not grant permissions or send work. Recent discussion is
scoped and bounded to 24 messages/16,000 characters for replay across answer-session
reconnects, and remains in memory; do not promise permanent or unlimited dialogue
history. The visible popup retains up to 120 messages in memory. Respect an existing
microphone Pause when updating or restarting. Local Qwen speech and Smart Turn use
a shared pause policy; ordinary spoken answers stream over one native audio clock
with adaptive buffering. Cold synthesis can remain slow; this is not full duplex
or verified human conversation smoothness. Do not enable a cloud speech provider
under the current local-only preference.
