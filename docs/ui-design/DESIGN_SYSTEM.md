# Motchi Hub Design System — Simple Mode ("Dynamic Island Neutral Matte")

This document is the single design rulebook for **all** Motchi Hub surfaces: Simple Mode HUD, Notch HUD, Husky Pill Bubble, Desktop Workbench, Settings, and every module under `upstream-overlay/ui-modules/`.

**Single source of truth for CSS tokens:** `plugins/progress-pet/hud-companion/upstream-overlay/motchi-tokens.css` (mirrored from upstream `packages/hud/src/tokens.ts`, `hud-metrics.ts`, and `useHUDLayout.ts`).

---

## 1. Color Palette (Zero Blue-Slate Cast, Zero Purple Defaults)

### Surfaces
| Token | Dark Mode | Light Mode | Usage |
| :--- | :--- | :--- | :--- |
| HUD / Pill ground | `#000000` (`rgba(0,0,0, α)`) | `#f5f5f7` (`rgba(245,245,247, α)`) | Simple dock, Husky button, auto-peek pill, expanding `MotchiPillBubble` |
| `--motchi-bg-canvas` | `#0a0a0c` | `#f5f5f7` | App window background |
| `--motchi-bg-surface` / sidebar | `#141416` | `#ffffff` | Sidebars, cards, Settings groups |
| `--motchi-bg-elevated` / hover | `#1c1c1e` | `#e8e8ed` | Hover rows, composers, modals |
| `--motchi-bg-card-active` | `#262629` | `#dcdce2` | Selected rows, active pills |

### Hairlines & Shadow
| Token | Dark Mode | Light Mode |
| :--- | :--- | :--- |
| `--motchi-border-subtle` | `rgba(255, 255, 255, 0.075)` | `rgba(0, 0, 0, 0.106)` |
| `--motchi-border-default` | `rgba(255, 255, 255, 0.10)` | `rgba(0, 0, 0, 0.08)` |
| `--motchi-border-strong` | `rgba(255, 255, 255, 0.18)` | `rgba(0, 0, 0, 0.16)` |
| `--motchi-shadow-ambient` | `0 9px 30px rgba(0, 0, 0, 0.133)` | `0 9px 30px rgba(0, 0, 0, 0.133)` |

### Typography & Neutral Inks
- **UI Font:** `-apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", system-ui, sans-serif`
- **Mono Font:** `"SF Mono", ui-monospace, Menlo, monospace`
- **Dark inks:** `#f5f5f7` (primary) · `#98989d` (secondary) · `#6e6e73` (muted)
- **Light inks:** `#1c1c1e` (primary) · `#6e6e73` (secondary) · `#8e8e93` (muted)

### Semantic Accents
| Role | Dark | Light | Notes |
| :--- | :--- | :--- | :--- |
| Primary / System Blue | `#0a84ff` | `#007aff` | Links, Send button, focus rings, active controls |
| Allow / OK | `#3ddc84` | `#1f9d4c` | Use `#000000` text on filled `#3ddc84` Allow buttons |
| Warning / Head `!` | `#ffd23f` | `#c08000` | Husky top-left approval `!` sign and warnings |
| Approval / Waiting | `#e9a16d` | `#a8521c` | Approval badge, section header, waiting dot |
| Critical / Deny | `#ff453a` | `#ff3b30` | Deny button text, tinted `0.14` fill / `0.30` edge |
| Message / Turn | `#82aaff` | `#2f62d0` | Unread message badge, turn indicators |
| Calm / Done | `#6cd8ac` | `#0f7b57` | Quiet status and completed actions |

> Provider brand colors (`claude`, `codex`, `antigravity`, `gemini`, `hermes`) are reserved strictly for agent identity marks and active agent pills — never as window chrome or generic accents.

---

## 2. Geometry & Radii

- **Floating HUD / Husky / `MotchiPillBubble`:** Dynamic Island pill radii — `999px` (pill badges & buttons), `26px` (expanding bubble panel), `22px` (peek/card), `14px` (inner rows/bubbles), `6px` gap.
- **Desktop Workbench & Settings:** Crisp density matching macOS apps — `12px–16px` cards/modals/composers, `9px–11px` buttons & list rows, `999px` pills & badges.

---

## 3. Motion

- **Single curve:** `cubic-bezier(0.2, 0.8, 0.2, 1)` (`--motchi-ease`)
- **Primary duration:** `0.4s` for pop/expand transitions (`--motchi-dur-hud`), `150ms` for crisp hover/press feedback.
- **GPU-only:** Animate `opacity` and `transform` (respect `prefers-reduced-motion: reduce`).

---

## 4. Mandatory Rules for All AI Agents & Contributors

1. **Consume `motchi-tokens.css`** — never introduce blue-slate backgrounds (`#0f1115`, `#151820`, `#1b202b`), purple default accents (`#a78bfa`, `#6d28d9`), or ad-hoc hardcoded hex chrome outside `motchi-tokens.css`.
2. **Husky is the single notification hub** — upstream `EndPill` bubbles are suppressed in both Simple and Notch modes. All pending approvals, unread messages, auto-peek alerts, and quick replies belong inside `MotchiDock` + `MotchiPillBubble`.
3. **Sync HUD appearance & transparency** — `MotchiDock` and `MotchiPillBubble` mirror Simple Mode's live `appearance` (`dark` / `light` / `system`) and `solidTransparency`.
4. **Desktop Workbench stays crisp** — apply Simple Mode's pure neutral palette, System Blue accents, `0.075` hairlines, and `[0.2, 0.8, 0.2, 1]` motion curve while keeping `12–16px` radii for high-density chat/settings layouts.
5. **Preview in real React** — follow `docs/ui-design/UI_LOCK.md` (no standalone HTML prototypes).
