# Current usable feature inventory

This skill keeps the existing native Mac companion. It does not replace it with
the separate Electron prototype. “Available” below describes implementation, not
universal host or fresh-customer acceptance. Check runtime capabilities first.

| Feature | How it is supplied / boundary |
| --- | --- |
| Transparent animated dog | Native helper reuses current artwork, entrance, dismissal, listening/thinking/speaking animation and Reduce Motion |
| Open/dismiss | Double right-click/native controls and local wake name; one entrance per conversation; explicit English/Chinese goodbye dismisses |
| Short announcements | Native routine notifications at top right for 1.5 seconds; questions/permissions remain actionable rather than auto-approved |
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
| Settings | General, Voice & conversation, Character, Projects, Connections, Appearance, Privacy; persisted supported settings and clear microphone state |

Character Settings offer the original Motchi (default), Shiba, Husky and cat,
with persistent selection, previews and Reduce Motion. All share the same
conversation, project and approval controls. Privacy includes visible-conversation clearing
and Pause; do not claim it deletes host transcripts or all project data.

No speaker identification, guaranteed far-field/bilingual accuracy, live full-duplex
conversation, arbitrary permission bypass, unattended agent wake-up, Linux/Windows
native parity or all-agent acceptance is claimed. The smart calendar's WLAN,
Android APK, home designs and remote microphone ownership are excluded.
