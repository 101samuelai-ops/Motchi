# Motchi Hub — UI vs Backend Gap Checklist

Recorded 2026-12-25 from live `0.23.26` (`motchi/orca-backend-phase-0`) audit. Items whose UI had no working backend were stripped from the desktop UI until their backend is built and verified.

## Fixed in this pass
- [x] **Runtime Skill Delivery (Composer skill chips & attach button)** — Implemented `resolve_skills()` + `format_skills_prompt()` in `github_skills.py`, injected bounded `SKILL.md` instructions into `chat_workbench.py` (`enquire`) and `workbench.py` (`coordinate_task` / `route_task`), rebuilt frozen `motchi-workbench` + `Motchi HUD`, and restored the composer `Attach Skill` picker without the unavailable warning.
- [x] **Unified Skills Library (removed duplicate Packages UI)** — Removed the duplicate `Packages` filter tab and permanently disabled `Attach Package (.pkg)` button from `WorkbenchGalleries.tsx`, keeping one unified Skills library.
- [x] **MRT Agent Map RPC allowlist (`orch_map_snapshot`, `orch_gate_resolve`, `orch_dispatch_reconcile`)** — Added all 3 actions to `motchi_workbench.rs` so the Map tab talks to its Python backend instead of returning `"Unsupported workbench action"`.
- [x] **Right-rail fake `+ Add` button & hardcoded `fallbackDesktopAgents`** — Removed hardcoded unverified fallback agent cards; right rail now lists only real discovered/reachable agents, and `+ Add` only appears in Project Group Chats where it calls `project_groups` (`op: "create"`) to add the agent to the active group.
- [x] **UI-to-Rust-to-Python RPC contract test** — Added `plugins/progress-pet/hud-companion/tests/test_workbench_rpc_contract.py` asserting every frontend `call()` action is allowed by `motchi_workbench.rs` and handled by `workbench.py`.

- [x] **Hermes Local & Desktop (`local_hermes`), Claude Code CLI, and Codex CLI self-healing routing** — Added `codex_cli_executable()`, `local_hermes.ensure_mcp_project()` (auto-syncing `~/.hermes/config.yaml` on project registration), `local_hermes.run_oneshot()` (sharing Hermes Desktop `state.db` with automatic fresh retry), and `_run_local_cli_fallback()` in `chat_coordination.py` so Hermes, Claude Code, and Codex always fall back to local CLI when no live Paper Plane mailbox or native session is open. Verified live installed `motchi-workbench` reports `reachable=True` and `blocker=None` for all three, plus `hermesGateway.readyForPickup=True`.

## Backend gaps still open (for future execution)
- [ ] **Group Chat multi-agent room backend (`group:project:<pid>:<teamId>`)** — `_project_groups()` only stores `{id, name, agents}` JSON; group messages still route through 1:1 `enquire` with no shared room bus, member fan-out, or agent-to-agent room delivery.
- [ ] **Remaining 23 agents in `agent_wake.py` `CAPABILITY_MATRIX`** — `cursor`, `claude-desktop`, `copilot`, `kimi-desktop`, `opencode`, `pi`, `cline`, `devin`, `goose`, `grok`, `qwen`, `openclaw`, etc. are `wake=False` (`unavailable_needs_adapter` or `unverified_observer_only`); only `antigravity` is `live_verified_macos`.
- [ ] **Pi idle observer adapter** — `agent-connection-state.ts` notes backend lacks an idle Pi observer adapter.
