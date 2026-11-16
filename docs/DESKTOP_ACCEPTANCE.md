# Desktop acceptance — 2026-11-17

Phone development and qualification are paused. Existing phone source, devices,
scopes and credentials are preserved; phone access is excluded from the current
desktop offer. Both installed apps and the main plugin cache are now 0.21.1.
This record distinguishes live behavior from isolated fixtures and customer gates.

| Workflow | Verified result | Remaining limit |
| --- | --- | --- |
| Central project conversation | Installed Motchi opens from HUD, renders recorded progress and answers a follow-up that distinguishes checklist completion from release readiness | The catalog is derived from observed chats. A historical parent-folder project named Motchi is distinct from the canonical repository, which currently has no catalog entry |
| Codex new chat and paper plane | An isolated chat started through Motchi and returned the exact test marker. A follow-up reached the same chat | An earlier independent creation attempt timed out with an uncertain receipt. It remains preserved and was never replayed |
| Additional work while running | First task remained running while the next message was queued; both returned their expected replies in sequence | This verifies queued follow-up, not arbitrary mid-turn semantic planning |
| Ordinary Codex question | A fresh chat automatically loaded its original Desktop owner, started its first turn, asked a genuine question through Motchi and confirmed the exact scripted answer. No manual chat navigation was used | The automatic route loads/selects the exact Codex chat once. Locked-screen startup remains unqualified; two locked attempts retained their empty chat IDs and uncertain receipts without replay. Human reply and window-focus acceptance remain separate |
| Completion results | Installed Motchi displays the attributed result from the isolated test chat | Chromium/WebKit fixtures additionally verify explicit open, collapse/reopen, no duplicate result and no passive automatic opening |
| Roles | Regression tests cover explicit provider names, disabled Codex, testing categories, ambiguity and unavailable destinations | User assignments remain preferences. Saving roles grants no permission and does not create missing message adapters or autonomous multi-step orchestration |
| Hermes desktop | After the user approved the existing native hook prompts, the original task completed with its exact marker. The installed reader returns that literal answer in both the shared bridge and native conversation snapshot | This is one real completed task, not arbitrary tool or approval parity. Permission/clarification prompts remain in Hermes. The exact result's native visual rendering was not separately inspected |
| Claude Free | Genuine browser account metadata was observed previously; current UI truthfully reports absent numeric windows and refused quota access | The browser currently shows a regional service block. No numeric allowance/reset or Claude↔Codex exchange passed. Observer 0.3.0 files are installed, but browser reload remains unverified because Chrome's extensions page is blank to the inspection tool |
| Other quota sources | Installed Copilot uses the same credential for quota and verified GitHub identity. Live UI shows linked account, 200/200 credits remaining, reset 2026-12-01. A configured shared API balance was read separately | Quota-account identity is established; the payer for historical execution chats is not inferred. Shared API balance is not two allowances. Missing quotas remain unknown |

The ordinary question test used a scripted test answer under explicit authorization,
not a human acceptance trial. No unrelated chat received a test prompt or answer.
The microphone stayed paused, and no phone pairing or settings change was made.

## Repairs installed

- Explicit Hermes, Claude, Copilot or Qwen names cannot silently become a selected
  Codex task. A disabled Codex role cannot bypass that preference through an owned
  chat. Plural tests/testing select the testing category before writing.
- Configured desktop Hermes role readiness is independent of optional Portal login.
- Explicitly opening a result selects its chat discussion and restores the latest
  attributed result once after collapse. Passive updates stay quiet.
- New Desktop Codex tasks load the exact created chat before dispatch, wait for its
  original owner and retry only discovery failures before mutation bytes. A timeout
  after dispatch remains uncertain and is never automatically replayed.
- Hermes launch diagnostics explain outstanding native hook consent. Completed
  answers come from a bounded read-only query for the exact session/project/turn;
  an older generic completion cannot replace the latest literal answer.
- Copilot's public profile request uses its supported API version. A quota needs
  a positive identity from the same credential; an unavailable profile no longer
  becomes a machine-home account identity.
- Claude availability diagnostics retain independent sign-out/transient failures.
  A stale region-error tab cannot renew itself to override a recovered account.

All 92 runtime resources match canonical source and the main plugin cache. Bundle
signatures verify. Fresh safe preflights preceded the paired restart; settings,
drafts, receipts and phone scopes were preserved. HUD-only startup launched the
companion. Installed UI confirms 0.21.1 Live, linked Copilot allowance, selected
desktop Hermes and the shared native conversation with microphone paused. No new
task, answer or hook approval was sent during post-install inspection.

## Verification and release status

The final full HUD Python suite passes 195 tests and the clean prepared Rust
workspace passes 1,069 tests. Three observer/browser suites, frontend type/build,
native self-tests, paired builds and signatures pass. Earlier Chromium/WebKit
checks cover literal answers, saved-answer recovery and quiet result reopening.
Counts from focused suites overlap the full suites and are not added again.

The canonical checklist remains 68/87. The historical parent-folder checklist was
neither merged nor reset. No roadmap acceptance checkbox was closed by this pass.

Customer sale remains blocked by required advertised agent acceptance, including
Claude Free's unavailable route/quota, canonical-project discoverability, a portable customer
installer, production signing/notarization and Agensi's decision on the essential
native runtime. Optional voice still needs human qualification. See the plugin's
[desktop quickstart](../plugins/progress-pet/DESKTOP_QUICKSTART.md) and
[release gates](../plugins/progress-pet/release/READINESS.md).

Private one-time evidence remains in the continuation workspace under
`work/desktop-acceptance/` and `work/four-blockers/`. Do not rerun their
send/launch/install scripts. The
Agensi skill is a prospective 0.5.0/protocol-2 review candidate, not a submitted or
approved listing. Code2video and video generation are deferred.
