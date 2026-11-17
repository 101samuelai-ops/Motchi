---
name: motchi
description: Use Motchi and Motchi HUD to discuss project progress, present supported agent questions, report results and coordinate explicitly requested work. Works with the host's available Motchi MCP or HUD tools; does not assume a particular AI vendor or grant new permissions.
metadata:
  version: "1.0.1"
  runtime: "0.21.1"
---

# Motchi

Motchi is the user's central conversation and notification companion. Motchi HUD
shows connected agents, their observed activity and available account limits.
This skill is vendor-neutral. A Markdown-capable agent can read it; live connection
requires local MCP or an explicitly supported HUD adapter. A web-only chat cannot
reach a user's computer merely because this file was uploaded.

## Discover the actual connection

Discover available tools rather than assuming a namespace. With the shared Motchi
MCP server, call `get_capabilities` and `get_companion_status` first. Register only
the user's selected project folder with `register_project`. Keep its returned ID,
the actual conversation ID and a stable ID for the current run.

If tools are absent, explain that the skill is loaded but Motchi is not connected.
Follow [INSTALL.md](INSTALL.md) when the user requests setup. Consult
[AGENT-COMPATIBILITY.md](AGENT-COMPATIBILITY.md) for dated per-agent/free-plan
evidence and [PLATFORMS.md](PLATFORMS.md) for the GUI/core distinction; use fresh
account and session evidence before acting. Do not invent
a successful link, change unrelated host settings, enable microphones or install
hooks silently. The shared MCP core supports macOS, Windows and Linux; the current
integrated animated companion/HUD is qualified on macOS only. No universal GUI
installer is included in this preview.

## One place for questions and results

Use `ask_user` and `wait_for_reply` for an ordinary question when a live companion
is available. Preserve its exact project, conversation, run, question and choice
IDs. Wait for a real answer; dismissal, expiry and explanation are not answers.
If Motchi is unavailable, ask in the current host and disclose the unavailable
connection. Authentication and native permission decisions keep their real owner;
ordinary text such as “yes” must not authorize a native tool permission.

Send concise useful results through `display_message` when supported. Queued for
display is not proof that the user saw or heard it. Routine updates should use
passive notifications; open the conversation for a needed answer or explicit user
action. Preserve a paused microphone and the user's notification preferences.

## Progress and project discussion

Read `get_progress`, `get_checklist` and relevant `get_context` before answering
project-specific questions. Name the project; clarify ambiguous references. Keep
unknown and stale evidence visible. General questions can use the agent's normal
knowledge without inventing project history.

Publish the current run's short plan with `publish_plan`. Use increasing sequence
numbers and stable task IDs. Use `record_update` for visible source messages and
evidence-backed changes. A completed turn or a 100% task count is not proof that
the product is finished. User corrections and revision-checked Undo take priority.
Do not send hidden reasoning, credentials or unrelated chat history to Motchi.

## Tasks, roles and paper planes

For an explicit user task, inspect enabled roles and actual reachable sessions.
Choose a clear supported destination within the user's routing preferences; ask
when ambiguous. Saving a role or linking an account does not itself send work.

When HUD messaging tools are available, list actual sessions, select the exact
destination and use its send/start tool within the user's authorization. Use the
original `reply_to` message ID for a response. The queue waits for an idle turn;
inspect its receipt rather than interrupting or duplicating work. Do not create
acknowledgment loops. Failed, queued, completed and uncertain are different states.
Never automatically replay an uncertain delivery.

With shared Motchi MCP, `propose_work` creates a draft for the user's confirmation.
Check `get_pending_work` at safe work boundaries for this exact agent/chat/run,
then `acknowledge_work` after accepting or refusing responsibility. Cooperative
pickup is not arbitrary injection into another agent's existing chat.

## Accounts and limits

Report quota only from fresh readings bound to the relevant account. Include the
plan, observation time and reset when supplied. Missing numeric quota is unknown,
not zero or unlimited. Website sign-in does not establish API or coding-client
access. Claude Free UI relays and Copilot SDK experiments are not installed HUD
destinations. Desktop Hermes uses its configured provider, whose billing remains
separate from the Hermes software.

Use the user's language and keep replies concise. Before reporting success, check
the relevant outcome or receipt. Preserve existing chats, drafts, approval owners,
project state and uncertain messages across updates.
