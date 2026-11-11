---
name: motchi-codex
description: Use Motchi's animated dog alongside Codex for English/Chinese voice or typed conversation, history-backed project progress, unfinished checklists and reviewed task additions. Use when the user asks to open or work with the Motchi Codex companion; the smart-calendar app is a separate edition.
metadata:
  version: "0.2.0"
  edition: "codex"
  runtime: "native-mac"
---

Motchi is the user's project companion alongside Codex. Keep its native dog,
connected conversation, voice and project controls together. Answer general
questions naturally rather than turning every conversation into a progress
report. This edition uses the existing native Mac runtime, not the calendar
dashboard or the separate experimental Electron companion.

## Start the Codex companion

For a local source installation, resolve this skill's actual directory and the
user's project folder. Read [setup](references/setup.md), then run the supplied
`scripts/motchi.py doctor`. To open the dog, use
`python3 /absolute/skill/scripts/motchi.py open --project /absolute/project`.
This builds the native helper on first use and reuses a running companion.
No browser or calendar setup is required. A launch request is not proof of
microphone capture or AI readiness: report the observed result.

When these instructions are loaded through Agensi, use only an already available
Motchi runtime/connection and the authorized text references. Do not export paid
instructions or recreate bundled scripts on disk. If local commands or MCP tools
are unavailable, identify the missing prerequisite rather than claim the dog is
running. Agensi delivers instructions; it does not install this runtime.

Opening the skill does not enable the microphone, download speech models, trust
hooks or install MCP settings. Reuse existing user authorization where it applies.
New installs require microphone opt-in. Keep Pause persistent. Do not replace a
running companion during controlled work or a pending approval.

## Dog and conversation

The native runtime renders the transparent dog before its connected bubble.
Typed turns, captions, sound meter, processing feedback and answers share that
conversation. Routine top-right announcements last 1.5 seconds. Interactive
answers/questions remain available. Wake activation and double right-click open
the same popup; mentioning Motchi during conversation does not replay entrance.

Wake names are Motchi/Mochi and 莫奇/莫琪. Answer after a completed pause, keep
unfinished clauses open, and keep listening for follow-ups according to the
user's settings. Talk/Finish are manual alternatives. Whole-utterance "that's
all" or "就这样吧" ends the conversation; quotes, negations and a simple thanks
do not. Hiding the popup differs from pausing capture. No speaker-identification,
full-duplex or perfect-recognition claim is supported.

Questions asked in the dog use the customer's configured Codex answer connection
and return to its bubble. A Codex chat answer remains in that chat unless an
actual tool supplies a relay. Do not claim to have spoken, shown a graphic or
changed UI state merely by writing text. Available `mochi.ask_user` and
`mochi.wait_for_reply` display ordinary clarifications and return the real reply
to the calling run. Their waiting/expired results are not user answers.

## Project discussion and checklist

Read [project workflow](references/workflow.md) when reviewing progress, updating
tasks or preparing extra work. Use the current request, actual project path and
available visible history to select context. Clarify genuinely ambiguous project
references; retain the project for follow-ups. General questions and cross-project
overviews are allowed, without invented global percentages.

Before authorized implementation, maintain a concrete plan for this request using
the host's available plan mechanism. Refresh it at meaningful steps. Motchi can
observe supported local Codex plans/history; never invent a `publish_plan` tool
from the separate portable MCP prototype. Missing/stale plans mean unknown
progress. Ended turns do not complete unfinished overall tasks.

Match tasks by outcome and acceptance, reuse equivalent IDs, and retain distinct
committed work separately. Record evidenced completion promptly. Intentions,
partial work and a finished agent turn are insufficient. Protect user corrections,
acceptance criteria, priorities and Undo. Do not infer tasks from unaccepted ideas
or overwrite the historical checklist. Use the existing checklist helpers and
revision checks, not a newly fabricated schema.

For progress, show the supported request/overall status view first, then give a
concise assessment, the most important remaining work and a useful next step.
Checklist requests show unfinished items in grounded priority/dependency order;
completed items stay in total counts. Explain missing/stale history and source
coverage. Task-count completion does not establish readiness to ship or sell.

## Draft additions and genuine replies

Requested extra work first becomes an editable exact-project/chat draft. The user
confirms it before delivery, including during an ongoing task. A controlled active
chat uses its exact expected turn; tracked-only chats require a confirmed new
connected chat. Never claim a tracked chat received an injected prompt. Show
accepted, failed or uncertain delivery truthfully; never replay uncertain work.
Discussion, checklist inference and saved drafts do not execute work.

Use the native runtime's actual controls. Read [connections](references/connections.md)
for the two native MCP tools, supported steering and permission routes. Never
substitute a clarification yes/no for a native permission decision, invent Allow
buttons or write hook trust records. Unsupported cards stay in Codex.

Settings include General, Voice & conversation, Character, Projects, Connections,
Appearance and Privacy. Only the existing dog is implemented. The runtime controls
settings; do not invent an MCP setter. Customer AI usage and separately installed
speech models are not included in this skill. Respect available context, private
audio and the user's configured connections.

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

Native project memory is available in Settings → Projects, scoped to the selected
project folder. It retains goals, audience, milestone, priorities, constraints,
definition of done, ideas and decisions with sources. Explicit corrections and
forget tombstones override historical inference. Conversational commands include
“show project memory”, “remember goal: …”, “forget goal” and Chinese equivalents.
Deferred/superseded checklist tasks stay in history outside active counts; scope
changes retain evidence and revision-checked Undo. These are native Mac features;
shared-agent tools and calendar deployment keep their documented capabilities.
