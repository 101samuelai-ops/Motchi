# Motchi development context

This repository root is the shared entry folder for agents developing Motchi. Motchi Hub coordinates work across connected AI agents.

## Start and resume

- Open this checkout and read [the checkpoint ledger](docs/CHECKPOINTS.md) before starting or resuming work. Before resuming, verify the checkout, revision, and working tree with `git rev-parse --show-toplevel`, `git rev-parse --short HEAD`, and `git status --short --branch`. Report the checkout, last confirmed checkpoint, and one next action. Flag any file access or state you cannot verify. <!-- user-specified -->
- Before changing the product, read [project memory](docs/MEMORY.md), the [roadmap](ROADMAP.md), and the [implementation baseline](docs/BASELINE.md).
- At wrap-up, update the relevant ledger row with the verified checkpoint and one next action. Keep the branch and revision, material local changes, and verification status accurate. <!-- user-specified -->

## Handoffs

- Use Paper Plane by default for Motchi-routed handoffs and replies. Target the exact project, chat, and run. Preserve receipts and `reply_to`. If the route is unavailable, leave the plane unsent and identify the chat that needs to check in. Never substitute a chat or agent, use screen reading or UI pasting as a fallback, or replay an uncertain send. Read [Paper Plane routes](docs/PAPER_PLANE_ROUTES.md) before sending or testing a handoff.
- Use the `$babeltele` skill to compress long agent handoffs and checkpoint summaries. Preserve the goal, exact checkout and revision or diff fingerprint, confirmed facts, evidence, constraints, and one next action. Keep the ledger readable. <!-- user-specified -->

## Product and maintenance

- Treat `ROADMAP.md` as the agreed future-work checklist. Preserve stable task IDs and acceptance criteria. Work on the scope the user requests; do not start every roadmap item automatically.
- Keep roadmap checkboxes and this repository's `.progress-pet.json` in sync. Mark complete only after implementation and appropriate verification, with evidence. Saving a plan does not complete its tasks.
- Follow the unified Simple Mode ("Dynamic Island Neutral Matte") design system in [DESIGN_SYSTEM.md](docs/ui-design/DESIGN_SYSTEM.md) and locked UI modules in `docs/ui-design/UI_LOCK.md` (files marked `// LOCKED-UI:`). All new and updated Motchi Hub UI must consume `motchi-tokens.css` (pure neutral black/off-white surfaces, System Blue `#0a84ff`/`#007aff` accent, Apple neutral inks, `0.075`/`0.106` hairlines, `cubic-bezier(0.2, 0.8, 0.2, 1)` motion — no blue-slate backgrounds, no purple defaults, no ad-hoc hex chrome outside `motchi-tokens.css`). Never create new standalone HTML UI prototypes—always preview and verify UI changes in the real React app via `python3 plugins/progress-pet/hud-companion/dev_preview.py` (`~/.cache/motchi-dev-upstream`, `--symlink-overlay`, `http://127.0.0.1:1420/?preview=1`), place new UI in isolated `upstream-overlay/ui-modules/`, keep Settings single-sourced in `Motchi.tsx`, enforce strict per-project isolation for Map/`CodeGraph3D`/Decisions, and verify with `node docs/ui-design/ui_contract_lock.mjs http://127.0.0.1:1420/?preview=1`.
- Product entry points are `motchi-companion/` (agent-only skill), `smart-digital-calendar/` (single-agent device target), and `motchi-hub/` (multi-agent desktop). Keep their packages and readiness claims separate. Existing shared native/plugin/HUD source lives in `plugins/progress-pet`; the Android client and calendar build entry point live in `smart-digital-calendar`. The shared Mac engine remains in the plugin. Preserve routing and approval limitations. Never write trust records or create synthetic approval buttons for unsupported requests.
- Single-slot side stage: `MotchiPillBubble` is the sole owner of all approvals, questions, plans, and agent messages; upstream `HUDScene` shows token/quota usage only and must never pop alerts or open concurrently with `MotchiPillBubble`.
- Host snapshot reading: `native_request("snapshot")` returns `{"accepted": true}`; always read live approvals/events via `invoke("cached_snapshot")` + `listen("hud:snapshot")`.
- Update `docs/MEMORY.md` with real user decisions and verified changes; separate current facts from proposals. This file is project memory, not a claim of application memory functionality.
- Do not commit private runtime state, chat transcripts, machine paths, credentials, caches, or built apps. Use isolated temporary projects for tests.
- The old generated `outputs` directories in the parent workspace are historical packaging; this repository is the source for new work.

Maintain this file and its compact Codex counterpart `AGENTS.override.md` together with `$agents-md-creator`.
