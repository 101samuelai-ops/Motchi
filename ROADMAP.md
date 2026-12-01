# Motchi product roadmap

Agreed on 2026-10-25. This is a future-work checklist, not a claim that these features are implemented. Existing source provides partial foundations; each item remains unchecked until its acceptance criteria and relevant checks pass.

The canonical planning checklist is this file. `.progress-pet.json` contains the same stable task IDs for the Motchi progress panel. Keep their completion states synchronized when work is actually verified. New ideas and optional experiments should be recorded outside the active milestone until agreed.

Desktop release scope update (2026-11-16): phone/relay qualification is paused by the user and excluded from the current offer. Existing MHUD-08 identity and unchecked state remain; no phone implementation or pairing was removed. Desktop acceptance, remaining agent/installer gates and the distinction between the canonical checklist and historical chat-folder progress are recorded in [desktop acceptance](docs/DESKTOP_ACCEPTANCE.md).

## Android calendar companion — approved 2026-10-27

The separate Android app uses the Mac over the same Wi-Fi. See [setup](docs/ANDROID.md) and [verified rollout and remaining checks](docs/ANDROID_VERIFICATION.md). No remote approvals or launcher replacement in this release. Optional wake-name listening and Mac microphone fallback are implemented in 0.17 with free local Qwen3-ASR and streaming keyword detection; optional Doubao Speech needs separate API setup. AND-10 remains open for human speech and field validation. See [voice controls and verification limits](docs/ANDROID_VOICE.md).

- [x] **AND-01: Verify the signed Android compatibility app** — Done when: Installation, rendering, touch, microphone and pinned local networking pass on the calendar before dashboard development.
- [x] **AND-02: Add the paired HTTPS Mac project service** — Done when: Share the desktop bridge, group projects once per canonical folder, authenticate/pin devices, revoke credentials and preserve stable asynchronous operation receipts.
- [x] **AND-03: Build the Android project dashboard and discussion** — Done when: Show unknown/count progress, activity, source coverage and freshness; retain project context, drafts, explicit actions and cached offline progress on the older WebView.
- [x] **AND-04: Add local push-to-talk transcription** — Done when: Record only after Start with Stop/Cancel and a 60-second cap; use a separately installed small multilingual whisper.cpp model, clean temporary audio and require editable transcript review.
- [x] **AND-05: Verify private comments and explicit Codex work** — Done when: Save comments without execution; confirm connected/new-chat work, preserve duplicate clarification, exact identities and failed/uncertain delivery without automatic replay.
- [ ] **AND-06: Package and install the Android release** — Done when: Install the signed release with debugging disabled, preserve the calendar, and verify a real progress question, comment and explicit task.
- [ ] **AND-07: Complete calendar and Mac field validation** — Done when: Complete normal Mac startup file-access setup and real sleep/wake, Wi-Fi roaming, power-cycle, multilingual and far-field microphone checks; record limits without claiming a speech accuracy score.
- [x] **AND-08: Offer the three approved Android home designs** — Done when: Settings selects or cycles Companion canvas, Sidekick studio and Bubble lounge; design, colours and primary project choices persist; unknown progress and project drafts remain intact; the signed update installs and layout switching is verified on the calendar.
- [x] **AND-09: Provide easy calendar access over WLAN** — Done when: Install the signed update over WLAN without clearing pairing; provide a quiet Open Motchi notification button, Easy access settings and conditional home-screen shortcut support; verify the button opens the dashboard with the Mac connected.

- [ ] **AND-10: Add optional local wake-name listening** — Done when: An explicit opt-in listens locally for Motchi, shows microphone state and provides pause/disable controls; false activations, project routing, privacy, battery and real calendar microphone behaviour are verified. Push-to-talk remains available.
- [x] **AND-11: Match the pictured dark calendar design** — Done when: The installed app uses the dark Companion canvas, serif speech bubble, compact composer, larger progress circles and stacked Primary/Secondary sections; previous appearance is restorable, all three designs remain selectable, and project pins, pairing and discussions survive the update.


- [ ] **AND-12: Add and validate Doubao speech recognition** — Done when: Official two-pass Doubao ASR is selectable with private Mac API setup, ambient wake detection stays local, corrected transcripts reach the right project, and real English/Chinese speech, pause timing and answer delivery are verified on the calendar.

- [x] **AND-13: Add free local bilingual speech recognition** — Done when: Install selectable Qwen3-ASR on the Mac without speech API credentials, validate English/Chinese synthetic transcription, and use a local streaming keyword detector to activate questions; record real speech acceptance separately under AND-10.
- [x] **UI-01: Show discussion in the main animated character section** — Done when: Render typed and voiced replies with question, scope and source coverage beside the character across the three retained layouts, keep that section on project pages, and verify the installed calendar reply without an automatic communication popup.

AND-12 partial verification: source/protocol/privacy tests, signed 0.16 APK installation and the updated Mac companion pass. The user has the consumer Doubao app only; a Volcengine Speech API key and real speech test remain required. See [setup and limits](docs/DOUBAO_SPEECH.md).

AND-06 rollout: the signed release and live flows are installed/verified. The calendar's userdebug firmware forces WebView inspection on despite the app requesting it off, so the debugging criterion remains open. See the rollout record before treating this device as a hardened release target.

AND-07 partial verification: after user-approved file access, a normal unlocked Mac restart reconnected the calendar and answered a live progress question. Locked startup/login, sleep/wake, roaming, power cycling and real multilingual/far-field speech remain unverified.

## Mac desktop interaction — requested 2026-11-05

- [x] **MIC-01: Keep the microphone active for the running Mac companion** — Done when: Maintain capture independently of the preview, persist explicit Pause against paired restarts, restore it on local Resume, recover a failed helper and verify live capture with the preview closed.
- [x] **UI-02: Animate interaction and open the desktop popup by voice** — Done when: Use real listening/thinking/speaking animation with Reduce Motion, show processing inside Motchi’s bubble, and verify a human wake name opens the same native top-right popup as double right-click with visible speech intake.

- [x] **UI-03: Combine desktop interaction into one clean chat** — Done when: Voice and typed turns, processing feedback and actionable requests share one conversation; project details collapse, controls remain usable, and the source UI and installed Mac update are verified.
- [x] **UI-04: Keep one voice conversation and show visual progress** — Done when: Repeated wake names preserve the current question and visible popup, explicit English/Chinese goodbyes dismiss without disabling the wake microphone, narrow name detection passes selected speech checks, and the installed Mac bubble shows recorded progress cards with unknown/source states.


The signed Mac update passes lifecycle, event-isolation and UI checks, with live Pause/Resume and preview-independent capture. The user now confirms wake opens the native popup. The installed caption/meter correction is accepted: the user confirmed both the meter and recognized words appear in the native popup. See [implementation and runtime evidence](docs/DESKTOP_INTERACTION.md). This does not complete AND-10 or PERS-03.

## Conversation and settings — agreed 2026-11-08

- [x] **CHAT-10: Keep follow-up conversation open and review task additions** — Done when: Automatically answer complete pauses, accept later English/Chinese follow-ups until explicit end/pause, preserve project context, and require an editable exact-chat draft with confirmation and no duplicate/uncertain replay before adding work.
- [x] **PRG-06: Show unfinished work in priority order** — Done when: Checklist requests and default lists omit checked tasks, use grounded priorities/dependencies, preserve full progress counts, and edit only real overall-checklist identities.
- [x] **UI-05: Add core Codex-style Settings** — Done when: The Mac popup and dashboard provide General, Voice & conversation, Character, Projects, Connections, Appearance and Privacy sections with working persisted controls, error handling and usable compact layouts; live Mac settings are verified.

See [conversation controls and verification](docs/CONVERSATION_SETTINGS.md). This increment does not finish alternate characters, notification preferences, speaker identity or calendar voice field acceptance.

## Character customization — requested 2026-10-25

This requirement supersedes dog-only presentation. The proposed build sequence is in [next milestone](docs/NEXT_MILESTONE.md); the initial Mac roster is the original Motchi (default), Shiba, Husky and cat, selected by the user on 2026-11-10.

- [x] **CHAR-01: Separate character assets from project behavior** — Done when: A character registry supplies each character's identity, transparent artwork and supported animation states; the existing dog remains the default; project, checklist and approval behavior share one unchanged controller.
- [x] **CHAR-02: Add a persistent character picker** — Done when: Users can preview and select bundled characters, the selection survives restart, and switching preserves the selected project, drafts, checklist and pending requests; invalid selections fall back to the default.
- [x] **CHAR-03: Verify animation and interaction across characters** — Done when: Every bundled character supports entrance, idle, waiting, celebration and dismissal, follows Reduce Motion, stays transparent and uses the existing top-right placement and announcement timing without disrupting replies.

## P1 — Trustworthy project understanding

- [x] **MEM-01: Remember user preferences** — Done when: Persist language, explanation length, notification preferences and desired initiative; explicit settings take precedence over inferred preferences.
- [x] **MEM-02: Remember project goals and completion criteria** — Done when: Persist audience, goal, milestone, priorities, constraints and an agreed definition of done separately for each project.
- [x] **MEM-03: Remember project decisions and their reasons** — Done when: Record accepted, rejected, deferred and superseded decisions with sources; retrieve the current decision without resurrecting an abandoned approach.
- [x] **MEM-04: Let users inspect and correct memory** — Done when: Provide conversational and visible controls to review, edit, forget and scope memories; changes survive restart and remain isolated by project.
- [x] **CHK-01: Classify instructions, ideas and open decisions** — Done when: Explicit work becomes committed tasks; maybe-statements become ideas; questions become decisions; quoted and rejected suggestions do not become commitments.
- [x] **CHK-02: Reconcile replacements, deferrals, bugs and reopened work** — Done when: Handle changed requirements and regressions without losing task identity or history; deferred and superseded work is outside the active milestone denominator.
- [x] **CHK-03: Resolve semantic overlap with expand, replace or separate** — Done when: Clear duplicates reuse task IDs; overlap is classified automatically as expand, replace, keep separate or skip, with reviewable reasons and persistent corrections.
- [x] **CHK-05: Match tasks and check off completion automatically** — Done when: Compare conversation outcomes to existing tasks without same/different questions, retain distinct scope and match reasons, prioritize recent completion evidence without skipping older history, protect manual corrections, and deliver a signed Android update with review status and Undo.
- [x] **CHK-04: Explain automatic checklist changes and support Undo** — Done when: Show the source conversation and reason for every automatic task change; preserve manual corrections and allow reversible changes.
- [x] **SYNC-01: Process conversation changes incrementally** — Done when: Persist event cursors and compact task/decision history; handle restart, repeated events and partial history without duplicates; show freshness, coverage and sync failures.
- [x] **PRG-01: Track milestone scope and explain progress changes** — Done when: Show completed and total agreed tasks for a named milestone, preserve scope-change history, explain denominator changes and distinguish unknown from zero progress.
- [x] **PRG-05: Show current-request progress and next-project priorities** — Done when: A running request uses its exact AI plan; missing/stale plans remain unknown; ended requests show the overall checklist and grounded next priorities; the connected bubble shows progress first and the signed Mac update is verified.
- [x] **QA-01: Evaluate checklist accuracy and evidence quality** — Done when: Create representative conversation cases and track false additions, missed commitments, duplicates, correction frequency and unsupported completion claims.

## P2 — Natural project discussion and changes

- [x] **CHAT-01: Route natural discussion to the right intent** — Done when: Distinguish status questions, brainstorming, new commitments, changed priorities and deferrals without requiring a mode picker; clarify ambiguous execution intent.
- [x] **CHAT-02: Discuss the impact of proposed work** — Done when: Explain which milestone, dependencies and scope a proposed change affects before commitment; avoid inventing deadlines or effort estimates.
- [x] **CHAT-03: Show checklist and instruction delivery outcomes** — Done when: Distinguish saved-only, sending, accepted, queued, failed and uncertain instructions; route to the exact connected chat/turn and never retry uncertain deliveries blindly.
- [x] **CHAT-04: Keep project identity and connection capability visible** — Done when: Show the selected project beside the composer and its available actions; preserve topic during a discussion and ask when project references are ambiguous.
- [x] **PRG-02: Separate implemented, verified and accepted completion** — Done when: Apply project-specific completion criteria, attach suitable evidence, reopen contradicted work and avoid equating a finished turn with a finished project.
- [x] **CHAT-05: Give source-backed progress and blocker answers** — Done when: Answer what changed, what remains and what needs the user using recorded facts, source links, current milestone and last-update time; identify unavailable information.
- [x] **QA-02: Verify project routing and instruction delivery** — Done when: Test multiple projects, active-turn races, disconnects, stale requests and failed/uncertain sends; measure wrong-project and lost-instruction incidents.

- [x] **CHAT-06: Analyze AI history for project and overview discussion** — Done when: Route named/topic questions, clarify ambiguity, support general and cross-project discussion, retrieve exact-project AI history and requirements before answers, expose bounded coverage, and verify a real read-only provider and calendar overview without silent work.

- [x] **CHAT-07: Give concise natural project assessments** — Done when: Paired typed/voice answers lead with a short practical summary, offer separate explanation/evidence, keep material uncertainty visible, validate exact source references and project identity, and verify a live contradictory-history case and the bundled UI.

- [x] **CHAT-08: Converse and prepare Codex work in the main section** — Done when: Answer ordinary/project questions naturally, retain relevant discussion context, prepare editable exact-project/chat work drafts, require explicit submission, show truthful delivery capability/receipts, prevent duplicate or uncertain replay, and verify the installed Mac preview.

- [x] **CHAT-09: Recover desktop AI access and explain answer failures** — Done when: GUI startup reuses the existing configured provider credential without storing secrets in project files, basic project lists remain available locally, failures explain the cause, and the installed service returns a real answer after normal startup.

## P3 — Returning to work and managing multiple projects

- [x] **RETURN-01: Provide a where-we-left-off summary** — Done when: On request, summarize completed work, current work, postponed scope and the next unresolved decision since the user last checked the project.
- [x] **PROJECT-01: Group related chats under projects and releases** — Done when: Allow several chats per project with separate milestones/releases and user-correctable membership; retain source chat identities and avoid merging unrelated work.
- [x] **ATTN-01: Create a cross-project attention inbox** — Done when: Collect unresolved questions, supported approvals, blockers and work ready for review; show what needs the user and keep dismissed items discoverable.
- [x] **ATTN-02: Prioritize actionable blockers and dependencies** — Done when: Distinguish running, waiting for the user, blocked and ready for review from actual evidence; suggest the next useful action without treating inactivity as failure.
- [x] **ATTN-03: Add quiet hours and selective notifications** — Done when: Support only-interrupt-when-I-need-to-act, project muting, batching and quiet hours; deduplicate notices, retain a history, and keep actionable requests available.
- [x] **QA-03: Measure usefulness and interruption cost** — Done when: Measure time to understand project state, actionable decisions resolved, notification dismiss/mute rates and whether short notices remain recoverable.

## P4 — Deeper personalization and optional enhancements

- [x] **PERS-01: Learn preferences cautiously with user control** — Done when: Suggest preferences from repeated corrections; show what was learned, allow rejection and reset, and never override explicit project instructions.
- [x] **PERS-02: Customize character identity and conversational style** — Done when: Beyond the character picker, offer a name, temperament, concise/detailed tone and animation intensity while respecting Reduce Motion and keeping product states understandable.
- [x] **PERS-03: Express meaningful states through character behavior** — Done when: Use consistent listening, working, waiting and celebrating behavior; preserve transparent top-right presentation and avoid decorative interruption loops.
- [x] **PRG-03: Offer optional effort-weighted progress** — Done when: Keep equal task counts as a clear default; allow reviewed weights, avoid double-counting parent/subtasks and explain weighted progress separately.
- [x] **PRG-04: Offer completion forecasts only with sufficient history** — Done when: Treat forecasting as optional, show its assumptions and uncertainty, account for scope changes and withhold dates when historical evidence is insufficient.

## Working example

> “How is the website doing? Also add tablet support.”

Motchi explains the current milestone and blocker, checks whether tablet support expands an existing layout task, updates the checklist using its automatic scope match, and reports whether the instruction reached the connected chat. Its answer exposes its sources and any uncertainty.

## Research

See [research sources](docs/RESEARCH.md). Research informs the design; the user-approved roadmap determines scope.


## Reliability milestone evidence — 2026-10-27

CHK-04 and SYNC-01 are implemented in source 0.12 and verified by the history-review regressions and isolated browser controls. See [review implementation and checks](docs/CHECKLIST_REVIEW.md). The installed app was not restarted. CHK-01, CHAT-05 and QA-01 have supporting improvements but remain unchecked: separate idea/decision storage, named milestone context and live model accuracy evaluation still need completion.

## Automatic checklist evidence — 2026-10-28

The user now prefers Motchi to decide same/different itself, superseding that question requirement in CHK-03. CHK-05 implements automatic same/different matching and evidence-backed completion. Broader expand/replace lifecycle handling in CHK-03 remains planned. See [0.14 checks and release limits](docs/AUTOMATIC_CHECKLISTS.md). The signed 0.14 APK is installed on the calendar over WLAN; Calendar Mirror confirms the connected dashboard with seven projects. A new task completion on-device remains unexercised.


## Bilingual voice and history discussion evidence — 2026-10-29

AND-13, CHAT-06 and UI-01 are verified in 0.17. The signed calendar and Mac updates are installed, a real all-project question displayed its source-backed answer in the main stage, and the user confirmed “It wakes and answers” after the streaming keyword detector replaced ambient full-ASR wake matching. Twenty Python suites, Android routing/appearance checks, Kotlin tests, lint and signing pass. Broader real bilingual accuracy, false activations, battery and field checks remain AND-10/AND-07; this is not proof of Doubao parity. Milestone/lifecycle/memory criteria in CHAT-05 and other broader tasks remain open. See [speech setup and verification](docs/QWEN_SPEECH.md), [discussion limits](docs/PROJECT_DISCUSSION.md) and [rollout](docs/ANDROID_VERIFICATION.md).

## Concise assessment evidence — 2026-10-29

CHAT-07 is verified in 0.17.1: a short assessment, separate next step/material uncertainty and collapsed evidence are visible in the main calendar character section. Exact references and project IDs are validated; invalid provider output falls back to recorded counts. The live conflict sample, 34 discussion checks, all 20 Python suites and Android build/UI checks pass. Voice accuracy and conversational turn-taking remain open under AND-10; [the proposed voice milestone](docs/VOICE_CONVERSATION_PLAN.md) records the diagnosis and options.

## Mac conversation progress — 2026-11-01

Source 0.18 implements the first local conversation increment and stages a signed Android APK. The user requested Mac testing before calendar rollout, so the calendar is not updated. Nonblocking capture, pause handling, cancellation and text-before-speech are covered by regression/synthetic checks; speaker filtering, echo-aware interruption and human speech acceptance remain pending. AND-10 remains unchecked. See [actual implementation and limits](docs/LOCAL_CONVERSATION.md).

On 2026-11-02 the user requested pausing Motchi recording and testing only on the Mac. A persistent local pause blocks paired reactivation, with an exact-device preview exception capped at five minutes. Extended synthetic English/Chinese continuation tests exposed and fixed hesitant completed-turn misses; both now wait through an unfinished one-second pause and submit once after completion. An exact-project real answer returned in 12.39 seconds. Human conversational acceptance, speaker filtering and field checks remain open under AND-10; no calendar update was installed.

The later physical-microphone speaker-loop test displayed its completed question before analysis and returned a real project answer automatically, with roughly 1.3 seconds from the last detected voiced frame to processing and another 30.4 seconds for the answer. Earlier unclear retries and human pause timing are not covered by that metric. Selected-project follow-ups and bounded discussion context are corrected. Recording is paused again. Instant response and human voice reliability remain unaccepted; AND-10 stays open.


The 2026-11-02 article-driven Mac update combines acoustic completion with bilingual clause/request cues, captions uncertain candidates, preserves a warm ASR worker when speech resumes, and repairs the same question during a bounded pre-answer continuation window. Eleven chosen real-model synthetic sentence cases and paced English/Chinese hold/repair scenarios pass; each repair emitted one final answer after cancelling its premature attempt. A separate real provider assessment took 11.33 seconds. These are not human/main-speaker/full-duplex acceptance results; AND-10 remains unchecked and the calendar rollout is deferred. See [measurements and limits](docs/LOCAL_CONVERSATION.md).


The following human check still reported missing words/no answer. Direct Mac capture recognized greetings with both local engines and exposed delayed first PCM, missing Hello wake variants and the preview's expired-test restart bug. Startup acknowledgment, wake variants, unknown-name gating and explicit bounded test restart are corrected. Human project-question acceptance is still pending; AND-10 stays open.


## Current Mac voice correction — 2026-11-03

Bare Motchi/Chinese wake, early input gain, pinned Silero speech/noise detection, bounded wake startup and real Qwen warmup are implemented. The automatic-project answer-loss race is reproduced and fixed; adopting the returned project retains delayed speech while real project switches still cancel. Explicit failure/cancellation feedback replaces stranded Thinking. Selected synthetic noise-tail endpoints were 746/733 ms; current service transcribed public English/Chinese fixtures and returned a real voice project assessment. Cold recognition was still 9.39 seconds; the following warm request was 0.52 seconds and the full answer took 14.69 seconds. The updated Mac service restarted with eight project groups. A fresh capture stalled; the next warm-start capture stayed continuous during a 14-second check. Human pause/accuracy acceptance and intermittent capture stalls remain unresolved, so AND-10 remains unchecked. No calendar update. See [measurements and rollout limits](docs/LOCAL_CONVERSATION.md).


The subsequent human check displayed words and an answer but required manual Finish. Recognition took 621 ms and answer generation 22.889 seconds. Missing Chinese question cues caused the automatic hold at a 0.4803 acoustic score. Added those cues, complete-request completion after 1.2–2 seconds, and a three-second standalone-statement fallback with unfinished-clause protection. Deidentified regressions pass (78 turn / 56 conversation cases); the installed correction awaits final reload/hands-free acceptance. AND-10 remains unchecked.

The next returned answer still felt slow. Retained diagnostics show processing at 755 ms after speech and another 17.164 seconds in the answer path. Removed a discarded history RPC and bounded voice-only reconciliation waiting to one second while retaining current history, counts and pending-review disclosure. The main section distinguishes question received from preparing a reply, with a settled waveform; new metrics split context/provider latency. Isolated regression checks pass and installed modules are signed. A standalone provider attempt supplied no validated answer or speed comparison; reload and fresh human timing remain pending. AND-10 stays unchecked; no calendar rollout.


The 2026-11-03 reply-responsiveness increment adds bilingual feedback every four seconds, optional short voice reassurance, earlier structured-answer delivery, bounded provider/context waits and explicit connection failures. Isolated cadence, stale-answer, privacy, routing and stalled-provider checks pass. This supports AND-10 but does not complete human wake, turn-taking or voice-accuracy acceptance. See [actual tests and deployment](docs/LOCAL_CONVERSATION.md).

The 2026-11-04 Mac correction adds a bounded 20-second follow-up window after an answer and exact playback-end receipts, so the second question can start a fresh turn without another wake name. Twenty-eight consecutive bilingual fixture checks and nine shipped-player checks pass, including project retention, playback failure, expiry and stale receipts. The user has explicitly enabled the Mac microphone, superseding the previous global pause. Human consecutive-question acceptance and calendar rollout remain pending; AND-10 stays unchecked.

On 2026-11-05 the user requested immediate post-answer listening. Exact playback completion now accepts the next audio frame without an added mute tail, and the browser sends completion without waiting for its start acknowledgement. Thirty controller and ten shipped-player checks pass, including immediately resumed speech and reordered receipts. The existing 20-second window is an opportunity to start a follow-up, not a delay. New installation/human acceptance is recorded in LOCAL_CONVERSATION.md; AND-10 remains unchecked.


## Main conversation and Codex draft verification — 2026-11-05

CHAT-08 is complete on the Mac preview: live Chinese explanation and contextual follow-up, correct project/change draft, editable text surviving reload, truthful tracked-chat/new-chat action, cancelled confirmation without work submission, and source-matched installed modules. Sixty-seven discussion checks, sixteen latency cases, authenticated transport and actual JSON-RPC fixture checks cover isolation, exact active/idle steering, duplicate and uncertain delivery. The broader intent lifecycle, roadmap memory and voice/field acceptance criteria remain open. See [discussion verification](docs/PROJECT_DISCUSSION.md).

## Conversation and Settings verification — 2026-11-08

CHAT-10, PRG-06 and UI-05 are complete for the Mac implementation and controller/UI acceptance scope. Seventeen targeted Python suites, native Swift self-tests, isolated browser controls and Kotlin/unit/lint checks pass. The exact release is signed and installed. The running service restored nine project groups, persisted/restored settings and supplied fresh microphone audio. A real Chinese checklist question returned a validated AI response in 16.0 seconds, with all 124 remaining items from the observed 516-item overall checklist, independently of the active request’s progress. No test work was sent. A fresh human continuous-follow-up trial is requested; broad acoustic and calendar acceptance remain AND-10 and the rollout remains Mac-only. See [details](docs/CONVERSATION_SETTINGS.md).

## Portable desktop and Agensi edition — approved 2026-11-08

The new companion is a separate development prototype. See [verification](plugins/progress-pet/desktop/VERIFICATION.md), [capability matrix](plugins/progress-pet/desktop/INTEGRATION.md), and [commercial release gates](plugins/progress-pet/desktop/RELEASE.md). A native build does not establish human microphone accuracy or complete host compatibility.

- [x] **DIST-01: Refresh the existing skill instructions** — Done when: Both existing skill entrypoints describe verified current checklist, conversation, draft, Settings and approval behavior and pass skill validation.
- [x] **DIST-02: Add transactional project state and expanded MCP** — Done when: Official SDK and store checks verify exact project/run identities, plans, source quotes, history review, protected corrections, Undo, drafts and uncertain delivery.
- [x] **DIST-03: Build and inspect the Mac desktop prototype** — Done when: A separate ARM64 Electron app and review DMG build, render the dog/conversation/progress/Settings and pass isolated UI checks without modifying the legacy app.
- [ ] **DIST-04: Verify human voice on both desktop systems** — Done when: Real Mac and Windows microphones pass wake, bilingual question, immediate follow-up, unfinished pause, noise, Pause and goodbye trials with separated latency measurements.
- [x] **DIST-05: Verify a native Windows prototype** — Done when: A native Windows 11 x64 build passes protocol/controller/UI tests and produces a runnable development installer; human voice remains separate. Evidence: native x64 CI produced the NSIS installer, launched the packaged app and passed frozen MCP exchange on Windows Server 2025; actual Windows 11 installation/voice acceptance remains in the release gates.
- [ ] **DIST-06: Verify each advertised agent workflow** — Done when: Codex, Claude Code and Cursor each demonstrate project events, ordinary questions and confirmed exact-run work pickup with truthful capability limits.
- [ ] **AGS-01: Confirm required-companion marketplace eligibility** — Done when: Agensi explicitly permits the separately installed companion, custom authenticated host and protected in-memory skill use before publication.
- [x] **AGS-02: Prepare the Agensi skill and review package** — Done when: The skill validates, its deterministic text-only ZIP excludes executables/private state, and seller question, draft listing and update instructions are reviewable. Evidence: source 0.1.1 checked against official rules on 2026-11-09; five-file ZIP, seven packaging tests, 13-tool contract check and companion parser check pass. Agensi eligibility/publication remain separate gates.
- [ ] **DIST-07: Release signed installers and official updates** — Done when: Developer ID/notarized Mac and Authenticode Windows installers, verified HTTPS downloads and a protocol-compatible signed update feed preserve customer state.
- [ ] **AGS-03: Choose pricing and publish the approved listing** — Done when: Eligibility, platform and host checks pass before setting the one-time price and publishing through Agensi.

## Codex skill / smart-calendar separation — requested 2026-11-09

Current skill distribution targets the native Codex companion. The earlier portable
Electron/Windows/other-agent work remains preserved as a separate prototype.
See [edition boundaries](plugins/progress-pet/editions/README.md).

- [x] **DIST-08: Separate Codex and calendar product entry points** — Done when: The Codex launch mode retains the native dog/conversation engine without a calendar socket, pairing or LAN discovery; calendar APK and paired transport retain their existing behavior. Verified by isolated local-mode and calendar transport regressions.
- [x] **DIST-09: Export a self-contained native Codex source skill** — Done when: One motchi-codex SKILL.md, launcher and allowlisted source runtime can be extracted outside the repository, build the Mac helper, pass native checks and exclude Android/Electron artifacts. Optional plugin packaging points MCP at its bundled script; no hooks/trust are installed automatically.
- [x] **AGS-04: Prepare the Codex-only Agensi review export** — Done when: One canonical Codex workflow produces a five-file text-only ZIP without scripts, executables or MCP settings; current dependency disclosures and a narrower eligibility question are recorded. This does not complete AGS-01 or publication.
- [ ] **DIST-10: Verify a fresh customer Codex-skill setup** — Done when: A clean supported Mac installs the source/runtime through the intended distribution, configures models with consent, and demonstrates wake, bilingual questions, follow-ups, progress, confirmed work and goodbye with the Codex-only mode. Record permission/setup friction and real latency; existing legacy-app trials do not substitute.


## Shared native agent skill — requested 2026-11-09

The current marketplace target now extends the native Codex companion to compatible
MCP agents, retaining the separate calendar product. See [the skill and capability
matrix](plugins/progress-pet/editions/agents/README.md). Native voice still uses the
configured Codex answer provider; full host and platform parity are not inferred.

- [x] **DIST-11: Connect shared agent tools to the native dog** — Done when: Scoped MCP project/run events, source-backed tasks, comments, ordinary questions and answers appear in the existing native companion; editable additions require native confirmation and exact active-run pickup; isolation, duplicate/uncertain delivery, extracted source build and native UI checks pass. Evidence: 21-tool official SDK, 18 new checks, native/store/UI regressions and extracted signed-helper self-tests pass; host acceptance remains DIST-06.
- [x] **AGS-05: Package the native shared-agent workflow** — Done when: A single canonical skill covers the current usable features and truthful host/provider limits; a deterministic six-text-file export excludes runtime/settings/private data, validates and is reviewable with updated seller disclosures. Evidence: source 0.3.0 / protocol 2 package, tool contracts and references pass; eligibility and publication remain AGS-01/03.

CHAR-01/02/03 are implemented for the native Mac companion: transparent bundled artwork, persistent picker, shared state/animations, chosen-character completion announcements and Reduce Motion pass the shipped-UI fixtures. The signed update is installed. Scoped recorded reports and background request-plan recovery pass their source checks. After file access was allowed, the installed service recovered nine projects and returned accurate English/Chinese reports in 0.093/0.064 seconds, plus an unfinished-only overall checklist in 0.067 seconds. Microphone capture is running with fresh audio. See [verification and limits](docs/PROGRESS_SPEED_CHARACTERS.md). Calendar character rollout and new human voice acceptance are separate.


## Caller focus and natural voice — 2026-11-10

- [x] **VOICE-01: Ignore room speech while preparing an answer** — Done when: Thinking accepts only a new wake call; stale answers/audio are cancelled, the existing conversation stays visible, and controller/runtime checks pass.
- [ ] **VOICE-02: Follow the conversation caller** — Done when: Temporary local speaker matching gates captions and ASR, lifecycle/error tests pass, and a real two-person English/Chinese check demonstrates useful caller filtering without claiming overlapping-speaker separation.
- [ ] **VOICE-03: Offer natural speaking tones** — Done when: Warm/calm/bright English/Chinese voices persist in Settings, preserve answer content and cancellation, and the user accepts their sound and latency on the installed Mac.

The signed runtime is installed. The first restart restored nine project groups and fresh audio; the final refinement restart awaits a macOS file/microphone access check. Source/controller, recorded-model and Settings checks are recorded in [speaker and voice verification](docs/SPEAKER_VOICE.md). VOICE-02/03 remain open for human acoustic and voice-quality acceptance. Broad AND-10 remains open; no calendar APK update or Agensi publication.


The user subsequently confirmed name-only interruption and recovered OS access, but rejected Kokoro as monotone. The expressive-voice refinement adds local Qwen CustomVoice with saved expression intensity; bilingual content, cancellation and UI checks pass. VOICE-03 remains open for the new voice's perceived quality and installed latency, and VOICE-02 still requires a two-person trial. See [current measurements](docs/SPEAKER_VOICE.md).

The expressive update is installed and signed. Its final service check restored nine projects and fresh microphone input (18 ms age), with Warm/Expressive selected. Voice-quality acceptance remains pending; the source tests and a healthy microphone do not establish perceived naturalness.

Native Voice & conversation now offers persistent 0.75×–1.5× speaking speed, including changes during playback. The user confirmed direct sample audio was audible but too slow; perceived quality and latency acceptance remain VOICE-03. This control changes playback pace, not answer-generation speed.

## Project memory and question replies — 2026-11-10

MEM-02/03/04, CHK-01/02/03 and QA-01 are implemented for the native Mac companion.
Project-scoped facts, ideas and decisions retain evidence and protected corrections;
Settings provides inspect/edit/forget, and explicit bilingual memory commands work.
Lifecycle changes preserve identities/history and Undo; deferred/superseded work
is outside active progress. Retained history is re-reviewed once with visible coverage.
Three synthetic live-provider samples matched all 18 expected actions with zero
false additions, unsupported completions, invalid quotes or duplicates in those
samples. This is not a general accuracy guarantee. See [verification](docs/PROJECT_MEMORY.md).

- [x] **CHAT-11: Choose or speak replies to exact agent questions** — Done when: Each question retains its choices, click/type/voice choices reach the exact supported waiting request, unclear speech stays an editable draft, and observed native questions clearly retain their original reply route. Evidence: waiting MCP roundtrip, stale/duplicate/isolation, short bilingual endpoint and actual native UI tests pass.

Named milestone membership, completion-stage acceptance, notification/initiative
preferences, field voice trials and commercial release gates remain open. Shared
agent imports retain inactive scope, but the new native memory/lifecycle actions
are not additional MCP tools or a calendar rollout.

## P1–P4 feature verification — 2026-11-10

The twenty open items in the P1–P4 feature sections are implemented and verified
for the native Mac companion. See [scope and evidence](docs/P1_P4.md) for milestone
tracking, completion stages, reviewed work delivery, the attention inbox, preference
learning, character style, weights and forecasts. The installed app restored nine
projects and fresh microphone audio; an exact-project report with planning context
returned in 455 ms.

The canonical checklist is 67/79 complete. The separate VOICE-02 and VOICE-03
acceptance items also carry the P4 phase tag and still need real two-person and
perceived-voice tests; their source implementation alone does not close them. The
other ten open items cover calendar, customer/platform/host and commercial gates.
Local usefulness instrumentation is implemented; fixture results do not establish
improved human productivity or interruption rates.

The first P4 caller trial reported that the user's own words were ignored. A
follow-up correction prevents stale speaker rejections from erasing resumed
speech and strengthens the short wake reference from a matched first question.
It is installed with passing source/recorded-model regressions; VOICE-02 stays
open for the real bilingual two-person retest, and VOICE-03 for sound/latency
acceptance. See [caller correction](docs/SPEAKER_VOICE.md).

## Separate replies and caller recovery — 2026-11-10

CHAT-11 now has distinct Chat with Motchi and Reply to Codex destinations, with
independent typed/voice replies, drafts and receipts. Caller enrollment and
recovery are refined after continued mismatch feedback. The user accepts the
voice sound, while latency remains unaccepted. Prepared processing audio no
longer competes with real answers for synthesis. Source/UI and recorded-model
checks pass; VOICE-02/03 remain open for the stated human acceptance criteria.
See [verification](docs/REPLY_SEPARATION.md).

## Bilingual retest — 2026-11-11

The user confirms English/Chinese recognition and follow-ups now work; the Mac
microphone-access blocker is resolved and live capture is verified. VOICE-02
still needs an explicit real two-person filtering result. VOICE-03 retains the
accepted voice sound but remains open for latency: a separate installed-runtime
probe shows substantial cold startup time, and the previous live reply had
used a disclosed fallback. See [retest evidence](docs/REPLY_SEPARATION.md).

## Motchi HUD edition — approved 2026-11-11

See [implementation plan](docs/MOTCHI_HUD_PLAN.md) and [prototype scope/evidence](plugins/progress-pet/hud-companion/README.md). The native Mac island is installed; full Agent HUD host migration, expanded adapters and human voice/visual acceptance remain open.

- [x] **MHUD-01: Audit Agent HUD capabilities and ownership** — Done when: Each reference feature has an owner, implementation route, acceptance check and explicit source/release gap.
- [ ] **MHUD-02: Build the movable resting island and minimal conversation** — Done when: Verify real Mac idle, wake, discussion, exact question options, conditional progress, hide/show, remembered dragging and edge docking, displays and goodbye without duplicate entrances.
- [ ] **MHUD-03: Integrate broader agent data with trustworthy progress** — Done when: Import public plans/history with exact project/run provenance and coverage; verify two agents and two projects through restart without duplicates or unsupported completion.
- [ ] **MHUD-04: Deliver persistent discussion with scoped tools** — Done when: Verify factual, analytical, general, cross-project and follow-up answers, cancellation, reconnect and streamed presentation with evidence and no implicit work execution.
- [ ] **MHUD-05: Verify confirmed actions and native reply adapters** — Done when: Verify exact-destination drafts, edits, confirmation, voice question replies, supported approvals and uncertain delivery on each claimed agent.
- [ ] **MHUD-06: Qualify voice continuity and response latency** — Done when: Accept real bilingual pauses, immediate follow-ups, wake-only interruption, goodbye, two-person filtering and separately measured recognition/endpoint/model/speech latency.
- [ ] **MHUD-07: Package the shared host, settings and skill rollout** — Done when: Verify host migration, single capture/approval ownership, install/upgrade/rollback, settings, notices and claimed platforms; keep calendar and marketplace gates separate.
- [ ] **MHUD-08: Verify encrypted phone access away from home** — Done when: Verify direct encrypted Android pairing and a deployed HTTPS relay on Android/iPhone cellular data, with separate status/conversation scopes, exact reviewed replies and task receipts, expiry/revocation and Mac sleep/reconnection. Preserve uncertain sends and original approval owners; never enable the Mac microphone or broaden an existing device scope implicitly.
- [ ] **MHUD-09: Verify Orchestra orchestration and Paper Plane recovery** — Done when: A real project team begins on task submission, survives restart and mailbox loss, and completes planning, development, free-plan snapshot review, feedback and verification with matched delivery receipts.

See [Orchestra and Paper Plane reliability](docs/ORCHESTRA_PLAN.md) for the implementation and live acceptance plan.

### Full public Agent HUD host increment — 2026-11-12

The pinned full source host, native engine and MCP relay are compiled and locally
installed, with original usage/statistics/session/settings/message/customization
implementations. The existing Motchi voice/project owner remains shared through
a primary-display conversation lease and scoped read-only activity context.
The latest UI uses icon-only rest and one bubble/composer; natural ordinary
question replies keep exact scope and full wording. Relaxed caller matching is
selectable. See [native host evidence](plugins/progress-pet/hud-companion/NATIVE_HOST.md).

The source tests pass and live collection starts. The unlocked Mac now shows the
original provider panel, icon strip and attached conversation; microphone capture
and ten projects recover. The answer timeout/reconnection correction passes live
English explanation and Chinese follow-up checks (6.85 / 9.71 seconds). These are
text-to-answer trials; broader human voice and display acceptance remain open. All MHUD-02–07 and VOICE-02/03 acceptance gates remain
open; no extra platforms, all-agent voice/approval parity, private mobile source
or completed history import are claimed. Canonical checklist: 68/86 complete.

### Unified Settings and question listening increment — 2026-11-12

One host Settings window now reuses all companion preference controls through a
private local socket, with a standalone fallback and one authoritative store.
Connected ordinary questions start listening once; typing takes over, Pause wins,
and permissions retain their separate explicit route. Processing speech is one
acknowledgment. Complete-question caller enrollment and duration-qualified
comparison windows reduce false rejection; actual two-person acceptance is open.
Rest/active/completion motion is refined. Next-work recommendation fixtures accept
exact overall unfinished IDs during a running request without changing progress
scope. The real configured provider passed the exact Chinese recommendation
fixture in 13.8 seconds. Credit display requires fresh credential-bound provider
data; the current provider is explicitly unavailable. Android phone setup uses
the existing paired Android client, separately from HUD's quota-sharing protocol.

Both signed local apps and all 59 companion resources are installed. After unlock,
the actual unified Settings and saved voice controls were verified. Capture is
pcmReady with fresh audio and ten project groups return. The live project answered
the exact Chinese next-work question with three validated unfinished priorities
and no fallback in 27.12 seconds (3.442 seconds context, 23.305 seconds provider).
This confirms live text answers; fast response and two-person voice acceptance
remain open. An initial empty cached project response recovered without a restart;
its exact transient cause is not established.
These are partial MHUD-02/04/05/06/07 increments, not full gate completion.
Canonical roadmap/checklist remains 68/86. See docs/MEMORY.md and
plugins/progress-pet/hud-companion/ANDROID_PHONE.md.

### Desktop responsiveness and private phone status — 2026-11-12

The actual native Settings gear now opens unified Settings independently of the
HUD renderer heartbeat. The installed sidebar shows dashed unknown-usage rings
when the provider has no real quota/balance. Complete-question caller enrollment,
post-recognition silence measurement and immediate event dispatch pass regressions;
fresh microphone capture is verified, while human voice/latency acceptance stays
open. The earlier 23.305-second provider delay is not resolved by these changes.

The optional read-only phone dashboard, secure pairing and private Tailscale Serve
integration pass source/mobile fixtures. Tailscale is installed on the Mac; account
sign-in and real Android pairing/mobile-data verification remain pending. MHUD-08
records this separate acceptance gate. Canonical checklist is now **68/87**; no
existing task was newly marked complete. No calendar APK or marketplace rollout.

### Shared husky presentation increment — 2026-11-12

The shared husky is integrated into the native plugin, its source exports and the
actual HUD dock. Posture, hover, real-state question/completion presentation,
keyboard interaction, reduced motion, routing isolation and existing action/dock
fixtures pass. The signed HUD is updated and its lease is fresh with Husky selected.
Both signed apps and the main plugin cache are now updated and activated. The
earlier restart blocker was stale: Codex confirmed the exact owned turns were
completed. The HUD keeps the single front husky throughout conversation; its
short ownership lease hides the companion's rear figures and restores the native
fallback when the HUD exits. Repeated-click, draft/fallback, messaging (55) and
paper-plane (7) checks pass. Settings, managed identities and receipts are
preserved. After the user granted fresh macOS microphone permission, capture
recovered with pcmReady, wake readiness and fresh audio. Live visual and human
acoustic acceptance remain unclaimed. This does not close
MHUD-02/05/06/07 or the voice acceptance gates. Roles and automatic task routing
remain separate pending work. Canonical checklist remains **68/87**.

### Unified questions, role settings and voice recovery — 2026-11-12

Supported ordinary Agent HUD questions now use Motchi’s attributed composer and
original reply owners, with exact-card validation, partial/queued/confirmed/uncertain
receipts and lease-based fallback. Completed agent results appear in Motchi; turn
completion remains separate from project completion. Settings now saves agent
roles and responsibilities for discussion recommendations. Automatic role-based
dispatch is still open under the user’s accepted preference for clear explicit tasks.
Expired-capture recovery, wake-generation isolation and brief question announcements
are implemented. Focused Python/Rust/browser/build/package checks pass, the original
55 messaging and seven paper-plane tests pass, and both signed apps plus all 65
cached companion assets are updated. Live exact-question import/acknowledgment is
verified without sending a synthetic answer. The initial larger-payload socket
failure is fixed and covered by a 100 KB macOS regression. After the user allowed
the fresh macOS microphone prompt, five checks over eight seconds verify continuous
PCM capture, wake readiness, maximum audio age 62 ms and no issue. The answered
question is cleared from both interfaces. Human voice/latency acceptance and
MHUD-02/05/06/07 remain open. No checklist checkbox or task count changes.

### Conversation continuity repair staged — 2026-11-13

Short typed/spoken replies now retain the preceding question's context in source.
Exact project clarification bindings and visible choice buttons replace the
repeated ambiguous voice query. Recent conversation replay survives provider
rotation/reconnection within a 24-message/16,000-character bound. Focused Python,
browser and native build/signature checks pass. Both signed candidates are staged;
the installed apps and cache remain unchanged while the current voice conversation
is open and restart confirmation is pending. Durable long-term dialogue, human
voice acceptance and automatic task dispatch remain open. Checklist stays **68/87**.

### Continuity and short-reply refinement installed — 2026-11-13

The user authorized restart. The staged continuity repair is installed in both apps
and the plugin cache, followed by a shared native-service refinement for short
answers and explicit bilingual follow-ups. Regression tests and a real synthetic
three-turn provider check pass, including context after reconnect (4.52–5.52 seconds
per answer). All 65 app/cache resources match source, signatures and ownership
leases verify, and saved state is preserved. The saved microphone preference was
paused before rollout and remains paused; human acoustic acceptance is still open.
This supersedes the staged rollout status above without closing any checklist gate.

### Typed question delivery and receipts — 2026-11-13

Installed literal typed replies, explicit Motchi discussion, visible delivery
failures and preserved unconfirmed answers in both apps/cache. A real answer reached
Codex but exposed an acknowledgment-envelope mismatch; the installed HUD correction
supports the current response while retaining exact request, owner and turn checks.
Python/browser checks and framed Unix-socket fixtures pass. A fresh human reply
after the receipt correction is still unverified. This is a partial MHUD-05 repair;
completed-turn dispatch and human voice acceptance remain open. Checklist **68/87**.

### Unified coordination and local speech rebuild installed — 2026-11-13

Clear explicit tasks now use role/category and exact-project/chat routing through
Agent HUD's original message owner in source. Ambiguity retains the original task;
uncertain sends never replay. Added editable paper-plane messaging, message receipts,
a longer visible conversation and independent done/monitor notification settings.
Quota answers preserve unavailable data. Local-only voice uses Qwen/MLX, Smart Turn,
one pause policy and adaptive native PCM streaming. See `docs/LOCAL_CONVERSATION.md`.

94 Python integration tests, five socket fixtures, four browser suites, native
self-tests, builds and signatures pass. Both apps/cache are installed with 67
matching resources and preserved saved state. An initial live-question preflight
blocked safely; installation proceeded only after requests cleared. Four reachable
chats verify through the live shared message route. Microphone stays paused.
Checklist stays **68/87**; human voice, durable dialogue, automatic fresh-chat creation
and broad agent qualification gates remain open.

### Passive project notices installed — 2026-11-13

Routine completions, monitoring, checklist and review updates use compact Agent
HUD-style attributed text bubbles without opening chat or enabling capture.
Questions/approvals and explicit user actions retain opening behavior; late answers
do not reopen dismissed conversations. Native/browser tests, visual review and 68
installed/cache resource matches pass. The existing HUD process and saved state
were preserved. Human wake/voice acceptance remains open. Checklist **68/87**.


### Saved answers remain in Motchi — installed 2026-11-13

Historical uncertain-answer recovery now prepares an editable, explicitly sent
follow-up to the same reachable chat through Agent HUD's existing message queue.
Saved answers/receipts are preserved; no expired-question replay or automatic
resend. Current request/disconnect guards, draft persistence, web/native transport,
31 Python tests, three browser suites and visual review pass. All 68 shared app/cache
resources and signatures verify; HUD connections/state remain intact and microphone
Pause is preserved. Human follow-up delivery remains untested. Checklist **68/87**.
See `docs/GITHUB_ORGANIZATION.md` for the verified local/remote source gap and
Agent HUD's current architecture; proposed cleanup and upstream upgrades remain
separate work.


### GitHub product folders and combined skill — 0.19.0, 2026-11-13

The user requested a source publication with a separate `smart-digital-calendar/`
and the existing `plugins/progress-pet/`, including `hud-companion/` and a combined
`SKILL.md`. Source/build/test links are updated; old calendar commands delegate.
Both plugin manifests are 0.19.0. The checkpoint includes the pending native/HUD
fixes recorded above. 127 unit tests, calendar preview/UI checks, skill validation,
packaging and source-path checks pass. This is source organization/publication,
not a new runtime or calendar rollout; no acceptance gate changed (68/87).

### Shared UI and microphone controls installed — 2026-11-13

Motchi now shares Agent HUD's palette/settings primitives, with direct companion
pages in the HUD's single sidebar. Global appearance changes reach both surfaces
without replacing an unfinished role draft. Microphone controls acknowledge their
exact request, show startup/pause/error feedback, and stop capture before bounded
wake-helper shutdown. Saved usage percentages are enabled in Display; unavailable
custom-provider limits remain unavailable. Both apps/cache verify with 73 matching
resources, strict signatures and preserved state. 99 integration tests, voice/UI
regressions and native visual verification pass. Capture remains paused; human
voice acceptance and broader agent qualification remain open. Checklist **68/87**.

### HUD bubble and account connections — 2026-11-14

Installed the actual translucent HUD hover-panel surface in Motchi's conversation,
following per-screen appearance/transparency/width/spacing without dropping drafts.
Settings → Agents now exposes official Codex account OAuth for Motchi's discussion
alongside its configured provider; existing tasks retain their connection owners.
Supported agent account readers show reported free/paid limits and explicit unknowns.
Other client logins and website quota logins are distinguished from execution access.
112 integration tests, five browser suites, built-HUD account fixtures and native
build/signature checks pass. All 75 app/cache resources and saved state verify.
The Mac was locked during restart; the screen lease/native visual check remains
pending until unlock. Real user OAuth/model output and broad agent qualification
remain open. See `docs/ACCOUNT_CONNECTIONS.md`; checklist stays **68/87**.

### Account linking before additional sending adapters — 2026-11-14

The user prioritized official account sign-in, quota readings and incoming status;
additional outgoing paper-plane adapters are deferred. The signed HUD-only update
adds account linking/refresh controls, fresh/stale/expired account status, original
chat activity and explicit unsupported question routes. The existing GitHub free
educational account returned a fresh quota reading in the live UI. The native
companion kept running; saved state, all 75 runtime/cache resources and microphone
Pause are preserved. Eight account-state tests, eight native tests, built-UI
fixtures, type/build/signature checks and native screen verification pass.
The earlier locked-screen visual-verification limitation is resolved. Actual
new-account OAuth, wider agent question/reply parity and existing MHUD gates stay
open. No checkbox/count change. See `docs/ACCOUNT_CONNECTIONS.md`.

### Connection-first setup and sale review — 0.20.0, 2026-11-15

Installed paired native apps/cache with connection → observed limits/local history →
roles/settings. Preserves disabled-client sign-in recovery, drafts and original
request owners; native role changes recheck connection evidence. Fixed stale/retired/
expired conversational quota readings and release-version metadata. Both app updates
are documented as a pair; no production auto-update feed is configured.

Agensi skill 0.4.0 and creator review package prepared against current rules. Installed
plugin eligibility, portable signed/notarized runtime, clean customer tests and human
voice/question acceptance remain open. After unlock the HUD version, account layout,
role navigation and update guidance passed visual review. The user opened the native
bubble, but the inspection tool still timed out; its visual verification remains
pending. File/service checks pass and microphone stays paused. No sale/readiness checkbox is
closed and the canonical total remains **68/87**. See release/README.md within the
plugin and marketplace/agensi/agents/RELEASE-0.20.0.md for the handoff.
