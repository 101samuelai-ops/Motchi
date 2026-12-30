# Motchi development context

Shared agent entry folder = repository root. Motchi Hub coordinates connected AI agents.

- Start/resume => open checkout, read `docs/CHECKPOINTS.md`. Before resume => `git rev-parse --show-toplevel`, `git rev-parse --short HEAD`, `git status --short --branch`. Report checkout, confirmed checkpoint, one next action, and access/state gaps. <!-- user-specified -->
- Before product changes => read `docs/MEMORY.md`, `ROADMAP.md`, `docs/BASELINE.md`.
- Wrap-up => update ledger row: verified checkpoint, one next action, accurate branch/revision, material local changes, verification status. <!-- user-specified -->
- Before sending/testing handoffs => read `docs/PAPER_PLANE_ROUTES.md`. Motchi-routed handoffs/replies default to Paper Plane for exact project/chat/run. Keep receipts + `reply_to`. Route unavailable => leave unsent, name chat needing check-in. Never substitute chat/agent, fall back to screen reading/UI pasting, or replay uncertain sends.
- Long agent handoffs/checkpoint summaries => use `$babeltele`. Preserve goal, exact checkout + revision or diff fingerprint, confirmed facts, evidence, constraints, one next action. Ledger stays readable. <!-- user-specified -->
- `ROADMAP.md` = agreed future work. Preserve stable task IDs + acceptance criteria. Work only within user scope. Sync checkboxes with `.progress-pet.json`; mark complete only after implementation + appropriate evidence-backed verification. Plans alone complete nothing.
- Product roots: `motchi-companion/` agent-only skill; `smart-digital-calendar/` single-agent device, Android client/calendar build; `motchi-hub/` multi-agent desktop. Separate packages/readiness. Shared native/plugin/HUD + Mac engine in `plugins/progress-pet`. Preserve routing/approval limits. Never write trust records or create synthetic approval buttons for unsupported requests.
- `docs/MEMORY.md` records real user decisions/verified changes. Separate facts from proposals. Project documentation makes no application memory claim.
- Use isolated temp projects for tests. Never commit private runtime state, transcripts, machine paths, credentials, caches, or built apps. Parent workspace's generated `outputs` are historical packaging. Use this repo for new work.

- UI workflow (`docs/ui-design/UI_LOCK.md`): never create new standalone HTML prototypes; preview real React UI via `python3 plugins/progress-pet/hud-companion/dev_preview.py` (`~/.cache/motchi-dev-upstream`, `--symlink-overlay`, `?preview=1`), consume `motchi-tokens.css`, add isolated `ui-modules/`, keep Settings single-sourced in `Motchi.tsx`, enforce strict per-project isolation for Map/`CodeGraph3D`/Decisions, and pass `node docs/ui-design/ui_contract_lock.mjs http://127.0.0.1:1420/?preview=1`.

Edit the instruction pair with `$agents-md-creator` to keep both files synchronized.
