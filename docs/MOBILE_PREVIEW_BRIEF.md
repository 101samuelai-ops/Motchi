# Motchi mobile preview

## Antigravity design handoff

Design the Motchi Workbench for Android phones, iPhone, and iPad. Use the [desktop Workbench](../plugins/progress-pet/hud-companion/upstream-overlay/Workbench.tsx) and its Antigravity design checkpoint in [the ledger](CHECKPOINTS.md) as the visual reference. Retain its conversation hierarchy, compact agent assignments, composer, typography, and spacing.

- Android and iPhone use a single conversation with a slide-out chat drawer. Keep the composer visible with the software keyboard open. Specify Android back behavior and iPhone safe-area spacing.
- iPad uses chat navigation beside the conversation when space allows. Use the drawer in narrow portrait and split-view widths.
- Include the transcript, per-chat draft, assigned agent, and delivery status. Show pairing, offline, reconnecting, and uncertain delivery as separate preview states. Use clearly labeled sample conversations and simulated connectivity.
- Deliver editable mockups for all three targets and a short spec for layout changes, component reuse, interaction states, and accessibility.

### Confirmed mobile design revision

Antigravity is the sole design owner for this revision. Use sample data in an editable, interactive design preview. Deliver Android phone, iPhone, and iPad layouts for review before the cloud relay and desktop pairing milestones.

- Keep the current Motchi Hub typography, transcript, composer, navigation, and existing chat actions. Include a Doubao-style General Chat and a folder for each project's conversations. Recent Chats shows only conversations outside project folders.
- Keep the Hub sidebar. On phones, a left-edge swipe reveals it and a visible button provides equivalent access. On iPad, use the sidebar beside the conversation when width allows.
- Each chat row has a context usage ring. The filled arc accumulates green through 30%, yellow from 30% to 60%, and red from 60% to 100%. At 75%, all three filled colors are visible. Provide the percent as an accessible label and show an unknown state when usage is unavailable.
- Adapt the desktop agent rail into a top island showing available desktop agents and credits where reported. Selecting an agent changes the next message's recipient in the current conversation. Show the selected agent near the composer and keep the conversation open when a message is sent.
- Include Doubao-style live two-way voice and a separate dictation action that puts editable text into the composer. Show the listening, speaking, and ended states in the preview.

## Implementation and verification

Claude maps the design to the [existing phone client](../plugins/progress-pet/hud-companion/PHONE_APP.md) and defines the fixture and test cases. OpenCode integrates the shared interface in the Android APK shell and Safari web app. Gemini agy reviews and fixes keyboard, navigation, layout, and state handling. Codex reviews the final diff and records device checks.

The preview must let a user switch sample chats, retain a separate draft in each chat, send a simulated reply in the active chat, and inspect offline and delivery states. Check Android WebView, iPhone Safari, and iPad Safari at narrow and wide widths where applicable. The preview uses local fixtures. Public HTTPS relay deployment and desktop enrollment are later milestones. The eventual relay uses ordinary HTTPS without a VPN or Tailscale.

## Checkpoint

2026-11-25. [Standalone preview](../motchi-hub/mobile-preview.html) added to the canonical checkout. Chrome checks at 360, 390, and 820 pixels verified drawer/sidebar behavior, chat-specific drafts, simulated sends, offline blocking, and unconfirmed delivery. Physical Android and Apple device checks and client integration remain pending. Next action is visual review of the preview.

2026-11-25. Canonical checkout on `codex/windows-release` at `b95d4b2` with existing local edits. The design brief is prepared. The Antigravity Paper Plane remains unsent because an exact recipient route could not be verified. Next action is to verify a live project and chat target, then send this brief once and retain its receipt.
