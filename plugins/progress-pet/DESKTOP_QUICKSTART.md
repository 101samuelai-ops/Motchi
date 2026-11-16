# Motchi desktop quickstart

Motchi brings supported agent questions, project answers, visual checklists and
reviewed messages into one Mac companion with a shared HUD. Start with text; voice
is optional. The current acceptance work covers desktop only. Phone access and the
smart calendar are outside this launch scope.

## Install or open

**Existing creator installation:** open Motchi HUD. It starts or reuses its paired
companion. If embedded settings show a disconnected companion, use Reconnect Motchi.
A running task, pending question or saved draft keeps its original owner. Preserve
microphone Pause unless you choose Resume.

**New customer:** a portable signed installer is not available yet. A source ZIP or
Agensi text skill is not that installer. Production signing, runtime provisioning
and fresh-Mac acceptance remain open in [release readiness](release/READINESS.md).
For an authorized developer source setup, use [native host build instructions](hud-companion/NATIVE_HOST.md)
and [local MCP setup](editions/agents/SETUP.md). These require development tools and
local configuration; use a separate test account rather than replacing a live owner.

Agensi, if it approves this offer, supplies the workflow instructions to an authorized
agent. The native app, runtime dependencies and account access are separate. The
skill does not silently install clients, trust hooks or turn on the microphone.

## Connect before assigning roles

Open Settings → Agents and select the actual client/account you use. Follow its
offered official sign-in or setup route. Review fresh connection status, reported
limits and observed local chats. Account sign-in, readable quota, message delivery
and question replies are separate capabilities.

| Account/client | What to expect |
| --- | --- |
| Codex | Existing reachable chats use the HUD's message adapter. New Desktop tasks automatically load the exact new chat once to establish its original reply connection; keep Codex available and the Mac unlocked for startup |
| Claude Free in the browser | Website sign-in and any provider-reported allowance are account observations. This is not Claude Code and does not supply its paper-plane message route |
| Claude Code | A separate installed/configured coding client with its own eligible access; only an observed reachable supported session can be a message destination |
| Hermes desktop/local client | Select Existing desktop setup to use its current model and credentials. Review hook trust prompts in Hermes if startup waits. Completed supported local answers return to Motchi; Portal login is optional and separate |
| Other agents | Use their reported capability state. Unknown allowance and unsupported routes remain visible as unavailable |

A Free account may supply no numeric quota or reset time. Report unavailable when
no reading exists or the provider refuses access. Token counts, guessed message
caps and a successful login do not establish remaining allowance. Keep a quota
with unresolved billing identity separate from another account's reading. Connecting an account does not import every
cloud conversation.

## Ask about a project and inspect its checklist

Click the husky to open Motchi. Name the project when needed: “What is left in
Motchi?” or “Explain the next unfinished item.” Follow-up questions retain the
current topic within the available recent context. Use the project picker when a
name is ambiguous.

The visual checklist shows recorded tasks and their evidence. An active request's
plan is distinct from the overall project checklist. Missing history means unknown;
a completed agent turn does not mean the project is ready to ship. Ask for the
source or correct an item explicitly when a recorded status is wrong. Keep the
existing task identity, revision and Undo history.

## Receive and answer a question

A supported live ordinary question opens Motchi with the agent, project, full
question and offered choices. Select a choice or type your answer, then use the
visible Reply action. Ask Motchi to explain a question when you want discussion
before answering. An explanation does not submit an answer.

Check the delivery state. Saved, queued and uncertain text is not confirmed
receipt. An uncertain reply stays saved; inspect it before creating a separately
reviewed follow-up. Closing the bubble dismisses presentation and leaves the
question unanswered. Real access/permission decisions retain the original owner;
use only the supported explicit control offered for that exact request.

For new Codex Desktop tasks, Motchi loads the exact created chat before sending the
first message. The tested unlocked flow establishes question replies automatically.
If Desktop cannot load it within the bounded wait, Motchi preserves the created
chat and receipt. Do not replay an uncertain start. Locked-screen startup and
arbitrary older disconnected chats are not covered by that test.

## Send work with the paper plane

Open the paper-plane composer, select the exact reachable agent/chat, review the
project and message, then Send. Inspect the receipt in Motchi and the destination
chat. Preserve an uncertain send instead of clicking again blindly. A new chat,
an unreachable client and an unsupported client are distinct states.

For a Codex/Claude comparison, test only actual reachable supported clients.
**Claude Free browser access does not provide a Claude Code destination.** A browser
account is therefore not a Claude Code delivery trial. Install, purchase or connect
a different Claude product only when the user explicitly chooses it.

## Roles, limits and voice

Settings → Agent roles assigns responsibilities to connected agents. Roles can
guide supported routing; saving one does not connect an agent, grant permissions,
create a missing adapter or establish autonomous multi-step orchestration. Review
the chosen destination when sending work.

Ask Motchi about limits only when a fresh provider reading exists. Keep the plan,
account identity, quota window/reset and freshness together; otherwise report the
missing reading. A billing account and the active execution client may differ.

For voice, separately prepare the local speech models and choose Resume in the
microphone controls. Pause persists across app restarts. Keep text available when
voice is unqualified. Synthetic audio and capture health are not human conversation
acceptance. No paid cloud voice API is required by this desktop scope.

## Current release limits

This guide describes intended use of implemented desktop paths, not a declaration
that every path passed on every client. Current live acceptance and customer gates
are in [READINESS.md](release/READINESS.md). Production installation, genuine user
question/message roundtrips, fresh account setup and any advertised voice claims
must be verified before sale. No phone, relay, native iPhone/watch or calendar
promise is included. A short demo is planned only after the desktop checks; no
video has been generated or submitted.
