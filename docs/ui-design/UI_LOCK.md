# Motchi Hub — Locked UI Contracts (`LOCKED-UI`)

> **Rule for all AI agents (Claude, Codex, Hermes, Antigravity):**
> Every UI module listed below is **LOCKED**. Do **not** alter its layout, colors, animations, or interactions unless the user explicitly names that module to change.
> When adding or updating UI features:
> 1. **Never create standalone HTML prototypes** (old `.html` files in `docs/ui-design/` are read-only archive). Always preview and test changes in the **real React app** via `python3 plugins/progress-pet/hud-companion/dev_preview.py` (`~/.cache/motchi-dev-upstream`, symlinked Vite HMR at `http://127.0.0.1:1420/?preview=1`).
> 2. **Consume `motchi-tokens.css`** (3-layer primitive -> semantic -> component tokens) and place new UI in isolated modules under `upstream-overlay/ui-modules/` — **add on, never rewrite locked modules**.
> 3. **Single source of truth for Settings** (`Motchi.tsx`) and **strict per-project isolation** for `MrtAgentMap`, `CodeGraph3D`, and `DecisionLedgerPanel` (never link or leak across projects).
> 4. After any UI change, run `node docs/ui-design/ui_contract_lock.mjs http://127.0.0.1:1420/?preview=1` and confirm 100% PASS.

| Module ID | Target Isolated File | Locked Invariants |
| :--- | :--- | :--- |
| `brand-shell` | `WorkbenchShell.tsx` | macOS Vibrancy chrome (`blur(20px) saturate(1.8)`) over opaque warm-graphite canvas (`#0e1015`), top-left Motchi Hub desktop icon (`icons/icon.png`), collapsible Left & Right sidebars, bottom-left `Settings` button. |
| `simple-bot-icon` | `SimpleBotIcon.tsx` | Real provider marks from `hud-agent-artwork.js` (`darkInk` inversion for Codex & Hermes), unified `data-agent-state` 6-state outlines (`approved` green `#34d399`, `failed` red `#fb7185`, `verifying` cyan `#38bdf8` rotating dashed, `waiting` amber `#fbbf24`, `speaking` brand glow, `idle` hairline) + canonical Simple Mode animations (`rest-breathe`, `pet-think`, `pet-talk`, `pet-listen`, `gemini-agy-spin`). |
| `context-ring` | `ContextRing.tsx` | Centered `%` number inside both header (`30px`) and left-sidebar (`24px`) rings; hovering sidebar ring morphs to `⋯` trigger for the right-click context menu; clicking header ring shows bottleneck agent breakdown + delta compression savings + `/compact`. |
| `chat-context-menu` | `ChatContextMenu.tsx` | Native macOS vibrancy right-click / `⋯` menu: `Rename` (inline `<input>`), `Pin`, `Mark Unread`, `Copy >` (`chat_export`), `Fork >` (`chat_branch` full/compact/project), `Split >` (Right/Left pane), `Archive`, `Delete`. |
| `folder-approvals` | `FolderApprovals.tsx` | `+ Add` project folder button; animated open/closed folder SVG + smooth CSS grid spring accordion showing **only** pending approvals grouped by individual agent (teams stay in top Window Tabs). |
| `general-agent-pills` | `GeneralChatBar.tsx` | `General chat` surfaces top agent pills (`All \| Claude \| Codex \| Hermes \| Antigravity`); `+ New chat` directs strictly to **Motchi** unless another agent is `@mentioned`. |
| `seamless-composer` | `SeamlessComposer.tsx` | No agent pill bar above textarea, no `@` or `/` text buttons; single compact `+` button (Attach + Skills); typing `@` or `/` opens the same unified vibrancy palette with live fuzzy filtering + keyboard navigation; blue `.action-inline` for `/actions` and brand-tinted `.agent-inline` for `@agents`. |
| `mrt-agent-map` | `MrtAgentMap.tsx` | Option C Multi-Team Pill Bar (lens dimming + token budget), dead-straight vertical spine (`L`) with smooth curved horizontal elbows (`Q`), hover team fan-out showing all members, unified Simple Mode state animations, `Hide struck-off`, `Expand ↔`, and inline station drawer (`BabelTele ↔ Canonical`, Gate resolve, Uncertain reconcile, Jump to turn). |
| `code-graph-3d` | `CodeGraph3D.tsx` | Background-synced (transparent) interactive 3D Canvas Neural Network (`code_graph.py` SQLite indexer), drag-to-orbit, synaptic signal pulses, click-to-focus 1-hop neighborhood + compact shared agent brief. |
