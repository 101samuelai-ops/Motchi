# Motchi and Agent HUD source review

## 0.20.0 checkpoint — 2026-11-15

The connection-first setup, shared UI/microphone controls and account integrations
are included in this source checkpoint, preserving all pending changes since
0.19.0. The native release version is 0.20.0; the Agensi skill is 0.4.0/protocol 2.
GitHub remains private. The complete creator review handoff and paired-update
procedure live in `plugins/progress-pet/marketplace/agensi/agents/RELEASE-0.20.0.md`
and `plugins/progress-pet/release/README.md`. This is not a published binary release
or a live Agensi listing. Native production download/signing/portable setup and
Agensi required-runtime eligibility remain unqualified. The older section below
records the previous source organization, not the current pending-source status.


Checked 2026-11-13 against GitHub's API and immutable source revisions. This is a
repository/architecture review, not an upstream upgrade or a publication.

## 0.19.0 source layout update

The user subsequently requested publishing the current source with two clear product
folders. `smart-digital-calendar/` now owns the Android client/build, and
`plugins/progress-pet/` owns Motchi with `hud-companion/` inside it. The plugin's
`SKILL.md` covers both; `skills/motchi/SKILL.md` makes it discoverable by the existing
Codex manifest. Legacy calendar commands delegate to the new source.
The shared Mac engine stays in the plugin. Source manifests are aligned at 0.19.0;
calendar APK and exported edition versions retain their own versioning.

The following comparison records the **pre-publication** review, before this source
checkpoint. Its Agent HUD architecture and pinned/upstream comparison still apply.

## Pre-publication GitHub versus local snapshot

| Source | Verified revision | Finding |
| --- | --- | --- |
| [Motchi](https://github.com/101samuelai-ops/Motchi/tree/9172590f1d5406273915cab8efe073bcec18ae5d) | `9172590` | Private repository; `main` last pushed November 12. |
| Local Motchi HEAD | `4826306` | One commit ahead of that remote, plus pending tracked/untracked product changes. |
| Motchi's pinned Agent HUD | `d14bc43` | Recorded in `plugins/progress-pet/hud-companion/upstream.lock.json`. |
| [Current Agent HUD main](https://github.com/jazzenchen/agent-hud-open/tree/365082368378b335b11d70af9fccd9cbe2bec9c8) | `3650823` | 49 commits ahead of Motchi's pin, with no divergent commits in the comparison. |

The recent local conversation bridge, receipt repair, local speech rebuild and
passive notices are not all represented by Motchi's published tree. For example,
the remote tree does not yet contain `hud_conversation.py`,
`agent_conversation.py`, `motchi_conversation.rs` or `notice.html`. A fresh GitHub
checkout therefore does not reproduce the currently installed application.
The README's old claim that the repository was public was stale; its local wording
now records the verified private status. No visibility setting was changed.

## How Motchi is organized

All current product source remains under `plugins/progress-pet/`:

| Location | Responsibility |
| --- | --- |
| `skills/completion-pet/scripts/` | Shared native Mac character, conversation UI, project/checklist engine, question routing and local voice. `CompletionPet.swift` hosts the surface; `dialog.html` renders the conversation. |
| `hud-companion/` | Agent HUD integration, provider artwork, styling, tests, pinned upstream source definition and build preparation. |
| `hud-companion/upstream-overlay/` | Motchi-specific Rust/React additions, private question/message bridge and Codex acknowledgment correction. |
| `editions/codex/`, `editions/agents/`, `editions/calendar/` | Packaging and entry points for Codex, cooperative agents and Android. They reuse the shared implementation. |
| `desktop/` | Separate Electron multi-agent prototype, not the installed native Mac HUD. |
| `android/` | Calendar/touchscreen client and its build source. |
| `tests/`, `hud-companion/tests/` | Shared behavior and native/HUD integration tests. |
| Root `docs/`, `ROADMAP.md`, `.progress-pet.json` | Project decisions, evidence, acceptance criteria and matching checklist identities. |

`work/motchi-agent-hud/` is a generated, patched checkout for builds. New product
changes belong in the canonical plugin source and overlay, not only in that
generated checkout. Installed app bundles and the Codex plugin cache are runtime
copies, not separate source repositories.

The [GitHub workflow](https://github.com/101samuelai-ops/Motchi/blob/9172590f1d5406273915cab8efe073bcec18ae5d/.github/workflows/motchi-desktop.yml)
is manual and builds/tests the Electron prototype on Mac and Windows. It does not
currently establish CI coverage or reproducible packaging for these recent native
Mac/HUD increments. The [edition guide](https://github.com/101samuelai-ops/Motchi/blob/9172590f1d5406273915cab8efe073bcec18ae5d/plugins/progress-pet/editions/README.md)
describes the shared-source packaging split.

## How Agent HUD handles questions and paper planes

Agent HUD is a Rust workspace with React/TypeScript packages and a Tauri desktop
host. Its [architecture guide](https://github.com/jazzenchen/agent-hud-open/blob/365082368378b335b11d70af9fccd9cbe2bec9c8/docs/platform-architecture.md)
separates normalized sessions/events (`core`), client/OS connections (`platform`),
collection (`runtime`), layout rules (`hud`), windows and tools (`host`), and UI.

| Flow | Source and ownership |
| --- | --- |
| Display a question | Client observer or hook supplies a normalized request. [`PermissionQuestionCard.tsx`](https://github.com/jazzenchen/agent-hud-open/blob/365082368378b335b11d70af9fccd9cbe2bec9c8/src/packages/hud/src/permissions/PermissionQuestionCard.tsx) keeps answer drafts by request and submits all question answer keys together. |
| Answer a live Codex question | [`desktop/reply.rs`](https://github.com/jazzenchen/agent-hud-open/blob/365082368378b335b11d70af9fccd9cbe2bec9c8/src/crates/platform/src/clients/codex/desktop/reply.rs) discovers the original desktop owner and sends the exact request response. Delivery is confirmed, failed or uncertain; it is never blindly retried. |
| Send a new follow-up | [`messaging/send.rs`](https://github.com/jazzenchen/agent-hud-open/blob/365082368378b335b11d70af9fccd9cbe2bec9c8/src/crates/messaging/src/send.rs) uses the shared sender and an enqueue operation. Codex receives a new queued turn when its current turn becomes free. |
| Track the reply and plane | The messaging journal tracks IDs and states; reply readers locate the relevant turn. `Flight` events drive `FlightLayer.tsx`. The animation accompanies delivery state; it does not deliver the text. |
| Unsupported request | [`QuestionAnswerElsewhere.tsx`](https://github.com/jazzenchen/agent-hud-open/blob/365082368378b335b11d70af9fccd9cbe2bec9c8/src/packages/hud/src/permissions/QuestionAnswerElsewhere.tsx) explains unavailable capabilities. Agent HUD itself does not answer every native permission or disconnected prompt. |

The detailed [agent messages guide](https://github.com/jazzenchen/agent-hud-open/blob/365082368378b335b11d70af9fccd9cbe2bec9c8/docs/agent-messages.md)
documents the queue, delivery journal, receipts, per-agent capabilities and paper
planes. Motchi already delegates to that same `AgentMessages` owner through its
private socket. It has not built a second Codex transport for follow-ups.

Motchi's current live-question path is:

```text
Agent request → Agent HUD's original request owner
             → Motchi private socket → hud_conversation.py → Motchi question
User answer  → exact question/card validation → original owner → delivery receipt
```

A historical uncertain answer cannot safely be treated as an unanswered live
request: it may already have arrived. The new recovery UI keeps its saved wording
and receipt, then offers an editable, explicitly sent follow-up through the same
HUD message queue. It stays in Motchi and retains the exact destination.

## Findings worth carrying into the next source cleanup

1. Preserve the local Codex acknowledgment adapter. Current upstream still expects
   the method wrapper and extra result layer associated with the earlier observed
   false “Desktop reply identity did not match” warning. Updating upstream alone
   would not repair that case.
2. Upstream has useful newer work: additional client hooks, Pi/OpenCode messaging,
   suppression of child-agent completion notices, and bounded retention of replies
   that would otherwise disappear after a later turn. These need selective
   compatibility review against Motchi's overlay, not an untested replacement.
3. Prepare a reviewed source checkpoint and native/HUD CI before treating GitHub as
   a reproducible release. Keep runtime state, receipts, chat transcripts, app
   bundles, caches and credentials outside the commit. No commit or push was made
   during this review.
4. Retain one transport owner per agent while separating question recovery,
   messaging, ordinary Motchi discussion and speech presentation into clearer
   modules. This is a proposed cleanup; no wholesale refactor was performed.

No T3 installation, phone pairing, Tailscale sign-in or paid speech API was added.
