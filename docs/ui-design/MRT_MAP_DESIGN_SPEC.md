# Motchi Hub — Right-Rail Live MRT Agent Map Design Spec (v2)

> **Status:** Design-first prototype v2 approved via `/grill-me`; ready for review before Orchestra team implementation.
> **Interactive prototype:** [mrt-map-prototype.html](mrt-map-prototype.html)
> **Scope:** Design & Orchestra handoff spec only. No app source files (`WorkbenchRightRail.tsx`, `workbench.css`, `motchi_workbench.rs`) have been modified yet.

## 1. Locked Design Decisions

| Dimension | Decision |
| --- | --- |
| **Placement & entry** | Tabbed inside `WorkbenchRightRail` (**`Map` \| `Agents`**), opened/synced when clicking any project in the left sidebar. Includes an **Expand ↔** width toggle (`420px` ↔ `580px`) when parallel branches widen. |
| **Real agent icons & team shapes** | Every node renders Motchi's existing real agent icons from `plugins/progress-pet/hud-companion/hud-agent-artwork.js` (plus Motchi's icon). Multi-agent team nodes combine icons into a geometric shape linked to the number of agents: **1 = circle**, **2 = capsule/twin-circle**, **3 = triangle**, **4 = rounded square (2×2)**, **5+ = pentagon/ring**. |
| **Strict agent brand colors** | Tracks, arrowheads, and node frames use **strictly each agent's own brand color** — no unrelated status colors anywhere on the map: Claude `#D97757`, Codex/ChatGPT `#10A37F`, Antigravity/Gemini `#4285F4`, OpenCode `#94A3B8`, Qwen `#615CED`, DeepSeek `#4D6BFE`, Motchi `#E2E8F0`. States are expressed via **line geometry & monochrome badges** (`✓`, `●`, `◎`, `⏸`, `?`, `×`). |
| **Directional MRT arrows** | Every MRT path segment carries directional chevrons/arrowheads pointing in the direction of flow: **downward** on the main spine, **outward** on side branches, and **inward** when merging back into the Verifier — colored to match the moving agent's brand color. |
| **Live agent icons** | State-driven live motion directly on the icons & tracks: **working** = rotating brand-color ring + subtle breathing icon + flowing dash pulse along the incoming track; **verifying** = rotating dashed scan ring; **blocked / uncertain** = gentle breathing halo; **completed** = calm still icon; **struck-off** = desaturated grayscale & still. All animations respect `prefers-reduced-motion: reduce`. |
| **Struck-off / unused ideas** | Dimmed dashed spur tracks ending in a dead-end bar (`┴`) with strikethrough title + short reason tag (`Not chosen`, `Failed check`), plus a top **`Hide struck-off`** filter toggle. |
| **Station interaction & controls** | Clicking a station expands an **inline drawer** (worktree mode/path/revision, Paper Plane receipt ID, **Canonical ↔ BabelTele** toggle, **Jump to turn ↗** chat highlight) with inline **Decision Gate** pills (first-resolution-wins + `answer_conflict`), explicit **Reconcile from original receipt** for `uncertain` dispatches (blind retry disabled), and **BudgetPolicy** approval before launching parallel worktrees. |

## 2. Backend Wiring Map (Phases 0–8 → UI)

| UI Element | Backend Source (`motchi_orchestration`) | MCP Tool / Store Call |
| --- | --- | --- |
| Project Run selector | `orch_runs` (bounded default 10 + cursor) | `run_list`, `run_show` |
| MRT stations, teams & arrows | `orch_tasks`, `orch_task_dependencies`, `orch_dispatches`, `orch_events` | `task_list`, `event_read` |
| Worktree badge & path | `orch_worktree_leases` | `worktree_show`, `worktree_release` |
| Verification badge & checks | `orch_verification_evidence` | `verification_show` |
| Receipt & BabelTele toggle | `orch_receipts`, `paper_planes`, `babeltele_envelope` | `receipt_show`, `message_inbox` |
| Decision Gate pills | `orch_gates` (first-resolution-wins) | `gate_list`, `gate_resolve` |
| Uncertain Reconcile button | `orch_dispatches` (`status='uncertain'`) | `dispatch_reconcile` |
| Fan-out Budget approval | `orch_budget_policies` | `budget_preview` + `dispatch_create` |

## 3. Orchestra Team Implementation Breakdown (When Approved)

1. **Backend Bridge (`motchi_workbench.rs` + `workbench.py`):** Expose read-only `orch_map_snapshot(project_id, run_id)` and mutating RPCs (`gate_resolve`, `dispatch_reconcile`, `budget_approve_fanout`, `worktree_release`) backed by `OrchestrationMCPTools`.
2. **Frontend Developer (`WorkbenchRightRail.tsx` + new `MrtAgentMap.tsx` + `workbench.css`):** Wire `window.MOTCHI_AGENT_ARTWORK` + brand-color palette, geometric team node renderer (1○ / 2⬭ / 3△ / 4□ / 5⬠), live state animations, directional SVG arrows, inline station drawers, and `Jump to turn`.
3. **Reviewer:** Verify zero unrelated colors on tracks/nodes, no blind retry on `uncertain` dispatches, verifier-only completion authority, and `prefers-reduced-motion` compliance.
4. **Verifier:** Run `pnpm run typecheck`, `pnpm run build`, and a headless Playwright spec covering project switch, team shapes 1–5, expand/compact width, `Hide struck-off`, inline Gate `answer_conflict`, `Uncertain` reconcile, and `Jump to turn`.
