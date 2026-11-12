# Native Agent HUD host — 2026-11-12

The public Agent HUD source at `d14bc43fe117f2f5d4e9143d5ebcf92c62225a66`
is now built as **Motchi HUD**, alongside the existing Motchi conversation/voice
companion. This includes the original desktop runtime, agent readers, quota and
cost views, statistics, session lists/details, native docking, settings, MCP
customization, messages and supported plugin/hook controls. These are compiled
implementations, not a claim that every account or agent has been field-tested.

The restricted Clawd sprite table is excluded and cannot be fetched by the
patched loader. Original code licenses, asset notices and a modification record
are retained. Motchi's existing character artwork and provider marks remain.

## Integration

- One existing service continues to own the microphone, transcription, speech,
  project state and confirmed work. The host does not turn capture on or unpause it.
- A private three-second presentation lease replaces the old resting island on
  the primary display. The native conversation uses the host's measured desktop
  coordinates. Expiry restores the original island; stale coordinates cannot
  hide it indefinitely. Actual multi-display handoff still needs qualification.
- The dog opens one attached conversation and starts a turn only when the saved
  microphone preference is already enabled. Character selection and microphone
  state are projected back to the resting mark. The agent marks retain their
  original hover, usage and panel behavior.
- Project discussion can read recent matching Agent HUD session activity through
  its existing scoped context tool. The adapter rejects demo/stale/oversized
  snapshots and excludes account identities, credentials, paths, unrelated
  projects and conversation text. Idle state and token/cost figures never prove
  checklist completion; parent/child usage is not summed again.
- Original agent hooks and local tools remain opt-in through upstream Settings.
  The installed fixed executable is available as a legitimate hook owner; a
  development checkout cannot become that owner. Existing Motchi approval routes
  are preserved. Do not enable competing hooks for one request.
- Natural voice answers work through existing Motchi MCP and owned Codex routes.
  Observer-only Codex desktop questions retain an unsent draft. The upstream
  host's additional hook questions still use their original controls; they have
  not all been adapted to Motchi voice. No approval response is synthesized.

## Rebuild

Requires a Mac, Node, pnpm, Bun, Rust and the normal Apple command-line tools.
The verified toolchain was Node 25.9, pnpm 11.22, Bun 1.4.4 and Rust 1.99.1.
Dependencies follow the pinned source's lockfiles. No generated toolchain or app
belongs in the repository.

```sh
git clone https://github.com/jazzenchen/agent-hud-open.git /tmp/agent-hud-source
git -C /tmp/agent-hud-source checkout d14bc43fe117f2f5d4e9143d5ebcf92c62225a66
python3 plugins/progress-pet/hud-companion/prepare_upstream.py \
  --source /tmp/agent-hud-source --destination /tmp/motchi-hud-source
python3 plugins/progress-pet/hud-companion/build_upstream.py \
  --source /tmp/motchi-hud-source --app '/tmp/Motchi HUD.app'
```

The builder embeds production frontend assets; no development web server is
required. It bundles the MCP relay with the existing Rolldown dependency, then
compiles the generated file from a temporary directory. This avoids the observed
new-compiler stall while discovering configuration in a protected Documents
folder. TLS validation remained enabled for all downloaded dependencies.

Installation on the current Mac uses the existing Motchi support directory and
preserves the old companion with a rollback copy. Production signing/notarization
and Windows/Linux builds remain release gates. The local signature is ad hoc.
Quitting Motchi HUD restores the old island after lease expiry. The HUD now embeds the companion’s existing Settings controls in the same
window, using the shared settings store through a private Unix socket. The
conversation gear opens this window; standalone settings remain the fallback.
Final single-installer migration remains open. This Mac's companion launch configuration
starts the installed HUD once on app launch; quitting the HUD does not create
a restart loop.

## Verification

- Pinned preparation reproduces the exact overlay and excludes restricted art.
- Rust native host with embedded frontend and TypeScript checks pass.
- Upstream core/HUD/runtime: 253 tests pass; interface: 173; MCP: 6;
  installer: 7; DeepSeek plugin: 14. These are fixture checks, not installed-agent
  acceptance. The MCP fixture run uses a temporary working directory.
- The signed packaged relay completes MCP initialization and lists its twelve
  base tools. Enabled host groups remain dependent on settings and connection.
- Motchi HUD controller/context tests: 29 pass. They cover voice routing, stale
  targets, explanations, caller tolerance, project isolation and snapshot freshness.
- Swift self-tests, shipped UI lifecycle and original-host render checks, 78 discussion checks, 17 latency
  checks and skill validation pass. The earlier docking/agent UI checks also pass.
- The locally installed host reports a live connected snapshot and detects six
  local clients. This proves collection startup, not six fully qualified
  integrations. It starts with client hooks and local tools disabled.
- After access recovery, the actual icon-only vertical strip, resting character,
  original provider/usage panel, session links and settings were observed. Open
  Motchi opens the shared bubble with a live sound meter. Its pointer is aligned
  with the character; the host lease stays fresh. Ten projects and pcmReady audio
  recover after the final installation. A new full human wake/follow-up/goodbye
  and multi-display trial remains open.
- Reproduced the reported unavailable answer with a healthy microphone. The
  persistent provider connection timed out at 30 seconds while context took
  113 ms; a fresh isolated connection answered in 5.9 seconds. Failed/idle
  connections are now discarded with old-reader callback isolation. The next
  user question reconnects; failed requests are never replayed automatically.
- Voice's former 12-second cutoff now shares the bounded 30-second typed allowance.
  The outer operation remains bounded. Initial prompts supply small verbatim
  evidence excerpts; missing details and saved corrections still require scoped
  tools. Provider error categories are preserved without raw diagnostics.
- Consecutive installed-service English explanation and Chinese follow-up returned
  validated answers in 6.85 / 9.71 seconds (provider 6.694 / 5.744 seconds). This
  verifies the text-to-answer path in these trials, not general provider uptime or
  end-to-end human speech latency. A native Chinese recorded-progress card was
  also visually checked. General explanation routing, timeout recovery and stale
  callbacks pass the targeted regressions.

MHUD-02 through MHUD-07 and VOICE-02/03 remain open for their full acceptance
criteria. The source does not supply the commercial iPhone/Watch/iCloud service.
No calendar APK, marketplace publication, remote checkout or fabricated agent
delivery is included in this update.

## Settings and turn-taking update

The settings-only bridge rejects work submissions, question delivery and approval
decisions. It preserves existing project-memory/milestone controls and validates
all preference writes through the original service. No localhost preview or
network credential is exposed. Built-interface checks cover speed, character,
privacy state, unavailable balance and the shared window.

New connected ordinary questions request one automatic voice turn; typing
cancels that turn’s transcription and automatic activation never unpauses
capture. Processing speech is a single prewarmed acknowledgment. Caller matching
uses a complete first addressed question and quality-duration checks for later
windows; it is still not speaker identification or a two-person acceptance result.

API balances require a fresh explicit selected-provider/credential binding. The
pinned upstream billing schema does not yet provide that binding, so the current
provider shows unavailable. A balance percentage also requires a provider limit;
spend and token estimates are never substituted. Android phone connection is
documented in ANDROID_PHONE.md.

After the user unlocked the Mac, the installed HUD Settings window was checked
through desktop control. The Motchi panel renders the shared controls and its
Voice & conversation page preserves continued follow-ups, Chinese + English,
Relaxed caller matching, Warm/Expressive and 1.25× speed. Capture is running with
pcmReady, wakeReady, no issue and 16 ms audio age. Ten project groups return after
an initial empty cached response; no restart or permission change was needed and
the transient cause is not established.

An authenticated installed-service check of the live project's Chinese next-work
question returned project scope, three valid unfinished priorities and no
summaryUnavailable, providerIssue or validationIssue. It took 27.12 seconds:
context 3.442 seconds and provider 23.305 seconds. The transient test client was
revoked afterward. This is a text-to-answer check, not a human microphone trial
or a response-speed acceptance. The native gear's same-window handoff is covered
by source checks; it was not separately clicked in this desktop verification.

## Settings gear, unknown rings and voice responsiveness

The subsequent native gear click was verified on the installed apps: it hides
the floating conversation and opens the original HUD Settings window. The native
host checks requests every 150 ms independently of renderer geometry/heartbeats;
the companion retains its two-second local fallback. Actual sidebar rendering
shows dashed neutral rings when quota entries are absent. The current custom
provider supplies no ChatGPT quota or verified credit; no numerical balance is
invented.

An early caption had still enrolled the first speech fragment despite the earlier
complete-question policy. Partial checks now explicitly suppress enrollment; the
final question learns the reference and later turns remain compared against it.
The endpoint controller re-reads silence after ASR, and a change event wakes the
desktop dispatcher without waiting for its normal health-poll interval.

Verification: 42 HUD Python checks, 55 caller checks, 71 bilingual turn checks,
27 Mac voice checks, 20 desktop lifecycle checks, Swift self-test, TypeScript,
frontend/native builds and installed gear/ring inspection pass. Both apps are
locally signed with rollback copies. The requested settings/phone/voice changes
match the installed runtime. Two supplemental HUD task/approval-control assets
pass the shipped action and lifecycle fixtures but remain staged: a live managed
task is waiting for approval, so restarting it would discard the reply route.
Capture is pcmReady/wakeReady with fresh audio. These checks do not establish
human speaker/latency acceptance or shorten the previous provider timing.

The settings bridge now also controls the optional read-only private phone
service. See ANDROID_PHONE.md for its separate transport and acceptance boundary.
