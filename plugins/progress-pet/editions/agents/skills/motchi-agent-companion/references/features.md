# Current usable feature inventory

This skill keeps the existing native Mac companion. It does not replace it with
the separate Electron prototype. “Available” below describes implementation, not
universal host or fresh-customer acceptance. Check runtime capabilities first.
The current launch is desktop-only; phone/relay work is paused and excluded.

| Feature | How it is supplied / boundary |
| --- | --- |
| Transparent animated dog | Native helper reuses current artwork, entrance, dismissal, listening/thinking/speaking animation and Reduce Motion |
| Open/dismiss | Double right-click/native controls and local wake name; one entrance per conversation; explicit English/Chinese goodbye dismisses |
| Short announcements | Compact attributed agent bubbles for routine completion/monitoring; full conversation opens for questions or user actions |
| Unified conversation | Typed messages, microphone meter, live words, processing and answers share the dog's bubble |
| Progress before prose | Exact active request plan first; overall checklist after run end; absent/stale data remains unknown |
| Bilingual voice | Existing local keyword/ASR/turn controller; model setup and microphone opt-in required; continued follow-ups, Talk/Finish/End and persistent Pause |
| Spoken answers | Existing native platform output and configured Codex answer connection; MCP display messages are text-only |
| History-backed discussion | Generic agent reviews supplied visible history; native Codex keeps its existing local observer and configured independent answer provider |
| Project selection/overview | Named-project matching, retained follow-up context, ambiguity clarification, grouped folder progress |
| Automatic checklist updates | Skill-driven semantic matching and evidence updates at work boundaries; native Codex retains its background review route |
| Protected edits and Undo | Revision-checked corrections, stored source quotes/reasons, protected restores |
| Private project comments | Persistent `save_comment`; no execution |
| Extra work while running | Editable draft, native confirmation, exact active-run pickup, accepted/failed/uncertain receipts; no universal prompt injection |
| Agent questions | `ask_user` and `wait_for_reply` route ordinary choices/free text back to the exact calling agent/chat/run |
| Native permission replies | Existing Codex owned-task and separately trusted synchronous PermissionRequest routes only; unsupported native requests stay in Codex |
| Permission discussion | Existing native Codex explanation route; generic agents may explain but ordinary “yes” is never native permission approval |
| Native Codex steering/new chat | Existing controlled-chat and confirmed new-chat paths; generic MCP uses cooperative pickup instead |
| Background operation | Existing helper stays running when dismissed; separate optional Codex auto-launch setup remains external and is not installed by the paid skill |
| Shared Settings | HUD appearance and companion settings share one sidebar. Account/API/client setup precedes agent configuration; roles guide task routing. Microphone controls show acknowledged start/pause/error state |

Character Settings offer the original Motchi (default), Shiba, Husky and cat,
with persistent selection, previews and Reduce Motion. All share the same
conversation, project and approval controls. Privacy includes visible-conversation clearing
and Pause; do not claim it deletes host transcripts or all project data.

No speaker identification, guaranteed far-field/bilingual accuracy, live full-duplex
conversation, arbitrary permission bypass, unattended agent wake-up, Linux/Windows
native parity or all-agent acceptance is claimed. The smart calendar's WLAN,
Android APK, home designs and remote microphone ownership are excluded.


## Account and history boundaries

Beyond Codex/Claude/Cursor/Antigravity/Hermes, GitHub Copilot has official GitHub
sign-in and a quota reader. Qoder variants, TRAE variants and WorkBuddy offer
website quota sign-in. Qwen Code has its official account flow (currently Plus/Pro)
but no subscription quota reader in Motchi. Other readers depend on a supported
model-provider account, credits or API key. There is no universal free-plan login.

Claude Free browser access is distinct from Claude Code. It supplies neither a
Claude Code session nor that client's paper-plane adapter. If Claude reports no
numeric allowance/reset window, show unavailable. Hermes/local client detection
and sign-in also require separate readiness and delivery evidence; roles do not
create missing adapters.

History means indexed local client chats, grouped by their exact source identities.
It does not mean every conversation from a website account. Quota login does not
prove execution entitlement. Show reported plan/remaining/reset/freshness; never
convert token counts or list-price estimates into subscription allowance.

Text and optional local speech share the native conversation. Local Qwen/MLX speech
and turn detection require separately prepared models and hardware. No paid cloud
voice API is required by this release. Human wake accuracy, acoustic turn timing,
fresh-customer setup and all-host end-to-end acceptance remain open.
