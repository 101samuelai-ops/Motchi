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

- UI workflow (`docs/ui-design/DESIGN_SYSTEM.md` + `docs/ui-design/UI_LOCK.md`): follow Simple Mode Neutral Matte tokens in `motchi-tokens.css` (neutral black/off-white surfaces, System Blue `#0a84ff`/`#007aff`, `0.075`/`0.106` hairlines, `[0.2, 0.8, 0.2, 1]` motion; no blue-slate backgrounds, no purple defaults, no ad-hoc hexes outside `motchi-tokens.css`); never create standalone HTML prototypes; preview real React UI via `python3 plugins/progress-pet/hud-companion/dev_preview.py` (`~/.cache/motchi-dev-upstream`, `--symlink-overlay`, `?preview=1`), add isolated `ui-modules/`, keep Settings single-sourced in `Motchi.tsx`, enforce strict per-project isolation for Map/`CodeGraph3D`/Decisions, and pass `node docs/ui-design/ui_contract_lock.mjs http://127.0.0.1:1420/?preview=1`.
- Single-slot side stage: `MotchiPillBubble` owns all approvals, questions, plans, and messages; `HUDScene` shows token/quota usage only and never pops alerts or opens concurrently with `MotchiPillBubble`.
- Host snapshot reading: `native_request("snapshot")` returns `{"accepted": true}`; always read live approvals/events via `invoke("cached_snapshot")` + `listen("hud:snapshot")`.

Edit the instruction pair with `$agents-md-creator` to keep both files synchronized.
