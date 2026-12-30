---
name: desktop-app-testing
description: Verify desktop applications end-to-end with headless agent-desktop accessibility checks, Playwright desktop-surface E2E tests, native self-tests, and idle battery/timer audits.
metadata:
  version: "1.0.0"
  category: "Verification"
---

# Desktop App Testing

Verify desktop apps without stealing foreground focus or spamming pixels. Combine native accessibility checks, headless browser surface tests, and idle energy audits.

## 1. Native Accessibility Verification (Headless `agent-desktop`)

Keep every operation headless (default). Never pass `--headed` unless the user explicitly asks for foreground/visible control.

1. Run `agent-desktop status` first to confirm Accessibility and Screen Recording state.
2. Query targeted controls first: `agent-desktop find --app "<App>" --role button --name "<Label>" --exact`.
3. For unfamiliar windows, request a bounded skeleton: `agent-desktop snapshot --app "<App>" --skeleton -i --compact`, then drill into one container via `--root '<ref>'`.
4. Act semantically on a fresh ref (`click`, `check`, `uncheck`, `set-value`) rather than coordinates.
5. Verify with an independent read or condition-based `wait` (never a fixed sleep). Inspect `data.surfaces` if a menu, popover, sheet, or alert opens.
6. Branch retries on `error.code` and `error.disposition.retry === "safe"`. Pause and ask the user if Accessibility permission or a physical click is required.

## 2. Desktop Webview / Surface E2E (Headless Playwright)

Run deterministic button, state, and error-handling specs against the built desktop bundle with mocked native IPC:

- **Button & Action Inventory**: Exercise every button, context-menu item, submenu, dialog, tab, and keyboard shortcut. Flag no-ops, duplicate actions executing the exact same RPC, orphaned routes, and permanently disabled stubs.
- **Smooth Transitions & Error Integrity**:
  - Assert zero `pageerror` and zero unhandled promise rejections.
  - Assert failed/refused sends do **not** trigger success/flight animations or fake `"Copied"` toasts.
  - Assert retries clear stale errors and in-flight locks always release in `finally`.
  - Assert menus/popovers dismiss on click-outside, `Escape`, and container scroll.
  - Assert inline rename inputs do not double-fire on `Enter` + `blur`.
  - Assert clipboard results are checked before confirming copy.
- **Visual & Accessibility Hygiene**: Verify `aria-label`, `aria-expanded`, `aria-pressed`, `role="switch"`, focus containment in dialogs, and `prefers-reduced-motion: reduce`.

## 3. Idle Battery & Energy Audit

Check every layer before shipping:

- **Frontend**: Every `setInterval`, polling `useEffect`, and `requestAnimationFrame` must pause when `document.hidden`, when the panel/tab is inactive, or under `prefers-reduced-motion`. Stop infinite CSS animations on completed/stopped cards. Avoid `Date.now()` in `useEffect` deps. Throttle idle decorative animations (e.g., <= 8-12 fps when resting).
- **Native Host (Rust / Swift)**: Eliminate busy-wait `try_wait()` loops, short `accept()` spins, and repeated config/JSON disk reads. Prefer blocking socket accept + self-connect/pipe shutdown, `Condvar::wait_timeout`, `DispatchSource.makeProcessSource` for parent exit, `mtime_ns` caches, and dirty-checked atomic writes. Attach global mouse/key monitors only while a dismissible panel is visible.
- **Backend (Python)**: Use deferred read-only SQLite transactions (`BEGIN DEFERRED`) for queries, initialize WAL once, cache policy files by `(mtime_ns, size)`, park idle daemon threads on `threading.Event`, and use exponential backoff on network retries.

## 4. Native Self-Tests & Sign-Off

1. Run Python unit/integration suites (`python3 -m unittest discover`).
2. Run Swift/ObjC self-tests (`--self-test`) and Rust crate tests (`cargo test --locked`).
3. Run Playwright desktop specs against the real built `dist/` bundle with screenshot checks.
4. Keep temporary build trees outside the repo and remove `/tmp` scratch outputs after verification. Report exact command counts and any remaining unverified hardware/OS checks.
