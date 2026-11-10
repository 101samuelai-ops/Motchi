---
name: progress-pet
description: Maintain Motchi's evidence-backed project checklist and explain current-request or overall progress. Use when tracking project completion or opening its progress panel.
---

Resolve the user's actual project directory, not the plugin installation directory. Use `scripts/progress_pet.py` relative to this skill folder (Python 3.9+, standard library):

```sh
python3 /absolute/skill/scripts/progress_pet.py --project /absolute/project status
python3 /absolute/skill/scripts/progress_pet.py --project /absolute/project add "Implement sign in"
python3 /absolute/skill/scripts/progress_pet.py --project /absolute/project done TASK_ID
python3 /absolute/skill/scripts/progress_pet.py --project /absolute/project reopen TASK_ID
python3 /absolute/skill/scripts/progress_pet.py --project /absolute/project serve --port 0
```

The shared checklist is `<project>/.progress-pet.json`. Reuse task IDs and preserve existing metadata/history. Start the panel as a persistent process; open its printed loopback URL using an available browser tool, otherwise return the URL. Reuse a known running panel for the project.

## Checklist updates

- Start agreed work with concrete completion criteria. Analyze available user/assistant history and structured plans before updating tasks.
- Match outcomes and acceptance criteria automatically. Equivalent work keeps its ID; distinct or uncertain scope remains separate. Routine Same task / Different task questions are superseded. Ideas, quotes and rejected suggestions are not commitments.
- Expand changed acceptance on the same task identity; replace explicitly superseded outcomes without losing their history. Defer/resume only on explicit scope decisions, and retain reasons and Undo. Keep ideas and open decisions outside committed work.
- Complete only evidenced scope. A finished turn, intention, partial implementation or another task's success is insufficient. Reopen when later evidence contradicts completion.
- Retain source quotes, chat identities, timestamps and reasons. Manual corrections and revision-checked Undo take precedence over automatic inference.
- Automatic inference never submits work. Requested additional work becomes an editable draft with an exact destination and explicit confirmation before delivery.

## Progress and discussion

An active request uses that exact chat/turn's recorded AI plan. Missing, stale or malformed plans mean unknown request progress. Do not replace it with a whole-project percentage or sum unrelated plans. When the request ends, fails or is interrupted, return to the overall checklist without completing unchecked tasks.

Overall progress is completed / total active checklist tasks with equal weights. Deferred and superseded tasks remain in history outside that denominator. No tasks means unknown / No tasks yet, not finished. Scope changes affect the denominator; counts are not effort estimates or shipping readiness.

Show progress before prose. Explicit checklist requests show unfinished overall-project tasks even during a running request. Use recorded priorities/dependencies and validated AI recommendations; disclose recorded-order fallback rather than inventing priorities. Completed tasks stay in the total.

Lead answers with a concise practical assessment, then relevant next actions and material uncertainty. Use actual counts and available project history. Natural assessments use the configured AI provider; deterministic counts remain when inference fails. There is no independent backup AI.

## History coverage

The Mac companion incrementally reviews discovered visible local Codex history through its private durable queue. Bounded batches resume from checkpoints; recent completion evidence can precede older backlog. Report reviewed/available coverage, missing sources, last review time and failures. Do not imply access to missing, remote-only or undiscovered chats, internal reasoning or arbitrary tool output. Review can lag or fail; completion is not instantaneous.

## Companion interaction

Use the sibling `completion-pet` skill for the installed Mac dog, top-right popup, voice, settings and supported Codex connections. The browser panel is separate from Codex's built-in pet. Ordinary clarification can use available `mochi.ask_user` / `mochi.wait_for_reply`; a pending result is not an answer. Permission decisions require a supported live approval route.

The cross-platform companion and Agensi edition are separate development targets. A plan does not establish installation, marketplace eligibility or Windows/agent compatibility. Never restart an active companion merely to refresh instructions.
