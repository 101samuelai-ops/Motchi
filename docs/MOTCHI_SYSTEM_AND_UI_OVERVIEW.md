# Motchi Hub — Backend & Frontend System Overview (`v0.23.26`)

> **Branch:** `motchi/orca-backend-phase-0` (rebased cleanly on top of `v0.23.25` / `f0f2e07`)  
> **Installed App:** `~/Applications/Motchi Hub.app` (`v0.23.26`)

---

## 1. Backend Architecture (Phases 0–8 + Workbench RPC Bridge)

All new orchestration code lives in `plugins/progress-pet/skills/completion-pet/scripts/motchi_orchestration/` and shares the existing SQLite database (`projects.sqlite3`) and `paper_planes` transaction boundary without duplicating plane bodies.

| Phase | Module | What it does & covers | Verified by |
| :--- | :--- | :--- | :--- |
| **Phase 0** | `contracts.py`, `state_machine.py`, `babeltele_envelope.py`, `benchmark.py` | 14 typed schemas + `CorrelationIds`; full lifecycle transitions (`pending → ready → dispatched → claimed → working → reported → verifying → completed` plus `blocked`/`failed`/`cancelled`/`uncertain`); stale-dispatch & revision-bound verification guards; first-resolution-wins Decision Gates; BabelTele protected-literal SHA-256 manifest with fail-closed integrity checks & canonical fallback; 8-stage p50/p95 latency benchmark fixture. | `test_orchestration_phase0.py` (11/11) |
| **Phase 1** | `store.py` | Transactional SQLite foundation (`OrchestrationStore`) extending `projects.sqlite3` with 18 `orch_*` tables + 15 indexes; restart-safe migrations; idempotency/uniqueness constraints for operation IDs, dispatches, receipts, completions, and gates; cursor-based bounded reads (default 10/20, hard cap 50). | `test_orchestration_phase1.py` (5/5) |
| **Phase 2** | `worktrees.py` | Hybrid Git worktree manager: `reuse_checkout` / `git_worktree` / `pinned_checkpoint`; base-ref fallback; in-flight deduplication; per-repo concurrency caps; restart quarantine; active/uncertain delete protection. | `test_orchestration_phase2.py` (3/3) |
| **Phase 3** | `process_host.py` | Shared process/session host: POSIX process-group tree-kill; bounded output + artifact logs; secret redaction; warm-session fallback; `failed` vs `uncertain` restart classification. | `test_orchestration_phase3.py` (2/2) |
| **Phase 4** | `mcp_tools.py` | Permissioned MCP tool surface: 12 read-only + 16 mutating tools, role guards (`user`, `coordinator`, `worker`, `verifier`), idempotent operation receipts. | `test_orchestration_phase4.py` (2/2) |
| **Phase 5** | `runner.py` | End-to-end sequential orchestration slice: Run → Task → Dispatch → Paper Plane → Worktree → Verifier + `consumer_generation` rebind on restart. | `test_orchestration_phase5.py` (2/2) |
| **Phase 6** | `fanout.py` | Role-based BabelTele fan-out: isolated candidate worktrees, token budget guard, evidence-gated winner selection, automatic loser cancellation post-verify. | `test_orchestration_phase6.py` (2/2) |
| **Phase 7** | `bots.py` | Bot backend: `SOUL.md`, versioned `MEMORY.md`, HMAC-SHA256 webhook triggers, replay/cooldown/budget guards, durable escalation queue. | `test_orchestration_phase7.py` (2/2) |
| **Phase 8** | `qualification.py` | Fixture qualification matrix report across providers, modes, and failure recovery scenarios. | `test_orchestration_phase8.py` (1/1) |
| **RPC Bridge** | `workbench.py` + `build_workbench.py` | Exposes `orch_map_snapshot`, `orch_gate_resolve`, `orch_dispatch_reconcile`, and `orch_budget_preview` to the desktop UI; bundled inside the frozen `motchi-workbench` runtime. | `test_orchestration_workbench_rpc.py` (1/1) |

**Total Backend Verification:** 31/31 tests passing (`python3.12 -m unittest discover -s plugins/progress-pet/hud-companion/tests -p 'test_orchestration_*.py'`).

---

## 2. Frontend Interface (`v0.23.25` Preserved + New Option C MRT Map)

### A. Preserved `v0.23.25` Motchi Hub Surfaces (100% Intact)
- **Icons & Branding:** Glowing Motchi Hub app icon (`icons/icon.icns` / `motchi-hub-icon.png`), Notch & Simple mode HUD marks, 0% context ring.
- **Updates Screen:** Real GitHub Releases auto-updater (`motchi_updater.rs`, `UpdatesPane.tsx` pointing to `101samuelai-ops/motchi-hub`, Infinity-to-Motchi light-trail update animation).
- **Hub Interface:** GitHub Login Gate (`MotchiLoginGate.tsx`), 2-tab Friends Mailbox + dropdown/orb/pullout, isolated Project Group Chats + 2-way Group/Orchestra sync, remade Plugins pane (`AgentPluginsPane.tsx`), collapsible Agents list, header speaker toggle, folder context menus, Execution Authority modes, and directional Paper Plane flight animations.

### B. New Right-Rail Live MRT Agent Map (`SimpleBotIcon.tsx`, `MrtAgentMap.tsx`)
Accessible from the right-hand rail in Workbench (`Map | Agents` toggle + `Expand ↔` button):
- **Simplified Layered Circular Team Nodes (Zero Dashed Polygons):** Lead Simple-mode agent in front, up to 2 faded half-circle teammates peeking behind (fanning out on hover), compact `+N` badge for 4+ agents, and `Team · duration` pill beneath.
- **Circle Ring State Colors:** Solid green (`#22C55E`) = Approve, solid red (`#EF4444`) = Disapprove/Struck, gentle brand-color pulse = Working/Verifying, muted slate (`#475569`) = Idle/Waiting/Sleep.
- **Smooth S-Curves & Connecting Dots:** Zero flat horizontal lines; hollow fork dots (`○`) where branches split out, solid merge dots (`●`) where branches merge back in; crisp open-V arrows gliding at 30 fps while proceeding (0 fps when hidden) and locking stationary when done.
- **Option C Multi-Team Group Chat Mode:** Top Team Pill bar with token budget readout (`actual/est`); Wide Rail Focus Lens (25% dim keeping clickable cross-team Paper Plane bridges visible); Compact Rail Auto-Isolate; `@team` composer auto-focus.

### C. UI Visual Previews
- **Interactive Prototype:** [mrt-map-prototype.html](ui-design/mrt-map-prototype.html)
- **Design Spec:** [MRT_MAP_DESIGN_SPEC.md](ui-design/MRT_MAP_DESIGN_SPEC.md)
- **Rendered Preview Artifact (with embedded Wide & Compact screenshots):** See `motchi-system-overview.md` / `mrt-map-preview.md` in the Antigravity artifact pane.

---

## 3. How We Will Prevent Branch-Base Rollbacks From Happening Again

What went wrong: Phase 0 started from the `codex/device-connection` checkout (`4a6eec2`, Hub UI `v0.23.2`), while the installed Mac app was `v0.23.25` (`f0f2e07`). Rebuilding from that branch rolled the Hub shell back 23 versions.

Three hard technical guardrails are now enforced:

1. **Automated Version-Floor Guard in `build_upstream.py` (`check_version_floor`):**
   - Before compiling, `build_upstream.py` reads `CFBundleShortVersionString` from `~/Applications/Motchi Hub.app/Contents/Info.plist` and compares it against `plugins/progress-pet/plugin.json`.
   - If `build_version < installed_version`, the build **aborts immediately** with an error instead of producing a downgraded `.app`.
2. **Post-Prepare Feature-Presence Preflight:**
   - Every desktop build verifies that key `v0.23.25+` files (`MotchiLoginGate.tsx`, `motchi-hub-icon.png`, `icons/icon.icns`, `UpdatesPane.tsx` containing the `motchi-hub` release channel) AND new MRT files (`MrtAgentMap.tsx`, `SimpleBotIcon.tsx`) exist in the staged `prepared/` workspace before `pnpm build` / `cargo build`.
3. **Branch-Base Ancestry Check Before Desktop Builds:**
   - Before starting any desktop build, verify `git branch -a --sort=-committerdate` and confirm the latest shipped `v0.23.x` commit (`f0f2e07`) is an ancestor of `HEAD`.
