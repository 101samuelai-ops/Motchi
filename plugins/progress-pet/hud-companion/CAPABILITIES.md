# Reference capability and ownership ledger

Source review: Agent HUD Open `d14bc43fe117f2f5d4e9143d5ebcf92c62225a66`.
The pinned source is now compiled and installed as Motchi HUD; see NATIVE_HOST.md.
Its full live visual, microphone and multi-agent acceptance is still open.
“Source present” is not the same as installed, account-connected or field-tested.

| Reference capability | Owner / integration route | Current Motchi delivery | Acceptance still needed |
| --- | --- | --- | --- |
| Compact bar, status, animations | Original Rust/Tauri host + Motchi conversation lease | Original source bar/modes plus Motchi resting mark; original native island remains the fallback | User confirms drag/dock/detach; display reconnect and focus checks remain |
| Hide/show and multiple displays | Native window bounds/preferences | Hide/Show, reset, persisted anchor, clamping tests | Real display disconnect/restart trial |
| Agent discovery (27 descriptors) | Upstream collectors → normalized project adapter | Original collectors compiled/installed; six local clients detected; existing Motchi project discovery retained | Qualify each claimed client and import its public evidence into the canonical checklist |
| Running/waiting/error states | Upstream runtime plus Motchi attention inbox | Existing Motchi activity and question indicators | Reconcile provenance and freshness across imported adapters |
| Quota rings, resets and balances | Upstream account/usage query | Original quota/reset/balance views included; Motchi progress remains task-based | Real account readings, missing/auth-expired handling |
| Tokens, cache, estimates, statistics | Upstream usage index/statistics pages | Original views and runtime included | Validate estimates against records, label unknown costs |
| Session lists and paginated history | Upstream session index/conversation feed | Original paginated session/history views; existing Motchi public-history retrieval retained | Cursor reset, partial history, duplicates, multi-agent isolation |
| Question/permission cards | One exact native/hook/MCP reply owner | Existing supported Codex routes retained, sleek options UI | Broader adapters; no synthetic approvals for observers |
| Session navigation | Upstream routes / supported Codex deep links | Existing Open in Codex retained | Verify additional client navigation |
| Messages and new sessions | Upstream shared delivery + Motchi draft review | Original message/start implementations included; existing confirmed Motchi drafts retained | Verify Claude Code and each additional delivery adapter |
| Active-turn steering versus queueing | Capability-specific delivery controller | Existing owned-Codex steering and explicit MCP pickup | Offline, restart, uncertain delivery on imported adapters |
| Layout customization skill/tools | Upstream inspect → draft → screenshot → Save | Original customization MCP and Save workflow packaged; Motchi Settings retained | Import customization tools without arbitrary JS execution |
| Settings, tray, shortcut | Original upstream host + Motchi extension page | Both native settings surfaces available; full host fixed executable installed | Full preference migration and rollback across host change |
| Updates and platform packaging | Product release layer | Local ad-hoc-signed Mac update and backup | Production signing/notarization, Windows/Linux qualification |
| LAN sharing | Separate calendar transport / later adapter | Existing paired calendar service retained; upstream quota-only sharing remains separate | Calendar client regression after host migration |
| iPhone/Watch/iCloud/subscription | Not fully supplied by desktop source | Not included | Separate product/licensing decision, not implicit parity |
| Wake/ASR/caller/speech | Motchi voice service, one capture owner | Existing local bilingual stack reused | Real caller, turn-taking and perceived latency acceptance |
| Task identity, plans, memory, Undo | Motchi evidence/checklist service | Existing authoritative service reused | Verify imports never duplicate or infer completion from idle |
| Intelligent discussion | Separate Codex session + scoped context tools | Persistent thread/tool prototype verified with real provider | Broader answer evaluation, streaming and latency work |

No second approval or task sender is installed by the island. Upstream hook and MCP opt-in controls are available but not automatically enabled.
No subscriptions, hosted service, customer pricing or Agensi listing are activated. Protected marketplace licensing and installed-companion eligibility
remain independent commercial gates.
