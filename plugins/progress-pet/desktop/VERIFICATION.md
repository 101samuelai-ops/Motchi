# Prototype verification — 2026-11-08

This record covers the new Electron edition, not a replacement rollout of the existing native Mac app or calendar. No recording preference or installed legacy application was changed.

## Verified locally on Apple Silicon

- Refreshed both existing skill entrypoints and validated them, plus the new marketplace skill, with the skill validator.
- **21 Python checks**: canonical project grouping, unknown progress, exact evidence/run isolation, monotonic/stale/terminal plans, duplicate events, manual corrections, Undo tombstones, read-only incremental legacy import, history-review revisions, draft confirmation, uncertain delivery and question/reply lifecycle. Voice-controller checks cover complete/unfinished pauses, immediate follow-up, repeated names, goodbye, late recognition, Pause and live preferences.
- **10 Node checks**: routing/ambiguity, exact project locking, native Windows executable resolution without cmd execution, credential protection, callback/domain checks, no protected-skill persistence, listing/payment-response rejection, supplied-history answer context, disconnect behavior, signed-update tamper/platform/protocol checks and unconfigured-feed behavior.
- Official Python MCP SDK initializes a real stdio server, lists tools, registers an approved fixture folder, rejects an unapproved folder, reads progress and exchanges an ordinary user reply. The same exchange also runs against the frozen executable.
- Real Electron with isolated synthetic projects and a loopback fake provider: dog artwork, current-request progress, answer in the main conversation, unfinished checklist, editable drafts surviving repeated refreshes, seven Settings sections, disabled Node integration and restricted IPC. No actual work is sent and the microphone stays off. Screenshots are generated under ignored `test-results/` and were visually inspected; draft/checklist overflow was corrected.
- The separate packaged-app fixture launches the actual Mac executable and frozen service with an isolated fixture project. Dog artwork, unknown progress, Settings, frozen dynamic voice import/Pause and rejection of the development skill flag pass; no microphone is enabled. The same fixture is included in native Windows CI.
- The frozen bridge starts with its private empty store, dynamically loads the voice module and preserves Pause. Runtime architecture/protocol/source hashes are checked before packaging, preventing stale or mismatched sidecars.
- The private GitHub repository and existing history are preserved. The eight unrelated pending source/document files were checked against their saved pre-task SHA-256 values; the pending memory changes remain separate from this work.
- Dependency audit reports zero known npm advisories after updating the build tooling and its patched minimatch dependency. Runtime license notices are collected; Electron also ships its Chromium notices.

The ARM64 `.app` and prototype DMG are built. The app has local ad-hoc signing and passes strict signature verification; the DMG passes `hdiutil verify`. This is not Developer ID/notarized distribution.

## Native build verification

[GitHub run 42472552800](https://github.com/101samuelai-ops/Motchi/actions/runs/42472552800), source commit `043f620`, passed on both native targets:

| Target / runner | Verified |
| --- | --- |
| macOS 15 ARM64 | 21 Python tests, 10 Node tests, real Electron fixture, frozen services, ad-hoc signed DMG, packaged app launch and official SDK exchange with frozen MCP |
| Windows x64 / Windows Server 2025 | The same tests, native frozen services, NSIS development installer, packaged app launch and official SDK exchange with frozen MCP |

The packaged app loads a synthetic approved project with unknown progress, renders the dog and Settings, preserves microphone Pause, dynamically loads its frozen voice module and rejects the development skill flag. No paid account or microphone recording is used. The Windows installer is unsigned; actual Windows 11 installation and acoustic acceptance remain release checks. CI artifacts are private and retained for 14 days, not a public download channel.

Browser release URLs returned intermittent 502/503/504 errors during initial runs. The workflow now retrieves official Electron and packaging-tool archives through GitHub's release API, validates official/pinned SHA-256 values, and uses the verified native distribution. Mac review images use native `hdiutil`. No integrity verification is disabled.

## Real local speech and answer adapters

These tests use generated speech files and the customer's existing configured models/AI connection. They do not establish human microphone accuracy.

| Check | Observed result |
| --- | --- |
| Qwen, generated English phrase | Readable question; “Motchi” became “Machi”; first recognition 4,341 ms including cold startup |
| Qwen, generated Chinese phrase | “莫奇，项目进度怎么样？” exactly; warm recognition 406 ms |
| Full local Chinese keyword → caption → endpoint pipeline | Activated, produced two caption updates and automatically emitted a question; 1,251 ms quiet-to-submit; 3,848 ms total fixture feed |
| Existing Codex CLI, bounded supplied project evidence | Correct concise next action and explicit remaining human-voice check; answer generation 22,025 ms |

The full-pipeline caption rendered the wake phrase as “目前”; the keyword detector had independently activated and the project question survived. Do not describe this as perfect recognition. The answer timing also shows why processing feedback is necessary. Recognition, endpoint and answer-provider latency are separate. Field microphone tests, background noise and actual turn-taking remain open.

## Not yet verified / release gates

- Windows 11 x64: native Windows build/runtime checks pass as recorded above; actual Windows 11 installation, microphone permissions, recognition, noise and conversational acceptance remain unverified. CI is not a human microphone trial.
- Codex, Claude Code and Cursor each need a real host demonstration. SDK transport checks alone are not host acceptance. The new runtime offers cooperative confirmed-work pickup, not unsolicited steering or native approval replies. Existing Mac Codex routes remain separate.
- Actual Agensi OAuth/owned-skill delivery, required-companion eligibility and custom host licensing remain unconfirmed. Public MCP tool schemas were inspected without signing in, purchasing, submitting or revoking another client's connection.
- Developer ID/Authenticode production signing, Apple notarization, official download/update hosting and live signed update acceptance remain open. The manifest verifier is tested, but the official feed/key is intentionally unconfigured.
- Marketplace publication and pricing remain deferred. The seller-review question and deterministic text-only ZIP are prepared; nothing was uploaded to Agensi.

See [release gates](RELEASE.md) and [agent capabilities](INTEGRATION.md). The GitHub workflow is infrastructure for native checks; application implementation remains under this plugin's new folders.
