# Shared Motchi interface

Motchi HUD runs the pinned Agent HUD React/Tauri application. The native Motchi
conversation retains its existing Swift/WebKit host and reply owner, while using
the same Agent HUD palette and settings primitives. This is shared presentation
and navigation, not a rewrite of the native voice or message service in React.

The companion bundles `agent-hud-theme.css` (the pinned upstream palette tokens)
and `agent-hud-settings.css` (the upstream settings primitives). `motchi-ui.css`
adapts the existing conversation and control markup. Provenance and Apache-2.0
notices are in `hud-companion/HUD-THIRD-PARTY-NOTICES.txt`. Keep these files aligned
with the reviewed upstream pin when upgrading; preparation does not fetch latest.

There is one HUD settings sidebar. Voice, character, notifications, reading,
privacy, roles, projects, milestones, attention and calendar connection are
extension pages. Each bundles the existing companion setting handlers behind a
same-origin, allowlisted local bridge. Frames contain one page without another
navigation sidebar; their measured height lets the parent own scrolling. Theme
changes update the current page in place and preserve an unfinished role draft.
Both entry points continue to use the authoritative companion settings store.
The companion opens the requested section in this window whenever the HUD runs,
with a local fallback when the HUD is absent.

The conversation follows the active HUD screen's System/Light/Dark appearance,
transparency, panel width and spacing through the short anchor lease. The ground
matches upstream `useHUDLayout.ts`: black or #f5f5f7 with alpha 1-transparency,
fading border/shadow, no backdrop blur, and full-opacity text. Its thin dividers,
inline project selector and compact neutral composer controls match the hover panel.
Settings pages continue using opaque settings cards. Reading links to Display;
there is no second conversation color/transparency setting. Live style changes do
not replace the composer DOM, so drafts and caret remain. Native window width is
bounded to the display; hidden/expired host leases restore native ownership.
Existing character, text-size and saved legacy appearance values are retained.

Microphone controls have an explicit request identity and show Starting/Pausing
until their acknowledgment. Older background snapshots cannot settle a newer
pending request. Once startup is acknowledged, Pause is available even while PCM
or wake detection is still preparing. Errors release the control with visible
feedback; failed explicit starts persist Pause rather than retrying silently.
The settings socket and native bridge use the same control response. Pausing
signals microphone capture before stopping the wake detector, bounds the grace
period per helper, and reaps an unresponsive child away from the UI path.

Usage collection and token history retain upstream ownership. Display → Show
numbers adds available quota percentages beside agent icons. An unavailable
provider allowance is not zero: a Codex custom provider has no ChatGPT-plan quota
unless an attributable provider supplies it. Token totals remain available.

Validation uses isolated voice/process fixtures, browser controls and the built
HUD settings window. No test enables the user's microphone or sends a live agent
answer. Human wake accuracy and acoustic conversation latency remain separate
acceptance work.

## Unified notices, 2026-11-15

Quota warnings/resets, credit updates, sign-in attention and hook-review notices
now enter Motchi's compact passive bubble and a bounded persistent Updates history.
They keep source attribution inside Motchi. The original HUD event is hidden only
with a fresh Motchi presentation lease and acknowledged notice ID; a short handoff
grace prevents a second icon flashing while the new event arrives. Connection or
acknowledgment failure restores the original event. Original question and approval
owners are unchanged. Passive updates do not open the full conversation.

The conversation bubble no longer has a triangular tail in any docking direction.
