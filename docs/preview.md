# Motchi Hub Front-Desk UI Rebuild — `preview.md`

> **Status:** Draft for review before any frontend code changes.
> **Base branch:** `motchi/hub-rust-v2` (`f08e416`, 100% Rust in-process `motchi-core` v0.24.0)
> **Uncommitted deletions on `motchi/orca-backend-phase-0`:** Committed cleanly at `fa492e0` (96 deleted files, working tree clean).

---

## 1. Visual Parity Guarantee ("Front Desk Stays Identical")

Every visual invariant from [UI_LOCK.md](ui-design/UI_LOCK.md) and `motchi-chat-redesign-v3.html` is **preserved 100%** during the rebuild. We are refactoring the **233 KB `Workbench.tsx` monolith** into clean, isolated, fast-rendering TypeScript/React modules backed by `motchi-core` (Rust in-process) — **not** changing the look, layout, colors, or animations you approved.

```mermaid
flowchart LR
  subgraph LeftRail["Left Sidebar (Vibrancy · 160–420px draggable)"]
    Brand["Motchi Hub Icon + New Chat"]
    Folders["Project Folders + FolderApprovals accordion"]
    Recent["Recent Chats + ContextRing (hover -> ⋯)"]
    Settings["Bottom-left Settings"]
  end

  subgraph Center["Front Desk Canvas (#0e1015 warm-graphite)"]
    Header["GeneralChatBar (All | Claude | Codex | Hermes | Antigravity) + Header ContextRing (30px)"]
    Transcript["Chat Transcript + SimpleBotIcon (6-state outlines + Simple Mode animations) + AnswerRunCard"]
    Composer["SeamlessComposer (+ button only, live @ / palette, blue /actions, tinted @agents)"]
  end

  subgraph RightRail["Right Rail (Collapsible · 200–640px draggable)"]
    MRT["MrtAgentMap (Option C pills, straight spine, curved elbows, hover fan-out, station drawer)"]
    Graph["CodeGraph3D (Transparent neural canvas, 1-hop focus)"]
    Agents["Assigned Agents & Group Room Decision Ledger"]
  end

  LeftRail --> Center
  Center --> RightRail
```

---

## 2. Locked Front-Desk Modules (`UI_LOCK.md` Parity Map)

| Module ID | Target Isolated Module (`upstream-overlay/ui-modules/`) | Current State | Locked Invariants Preserved |
| :--- | :--- | :--- | :--- |
| `brand-shell` | `WorkbenchShell.tsx` | Inline inside `Workbench.tsx` (233 KB) | macOS vibrancy (`blur(20px) saturate(1.8)`) over `#0e1015`, top-left `icons/icon.png`, draggable/collapsible Left & Right sidebars, bottom-left `Settings`. |
| `simple-bot-icon` | `SimpleBotIcon.tsx` | Already isolated (22 KB) | Real provider marks (`darkInk` inversion for Codex/Hermes), 6-state outlines (`approved`, `failed`, `verifying`, `waiting`, `speaking`, `idle`), Simple Mode animations. |
| `context-ring` | `ContextRing.tsx` | Inside `WorkbenchNavigation.tsx` | Centered `%` inside header (`30px`) & sidebar (`24px`) rings; hover sidebar ring morphs to `⋯`; click header ring opens bottleneck + delta token savings + `/compact`. |
| `chat-context-menu` | `ChatContextMenu.tsx` | Inline in `WorkbenchNavigation.tsx` | Native vibrancy menu: inline `Rename`, `Pin`, `Mark Unread`, `Copy >`, `Fork >`, `Split >`, `Archive`, `Delete`. |
| `folder-approvals` | `FolderApprovals.tsx` | Inline in `WorkbenchNavigation.tsx` | `+ Add` project folder, animated open/closed folder SVG, spring accordion showing **only** pending approvals grouped by agent. |
| `general-agent-pills` | `GeneralChatBar.tsx` | Inline in `Workbench.tsx` | `General chat` top pills (`All \| Claude \| Codex \| Hermes \| Antigravity`); `+ New chat` routes strictly to **Motchi** unless `@mentioned`. |
| `seamless-composer` | `SeamlessComposer.tsx` | Inline in `Workbench.tsx` | Single `+` button (Attach + Skills), no agent pill bar or `@`/`/` text buttons, live `@`/`/` vibrancy palette with fuzzy search, blue `.action-inline` & tinted `.agent-inline`. |
| `mrt-agent-map` | `MrtAgentMap.tsx` | Already isolated (25 KB) | Option C Multi-Team Pill Bar, dead-straight vertical spine (`L`) + curved elbows (`Q`), hover fan-out, `Hide struck-off`, `Expand ↔`, inline station drawer. |
| `code-graph-3d` | `CodeGraph3D.tsx` | Prototype only (`motchi-chat-redesign-v3.html`) | Background-synced transparent 3D Canvas neural graph, drag-to-orbit, 1-hop focus + compact shared agent brief. |

---

## 3. What Changes Under the Hood (Why Rebuild Now)

1. **Break up the 233 KB `Workbench.tsx` monolith** into the 9 clean modules under `upstream-overlay/ui-modules/` with zero duplicate CSS (`workbench.css` 70 KB + `antigravity-chat.css` 41 KB consolidated cleanly).
2. **Direct typed `motchi-rpc.ts` hooks** talking to our 100% Rust in-process `motchi-core` (zero polling churn, instant event-driven updates via `motchi:refresh` and `motchi:enquiry`).
3. **Live Token-Savings & Decision Ledger UI** wired directly into the Header `ContextRing` popover and Right Rail (`BabelTele` saved-tokens pill + struck-off/final Decision Ledger from Rust `group_room`).
4. **Verification Gate:** Every locked interaction verified by `pnpm run typecheck`, `pnpm run build`, and `node docs/ui-design/ui_contract_lock.mjs` before packaging.

---

## 4. Locked Design Decisions (`/grill-me` Confirmed)

1. **Visual Baseline:** Match `docs/ui-design/motchi-chat-redesign-v3.html` + `docs/ui-design/UI_LOCK.md` pixel-for-pixel as the canonical front-desk look.
2. **Right Rail & Strict Per-Project Isolation:** Scope `MrtAgentMap`, `CodeGraph3D`, and `DecisionLedger` strictly to **Project Group Chats & Orchestra**, and enforce strict per-project isolation in both UI and Rust `motchi-core` (`code_graph_snapshot`, `orch_map_snapshot`, `group_room_snapshot` never link or leak data across projects). General Chat shows compact Assigned Agents only.
3. **Floating Bubble (`MotchiBubbleWindow`):** Compact single-column shell reusing `SeamlessComposer` + transcript + `GeneralChatBar` (no sidebars, one-click Expand to Hub).
4. **Settings & Rollout:** Keep all previously designed Settings pages (`Brain`, `Husky`, `Notifications`, `Privacy`, `Device Connection`, plus `General`/`Display`/`Agents`/`Updates`), build modular `ui-modules/`, verify `ui_contract_lock.mjs` + `typecheck` + `build`, install signed `Motchi Hub.app v0.24.1`, and push to GitHub.
