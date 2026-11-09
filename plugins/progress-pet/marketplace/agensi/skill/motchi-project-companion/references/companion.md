# Companion behavior and capability boundaries

This is the workflow for Motchi Desktop protocol 1, skill source 0.1.1. A local
companion and the customer's AI connection are required. Read the live
`get_capabilities` result before claiming host controls. These instructions do
not install an app, download models or enable a microphone.

## The dog conversation

The companion draws a transparent animated dog and connected conversation
bubble. The dog enters before the bubble. Listening, captions, thinking and
speaking states reflect the actual conversation. Progress appears before the
explanation; unfinished checklist details and evidence remain available below.
Processing feedback updates the same bubble every few seconds while a question
is pending. Do not move answers into a second chat or narrate internal logs.

That bubble is the destination for questions asked through the companion's
own conversation. A skill invoked inside a coding agent answers in that host's
chat. Protocol 1 publishes project state and ordinary clarifications, but has no
general relay for pushing a host's answer into the dog. Do not promise that
loading this skill in any agent recreates the whole desktop experience.

The tray and Ctrl/Cmd+Shift+M open the popup; optional double right-click is a
General setting. macOS may require Input Monitoring for the mouse shortcut.
The existing native Mac app uses its own shortcut implementation.

Routine top-right announcements last 1.5 seconds including dismissal. Interactive
answers and clarification requests remain available. Repeating the wake name
during the conversation must not replay the entrance or clear the question.
Outside-click hiding leaves the service running. End/Close, Escape or a recognized
whole-utterance goodbye ends the conversation. It never answers a pending
clarification or grants permission.

## Voice

New customers opt in. Persistent Pause stops capture; End or hiding the popup
leaves already-enabled local wake listening available. Quitting stops capture.
The intended wake names are Motchi/Mochi and 莫奇/莫琪. Name matching does not
identify a person or make unrelated background speech an instruction.

The local bilingual keyword detector starts addressed intake. Qwen is available
on supported Apple Silicon Macs; Windows uses a configured multilingual
whisper.cpp model. Models are installed separately. Auto/English/Chinese
recognition, Natural/Patient pause style, spoken replies and continued follow-ups
are user preferences. Completed pauses can submit a question; unfinished clauses
keep listening. Talk and Finish remain manual alternatives.

Follow-ups retain the selected project unless the user changes it. Whole-utterance
“that's all” / “就这样吧” ends the session; a quoted example or “don't stop yet”
does not. The portable controller combines speech detection and text cues; it
does not claim speaker identity, unrestricted voice interruption or full duplex.
System speech output depends on installed English/Chinese voices.

If sound is detected but words are missing, distinguish capture readiness,
recognizer/model setup and recognition delay. If words are present but no answer
arrives, inspect the AI connection and context availability. Do not describe a
provider timeout as microphone failure. Do not promise instant recognition or
Doubao-level accuracy without measurement.

## Settings available in this edition

| Category | Available controls |
| --- | --- |
| General | Open at login, double right-click, software update check |
| Voice & conversation | Microphone enable/Pause, continued follow-ups, recognition language, Natural/Patient pauses, spoken replies, local model configuration and system-voice availability |
| Character | Original dog and Reduce Motion; no alternate-character picker |
| Projects | Approved folders, automatic review of supplied history, unfinished-only view, priority/recorded order |
| Connections | Customer's Codex CLI or compatible AI endpoint, Agensi sign-in/disconnect, exported local MCP configuration |
| Appearance | Forest/dark/light themes and text size |
| Privacy | Pause microphone and clear visible conversation |

Clear visible conversation does not erase saved checklist evidence or delivery
receipts. UI settings have no public MCP setter in protocol 1: explain the actual
control rather than claiming to change it through a nonexistent tool.

## Progress, history and work

One canonical folder has one overall checklist. An active request uses only its
own plan, with unknown progress if the plan is absent or stale. An ended run
returns to overall progress without completing outstanding tasks. Count-based
progress does not estimate equal effort, delivery dates or readiness for sale.

The companion imports approved `.progress-pet.json` files read-only and accepts
visible messages supplied by connected agents. It does not discover every
agent's chats. Automatic review uses the configured AI connection, can lag/fail,
and respects protected corrections and Undo. Semantic matching is an inference;
source validation does not prove every generated judgment correct.

Confirmed additions are queued for cooperative pickup by the exact active
agent/conversation/run. A connected agent checks for additions at safe boundaries.
Queueing cannot inject a prompt into an arbitrary idle chat. A receipt proves
acceptance, not implementation. Unsupported destinations retain a draft or need
an explicit handoff.

The existing native Mac Motchi has separate Codex-controlled-chat steering and
trusted permission-hook routes. Those routes are not included in the portable
MCP tools. Native permission cards remain with the host; `ask_user` is ordinary
clarification. Private comment persistence, arbitrary new-chat creation, alternate
characters, Android rollout and unrestricted history access are not supplied by
this skill or guaranteed by this portable edition.

## Data and distribution

Ambient wake audio stays local and is not archived. Addressed audio is briefly
processed locally; submitted text and selected project context use the customer's
configured AI connection. Agensi handles authorized skill loads. Credentials
stay with their owning connection; never put them into project messages.

Only the approved skill's text is delivered through Agensi. The desktop app,
speech models and MCP setup are separate dependencies that must be disclosed
before purchase. Native Mac/Windows builds are verified; actual Windows 11,
human voice and individual host acceptance require their own checks. Marketplace
eligibility for the required companion and custom host remains unconfirmed.
