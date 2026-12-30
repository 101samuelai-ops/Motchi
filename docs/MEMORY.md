# Persistent Motchi project memory

## Motchi Hub v0.24.0: 100% Rust in-process backend, unified frontend, Husky-only & no local voice — 2026-12-30

- The user chose to focus on Motchi Hub first (lightweight, efficient, parallel multitasking, low token usage), deferring the phone/iPad app to a thin "allocate task + check progress" client.
- Removed all 42 local voice scripts/tests (`MacMicrophone.swift`, `mac_voice.py`, `desktop_voice.py`, `wake_detector.py`, `motchi-voice.ts`, etc.) and stripped non-Husky characters (`shiba`, `cat`, legacy `motchi` fallback), keeping only the animated Husky (`motchi-pet.js`).
- Unified desktop settings in `Motchi.tsx` (retiring the legacy `dialog.html` iframe) and froze the typed RPC contract in `motchi-rpc.ts`.
- Built `plugins/progress-pet/hud-companion/motchi-core` in 100% Rust (SQLite WAL store compatible with existing `projects.sqlite3` & `conversations.sqlite3`, o200k + BabelTele 3-tier + Decision-Diff token engine, `tokio` parallel `@mention` fan-out, Group Room + Decision Ledger, Orchestra/MRT Map, Skill delivery, `ring` X25519+AES-256-GCM `PhoneCrypto`, and native stdio MCP server) and wired `motchi_workbench.rs` directly in-process inside Tauri—eliminating Python and PyInstaller from `Motchi Hub.app`.

## Hub audit, 2026-12-10

The compact General Chat window now gets its live reply events from the native Workbench bridge. The Mac service uses the shared checklist store for planning, impact previews, and task lifecycle actions. These changes and the verified test gates are recorded in the [audit report](HUB_QA_2026-12-10.md).

## Agent navigation and Android layout

The user wants the horizontal agent strip visible while a desktop conversation is open, including when the right sidebar is open. Each agent has a dedicated General Chat with its own history and draft. The requested Android design uses the same chat-first structure with agent tabs, message bubbles, a sidebar, and a pinned composer.

## Hub conversation actions and update cleanup

The user approved a slash action library in the Motchi Hub composer. Typing `/` opens the menu. The selected action runs through the user's Antigravity conversation and its existing permissions. The GitHub update includes the reviewed agent chat and Hermes changes.

For future macOS Hub updates, verify that the replacement launches and opens the existing user data before moving superseded app copies, installers, and rollback bundles from that update to Trash. Keep the current version, user data, settings, source and older versions the user explicitly asks to keep.

## Chat attachments

The user requested full-conversation drop and a plus picker for desktop file and image attachments, with Files and Photos access on paired phones and iPads. Motchi reads supported document text and passes supported raster images to its Codex vision route. Text-only agent deliveries accept document text. Desktop accepts up to four files, 2 MB each and 4 MB total. Encrypted phone requests accept up to four files and 1.5 MB total. Mac builds bundle the PDF parser with both conversation runtimes.

## Device Connection — 2026-12-05

The user assigned the Device Connection implementation to Antigravity in Orchestrator mode and cloud research and verification to Codex. The worktree implements separate phone and tablet installation and pairing flows. It uses the supplied white-outline icon, an Android APK, and an installable Safari Home Screen client for iPhone and iPad. Antigravity used the existing all-device browser reference. 联通云 shows the 星罗 subscription as Token Plan-Lite. A public HTTPS relay host and physical-device acceptance are still open.

## GitHub skill discovery and Paper Plane parity — 2026-12-02

The user wants public GitHub skill discovery inside Motchi Hub and considers matching backend code sufficient for marking route implementation complete. Skills now has a GitHub tab that uses the user's GitHub CLI login for code search. Results link to public `SKILL.md` files at the revision returned by GitHub. Provider and model eligibility remain separate from the code comparison and exact-chat receipt tests.

## Named-agent replies in Motchi chat — 2026-12-02

Motchi is the user-facing sender for named-agent questions. The Hub and bubble bind each Paper Plane to its originating turn and wait for the exact recipient's linked reply. General Chat uses the General tasks workspace, while a linked chat uses its project. Missing or ambiguous mailboxes leave the request unsent. After a reply, the chat shows the attributed final answer and keeps the receipt with the turn. The live Hermes mailbox and Outlook round trip remain unverified.

## Hub and bubble conversation history — 2026-12-02

The user wants Delete chat in Hub, Clear history in the text bubble, and continuity inspired by Doubao. Hub and the Mac bubble now share the General Chat transcript and model context. The migration keeps saved turns from both prior identifiers. Clearing a conversation removes its saved Motchi turns and summary, updates both views, and keeps agent messages, work receipts, and project checklists. The installed app still needs a signed build and live acceptance. Exact project-chat handoff remains future work.

## Named-agent questions from General Chat

An explicit request such as “help me ask Hermes what…” now uses the named agent's existing task route. The reported turn had instead been stored as a General Chat answer with a provider connection failure. Verified the corrected recipient with an isolated launcher fixture and refreshed the Mac service and frozen Workbench from the installed source snapshot.

## Notch hover and legacy cleanup — 2026-12-02

The user wants the full Notch panel to open on hover near the notch and wants the dog to open its conversation on click. The installed Hub now excludes the dog's clickable area from Notch hover handling. The native-pointer browser regression covers both hover targets and the dog click. The installed dog's accessibility activation showed the text bubble with the microphone paused.

The user approved removing the old Companion-to-Hub launcher, the two-app release packager, and the Electron prototype. The shared project state engine and its tests moved into the current Hub and MCP source layout. The verified Hub and MCP exports carry the same store.

## Mac dog conversation and single install — 2026-12-02

The dog button reached the bundled helper, which expanded its conversation window outside the active Stage Manager set. The managed panel now uses floating, all-app placement above the Hub HUD and becomes the key window on an explicit conversation request. The compositor confirmed the panel was visible after cold and warm accessibility activation while the microphone was paused. Physical click and typing verification remain open.

The login launcher starts the single Motchi Hub application in the user's Applications folder. Rollback bundles are stored in an excluded archive. The prior Motchi HUD path resolves to the installed bundle for existing hooks and agent integrations. The user asked to approve each source removal after reviewing its purpose and impact.

## Mac Notch placement and reopen — 2026-12-02

Motchi stands 12 points to the left of the notch reported by macOS. The saved Simple edge no longer affects that position. On displays with a camera cutout, the resting Notch omits the detached agent marks. Agents remain available inside the expanded panel. Reopening either installed Mac Hub entry raises the running instance and reapplies the HUD window layout. The installed build verified the Notch layout, expanded panel, and launcher handover on the built-in display.

## One Mac app for Motchi Hub and its service — 2026-12-02

The user wants Motchi inside the Hub and reported that both Simple and Notch failed to open. Hub builds now include a managed service that starts on demand, uses the existing settings store, and suppresses its own resting island. The shared HUD reports hit regions again after resize or delivery failure and reads visibility using the same native predicate as its pointer worker. The updated Mac install loaded Notifications and the dog conversation from the bundled service. Both live HUD panels opened through their controls, and Simple was restored. The browser suite covered both modes. Clean-machine and mouse-hover acceptance on other displays remain open.

## HUD dog without Companion — 2026-11-30

The user wants the dog visible within the HUD while Companion is closed. The Mac HUD now keeps its own idle husky when the Companion position update cannot be written. A dog click opens Workbench when Companion is unavailable and uses the native conversation when Companion is already running. Restoring the missing temporary directory brought the dog back with Companion stopped, then both Mac Hub copies were updated with the source fix. The installed dog was visible after restart, and the unaided click behavior passed the browser fixture. The installed standalone click still needs a live check.

The user then reported a brief flash of the tan dog at startup. The dock had initialized its character to the old artwork before the first native update arrived. It now mounts the husky before the first paint and uses the husky when the update has no character. The delayed-update fixture passed, both installed Mac Hub copies were updated, and the husky was visible after restart.

## One Motchi conversation, agent roles and voice recovery — 2026-11-12

The user explicitly requests that supported HUD agent questions and Codex results appear in Motchi’s conversation, agent roles be configurable in HUD settings, and voice conversation become smoother. This increment is installed in both local Mac apps and the plugin cache. Existing managed identities, work receipts, saved preferences, HUD layout/screen configuration and prior candidates are preserved. The new `agentRoles` empty default is the only settings-response addition; the persisted preference file is byte-identical.

A private local question bridge now imports ordinary HUD questions into Motchi’s existing composer, with the agent/project identified. The native WebView acknowledges imported request IDs under a short lease before the HUD hides their duplicate presentation. Losing the connection/lease restores the original HUD controls. Answers bind to the original session, unchanged full card and answer keys; multi-question answers are saved until complete. Submitted, confirmed, rejected and uncertain delivery remain distinct, with durable receipts and no automatic replay. Permission/plan decisions are not accepted by this bridge. Unsupported questions retain their original route and an unsent draft; this is not universal interception of every agent interface.

The host’s conversation feed now retains bounded completed assistant replies and their exact agent/chat/turn attribution for display in Motchi. Historical catch-up does not trigger a new-result popup. Very long results are explicitly labelled excerpts; when only completion metadata is available, the UI says to open the source chat for the full result. Turn completion does not mark a project/checklist complete. The original messaging transport and paper-plane animations are retained.

HUD Settings → Motchi → Agent roles now lets the user assign a role name, responsibilities, work categories and enabled state to Codex or other listed/detected agents. Unfinished role edits survive settings refreshes and agent switching. Saved assignments enter discussion context for recommendations. Automatic role-based task dispatch remains unimplemented; the user’s prior preference to automatically start clear explicit tasks remains an open implementation requirement, not revoked authorization. Saving a role neither connects an unavailable agent nor sends work or grants permission.

Voice fixes retire expired audio without replaying it as the next question, preserve the exact pending-question destination during recovery, and tag wake-worker PCM/results with generations so stale detections cannot reactivate a new turn. New active turns and playback clear the old detector context. Short agent-name announcements yield when the user has already begun answering, and exact playback-end receipts resume capture without an added mute tail. Follow-ups-until-goodbye and existing name/pronunciation configuration remain; broad fuzzy wake thresholds were not loosened. These fixes do not establish human wake accuracy, far-field/noise performance or full-duplex interruption.

Verification: 58 HUD/settings/question/voice unit tests, three Rust bridge/reply-store/socket tests, eight Codex packaging tests, focused existing voice/question/approval/recovery suites, actual-page browser fixtures and the real React lease/fallback fixture pass. Original 55 messaging and seven flight tests pass. TypeScript, frontend and native builds and strict installed signatures pass; all 65 installed/cached companion assets match source. Live validation found and fixed BSD accepted-socket nonblocking inheritance that truncated larger replies; a 100 KB backpressure regression now passes. The HUD settings response bound also accommodates the existing large project snapshot. A HUD-only repair preserved the main companion PID and the exact pending external Codex async-question ID, content and owner. The live question is imported once, reply-capable, attributed to Codex and acknowledged by the native WebView. No test message, answer or permission decision was sent to a live agent.

The user subsequently confirmed allowing the new macOS microphone prompt. Capture recovery is verified without another restart: five health checks over eight seconds all report running capture, `pcmReady`, wake readiness, fresh PCM (maximum audio age 62 ms), and no issue. The service is idle and ready for Motchi / 莫奇; the answered question has cleared from both the HUD and native companion, with no pending approvals. All 65 source/cache resources, strict signatures, saved settings/identities/receipts and fresh presentation/conversation leases still verify. This resolves the permission/capture blocker, not human recognition, endpoint latency or conversation-quality acceptance. No test message or permission decision was sent. The earlier expired 60-second intake was ended only after checking that no live question/approval remained. Desktop computer-use inspection remains unavailable; browser fixtures and runtime projections are not live visual acceptance. Tailscale sign-in/phone pairing remains deferred, T3 remains evaluation-only, and the checklist stays 68/87.

## Single front husky and retained messaging — 2026-11-12

The user reports a second figure flashing behind the front husky on click and asks to keep the front animation while retaining Agent HUD's messaging/paper-plane functions. The cause was overlapping host and companion renderers during their expanded-state handoff. The short host lease now negotiates character ownership: the HUD keeps the front character through the entire conversation, while the native companion supplies the bubble and controls and hides both of its character layers. Loss of the host lease restores the native fallback. Native engagement/question/completion/listening state projects to the front character; repeated clicks keep the same open interaction instead of activating it again. This does not alter message recipients or permission ownership.

The earlier restart blocker was a stale managed-controller status. Authoritative Codex reads confirmed the exact latest turns of both owned chats completed, with no live owner approval or reply-capable question. A newly mirrored desktop question has `source:local` and `canReply:false`; its original Codex owner remains independent of the companion. Both signed apps were safely relaunched and the installed plugin cache updated. The live projection confirms Husky, `characterOwner:hud`, question state and a fresh host lease. The same mirrored question remains present. Managed identities, saved delivery receipts, all settings and HUD app/layout/screen configuration were preserved, with complete rollback copies. Completed managed chats reload as disconnected; no work was replayed or automatically resumed. This supersedes the preceding pending-restart note; it does not fix the underlying stale-status controller bug.

Verification: the actual React dock fixture covers immediate standing, repeated clicks, continuous front visibility, state projection, rest and reduced motion; native browser fixtures cover both rear layers hidden, fallback restoration and draft retention, plus existing actions/docking/UI. Native self-tests, TypeScript/frontend/native builds and strict signatures pass. All 64 installed companion resources and cached plugin assets match source. The original messaging executables are unchanged; 55 messaging and 7 paper-plane tests pass, and live session discovery still reports reachable Codex sessions. No test message or permission decision was sent to a live chat. Desktop computer-use inspection was unavailable, so installed visual acceptance is not inferred from fixtures/runtime state.

After the native executable change, macOS TCC explicitly reported that its previous microphone code requirement no longer matched and requested fresh microphone permission. The user then confirmed allowing the system prompt. The installed service now reports enabled/running capture, `pcmReady`, wake readiness, 53 ms audio age and no capture/provider issue. The HUD ownership lease remains fresh, with the husky idle and disengaged; no questions or approvals are pending in this check. This verifies capture recovery, not human recognition or conversation accuracy. No TCC records or trust settings were changed programmatically. Roles/routing, real voice quality, Tailscale and the unapproved T3 pilot retain their previous status. Canonical checklist stays 68/87.

## Shared husky rollout — 2026-11-12

The user points out that the main plugin and actual HUD still show the previous dog. Confirmed that the earlier husky was connected only to the isolated preview; the HUD dock and native conversation had independent older renderers. The same `motion/motchi-pet.js` now ships in the main native plugin/source exports, fallback island, conversation and React HUD dock, with original character choices preserved. Husky is explicitly selected through the existing appearance settings, retaining all other preferences.

Click/keyboard activation or addressed voice stands the husky; hover/focus only stirs it while prone. A click remains engaged even with the microphone paused. Follow-up pauses preserve engagement, ending the voice conversation or closing the view returns it to rest, and automatic incoming-question listening does not stand until speech arrives. Real waiting-question and completion presentation use the existing owners; they do not send replies or decide approvals. Completion does not restart on repeated snapshots, and reduced motion/hidden-view suspension are respected. The compact HUD uses the same art with a tighter camera.

Verification: the shared-character and actual React dock browser fixtures pass; existing HUD lifecycle, docking and task/approval action browser checks pass; all 42 HUD Python checks, 13 source-package tests, native Swift self-tests, TypeScript and embedded host builds pass. Both installed app signatures verify, and the five changed presentation assets match source and the installed plugin cache. The HUD was independently relaunched, reconnected and published a fresh lease with Husky selected; existing app/layout/screen preferences are identical and no unsaved HUD drafts existed. Native computer-use inspection was unavailable, so live visual acceptance is not claimed; isolated actual-component screenshots were inspected.

The main companion app files are installed for the next launch, **but its existing process/WebView was not restarted or reloaded**. It still owns one active task, with its process ID and both owned-task states unchanged before/after installation. Its currently loaded conversation retains the older renderer until a safe restart. New question/completion projection from native code also awaits that activation. The live snapshot has no pending ordinary question or approval at verification; no decision, work resend, hook trust or policy change occurred. Previous signed candidates and rollback copies are preserved. Do not rerun the one-time installation script blindly. Broader Roles/routing/voice work, Tailscale sign-in and T3 pilot remain pending/deferred as previously recorded; roadmap completion stays 68/87.


## Husky appearance and engagement posture — 2026-11-12

The user accepts the current motion direction for now, requests a husky appearance, and specifies lying down by default, standing on click or when speaking to Motchi. The isolated study now uses a shaded silver-and-white coat, husky mask, pointed ears, blue eyes and four articulated legs. Engagement controls standing independently of expression: clicking or an addressed conversation raises the dog; hover/focus only stirs its eyes/ears while prone. Normal follow-up pauses retain the active conversation, and ending it returns to lying down. Unattended question/completion events retain the resting posture; completion can wag the tail without rising. Repeated clicks keep the conversation open.

The browser preview verifies completed standing/resting transitions, repeat clicks, focus while prone, waiting-question posture, simulated addressed-conversation activation, reduced motion and 736/320-pixel layouts without horizontal overflow or console errors/warnings. A visible character was incorrectly reported as offscreen by the embedded browser; animation suspension now uses page visibility and explicit host pause. Monotonic preview-state revisions reject older host snapshots. This is source/preview work only: microphone activation is simulated, no live companion restart or installation occurred, and Roles/routing/real voice qualification remain open. Existing checklists, staged desktop fixes, owned tasks and original approvals are preserved.

## Unified agent conversation and natural motion — design clarification, 2026-11-12

The user wants Motchi to present connected agents' questions in its own conversation, identify the originating agent/project, return answers through the supported exact-request route, and serve as the shared control/overview with Motchi HUD. They request more natural idle, incoming-question, completion and slight hover-wake animation inspired by Agent HUD. The current report of both false wake activations and missed calls, plus unsmooth conversation, supersedes any inference that earlier limited successes established voice acceptance.

The user explicitly chooses automatic agent selection and immediate start for clear task instructions, asking only when ambiguous. This supersedes requiring an extra confirmation for every clear task instruction; ordinary discussion, advice, inferred tasks and permission approvals remain distinct. Codex is the first agent currently used, and the user requests a Settings page for assigning agent roles. No T3 pilot is authorized by this choice.

The user selects a soft 3D-style pet with an illustrated look and lifelike breathing, eyes, ears, weight and movement. Incoming questions should briefly announce who is asking, show the full question and wait until the user finishes speaking. Name-only wake remains, with recognition of similar pronunciations. Qualify those close variants against ordinary non-addressed speech rather than assuming a lower threshold fixes both false wakes and missed calls. Existing follow-up-until-goodbye behavior remains the target.

Inspection of the pinned public HUD source confirms procedural pose blending (about 300 ms), awake morphing (about 500 ms), a 400 ms question head tilt, and coordinated 400 ms card geometry/opacity transitions using cubic-bezier [0.2, 0.8, 0.2, 1]. Motchi's host-dock SVG still has simpler whole-body breathing and hover-tail motion. A coordinated articulated character, question queue, role-based routing and measured voice calibration are design proposals, not an implemented or accepted update. Preserve existing open roadmap gates, checklist states, live owned connections, drafts and approval owners; no restart or runtime replacement occurred during this design investigation.

An isolated original motion study is now in `plugins/progress-pet/hud-companion/motion/`. It uses shaded vector artwork to explore the selected dimensional illustrated look, with independent head/ears/eyes/body/tail/paws, smooth pose transitions, idle/hover/question/listening/completion states and reduced motion. It is not a rigged 3D mesh or installed runtime integration. The interactive study explicitly simulates requests, replies and verified completion; it has no microphone or task transport. Supported browser inspection verified the awake pose, example question/choice acknowledgment, completion returning to rest, gentle wake without listening, listening presentation, reduced motion and layouts at 736/320 pixels with no horizontal overflow or console warnings/errors. This is preview verification, not user acceptance of the art or any voice/agent-control claim. Roles settings, real question announcements, automatic task routing and wake calibration remain implementation work.

## Continuation reconciliation and T3 evaluation — 2026-11-12

Read the workspace/repository guidance, complete memory, roadmap and baseline before reconciling the installed runtime. Source was clean at 4826306. Strict signatures pass for both installed apps. Sixty mapped companion resources match source; only the staged hud.js/hud.css shortcuts differ. The live service returns 13 chats without a catalog issue. The earlier managed work task remains active; this snapshot has no actionable approval or ordinary question. Preserve that connection and any request still owned by its original chat; no approval was decided, task resent or companion restarted.

The 42 HUD/settings/voice/phone tests and 122 hook/control/conversation checks pass again. The standalone Playwright launch still fails in the process sandbox. A separate isolated shipped-page harness through the supported in-app browser passes 22 assertions in compact 480×620 dark and light layouts: edited confirmed instructions, exact destinations, duplicate/uncertain delivery, MCP draft routing, current approval IDs, explicit decisions and native fallback. These are synthetic UI checks, not real permission grants or agent-host acceptance. A newly signed candidate is staged from the installed app with only the two shortcut resources changed; both it and the earlier candidate retain identical native executable code after excluding signature metadata. The earlier candidate is preserved. Installation remains pending a safe reload after the active managed task is resolved.

Read-only runtime settings showed fresh pcmReady capture and wake readiness, but an expired 60-second listening intake. The existing end-conversation control cleared only that expired intake. The subsequent state is idle, microphone enabled/running, wakeReady, 48 ms audio age and no issue. Warm/Expressive, automatic bilingual recognition, Relaxed matching and 1.25× speed remain saved. This is capture/lifecycle verification, not a new human speaker or latency acceptance result.

The Tailscale app is running at “Join a tailnet — Not connected.” The phone dashboard is disabled with no paired phones. The user explicitly chooses “Continue checks; I’ll sign in later.” Do not start pairing, expose the listener or change existing network routes before setup resumes. Mac/Android account sign-in, HTTPS pairing, mobile-data and sleep/reconnect acceptance remain open under MHUD-08.

Evaluated T3's current official outside-agent MCP documentation and pinned access/thread tool source. It is a viable proposed additional connection via an OAuth-capable client adapter: read project/thread/plan data, then separately qualified confirmed launch/send/interrupt and exact-ID ordinary question replies. The ordinary-question tool explicitly cannot approve permission requests. T3's auto send can start/steer/queue and its new-thread default is Full access, so a future adapter needs explicit delivery modes, durable uncertain receipts and a user-chosen Supervised cap. Recommend a read-only pilot first. No T3 app/command, environment URL, authentication or live integration is established. See docs/T3_CODE_MCP_EVALUATION.md. This is evaluation, not authorization to implement every proposed pilot check.

Canonical roadmap/checklist remains 68/87 with stable IDs and open acceptance gates. The parent historical checklist is preserved. No calendar APK, marketplace publication, hook trust or approval-policy change occurred.

## Work and approval shortcuts — source candidate, 2026-11-12

The user requests execution and approval access “here”; the implementation currently assumes the Mac floating conversation, with target clarification still pending. The compact HUD hid its existing project tools whenever progress was absent. Added a visible Run task shortcut that reuses editable, confirmed work delivery for the exact selected chat, plus a Review approval shortcut to the existing request cards. Connected Codex, tracked/new-chat and MCP draft routes retain their existing owners. Pending requests block new work; opening uncertain receipts never resends them. Approval titles distinguish questions from permissions, and long command details wrap within the bubble. Unsupported native requests retain Review in Codex; conversational text does not grant permission.

JavaScript syntax, diff checks and 122 existing hook/control/work-confirmation checks pass. Added a shipped-browser fixture for task edits, exact destinations, duplicate/uncertain sends, MCP routing, explicit approval IDs, native fallback and light/dark layout. Its browser launch failed under the filesystem/process sandbox; the normal client escalation request is still awaiting approval. The interface checks have therefore not passed yet. A locally signed candidate copies the installed native app and replaces only hud.js/hud.css; it is staged, not installed. No live task or permission was issued, no phone control was added, and no canonical acceptance checkbox was completed. The concurrently added MHUD-08 and 68/87 roadmap state are preserved.

## Desktop responsiveness and private phone status — 2026-11-12

The user requests fixing the Settings gear, visible sidebar rings, faster wake/end-of-question response and Android status access away from home. Their latest order is **finish desktop, then help finish Tailscale setup**. The calendar APK and existing credentials stay unchanged.

The native gear now hides its floating conversation, requests the exact HUD Settings window and falls back locally if the request is not consumed. The HUD checks independently of renderer heartbeats every 150 ms. The actual gear click opened unified Settings. Sidebar icons now retain a dashed neutral ring when the upstream connection has no quota; this was visually checked. The current custom provider supplies neither ChatGPT plan limits nor a verified API balance. A dashed ring means unavailable, never remaining credit.

Corrected an early-partial enrollment bug: captions validate speech without saving a caller reference; the completed first question supplies that reference. Follow-ups still compare to it. Endpoint decisions now use silence measured after recognition finishes, and voice events wake the desktop dispatcher immediately. Regression tests pass. Both apps are installed and locally signed; the requested settings, phone and voice runtime changes match source. Supplemental task/approval-control UI edits pass their fixtures but remain staged because a live managed task is waiting for approval; do not restart and discard that request. Live microphone capture reports pcmReady/wakeReady with fresh audio and no issue. Human false-rejection and timing acceptance remain open. This increment does not remove the previously measured 23.305-second provider delay or establish full-duplex/speaker identification.

A separate read-only phone dashboard is implemented behind private Tailscale Serve. It binds loopback, uses HTTPS on tailnet port 8443, short-lived single-use pairing, hashed revocable credentials and secure cookies. It exposes project/task status only, with unknown-progress and offline states; no conversations, paths, tool permissions, microphone or work controls. Existing Serve routes are preserved and public Funnel is rejected. Source security, pairing/revocation and mobile layout fixtures pass. The official signed/notarized Tailscale Mac installer was verified and installed; Mac sign-in, Android sign-in, real pairing and mobile-data verification are still pending. No real remote connection is claimed.

Added MHUD-08 as an open acceptance item. Canonical roadmap/checklist is **68/87**; existing gates remain open and the parent historical checklist is untouched. See plugins/progress-pet/hud-companion/NATIVE_HOST.md and ANDROID_PHONE.md.

## Unified settings and conversation refinements — 2026-11-12

The user chooses one spoken “Let me check” acknowledgment, then silence until the answer, and an Android phone. Motchi and the HUD now use one Settings window: the original Motchi controls (including project memory, milestones and privacy) are bundled into the HUD, retaining the native fallback if the host is unavailable. Appearance and follow-working-chat preferences join the authoritative service store, migrated from the native view. A private mode-0600 Unix socket supplies only settings/project-preference operations; it exposes no network listener, task sender or approvals. The native gear opens the same host window.

New reply-capable ordinary questions activate listening once, without undoing persistent Pause. Starting to type cancels voice processing for that turn; audio is drained without retaining/transcribing room speech until text mode ends or Talk is explicitly used. Exact question identities and existing unsupported-reply boundaries remain. The question is visual; this does not introduce permission decisions through speech. Processing speech now attempts one prewarmed English/Chinese acknowledgment after 1.5 seconds, skipped if the answer is already ready. It no longer repeats on an eight-second timer.

Caller matching now learns from the first complete addressed question instead of comparing it to a short wake-name embedding. Very short comparison windows cannot veto a clear utterance, while sustained mismatches and model errors remain rejected. Compatible full windows can resolve a marginal whole-utterance score in Relaxed mode without drifting the saved reference. The reference remains ephemeral, and real two-person acceptance is still open. Resting breath/tail motion, attentive head movement and completion bounce/sparkle respect Reduce Motion and motion preferences.

“我们还有，能做什么？” and English next-work questions route as recommendations. During active work they may reference exact unfinished overall checklist IDs, while current-request counts remain separate. The initial context exposes valid priority IDs; fabricated IDs/evidence still fail validation with a non-sensitive diagnostic category. Oversized project-tool reads now retain accepted memory and recorded counts, with explicitly shortened history/task detail, instead of rejecting the complete read. Thirty-five HUD/settings/conversation tests, eighty discussion checks, fifty-five speaker checks, sixty conversation/settings checks, eighteen latency checks, desktop voice lifecycle and native/UI checks pass. A synthetic project through the real configured provider answered the exact Chinese phrasing with valid unfinished-task recommendations in 13.8 seconds. This is a provider fixture, not an acoustic or live-project acceptance result.

API credit presentation accepts only fresh, credential-bound provider balances; percentage requires a real limit. Agent/unknown billing modes show no balance circle. The current API provider supplies no verified balance, so Settings discloses unavailable rather than treating estimated token cost as remaining credit. The pinned HUD balance schema currently has no selected-provider credential binding; a provider adapter is still required to display a real balance for this connection.

Both updated, locally ad-hoc-signed apps are installed with rollback copies. All 59 companion resources match source. After the user unlocked the Mac, the actual HUD Settings window opened the embedded Motchi controls, and its Voice & conversation page showed the preserved bilingual recognition, Relaxed caller matching, continued follow-ups, Warm/Expressive voice and 1.25× speed. Live capture reports pcmReady, wakeReady and 16 ms audio age without an issue. Project discovery initially returned an empty cached response, then recovered to ten project groups without reinstalling or changing permissions; the exact transient cause is not established.

The installed service answered the exact Chinese next-work question for the live Motchi project with three validated unfinished priorities, project scope and no summary/provider/validation fallback. End-to-end time was 27.12 seconds, including 3.442 seconds context and 23.305 seconds provider work. This verifies the text-to-answer path, not fast responses or a new human acoustic trial. Provider latency, real two-person caller acceptance and the broader MHUD gates remain open. Android phone setup is documented in plugins/progress-pet/hud-companion/ANDROID_PHONE.md; no APK/calendar update or marketplace publication occurred. Canonical checklist remains 68/86.


## HUD live verification and answer recovery — 2026-11-12

The Mac access prompts are cleared. The installed native HUD shows the icon-only vertical strip, resting character, original provider/usage panel, session links and settings. Its Open Motchi control opens the shared conversation and live microphone meter. The conversation pointer is corrected to join the character instead of pointing at an unrelated horizontal offset. The host lease is live and ten projects return after restart. These checks do not complete multi-display or all-agent acceptance.

The user reported the recurring AI-service-unavailable message. Live retries reproduced it with healthy microphone audio: context preparation took 113 ms but the persistent answer connection exhausted 30 seconds. The earlier voice-only provider cutoff was just 12 seconds. A separate fresh connection answered the same explanation in 5.9 seconds. The updated controller drops a failed or idle connection, ignores delayed callbacks from its previous instance, and lets the next user question create a fresh connection without automatically replaying the failed request. Voice and typed answers now share a bounded 30-second provider allowance; the outer deadlines remain bounded. Initial project prompts include a small set of exact source excerpts, with full scoped tools and evidence validation retained. Safe timeout/authentication/rate/connection categories replace the generic failure. General explanations no longer become project choices merely through shared checklist vocabulary.

The source matches the installed, ad-hoc-signed app and rollback copies remain available. Consecutive installed-service English and Chinese follow-up tests returned verified AI answers in 6.85 and 9.71 seconds (provider 6.694 and 5.744 seconds), without the unavailable fallback. A Chinese recorded-progress card was also visually observed in the native bubble. These are text-to-answer checks, not new human microphone or speech-output latency acceptance. After the final restart, all ten projects and fresh pcmReady audio returned without a catalog/capture issue. An expired listening turn was cleared without pausing the microphone.

29 HUD/controller/context tests, 80 project-discussion checks and 17 latency checks pass, along with the affected shipped UI/docking checks. Canonical checklist stays 68/86; MHUD-02–07 and VOICE-02/03 retain their complete acceptance criteria. No calendar update, marketplace publication, new hooks or approval-policy changes.


## Full Agent HUD source host and unified voice — 2026-11-12

The user requests broader tolerance for their own voice, dog/provider icons without labels, one conversation/composer with no visible history, natural voice answers to Codex questions, and the full public Agent HUD functionality. The latest single-bubble preference supersedes the earlier separate Chat/Reply tabs.

Relaxed caller matching is now the default (.30 match/.18 clear mismatch), with Balanced available. Every bounded window is checked; short uncertain fragments are kept, and accepted follow-ups do not drift the caller reference. Three public same-speaker segments scored .849/.780/.322 and all passed Relaxed; this is fixture evidence, not two-person human acceptance. Natural replies preserve the whole spoken answer and qualifications, bind exact question/project identity at activation, reject stale/replaced targets, and keep explanations read-only. Ambiguous choices and observer-only Codex questions remain editable unsent drafts. Supported Motchi MCP/owned-task questions still use their real reply routes; permissions retain explicit trusted controls. Updated skill instructions prefer those supported question routes.

The compact native interface was installed and visually checked earlier in this increment: character + agent mark, one attached bubble and one composer, with no Chat/Reply tabs. The full pinned Agent HUD source is now staged reproducibly with narrow Motchi overlays, compiled and ad-hoc signed as a separate Motchi HUD app, with original engine/MCP/usage/statistics/session/settings/message/customization implementations and retained notices. Restricted Clawd sprites are excluded. The host runs from the existing Motchi support directory with isolated data; its initial live snapshot is connected and detects six local clients. Hooks and local tools start disabled. This is source functionality and collection startup, not universal agent qualification or the private iPhone/Watch/iCloud product.

A short presentation lease attaches the existing native conversation to the primary HUD's measured position, reflects the selected character/microphone preference and restores the original island on expiry. Capture and project state remain in one existing service. The installed host is launched once when the companion opens; closing the host does not trigger a restart loop. Scoped Agent HUD activity is available through Motchi's existing context reads, excluding credentials/accounts/unrelated projects; usage and idle state never complete checklist items. Importing all upstream public plans/history, extra hook voice replies and broader adapter acceptance remain open.

253 upstream Rust tests, 173 UI tests, six MCP tests, seven installer tests and fourteen plugin tests pass. The packaged MCP relay initializes and lists twelve base tools. Twenty-five Motchi HUD/context tests, Swift self-tests, shipped-controller UI checks, discussion/latency regressions, edition packaging and skill validation pass. The initial locked-Mac verification blocker was subsequently cleared; current live findings and answer-recovery limits are recorded above. See plugins/progress-pet/hud-companion/NATIVE_HOST.md. MHUD-02–07 and VOICE-02/03 remain open; the canonical checklist remains 68/86. The parent historical checklist is unchanged. No calendar APK or Agensi publication occurs.


## Island edge docking — 2026-11-11

The user confirms real dragging works and requests Agent HUD-like docking with the long side against the screen edge. Added remembered left/right vertical docking (72 × 292) and top/bottom horizontal docking (292 × 72), a 26-point snap range, drag-away detachment, inward-opening conversation and reset of both position and orientation. The dog and microphone/Hide controls remain upright. A floating island near the bottom opens above rather than overlapping its conversation. Usable display bounds respect the menu bar and system Dock.

Native geometry/self-tests and shipped UI lifecycle/docking checks pass, including negative-coordinate display fixtures, controls, Chinese typing and layout overflow. Docked fixture screenshots were reviewed. The ad-hoc-signed update is installed with a rollback copy, preserving existing app identity, pairing and voice preferences. The restarted service restores ten projects without a catalog issue and pcmReady audio at 43–83 ms age. The user confirms both edge docking and detachment work. Real multi-display behavior and the full MHUD-02 acceptance criteria remain open; broader Agent HUD parity and response-latency acceptance also remain open. The parent historical checklist is unchanged.

The user then requests replacing the island's fixed Motchi label with the agents Motchi handles, using Agent HUD's icons. The label now uses actual Codex chat identity or explicitly registered MCP agent identity, prioritizes the selected agent, and groups multiple chats under one mark. Up to three icons are visible, with overflow and hover names/counts; unknown agents use a generic mark, and folders alone do not imply an agent. Thirty upstream provider PNGs are embedded unchanged as text data URLs, with the adapted alias/tint map, Apache-2.0 license, MIT icon attribution, original notices, hashes and modification record bundled in runtime/source exports. Restricted Clawd artwork is excluded. Identity/grouping, icon decoding, multiple-agent layout and package checks pass. The signed update is installed and all 56 resources match source; a native screenshot verifies the Codex mark/label and ten projects reconnect. After the user allowed the macOS microphone prompt, the installed service reports running capture with pcmReady audio at 86 ms age, English/Chinese automatic language selection and “Ready · say Motchi / 莫奇,” with ten projects and no capture/catalog issue. This verifies permission recovery and wake readiness, not a new human conversation or response-latency acceptance. This adds visual identity, not unverified collectors or agent-control capabilities.

## Movable Motchi island — first implementation, 2026-11-11

The user approves the HUD direction with a freely movable/hideable island, a lying-down resting character, minimal Apple-style conversation, conditional progress and exact Codex question options. Natural endings must work; discussion should use real reasoning/context tools. They prefer one or two sessions and at most ¥50 in token spending. The agent cannot enforce or verify a yuan billing cap; keep calls focused and do not invent a monetary conversion.

The native Swift/WebKit island is implemented and installed with a strict ad-hoc signature check and rollback copy. It reuses one existing Python bridge/microphone owner, preserves pairing/preferences and the prior Mac presentation, and adds remembered/clamped positioning, Hide/Show/reset, adaptive conversation height, resting variants, scoped question/voice replies and existing confirmed work controls. The attempted Rust/Tauri dependency fetch exhausted disk space. Only that attempt's generated build/toolchain folders were removed; the pinned research source and repository history remain. Full Agent HUD host/adapters/statistics are not shipped by this prototype.

The HUD discussion uses a separate persistent Codex app-server session and two bounded public-context read tools, with exact project scope, cancellation, ephemeral bounded thread retention and no action/permission gateway. Existing external-agent MCP remains. Configured Codex providers/API credentials stay in Codex. Two real-provider fixture questions used the tool and retained follow-up context (11.97 s and 10.28 s); fast recorded progress returned one real project card in 0.25 s. These are not end-to-end voice guarantees. Ten projects recovered, with fresh pcmReady microphone audio. The installed native resting island was visually captured.

The user confirms waking opens the island but reports dismissal failure. The live microphone had 62 ms fresh audio and caller rejection. Added a five-second maximum, local-only exact-goodbye fallback after a stable pause for rejected/uncertain voice; it can only dismiss, never publish rejected speech, answer an agent, send tasks or grant approvals. Processing/playback still requires wake interruption; cloud recognition and targeted agent answers do not use this fallback. Eleven new tests, caller/turn/microphone regressions, native/UI/question-card checks and source packaging pass. Correction is installed. The user confirms dismissal now works but reports slow responses. The initial discussion prompt now sends a small project index; full retrieved history/memory remain accessible through scoped tools before project-specific claims. A fixture verifies over 90% less initial payload with exact evidence retained; installed end-to-end speed improvement is not yet established. Multi-display and latency acceptance remain open. See plugins/progress-pet/hud-companion/README.md and CAPABILITIES.md.

MHUD-01 is complete for the source/capability audit. MHUD-02 through MHUD-07 remain open against their full acceptance criteria. Existing roadmap entries and the parent workspace historical checklist are preserved. No calendar APK or Agensi publication is included.


## Agent HUD product direction — proposed 2026-11-11

The user wants Agent HUD's graphic design, desktop bar and capabilities incorporated into Motchi, reusing stronger overlapping components and skills. Calling Motchi should make the character emerge from the bar and answer; the user also requests a stronger Codex/MCP connection for agent-like discussion. The current native answer path already uses Codex but starts ephemeral structured requests with configured MCP/plugins disabled; shared-agent MCP and owned-task app-server controls already exist. The proposal is a Tauri/React HUD host with retained Motchi Python services, a persistent selected-tool discussion controller, evidence-backed project progress and user-confirmed delivery. Existing confirmation-before-additional-work and separate agent-reply UI remain applicable.

See docs/MOTCHI_HUD_PLAN.md for the proposed milestones, reference capability boundaries and acceptance checks. This is a plan only: no application source, running service, agent configuration, microphone state or release was changed. The canonical roadmap/checklist remains unchanged; these milestones are not marked implemented. Upstream source/release differences, restricted artwork, platform qualification and Agensi eligibility remain explicit.

## Bilingual caller retest and microphone recovery — 2026-11-11

The user confirms English and Chinese questions/follow-ups now work after the caller correction and reports allowing the macOS microphone prompt. Authenticated service checks show nine projects, no catalog issue, running capture with pcmReady and fresh audio at 23–101 ms. This resolves the pending microphone-authorization check and confirms the reported own-voice rejection is no longer reproduced in that user trial. It does not establish a real two-person filtering result; that clarification is pending, so VOICE-02 stays open.

The live service's last speech status disclosed fallback to the basic local voice. A separate probe of the exact installed expressive runtime generated both English and Chinese successfully without fallback: first request 23.624 seconds including cold model load (2.985 seconds generation), then 3.518 seconds warm (3.510 seconds generation). Audio was generated for diagnosis, not played or substituted into the user's conversation. The last live fallback's cause is not established by this probe. Sound was accepted previously; cold-start and complete spoken-response latency still need improvement/acceptance under VOICE-03. No runtime change or restart occurs in this verification turn.


## Separate Codex replies, caller recovery and speech delay — 2026-11-10

The user reports continued “unclear / doesn’t match” rejection, requests separate Codex replies and Motchi chat, and says voice sound is okay but delay needs improvement. Added separate destination tabs, exact-question text/voice inputs and receipts, independent drafts/history, snapshot focus retention and cancellation when leaving a targeted reply. Normal Talk always addresses Motchi. Permission discussion preserves the existing approval route.

Short wake fragments no longer establish hard caller references; the first sufficiently clear addressed question can enroll. Repeated rejection can recover on a deliberate new wake without repeated entrance, with a visible relearn action and distinct model-error feedback. Fifty-five caller checks plus actual recorded same/different-speaker fixtures pass; this is not new human acceptance. Processing speech now uses prepared public phrases and cannot queue synthesis ahead of the answer. Bilingual preparation took 19.34 seconds once; cached feedback returned in under 1 ms, and two short full answers synthesized in about 3.75 seconds after warm-up. Full spoken-response latency includes additional recognition and answer-model time. Warm/Expressive/1.25× remain unchanged. Source/UI/conversation/permission regressions pass. VOICE-02 stays open; VOICE-03 sound is accepted but latency remains open. The signed installation matches all 49 source resources and restores nine projects. The final reload is waiting in macOS microphone authorization; a prompt check and real caller retest are pending. See docs/REPLY_SEPARATION.md.


## P1–P4 feature completion — 2026-11-10

The user requests finishing P1–P4. Implemented twenty open feature-section criteria in the existing combined native Mac app: preferences; release task/chat membership and scope history; completion-stage evidence and criteria; natural intent and reviewed work impact; exact-turn durable delivery; source-backed and since-last-check summaries; a recoverable attention inbox with grounded action states, quiet hours, batching and project muting; private usefulness measures; cautious preference suggestions; character display name, temperament and intensity; reviewed effort weights/parent groups; and optional evidence-gated forecasts. Settings adds Milestones and Attention alongside its seven existing sections. Editing a work draft requires refreshed impact/destination review. Priority/deferral instructions do not create extra implementation tasks.

All 25 affected Python suites pass, including 74 planning/preference/attention checks and 13 delivery scenarios with zero wrong-project/lost-instruction incidents in those fixtures. Native DOM/layout/self-tests, 18 shared-agent and eight Codex-edition checks pass. A synthetic case through the real read-only provider produced all four expected verification/acceptance/deferral/priority actions with valid quotes in 11.92 seconds. These are bounded checks, not a general accuracy or productivity claim.

The exact update is installed and ad-hoc signed, preserving app identity, pairing, local models and enabled microphone. Nine projects returned without a catalog issue; microphone audio age was 94 ms. An authenticated recorded-status question returned the exact project and planning context in 455 ms. Speaking speed remains 1.25×. Canonical roadmap/checklist: 67/79 complete. VOICE-02/03, also tagged P4, still need human two-person and perceived sound/latency acceptance. In an actual Motchi question the user reported caller filtering needs improvement, specifically that their own words were ignored. Fixed stale preview/endpoint rejections discarding newly arrived speech, retained short uncertain fragments, and strengthened the wake reference once from an already-matched first question. Forty-eight targeted and 306 conversation regressions pass. Real recorded comparisons accept the same speaker, retain a short uncertain fragment, and reject different English/Chinese voices; this is not a passing human two-person trial. Ten other calendar/customer/platform/host/commercial gates remain. No calendar or Agensi publication occurs. Parent historical work is preserved. See docs/P1_P4.md.


## Project memory, checklist lifecycle and answerable question cards — 2026-11-10

The user chose project memory/checklist reliability as the next group, then requested question options, Codex synchronization and voice answers. Added exact-question choice cards and an explicit Answer by voice action. Unambiguous English/Chinese labels/ordinals return through the real pending MCP/owned-agent request; other speech stays an editable reply draft. Built-in Codex observer questions now retain choices but still require their native control. Future skill questions prefer the supported Motchi MCP route. No synthetic permission/native-tool response is created.

Native project memory stores goals, audience, milestone, priorities, constraints, completion criteria, ideas and sourced decisions. Settings → Projects and explicit bilingual memory commands support corrections/forgetting with project identity and revisions; forgotten/protected records resist historical replay. Checklist scope supports defer/resume, expansion, replacement, regression reopening and atomic protected Undo. Inactive scope leaves active counts without deleting history. A one-time incremental replay classifies retained old history; unavailable history remains unknown. The seven selected MEM-02/03/04, CHK-01/02/03 and QA-01 criteria plus new CHAT-11 are verified in source/tests, bringing the canonical roadmap to 47/79 complete. Named milestone scope, completion stages, notification/initiative preferences and field/release gates remain open.

Three live-provider synthetic samples matched 18/18 expected actions with no false additions or unsupported completions in those samples. Controller, source/export, native self-tests and actual UI checks pass. The nine earlier pending spoken-summary edits are deliberately included after review and regression checks, preserving next-step/caveat content. The parent historical checklist is preserved. The exact signed update is installed; its restarted service exposed ten project memory views with no catalog issue and fresh microphone audio (23–63 ms). A real Motchi MCP question returned the user’s “Voice reply worked” answer to this Codex run. See docs/PROJECT_MEMORY.md for exact scope, limitations and rollout evidence.

## Speaking speed control — 2026-11-10

The user could not hear the embedded voice samples, but confirmed hearing direct Mac speaker playback and said the new voice speaks too slowly. Added a native Voice & conversation → Speaking speed selector: 0.75×, 1×, 1.15×, 1.25× and 1.5×. Fresh installations default to 1×. The saved numeric preference applies through the native player to expressive, basic-local and system fallback audio, including a reply already playing, without regenerating text or speech. It changes playback speed, not thinking/synthesis latency. Voice-quality/latency acceptance remains open under VOICE-03.

Native player checks, persisted/invalid numeric preference checks, the actual Settings selector and follow-up/cancellation regressions pass. A test fixture race was removed by suppressing its automatic endpoint queue when it manually assesses the endpoint; no production turn-taking rules changed. The signed update is installed; authenticated Settings saved/read back 1.25× and the voice snapshot carries that rate. This is an initial suggested preference in response to slow speech, not a user-selected exact speed. Native self-tests, 147 targeted Python checks, Settings UI and 26 edition/export tests pass. After the user allowed the macOS prompt, three authenticated checks confirmed running microphone input with 17–70 ms audio age, wake detection ready, nine projects and no reported capture/catalog issue. Warm/Expressive and the saved 1.25× rate remain selected. This verifies permission recovery and configuration, not a new human quality acceptance. Deployment verification is recorded in docs/SPEAKER_VOICE.md. Preserve the nine pre-existing pending spoken-reply edits. Calendar APK and Agensi distribution are unchanged.


## Expressive voice refinement — 2026-11-10

The user confirms wake-only interruption works (“Yes—only the name interrupts”), rejects the previous Warm & friendly voice as robotic/monotone, and allows the macOS access prompt. The recovered installed service showed nine projects and fresh microphone audio (73 ms age); its output engine was local Kokoro, not a system fallback.

Added optional local Qwen3-TTS 1.7B CustomVoice (MLX 4-bit) with instruction-conditioned emphasis, intonation and rhythm. Warm/calm use the stock Serena voice; bright uses Vivian. Native Voice & conversation now offers Subtle/Natural/Expressive, defaulting to Expressive. Models stay in private support storage, are pinned by hashes, and run offline with no cloning. Warmup is background-only. Complete audio is validated before playback, cancellation never falls back, and genuine failure is disclosed when falling back to basic local/system speech. Existing wake/caller/confirmation boundaries remain.

All six tone/language samples generated successfully. English local readback retained all words; Chinese retained counts, caveat and question, transcribing the sentence particle 啦 as 了. Warm model generation took 5.48–7.47 seconds for 8.24–12.08-second clips on the 8 GB M2 Mac; the app still plays a complete WAV rather than streaming the first chunk. Six new contract tests, 340 released conversation/speaker checks and actual Settings UI checks pass. Samples are offered for human assessment; VOICE-03 stays open until perceived sound and installed latency are accepted, and VOICE-02 still needs a two-person check. The exact signed update is installed; after startup it restored nine projects and fresh microphone input (18 ms age), with Warm/Expressive selected and no reported speech or catalog issue. Eighteen shared-agent and eight Codex-edition export tests pass. Rollout verification is recorded in docs/SPEAKER_VOICE.md. Preserve the nine pre-existing pending spoken-reply edits and the parent historical checklist. No calendar APK or marketplace publication is included.


## Conversation caller and natural voices — 2026-11-10

The user chooses “Follow whoever calls Motchi for that conversation” and “Warm and friendly.” Ordinary speech must be ignored while Motchi thinks; only a fresh name call interrupts. Implemented wake-only processing, cancellation without repeated entrance, local ephemeral CAM++ caller matching before captions/ASR, and optional bilingual Kokoro speech with warm/calm/bright presets in native Settings. Speaker references clear on goodbye/Pause/new call and stay out of files. Missing models are visibly unavailable; configured model failure rejects speech. Short/overlapping speech remains uncertain and is not identity authentication or full duplex.

Thirty-seven targeted checks, microphone/conversation/portal regressions and shipped Settings controls pass. Real recorded-model comparison accepted the same speaker and rejected two different fixture voices; warm matching took about 168–198 ms. Six tone/language outputs are generated; local retranscription preserves warm English/Chinese sample content. Natural synthesis adds about 4–6 seconds for the short measured samples while text remains independent. The first scoped signed restart restored nine projects, caller focus on, warm tone, wake readiness and microphone audio at 70 ms age. The final restart after numeric/short-wake refinements loaded both models but is waiting in a project-file open and has no first microphone frame; a macOS access-prompt check is pending. Installed runtime resources match published commit 3e60c00. Human two-person, interruption and perceived-voice acceptance remain open. Models are separately installed in private support storage. This supersedes ordinary thinking-phase continuation repair, preserves the nine pre-existing spoken-reply edits and parent historical checklist, and makes no calendar APK or Agensi deployment. See docs/SPEAKER_VOICE.md.


## Accurate request reports, faster status and four characters — 2026-11-10

The user confirms the initial roster: original Motchi (default), Shiba, Husky and cat. The native picker now persists this choice, keeps project/chat/draft/permission/microphone state intact, uses transparent shared animations and applies Reduce Motion. Completion announcements use the chosen character at the existing top right for 1.5 seconds. CHAR-01/02/03 are complete for the native Mac implementation and UI verification scope; calendar rollout is separate.

Single-project “overall”/“整体” questions no longer route to all projects. Active progress uses the exact request's published AI plan, then returns to the overall checklist after it ends. Where a local tracked Codex run lacks a plan, asynchronous read-only review can recover concrete public assistant commitments and exact outcome evidence from only that run. Structured plans win; recovered plans are labelled, partial sources stay unknown, late results cannot attach to another run, and this view never mutates the overall checklist. Simple factual status/checklist reports avoid the answer-model wait, disclose pending history review and prioritize recorded unfinished tasks; analysis, recommendations and general chat retain history-backed AI reasoning.

The pre-update live question took 9.590 seconds and incorrectly returned nine project cards. Twenty-eight new checks and staged-source progress/discussion/latency/conversation regressions pass. Real provider recovery found one broad current commitment in 9.063 seconds without inventing granular completion. The native startup stall was traced to a receipt read before the event loop; project/receipt reads now run off the UI thread. A blocked FIFO receipt fixture permits startup and Stop in 0.54 seconds. Native self-tests, four-character/progress/settings UI and 18 shared-agent plus eight Codex-edition checks pass.

The scoped update is installed and signed, preserving launch identity/configuration, pairing and microphone preference. After the user allowed file access, the service was restarted for the changed Wi-Fi address and recovered nine project groups. The final live recorded reports took 0.093 seconds in English and 0.064 seconds in Chinese for the exact selected current request (0/3); an ended request used its overall 11/13 checklist and showed only the two unfinished tasks in 0.067 seconds. Fresh microphone audio arrived at 59 ms age with capture enabled/running and no reported issue. The Chinese “进度怎么样/如何” routing correction adds four tests (32 request-report checks total), while analytical improvement questions retain AI reasoning. These are service/report timings, not end-to-end speech latency or a new human recognition trial. Preserve the original nine pending spoken-reply edits and parent historical checklist. Details are in docs/PROGRESS_SPEED_CHARACTERS.md; no Agensi publication occurred.


## Shared native MCP agent skill — 2026-11-09

The user expands the Codex companion skill to other compatible AI agents while keeping the calendar separate and retaining all currently usable native Motchi features. The current canonical workflow is plugins/progress-pet/editions/agents/skills/motchi-agent-companion, version 0.3.0, protocol 2. Its four references inventory the actual dog, voice, unified bubble, conversation, project/checklist, confirmed-work, questions, Codex-specific approvals/steering and Settings capabilities. Existing Codex-only and portable/Electron sources are preserved; this implementation does not switch the native UI.

Added 21 official-SDK local stdio tools with fixed per-connection agent identity and explicit project roots. The existing native dog now shares transactional agent plans, supplied-history evidence, persistent comments/messages, protected checklist corrections/Undo and ordinary question routes. Other agents can display answers in the same bubble and pick up user-confirmed editable work for the exact active conversation/run. Pending pickup is atomic, offers once and retains uncertain delivery. No generic approval, forced steering, confirmation or microphone-enable tool is exposed. Native Codex retains its supported owned-task/trusted-hook controls. Generic history review is performed by the active skill using supplied visible messages; unavailable histories are not fabricated. Shared checklist imports are read-only and preserve newer agent changes when unrelated legacy tasks change.

Independent typed/voice reasoning in the native helper still needs the customer's existing configured Codex answer connection. Other hosts can supply their own text answers through MCP, but that does not connect their model to live voice or speak display-message text. The native UI/voice remains macOS-only; source portability and standard MCP handshake are not complete Windows/Linux or Claude Code/Cursor acceptance. Local model setup, fresh-customer microphone trials, real advertised-host demonstrations and production signing/downloads remain open.

Eighteen new core/adapter/SDK/export tests, 21 portable engine checks, eight Codex-edition checks and three native UI fixtures pass against the isolated staged source. Its existing regressions pass 51 portal, 20 desktop voice, 16 microphone-policy, 17 paired-wake, 49 conversation/settings, 31 request-progress and 67 discussion checks. The separately extracted 47-file source builds an ad-hoc signed native helper and passes strict signature verification, all 21 native self-tests and an official SDK exchange through its own launcher. The six-file paid text ZIP, tool coverage and skill validation pass. This is source/controller/packaging verification; no installed app restart, microphone activation, calendar migration or new human speech/agent-host trial occurred.

Current seller notes are plugins/progress-pet/marketplace/agensi/agents/README.md. Agensi's installed-plugin exclusion still leaves required-companion eligibility unconfirmed. The proposed arrangement uses the buyer's authorized agent as the skill consumer, sending only project events/outputs to Motchi; no custom Agensi host or redistribution of paid instructions is needed. The narrower seller question is prepared, not sent. Runtime code/dependencies/models/settings remain out of the six-text-file review ZIP. GitHub versioning and reviewed Agensi skill uploads are separate update channels; no listing, purchase or marketplace submission is made. DIST-11 and AGS-05 are complete for the stated verification scope; release gates stay open. The nine pre-existing pending spoken-reply files and parent historical checklist are preserved.


Updated: 2026-11-08. This file is durable project memory for future development sessions; it does not implement a user-facing memory engine by itself.


## Codex skill and calendar edition split — 2026-11-09

The user clarifies that the current saleable skill must target the existing native Codex dog/conversation experience, not the smart-calendar dashboard or the portable Electron prototype. Added separate product entry points under plugins/progress-pet/editions/codex and editions/calendar. Existing shared source, Android package/signing/pairing and the original combined launcher are preserved. New Codex launches use a local-only service adapter: no calendar socket, LAN discovery, certificate or pairing menu, with separate Mochi/codex private settings and first-use microphone opt-in. Shared project checklists retain their canonical folder identity.

The motchi-codex 0.2.0 skill includes a launcher and three workflow/setup/connection references. A deterministic exporter creates either a complete local source skill, an optional Codex plugin wrapper with the existing two-tool MCP, or a five-file text-only Agensi candidate. The local source skill builds the existing native Mac helper on first use; it does not require the Electron app or a browser. It is a separate native process alongside Codex, not an injected Codex widget. The former 13-tool portable skill is retained as historical source. Current native-platform claims are Mac-only; Windows and other agents are not inferred from the earlier prototype.

Eight new isolation/export tests pass, including extracted runtime imports, absence of LAN/certificate creation, persistent Pause and text-only Agensi contents. Existing 51 Android portal, 20 desktop voice, 16 microphone policy, 17 paired wake and 49 conversation/settings checks pass against the isolated staged source (the working tree including the preserved pending voice edits also passes its 19 paired-wake cases). The extracted skill builds an ad-hoc signed native helper with codex launch settings; all 21 native self-tests and skill validation pass. This verifies packaging and controller boundaries, not a new customer microphone trial. The live legacy app was not restarted or migrated; fresh Codex voice state still needs separately configured local speech models and opt-in.

Agensi's current rule explicitly excludes installed plugins/hooks/MCP settings while permitting disclosed external MCP dependencies. A source-code wrapper does not establish eligibility. Only the Codex workflow's five text files are prepared for its review; the local runtime and plugin exports are creator-side artifacts. Codex is the proposed authorized skill consumer; no custom Agensi host or forwarding protected text to answer-provider runs is required. The narrower seller question is prepared, not sent. No Agensi upload/publication occurs. Existing pending spoken-reply edits and the parent historical checklist are preserved.

## Agensi skill source package — 2026-11-09

The user requests a dedicated GitHub skill folder reflecting current Motchi behavior and Agensi rules. Updated the existing separate plugins/progress-pet/marketplace/agensi folder to source 0.1.1 instead of creating a second divergent skill. The five-file text package contains the entrypoint, license, all 13 tool contracts, companion behavior/Settings and worked examples. It distinguishes callable-agent workflows from supplied-context answer/review invocations and keeps task matching, evidence, protected corrections, Undo, progress scopes, unfinished priorities and confirmed additions explicit.

Agensi's official packaging, listing, protected-content, connection, update and submission rules were checked on 2026-11-09. The source remains creator-owned in the private repo; customers load paid instructions through authorized Agensi access. The animated dog, microphone and desktop controls require the companion. The portable MCP does not relay arbitrary host answers into the dog or inherit native Mac Codex approval/steering routes. Required-companion eligibility and custom-host licensing remain unconfirmed; the user's confidence that it is ready is not evidence of marketplace approval. No Agensi seller message, submission or purchase was made.

Skill validation, seven packaging tests, all 13 documented-tool names, relative links and the real companion instruction parser pass. The deterministic source 0.1.1 ZIP has five files / 13,514 bytes; its manifest records file/archive hashes. Seller README, listing fields, compliance record, validation, seller-review question and update instructions are reviewable in the separate GitHub folder. This is packaging/documentation verification, not new microphone or agent-host acceptance. Existing application source, historical root checklist and nine pre-existing pending files are preserved; no app restart or installation is performed.

## Desktop companion and Agensi prototype — 2026-11-08

The user approves a separately installed animated desktop companion plus an Agensi-paid project workflow, initially targeting Apple Silicon macOS and Windows 11 x64 with Codex, Claude Code and Cursor. Customers supply their own AI connection. The two existing skill entrypoints are refreshed first; the legacy native app, calendar rollout, parent historical checklist and unrelated pending spoken-reply edits are preserved. New implementation lives under plugins/progress-pet/desktop and marketplace/agensi; the root GitHub workflow is native-build infrastructure. The existing repository is now private, with its history retained.

The new Electron prototype has one transparent dog conversation, visual request/overall progress, short top-right announcements, tray/shortcut controls, seven Settings sections, local microphone opt-in/Pause, bilingual wake/ASR adapters and confirmed exact-run work drafts. Its transactional SQLite/MCP store validates exact source quotes, event/run identity, stale plans and duplicate delivery; protects corrections and revision-checked Undo; imports existing checklists read-only on content changes; and reconciles supplied visible history through the configured AI provider. It does not claim access to unavailable conversations. Native Mac Codex steering/approval routes remain in the existing app; the new MCP runtime offers cooperative work pickup and ordinary questions, not universal injection or permission replies.

Local verification passes 21 Python checks, 10 Node checks, source/frozen MCP exchanges and a real isolated Electron UI fixture. Synthetic Qwen Chinese transcription is exact; English renders Motchi as Machi. The full Chinese local wake/caption/endpoint fixture submits automatically after 1,251 ms of quiet. A real existing-Codex evidence-based answer takes 22,025 ms. These are adapter/fixture measurements, not human microphone acceptance or speaker identification. The separate Mac prototype app/DMG is built with local ad-hoc signing; production Developer ID/notarization is still absent. See the new desktop VERIFICATION.md and RELEASE.md for exact limits.

Agensi distribution remains blocked on explicit eligibility confirmation for the required companion and custom protected-skill host. The seller question, draft listing, proprietary skill, three-file text-only deterministic ZIP and update procedure are prepared; no seller message, purchase, upload or publication is performed. OAuth uses PKCE/system credential protection and keeps skill text in invocation memory; live entitlement acceptance is not verified. A signed-manifest updater contract exists but no official feed/key is configured. Actual Windows 11 installation, human voice on both systems, per-host demonstrations, official signing/downloads and price remain release gates; GitHub commits do not update Agensi.

Native GitHub run 42472552800 (source 043f620) now passes on macOS 15 ARM64 and Windows x64. Both run the 21 Python/10 Node tests, real Electron fixture, native frozen services, packaged app smoke check and frozen official SDK MCP exchange. Mac produces an ad-hoc signed DMG; Windows produces an unsigned NSIS installer. Windows CI uses Server 2025; actual Windows 11 installation and acoustic acceptance are not inferred. DIST-05 is complete for native prototype build/runtime verification. Upstream browser download failures are handled with official release-API archives and verified hashes. Private CI artifacts expire after 14 days and are not the public release channel.

## Continuous conversation, reviewed additions and Settings — 2026-11-08

The user explicitly chooses automatic answers after a pause while keeping follow-up listening open until the conversation is ended. They do not want mandatory “send it” for every question. Additional work must first appear as an editable draft, with confirmation before delivery. Their initial Settings categories are General, Voice & conversation, Character, Projects, Connections, Appearance and Privacy; more controls can be added later.

The Mac implementation adds persistent conversation-open state beyond the former 20-second window, with local English/Chinese goodbye and explicit End controls, exact project context and existing playback echo suppression. Pause still stops recording. Settings persist pause style, recognition language, spoken replies, response length and checklist filtering/order on the authenticated Mac service. Native presentation controls persist separately. Character currently supplies the existing dog and motion controls; alternate characters remain CHAR-01/02/03. This is not speaker identity or full-duplex interruption.

Native and dashboard work additions require an editable exact-target draft. Controlled active chats use the existing expected-turn steering; tracked chats require a confirmed new connected chat. Durable receipts prevent duplicate chat creation and never replay uncertain delivery. Remaining checklists omit completed entries and prioritize evidence-based task/dependency order while retaining all tasks in completion counts. Editable dashboard checkmarks now use overall checklist IDs/revisions, never current-plan IDs. Verification and rollout are recorded in CONVERSATION_SETTINGS.md. Preserve the separate pending short-spoken-reply edits and defer calendar deployment. Human speech timing and field acceptance remain AND-10.

The exact scoped Mac update is now installed and signed. The live service discovered nine project groups, saved/restored preferences and retained fresh microphone capture. A Chinese checklist request returned a valid AI response in 16.0 seconds and 124 actual unfinished items, preserving the separate current-request progress scope. UI-05, CHAT-10 and PRG-06 are complete for these implementation criteria; a new human follow-up/dismissal trial was requested and AND-10 remains open. Calendar installation and the existing short-spoken-reply edits are excluded.

The human retest heard “就这样吧” but did not dismiss. Stable whole-utterance goodbyes now bypass uncertain acoustic completion after 1.2 seconds of quiet, including exact cached captions; resumed speech cancels that candidate. Narrow Chinese goodbye prefixes are supported. Low-confidence/cache/continuation tests pass. The user subsequently confirmed “It closes automatically now” in the installed Chinese goodbye retest. This confirms that dismissal scenario; broader human voice timing remains AND-10.

## Request progress before conversation — 2026-11-08

The user asks for a bubble visibly connected to Motchi, progress before prose, the active request's AI checklist while work runs, and the overall project checklist with next priorities afterward. This supersedes using the whole-project percentage during a running request. New Motchi-controlled implementation chats request a short structured plan before work and updates after verified steps. Existing tracked chats are observed only; an absent plan remains unknown rather than an invented percentage.

Current-request progress requires an exact matching turn and valid plan statuses. Ending, failing or interrupting a turn returns to the overall checklist without completing unchecked tasks. Multiple running requests retain separate plans; the default displays one named chat and discloses the count of active requests. Typed and spoken progress discussion share history-backed context, distinct current/overall counts and verified task IDs for AI next-priority suggestions. Recorded dependency/priority/order suggestions remain available when the provider fails. Suggestions never execute work or rewrite priorities. The original workspace checklist remains intact.

Source and isolated browser checks pass, and the exact scoped Mac update is installed and signed. The running service rediscovered nine projects; a real Chinese progress request returned its overall checklist and an AI recommendation linked to an unfinished task. The microphone remained enabled with fresh audio, and the native popup opened. Runtime evidence is recorded in REQUEST_PROGRESS.md. PRG-05 is complete for this scope; AND-10 and calendar rollout remain separate. Preserve the pre-existing pending spoken-reply edits.

## Stable voice conversations and visual progress — 2026-11-08

The user requests one popup per conversation, no repeated entrance when Motchi is mentioned again, local dismissal for “that’s all” and equivalent English/Chinese goodbyes, less sensitive wake-name detection, a dark-green serif speech bubble matching the supplied image, and visual progress inside answers. This supersedes broad similar-sound wake aliases. Motchi/Mochi and 莫奇/莫琪 remain recognized names; ordinary words such as 默契 and aliases such as Moki are removed. Manual Talk and the shortcut remain available.

Repeated keyword events no longer replace listening/processing turns. The native popup also updates in place when already visible. Final explicit goodbyes invalidate the voice generation, stop pending playback and close the popup without pausing the wake microphone or granting/denying a pending request. Quotes, negated instructions, task-completion statements and a simple “thanks” do not end the conversation. A short post-dismissal keyword drain prevents queued events reopening it. The existing bounded follow-up opportunity remains; unrestricted background listening as conversation and speaker identity are not claimed.

Typed and voiced progress replies carry recorded task-count cards, with green completed, blue active, amber input-needed and red error states. Counts are grouped once per project and never taken from generated percentages. Unknown checklists remain unknown; plan-only counts retain their scope. The main preview also renders these cards. Broader voice field acceptance stays under AND-10, and calendar installation remains deferred. The signed installed Mac update passed an authenticated Chinese AI/progress-card request and a native one-entrance/dismiss-to-idle check with fresh microphone audio. UI-04 is complete for these scoped criteria; a new human acoustic trial is still pending under AND-10. Verification and rollout are recorded in DESKTOP_INTERACTION.md.

## Desktop answer connection recovery — 2026-11-07

The user reported repeated Chinese “could not produce a reliable answer” replies despite visible speech. The installed service reproduced the failure. The selected Codex provider requires a shell environment credential; the GUI app had no such credential. A CLI run without that variable reproduced an authentication failure in 0.31 seconds, while the configured shell succeeded. This is an answer-backend failure, not evidence of a failed microphone or speaker identification.

Source now resolves only the selected user-configured provider env_key from the user's login shell when absent from the existing process environment. It passes that value privately to Codex subprocesses for answers, checklist inference and controlled chats, caches it only in memory and never persists or logs it. Existing environment values take precedence; no new key, provider, model, approval policy or trust record is configured. Failures become safe categorical explanations. Basic English/Chinese project-list questions use the grouped local catalog without model inference. Motchi still has one configured AI answer provider, with local recorded-data fallback rather than an independent backup LLM.

The exact release tree passed 185 relevant checks, and a GUI-environment reproduction recovered the existing credential and returned a real Chinese model answer in 11.3 seconds. After the user unlocked and allowed existing project-file access, the signed Mac app restarted and its authenticated service returned the screenshot’s nine-project list in 0.42 seconds, a real Chinese general answer in 12.38 seconds and a spoken-budget Chinese capabilities answer in 5.9 seconds. No unavailable fallback appeared. Fresh microphone audio, ready keyword detection, source-equal installed resources and valid signing were verified. CHAT-09 is complete; broader human voice accuracy, playback and turn-taking acceptance remain AND-10. Calendar rollout and unrelated pending spoken-reply changes remain excluded. See ANSWER_CONNECTION.md.

## Unified desktop conversation — 2026-11-05

The user confirmed both the popup microphone meter and recognized words appear, then requested combining everything into a clean single chat box. The Mac popup now merges voice and typed turns, transient processing feedback and inline actionable requests into one scrollable conversation with one composer. Progress/checklist/source and Codex work controls collapse under Project & checklist. Pause remains visible, Talk sits beside typing, and Finish appears during active intake. Completed voice turns are deduplicated and scoped to their exact project; older messages remain readable without forced scrolling. Conversation history retains the existing in-process lifetime.

Eighteen shipped-function checks and isolated browser voice/typing/approval/layout fixtures pass. The update is signed and installed, its dialog bytes match source and fresh live PCM was observed after restart. The fixtures did not grant real permission or send work. UI-02 and UI-03 are complete for their scoped interaction criteria; AND-10 remains open for broader voice/field acceptance. No calendar rollout. See DESKTOP_INTERACTION.md.

## Desktop interaction and app-owned microphone — 2026-11-05

The user requests dog interaction animation, first-person processing feedback in the main bubble, saying Motchi to open the existing double-right-click popup, and continuous microphone use while Motchi runs. App-owned listening is enabled on this Mac with explicit user authorization. Closing the preview does not stop capture; native/local Pause persists and blocks paired-device reactivation, while explicit Resume restores capture. New installations remain opt-in and calendar rollout remains deferred.

The installed, signed update includes real-state dog animation, Reduce Motion, bilingual rotating bubble feedback, independent native/preview voice queues and native playback receipts. Live checks confirmed Pause, Resume, fresh PCM and 30 seconds of uninterrupted capture without a preview server. A real typed explanation showed processing and its answer in the main bubble. Runtime checks uncovered and corrected dead-helper recovery, remote reactivation after local Pause and repeated large-snapshot scanning on the native UI thread. Fragmented JSON decoding now runs incrementally on a background queue; explicit voice activation reached the native top-right dialog after that fix.

The first wake trial returned “No response.” After the native UI fix, the user confirmed the popup appears but reported no speech intake. Diagnostics showed ongoing PCM, detected speech and 1.8–2.3-second recognition work. A pending Codex request prevented native caption rendering; that gate is corrected, with a live input meter and Talk/Finish controls added and six regression checks passing. The signed correction is running with fresh audio. The user confirmed both the native meter and recognized words appear. MIC-01 and UI-02 are verified; AND-10/PERS-03 remain open. Do not treat one successful popup as universal acoustic wake accuracy. See DESKTOP_INTERACTION.md for checks and limits. Preserve the separately edited short-spoken-reply work; this deployment did not install that concurrent change.

## Short spoken replies and useful next steps — 2026-11-05

The user requests concise spoken replies that explain the most useful next step and keep important uncertainty visible. Source now gives the generated answer, next step and caveat one shared 45-English-word/100-Chinese-character allowance. Guidance prioritizes a concrete useful action with its reason, recorded blockers and unresolved acceptance checks; caveats describe uncertainty that could change the conclusion or action. Ordinary explanations and greetings need no forced next step.

Mac and paired Android synthesis now read the visible summary, next step, caveat and current pending-review notice, leaving explanation/evidence on screen. Oversized generated speech becomes a labelled fallback with a retry; synthesis refuses oversized utterances instead of clipping away a possible qualification. All 283 targeted regression checks pass, including isolated authenticated transport, bilingual/mixed-language limits and both synthesis paths. See PROJECT_DISCUSSION.md. This is source verification only: no installed Mac update, calendar rollout or live spoken/model quality acceptance was performed. Keep AND-10 open and the existing microphone preference intact.


## Conversational intelligence and project steering — 2026-11-05

The user confirms both consecutive voice questions are answered, then asks for better answer framing and intelligence. This confirms that specific Mac follow-up trial, not universal accuracy, speaker identity or full duplex. Keep AND-10 open and calendar rollout deferred.

The user wants the main character conversation to answer broader questions and discuss/steer/add work with a strong Codex connection. Source now uses question-specific framing, recent conversational context and model intent, keeping general Q&A separate from status counts. Concrete work becomes an editable main-section draft with the exact project/chat and an explicit Send action. Controlled chats can be steered; tracked chats require a confirmed new connected chat. Drafts and delivery receipts persist; uncertain instructions never replay automatically. Implementation checks are documented in PROJECT_DISCUSSION.md. HTTP/authenticated delivery fixtures pass. The final conversation modules are installed, signed and source-equal. After unlock, the live preview answered a Chinese general explanation and contextual follow-up, selected the right Motchi project for a change request, preserved edited drafts across reloads, and showed the exact tracked-chat confirmation. The model now names the same Start connected chat action shown by the UI. No work was sent during these checks. CHAT-08 is complete with this scoped evidence; existing desktop chat injection and universal intent accuracy are not claimed.

## Microphone preference — 2026-11-04

The user explicitly requests enabling Motchi's microphone in the Mac preview. This supersedes the earlier instruction to keep Motchi recording globally paused; use the existing local resume and wake-listening controls. Local resume completed and the connected preview reached “Microphone ready” with “Pause microphone” enabled. This request does not authorize a calendar rollout or establish human voice accuracy/turn-taking acceptance. AND-10 remains open.

## Consecutive voice questions — 2026-11-04

The user reports that the first question works but the second does not. They want conversational follow-ups after the initial activation. The Mac controller now opens a 20-second follow-up window after a complete answer, renewed once after that exact answer's playback ends. Actual new speech starts a fresh turn, retaining project context and clearing old transcript/endpoint caches. The loopback player reports exact turn/operation playback completion, including playback errors; repeated or obsolete receipts cannot renew the window. Idle expiry, a real project switch and pause clear follow-up permission. Recognition remains muted during Motchi output, with a short post-playback echo tail. This is bounded follow-up support, not speaker identification or full duplex. Fixture checks pass; deployment and human acceptance are tracked in LOCAL_CONVERSATION.md. AND-10 remains open.

The signed installed Mac app and loopback preview are now running after unlocked startup. On 2026-11-05 the refreshed preview showed eight connected projects, live capture/transcription and Ready with the microphone enabled. Human acceptance of an intentional first question and unaddressed second question remains pending; do not infer it from ambient captured speech. No calendar rollout.

The user then requests immediate listening after the spoken answer. Exact completion now removes the former 180 ms mute tail and the browser sends that completion without waiting for its start acknowledgement. Thirty controller and ten actual-player checks pass, including zero-clock-advance speech and a late start receipt. The 20 seconds remains a follow-up opportunity, not a wait. Installation/live acceptance is tracked separately; this does not establish instantaneous captions/model answers or full duplex.

This latest correction is pushed and installed/signed in the existing Mac app, with source byte equality verified. Its service and loopback preview reopened after unlock. A later reconnect check found both processes alive but the service bound to a former network address that was no longer assigned to the Mac. The live test now needs the scoped service/preview reconnect to the current Wi-Fi address, followed by actual PCM readiness. Do not infer microphone or speaker-recognition failure from this network outage. Keep human immediate-follow-up acceptance open.

The scoped reconnect then succeeded with eight connected project groups. Browser listening is now blocked by another paired device's Mac microphone ownership. Calendar Mirror control timed out; the user was asked to pause the calendar's Motchi microphone for the browser trial. The latest service/transport are connected, but fresh browser audio and human immediate-follow-up acceptance remain pending.

## Reply responsiveness — 2026-11-03

The user wants visible reassurance every few seconds while Motchi prepares an answer, short spoken reassurance during longer voice replies, and an answer/failure instead of stranded Thinking. Source now updates the main character section every four seconds, stops feedback on completion/cancellation/disconnection, polls discussion receipts every second, and prevents earlier requests from clearing newer feedback. Spoken notices run separately from answer generation and are discarded after completion, resumed speech, pause or a replaced turn; they never become project-history answers.

Structured completed provider messages return without waiting for the CLI turn acknowledgement. Spoken inference is bounded to 12 seconds and typed discussion to 20; a provider delay falls back to clearly labelled recorded counts, retaining source coverage rather than inventing a summary. The authenticated discussion wrapper separately bounds context/lock waits to 20/32 seconds and rejects late publication. Multi-project history/task-detail budgets are shared across projects; full counts remain intact. Independent preview reads no longer block answer receipts behind a slow snapshot. The preview transport times out broken connections. Isolated timeout, stale-answer, bilingual UI cadence and routing checks pass; deployment and live measurements are recorded in LOCAL_CONVERSATION.md. The updated signed app and preview restarted; eight real project groups reconnected and a typed Chinese project question returned a validated assessment in the main section with waiting feedback cleared. It was visible by the 14.9-second follow-up observation, which is an upper bound rather than a precise latency measurement. These changes do not establish instant model answers or human voice acceptance. Keep AND-10 unchecked and the existing microphone pause intact; no calendar rollout.

## Current voice correction — 2026-11-03

The user requests Chinese and bare Motchi/similar-sound activation without “Hey,” superseding greeting-only matching. The intermediate human test activated but reported slow captions and no prompt answer after finishing. Do not report AND-10 accepted. Broad matching can false-wake on background mentions; speaker identity/filtering is still absent.

Source now adds early bounded input gain, pinned optional Silero VAD, bounded asynchronous keyword startup, wider bilingual keyword decoding, genuine Qwen inference warmup and honest native PCM readiness. A distinct answer-loss race is fixed: automatic project routing changed server context before the next old-context heartbeat, which erased the completed answer. Caller context now remains until delivery, and adopting the returned exact project keeps delayed audio. Actual project switches still cancel. Failed/cancelled questions leave a visible main-stage message; paused/revoked clients get no late text.

The selected synthetic noise-tail tests processed after 746/733 ms; this is not a human or provider latency claim. The existing authenticated service correctly transcribed retained public English/Chinese speech: cold 9.39 seconds, then warm 0.52 seconds. A full selected-project voice request returned a real assessment in 14.69 seconds. Real conversational acceptance, streaming ASR, speaker filtering and echo-aware interruption remain pending. Tested source modules are copied/signed in the existing Mac app. After the exact dog-menu quit, the updated app launched with a new bridge process and eight connected project groups. The first live capture stalled and stopped; the next warm-start observation delivered continuous audio for 14 seconds (first PCM 2.773 seconds, sampled audio ages 11–102 ms). Intermittent input stalls remain unresolved. The same sandbox cannot expose Metal to a new Qwen process. Keep the Mac recording policy paused, no test exception, and no calendar rollout. See LOCAL_CONVERSATION.md for evidence and next check.

An earlier human check confirmed visible words and an answer, but required manual Finish and still felt slow. Measured recognition was 621 ms, manual processing began after 11.787 seconds and the answer took another 22.889 seconds. The endpoint score was 0.4803; a missed Chinese question form made the text cue unknown. Added 哪个/哪一项 and related forms, a complete-request automatic 1.2–2-second pause policy, and a three-second fallback for sufficiently long addressed standalone statements. Unfinished clauses/fillers and short unknown names remain held; resumed speech still repairs the same turn. Finish mode is observable. Deidentified regression cases pass (78 turn / 56 conversation cases). These do not complete AND-10. Preserve the long provider-latency and intermittent-capture limitations.

The next human test returned an answer but still felt slow to recognize the end. Its retained measurements show processing began 755 ms after detected speech; recognition took 607 ms and the answer path another 17.164 seconds. The main delay was after endpoint detection. Do not shorten pauses blindly or claim all 17 seconds were model inference: that older timing also included context preparation. Source now skips an unused legacy notes RPC, bounds spoken checklist-review waiting to one second total (typed stays eight), preserves current history retrieval/full counts and discloses pending reconciliation. Voice diagnostics separate context/provider time. The main section says “Question received” / “问题已收到” and settles its waveform while preparing the answer, instead of appearing to keep recording the question. The microphone may still monitor the wake name; do not claim capture is physically off during processing. Eight new latency tests, existing discussion/handoff/privacy checks and a synthetic DOM state check pass. A standalone provider check returned no validated summary, so it supplies no real speed comparison. The updated Mac modules are backed up, installed and signed; the running service still needs reloading before new timing verification. No calendar rollout. Keep recording paused with no test exception after checks; AND-10 stays open.

## Current microphone decision — 2026-11-02

The user now requests pausing all Motchi recording and an isolated Mac live test, superseding the earlier decision to leave the calendar microphone session intact. The persistent local pause prevents paired clients (including the calendar) from restarting Mac capture or speech processing. Only an exact temporary preview device may get a five-minute test exception; keep recording paused after testing. This does not disable unrelated applications' microphones or prove a disconnected Android microphone is off. No calendar rollout is requested.

The longer English/Chinese synthetic pause tests initially failed to submit after completed speech. A third check at two seconds combines a hesitant acoustic score with an explicit complete-question text heuristic, retaining unfinished-clause holds. Both paced continuation fixtures now wait through the unfinished one-second pause and submit once. “Progressing” also retains project discussion routing when a name is misheard. A separate exact-project live provider question returned a concise supported answer in 12.39 seconds; a previous unscoped attempt timed out. These do not establish human accuracy or GPT-Live parity. See LOCAL_CONVERSATION.md; AND-10 remains open.

Latest live feedback: the user reported sound detected but no words and slow recognition. Fixed a helper authorization wait, honest audio-start status/timeout, final transcript delivery before slow answers and punctuated Chinese wake-only greetings. Actual PCM and a Chinese greeting answer were observed, but a completed spoken progress question remains unaccepted. The Mac speakers were muted and physical microphone input was roughly 25%; desktop control could read but could not operate that gain slider. User adjustment was requested before another test. Do not report the speech issue solved or AND-10 complete from the synthetic checks.

The user then confirmed raising input and unmuting output. A public spoken question reached the real microphone but misheard Motchi as Machi and exposed topic routing overriding a selected project. That follow-up bug is fixed. Bounded answer context retains complete counts and discloses omitted task details; full checklist reconciliation remains unchanged. The final speaker-loop question “What still needs attention in this project?” displayed its transcript while thinking and returned a real project answer in the main section. Last detected voice → processing was 1.292 seconds; answer generation took 30.404 seconds, with earlier unclear retries outside that metric. This is not accepted instant conversation or human accuracy. All Motchi recording is paused again, the test exception cleared, and speaker mute restored. AND-10 remains open; no calendar APK rollout occurred.

## Product intent

The user wants Motchi to analyze each project's progress, discuss status, accept additional work through conversation, and continually recognize checklist commitments and completion evidence in available project conversations. The experience should reduce manual project management while making corrections easy.

## Agreed next work

The user approved converting the preceding product analysis into the progress checklist in `../ROADMAP.md`. Priorities: P1 trustworthy understanding; P2 natural discussion and delivery; P3 returning to work and multiple projects; P4 deeper personalization and optional weighting/forecasting. Saving this roadmap is not authorization to implement every item in this setup turn.

## Existing user preferences

- Reference design and full checklist audit (2026-10-28): the user wants the calendar to match the pictured dark Companion canvas. Signed Android 0.14.1 installed over WLAN; Calendar Mirror shows the dark green canvas, serif bubble, compact typing, larger rings, stacked Primary/Secondary sections, seven retained projects and Mac connected. The update applies the reference once, retaining a restorable previous appearance; later customization persists. All three designs remain available. The full checklist audit corrected 41 stale historical items, preserved original IDs/evidence, and synchronized missing canonical entries. The agreed roadmap is now 44 items, with 11 verified complete. Historical live counts also include older/duplicate work. Wake-name listening is now explicit pending AND-10; the reference patch is verified AND-11. See CHECKLIST_AUDIT.md and ANDROID_APPEARANCE.md. This does not establish instant/perfect checklist updates or complete future roadmap features.
- Automatic checklist decisions (2026-10-28): the user explicitly wants Motchi to decide same/different tasks itself and check off finished work as completion is reported. This supersedes the earlier preference to ask about duplicate scope. Version 0.14 matches by outcomes/acceptance, keeps distinct or uncertain scope separate, prioritizes recent updates ahead of historical backlog, and retains evidence, Undo and protected manual corrections. The Mac companion scripts are updated in place. The signed Android 0.14.0 APK subsequently installed in place over WLAN; package inspection confirms versionCode 4, and Calendar Mirror shows Mac connected with seven live projects. Pairing and the Open Motchi notification were retained. A new completion arriving on the device was not exercised in this installation check. Do not claim zero-latency completion, universal history access or perfect classification. See AUTOMATIC_CHECKLISTS.md.
- Easy calendar access (2026-10-27): the user wants Motchi installed through WLAN and an accessible button on the calendar. Signed Android 0.13.2 is installed in place, preserving pairing. A quiet ongoing notification provides **Open Motchi**; Settings → Easy access controls it and offers a home-screen shortcut only when the launcher supports pinning. The user confirmed: **“Yes—Motchi opens and Mac is connected.”** Notification restoration is implemented for app replacement and normal boot; physical reboot restoration and actual shortcut pinning were not tested. The calendar launcher remains installed.
- Approved Android layouts (2026-10-27): retain all three final designs—Companion canvas, Sidekick studio and Bubble lounge—and allow selection/cycling in Settings. Source and installed Android 0.13.1 implement this with saved local appearance, background/text colours, primary/secondary project pinning, larger Motchi, rotating speech bubbles, compact typing and a microphone-level waveform during push-to-talk. The user confirmed all three designs work on the calendar. Wake-word support remains requested but unimplemented; this update does not enable continuous recording. See AND-08 and the Android verification record.
- Latest Android design refinement (2026-10-27): keep projects visible at a glance with distinct status colours, and allow user-selected primary and secondary project sections. Enlarge Motchi, replace the oversized heading/talk button with a speech bubble cycling through predefined prompts, keep typing compact, retain the curved voice waveform, and offer background/text colour personalisation. The user now requests seamless wake-word activation when Motchi is called, superseding the earlier no-wake-word preference for future design; the installed 0.13 app still uses push-to-talk. Companion canvas, Sidekick studio and Bubble lounge are the final three proposed front-page layouts awaiting selection. Wake-word behaviour in these previews is simulated; continuous microphone capture is not implemented or enabled by this design work.
- Android front-page design exploration (2026-10-27): combine Conversation first with Project studio. Put Motchi on the left of the opening section and “What’s on your mind?”, typing and Talk to Motchi on the right. One tap changes the talk button into a curved waveform, with greater vertical amplitude when receiving speech. Show clear circular project progress; complete is green, error is red, and needs-input items must stand out. Blue for in-progress and amber for needs-input are proposed in the three new previews. Companion desk, Signal studio and Focus lounge are design alternatives, not an implemented Android update or a final selection. Preview voice is simulated and does not record audio.
- Interchangeable characters, requested on 2026-10-25, supersede the earlier dog-only preference. Keep the current anime dog as the default and preserve transparent space around the selected character. The initial additional character roster is still to be decided.
- Popups at the primary screen's top right; ground line, leap, landing, then chat; animated return on dismissal.
- Double right-click opens the companion; click outside dismisses it.
- Routine tracking/completion announcements last 1.5 seconds. Questions, approvals and returned answers remain available for reading and action.
- If dismissed while answering, return the answer at the top right.
- Follow the appropriate project automatically and preserve project-specific conversations and drafts.
- Supported real approvals should be answerable in Motchi, with a way to ask about the request first. Never fabricate an approval path for unsupported native cards.
- Launch Motchi automatically when Codex desktop opens. The installed login helper was verified on 2026-10-24.

## Product decisions

- Capture commitments, ideas and unresolved decisions separately. Brainstorming alone does not add committed scope.
- Preserve stable task identities; resolve overlap as expand, replace, separate or skip.
- Keep source evidence, manual corrections and an undoable change history.
- Explain progress through milestone scope, blockers and freshness; task counts are not precise effort estimates.
- Separate implemented, verified and accepted states when the project requires them.
- Observing and extracting tasks must not silently instruct Codex to execute them. Work delivery follows an explicit user instruction and reports actual transport status.
- Memory must be inspectable, correctable, forgettable and scoped. Do not infer sensitive personal traits as preferences.
- Use incremental observations and persistent task/decision records; do not imply complete history coverage when only recent local chats are available.
- Keep routine updates quiet and aggregate nonurgent changes. Maintain an inbox for dismissed actionable items.

## Current limits to preserve in explanations

The existing source already has local project discovery, recent-history checklist inference, similarity clarification, read-only answers and additional-work delivery to Motchi-owned chats. These are foundations, not proof that the new roadmap acceptance criteria pass. Arbitrary existing desktop chats cannot universally be steered. Native filesystem/network cards still need their native approval interface when no supported live reply route exists. Do not modify Codex hook trust or weaken approval rules.

## Repository and maintenance

Requested GitHub account: the authenticated `101samuelai-ops` account. Canonical repository: https://github.com/101samuelai-ops/Motchi (public, created by the user). On 2026-10-25 the user chose the product name Motchi and this repository in place of the earlier private mochi repository. Preserve the user-created initial commit. Future commits go to Motchi. The initial commit records the roadmap and memory; the next imports the source baseline. Preserve project scope and integration limits in future changes. Follow `../AGENTS.md`; update memory only with actual user decisions and verified results.

The local canonical repository folder is `Motchi/` in the parent workspace. Legacy protocol/storage identifiers are retained for compatibility; product/display branding is Motchi. The 29 roadmap items are future feature work, not completed by this repository setup.

## Character customization update — 2026-10-25

The user wants changeable Motchi characters and is deciding the next implementation milestone and development model. Character selection should change presentation without losing project memory, checklists, pending questions or approvals. Added CHAR-01 through CHAR-03 as planned work; these bring the roadmap to 32 items. `NEXT_MILESTONE.md` contains a recommended sequence, not a user-approved implementation commitment. Dog/cat/robot are possible starting choices, not an agreed roster. This update does not change the current model settings or implement character switching.


## Selected reliability milestone — 2026-10-27

The user chose reliable checklist updates based on AI chat history and better project-progress discussion as the implementation priority. Character customization stays planned. Source version 0.12 adds a private durable visible-history queue, project review checkpoints, bounded review from the beginning of available local logs, coverage/freshness, exact-quote evidence, and revision-checked Undo for automatic additions/completions. Structured user question answers retain their context. Progress answers expose remaining work, recorded pending inputs, recent evidence and history limitations. Manual corrections remain protected; inference never sends work.

Verified: 12 Python suites, including 25 history-review cases; 19 native interaction checks; isolated browser Undo and coverage checks. The optional live synthetic model evaluation could not initialize Codex's in-process client inside the development sandbox. Do not claim a model accuracy score. See `CHECKLIST_REVIEW.md` for details and limitations. CHK-04 and SYNC-01 are implemented/verified; broader classification, lifecycle, milestone-aware discussion and model-quality evaluation remain incomplete. The installed companion, trusted hook registration and auto-launch target have not been replaced or restarted by this update.


## Android calendar companion — 2026-10-27

The user approved an installed, separate Android app with a project dashboard and project discussion. The Mac stays responsible for project analysis and Codex execution on the same Wi-Fi. Home groups chats by canonical folder, counts one shared checklist, preserves unknown progress and prioritizes user input. Project discussion keeps the exact project/chat visible and separates Ask, Save comment and explicitly confirmed Send to Codex. Tracked-only chats require confirmation to start a connected chat in the same project. No automatic execution from observation, questions or saved comments.

Source 0.13 adds the bundled Kotlin/WebView Android shell, optional pinned HTTPS portal sharing the desktop bridge, revocable paired devices, private comments, durable asynchronous operations and no replay of uncertain sends. Voice uses push-to-talk, a 60-second maximum, local Mac whisper.cpp small multilingual transcription and editable text review. Audio never goes to a cloud transcription provider. The model and executable are private runtime dependencies, not source-controlled assets. Cached progress remains available when disconnected; live actions require the awake Mac.

Verified on an Android 11 Allwinner calendar: signed compatibility installation, Chrome 83 rendering, touch, microphone start/stop and networking before full UI; portrait/landscape dashboard, real progress answer, private comment and an explicitly confirmed connected Codex test that returned “Android integration verified.” Microphone denial/cancel, editable transcription, ambiguity choice, and a server-offline cached dashboard also passed. CSS dialog positioning was adapted for Chrome 83. See AND-01 through AND-07 and docs/ANDROID_VERIFICATION.md for rollout state.

The signed 0.13.0 release is installed and is non-debuggable; the calendar remains installed and automatic rotation was restored. After a desktop-session Mac launch it reconnected with seven live project cards, the saved comment and connected test chat retained. The real native transport rejected a wrong certificate pin. All 13 Python suites, the final 39-case portal suite, 16 Android core checks, 19 native checks and release lint passed. A delayed check corrected an early inspection claim: this calendar runs userdebug firmware, and its Chrome 83 WebView ignores the public disable-debugging API. The APK explicitly requests inspection off, but inspection remains available through authorized ADB. No device policy/firmware changes were made. AND-06 stays open for this hardening criterion, and AND-07 remains open for field validation.

After the user allowed the Mac file-access prompts, a normal unlocked LaunchServices restart loaded projects and reconnected the calendar. An explicitly submitted live progress question completed with a current checklist answer; the stale-data guard blocked an initial attempt during reconnection. No implementation instruction was sent or replayed. The one-time consent and unlocked normal-launch check now passes; this does not verify future locked startup or login.

Keep these limits explicit: a clean synthetic question transcribed accurately, but weak actual calendar microphone audio produced an unreliable transcript; quiet-input rejection and mandatory review do not establish far-field or multilingual accuracy. Physical Mac sleep/router roaming/power cycling and later locked startup/login were not forced in this session. No remote approval controls, wake word, public endpoint, calendar removal or launcher replacement were added. Character customization and broader checklist classification/memory remain separate roadmap work.


## Live voice and Mac microphone fallback — 2026-10-28

The user requests a visible wake-response UI and live speech-to-text. The calendar enumerates a built-in microphone but produces almost no usable input; the user reported a stationary recording meter and selected the Mac microphone instead. Do not describe the calendar's physical microphone as working, or definitely absent. Android 0.15.2 adds source/language choices, a live transcript and measured waveform, Listen now, Finish question and Pause. Mac capture uses a bundled AVAudioEngine helper with native voice processing, private local Whisper and a separately installed WebRTC speech detector. Only addressed final questions reach the read-only answer provider. Partial transcripts never submit questions or add chat history. No voice work submissions or approvals.

Verified so far: signed build/lint/unit checks, actual Mac input and moving calendar meter, and automated routing/privacy/ownership/disconnect tests. The user's first Mac test still reported very inaccurate recognition, poor pause detection and no answer. Version 0.15.2 addresses this with fixed English/Chinese selection, native voice processing, WebRTC segmentation and explicit Finish question; human acceptance remains required. Keep AND-10 pending; a running microphone or a moving meter is not evidence of successful conversation. See ANDROID_VOICE.md.


## Doubao recognition request — 2026-10-29

The user requests Doubao-level voice recognition and confirms they only use the consumer Doubao app. That login is not Speech API access. Version 0.16 adds the official Volcengine Doubao streaming ASR adapter, private local key setup, provider selection, bilingual two-pass final correction and sanitized setup/quota errors. The selected provider on this Mac is Doubao; no API credentials are configured, so real cloud recognition is unavailable. Never claim verified accuracy, live API success or successful voice answers from protocol fixtures. AND-12 records the outstanding API setup and human acceptance.

This request permits cloud recognition for addressed speech, superseding the earlier local-only transcription boundary for the selected provider. Ambient wake detection stays local; only locally detected activation, explicit Listen now/recording or a server-validated follow-up permits cloud audio. Pause cancels capture and queued questions. Questions remain read-only; voice never sends work or approvals. Project history is not sent as a speech vocabulary.

Signed Android 0.16.0/versionCode 9 installed in place over authorized WLAN, preserving pairing and the connected dashboard. The installed Mac modules/helper were updated, signed and restarted; the private speech dependencies include WebRTC VAD and websockets. The helper now uses raw physical microphone input after the earlier native voice-processing path suppressed it. Human microphone quality, wake recognition, endpoint timing and answer delivery remain pending. The calendar's physical microphone remains unconfirmed/near-silent; Mac input is the fallback.

Verification: all 18 Python regression suites passed, including 24 Doubao protocol/auth/privacy checks; Android routing/appearance checks, Kotlin speech-segmentation unit tests, release lint, APK signature and Mac app/helper signing passed. These establish implementation behaviour, not a speech accuracy score. See DOUBAO_SPEECH.md and ANDROID_VOICE.md.


## Free bilingual recognition and history-aware discussion — 2026-10-29

The user now wants a free open-source English/Chinese recognition alternative, replies only when calling Motchi (or explicitly tapping Talk), automatic relevant-project selection, general/macro conversation, AI-history analysis before progress answers, answers in the main animation section, and completion check-offs backed by work evidence. A bare wake allows one next question; after the answer Motchi requires activation again. This supersedes an automatically open follow-up window. Voice remains read-only; task execution still needs an explicit Send to Codex.

Source 0.17 adds Qwen3-ASR through MLX-Audio, installed privately as the 0.6B 8-bit model on this 8 GB M2 Mac. Qwen is selected locally, replacing the unusable-without-API-key Doubao selection; Whisper and optional Doubao remain selectable. English/Chinese synthetic examples passed, but there is no human speech accuracy score or proof of Doubao parity. Speak near the Mac microphone; the calendar microphone is still near-silent/unconfirmed. Real English/Chinese recognition, false activations and endpoint timing remain AND-10 acceptance work. AND-12 remains pending optional API credentials/testing.

Typed and voiced discussion share exact-folder grouping, automatic project/topic routing, ambiguity choices, general chat and multi-project overview. A bounded current checklist review and retrieved initial requirements/recent/relevant AI history precede answers. Sources report retrieved/available sections and catching-up state. At most 20 projects, 300 task records per project and bounded history snippets enter a response; unavailable or omitted history is not claimed as read. New questions do not execute work or approvals. Existing source-quote checks, manual corrections and Undo protect checklist changes.

Signed Android 0.17/versionCode 10 is installed over WLAN. The Mac scripts are updated and signed; normal startup and Calendar Mirror show the connected dashboard after unlocking. All 20 Python suites, Android core/appearance checks, release lint, Kotlin tests and signatures pass. A real read-only provider check returned structured project JSON with AI-history source references and correctly preserved unverified speech acceptance. All three layouts render replies in their shared main character section in the preview. See ANDROID_VERIFICATION.md for the separate on-device reply check and remaining human acceptance.


The first human 0.17 wake check still failed (“picking up sounds but not responding”). Full ASR on background utterances could miss a call while busy. The corrected Mac path now uses privately installed `sherpa-onnx==2.0.1` and the official bilingual streaming 3M keyword model, with fixed phoneme/pinyin phrases for Hey Motchi / 你好莫奇. Idle listening no longer submits ambient utterances to full ASR; activation acknowledges immediately in the main stage, then Qwen handles the question. Real-time synthetic English/Chinese wake positives and non-wake negatives pass. The user confirmed **“It wakes and answers”** after this correction. Preserve that successful check without claiming measured bilingual accuracy, perfect wake detection or complete AND-10 field acceptance.

Canonical roadmap/checklist now contains 48 items, 14 verified complete. AND-13, CHAT-06 and UI-01 record this release's scoped work. Existing broader milestone/lifecycle/QA tasks and AND-10 remain pending. The parent historical checklist retains its original tasks and sources; verified work items were checked off with verification notes.


## Concise assessments and natural voice direction — 2026-10-29

The user wants Motchi to synthesize shorter, more natural summaries explaining the practical state of a project, with supporting context available separately. They also report that real speech recognition and pause timing remain unreliable, and ask how to approach GPT-Live-style conversation. Do not reinterpret the earlier successful wake test as speech accuracy or turn-taking acceptance.

Source 0.17.1 separates the paired dashboard's natural assessment, next step, important caveat and collapsed explanation/evidence. Exact reference validation rejects wrong-project identities, invented message IDs, altered quotes and oversized output; labelled recorded-count fallbacks remain available. Later user-reported regressions take precedence over earlier AI success claims in the synthesis prompt. General chat hides unrelated project coverage. Only validated displayed assessments enter follow-up context. Existing checklist evidence, manual corrections, Undo and explicit work/approval boundaries remain intact.

Verified so far: 20 Python suites, 34 project-discussion cases, 26 Android core checks, 24 appearance checks, signed release build/lint/Kotlin tests. A real configured-provider synthetic conflict case returned a concise summary identifying an unresolved tablet failure despite earlier passing tests, with correct references. Signed Android versionCode 11 is installed in place over WLAN; the two updated Mac modules are copied, signed and normally relaunched. On-device presentation is recorded separately in ANDROID_VERIFICATION.md. Reference validation is not a general model-accuracy guarantee.

VOICE_CONVERSATION_PLAN.md records the diagnosed 0.84-second fixed pause cutoff, chunked ASR and capture discarded during a final answer request, plus missing TTS/echo/interrupt capabilities. Recommended next milestone separates conversation timing from project analysis, preserves explicit wake activation, and benchmarks a local turn controller against an optional GPT-Live client-delegation path. This is a proposal, not an implemented voice upgrade, API signup, new cloud-audio consent or authorization to start paid sessions. AND-10 stays pending.

On-device 0.17.1 verification subsequently passed: a real read-only progress question displayed the concise assessment beside the dog with a collapsed explanation and correctly retained unresolved voice issues. The canonical roadmap/checklist now has 49 tasks, 15 complete. Current voice work remains pending.

The final bridge-only restart later encountered the known locked-Mac startup limit (saved project state read waits); desktop-control explicitly reported locked and the calendar showed cached progress. Unlock/reconnection was requested. Do not claim locked startup is fixed or leave this limitation out of rollout status.

After the user approved the unlock/access request, the existing companion resumed and its authenticated service listened again. Calendar Mirror visibly confirmed Mac connected, the new assessment retained and local keyword listening. Reconnection is verified; this does not fix startup while locked.

## Local conversation direction — 2026-10-30

The user explicitly declines adding GPT-Live and wants similar conversation features in Motchi. This supersedes the optional GPT-Live prototype recommendation in the earlier voice plan. Retain local wake activation, use the Mac microphone fallback and keep answers/captions in the main character section. Speaker tracking should follow the person who activated Motchi; recognizing a registered identity remains a separate optional feature. Do not enable unrequested continuing conversations, create speech API credentials or start paid voice sessions.

VOICE_CONVERSATION_PLAN.md now proposes a separate nonblocking conversation controller, local bilingual endpoint estimation, temporary speaker matching plus conversational intent checks, and tested speech playback/echo-aware interruption. Upstream Smart Turn v3.2 documentation lists Chinese/English and an 8 MB int8 CPU checkpoint; sherpa-onnx documents local speaker identification. These are researched candidates, not installed or benchmarked upgrades. The existing Qwen recognizer and configured text answer provider remain in place; local speech does not imply fully offline project discussion. No application source, runtime, APK, checklist completion or voice acceptance changed in this documentation update. AND-10 stays open.

## Mac conversation increment — 2026-11-01

The user approved implementation and explicitly chose **continue implementing/testing on the Mac before updating the calendar**. Do not request WLAN details or install the staged APK until they resume calendar rollout. Retain local speech, wake-only one-question activation and the existing configured text answer provider; no GPT-Live or paid speech setup.

Source 0.18 adds continuous meter/keyword capture during analysis, superseded-turn cancellation, late transcript/answer/audio rejection, a 60-second question cap, minimum 1.2-second candidate silence, private Smart Turn v3.2 endpoint inference and an explicit unfinished-clause transcript guard. Resumed speech cancels endpoint confirmation. Missing setup requires Finish/Listen now. Protocol-2 clients get text before TTS and playback-only events; older calendar clients keep one combined event. Fresh activation preserves an outstanding project choice without granting ambient follow-up permission. Exact-project history, evidence-backed checklist changes, manual corrections, Undo and explicit execution/approval boundaries remain.

The pinned Smart Turn CPU model and ONNX runtime are installed privately on the Mac. Four public synthetic English/Chinese fixtures transcribe without normalized token differences. The acoustic endpoint alone wrongly finished an English “especially…” clause (3/4); the additional explicit guard holds it (4/4 controller decisions). This is a smoke check, not real speech accuracy or Doubao parity. Regression evidence and setup are in LOCAL_CONVERSATION.md. Signed Android 0.18/versionCode 12 build, lint and Kotlin tests pass; the APK remains staged and uninstalled.

Temporary speaker-reference matching, same-speaker intent filtering, overlap handling, echo-aware voice interruption, true streaming ASR and human conversational acceptance remain pending. Playback uses manual Listen now interruption while echo handling is unverified. AND-10 stays unchecked; do not infer completion from passing synthetic samples. Existing locked-Mac startup remains a separate limitation.

Verification: all 22 Python suites pass (30 conversation cases, seven endpoint process cases), along with 19 native checks, 50 Android JavaScript checks, release lint/Kotlin tests and signatures. Updated Mac modules are installed with a local backup and signed under the existing app identity. Normal restart was requested, but macOS reports the screen locked; the project service is waiting and live restart/microphone verification is pending. The user was asked to unlock or choose automated checks only. Do not claim a live reconnection before checking it after their response. No calendar APK was installed.

The user subsequently confirmed the Mac was unlocked. Post-unlock verification passed: the installed authenticated HTTPS service loaded six project groups without a catalog issue, source bytes match the committed modules, Qwen remains selected and Smart Turn is configured. A scoped 30-second microphone check measured changing input (peak RMS about 151), with the local keyword detector ready and no reported capture/turn-setup error. The shorter initial check returned zero during startup and was not accepted as capture proof. Temporary diagnostic device access was revoked and its microphone session stopped afterwards. This establishes Mac restart/input transport, not human bilingual accuracy or a calendar connection. The calendar was not updated; AND-10 and speaker/echo acceptance remain pending.

The user requested an open preview test. `android/preview.py --live` now serves the bundled dashboard on loopback with real project data, read-only discussion and native Mac voice controls. A real typed progress question completed beside Motchi, six project groups rendered and the preview microphone controls were checked then paused. Browser access uses host/origin/nonce checks; temporary bridge credentials remain server-side and are revoked on normal shutdown. Preview work/comment/checklist/approval mutations are blocked; the existing automatic analyzer continues independently. Twenty-six targeted HTTP/voice checks pass. Human bilingual speech acceptance and AND-10 remain pending; the calendar was not changed. See LOCAL_CONVERSATION.md.

## Faster endpoint and complete speech starts — 2026-11-01

The user reports the conversation is still too slow and recognition starts are inaccurate. The live preview showed surrounding conversation extending an activated question to the 60-second cap. Main-speaker identification remains unimplemented; do not claim this timing patch removes background speakers.

Source now checks a high-score complete endpoint after 560 ms and rechecks tentative results at 1.2 seconds. It retains a 2.4-second local wake buffer, preloads existing speech workers when listening begins, reuses a caption only for the exact activation/voiced revision, clears follow-up caches, and separates unclear transcription from endpoint failure. The optional cloud recognizer does not receive pre-activation buffered audio. The main section shows Thinking during analysis. Real reply time still includes project analysis.

Paced synthetic joined wake/question tests passed in both languages through the actual local keyword detector, Qwen and controller. Observed candidate silence was 580 ms English and 1220 ms Chinese, with exact caption reuse. Their answer is a local fixture, not a real provider timing/accuracy test. The existing four synthetic endpoint cases also pass. Updated Mac modules are installed with a backup and verified signing; desktop control reports the Mac locked, so restart and live verification await unlocking. The preview test microphone was paused and its temporary device revoked on shutdown. No calendar update was made; AND-10 stays open. See LOCAL_CONVERSATION.md.

## Voice patch restart — 2026-11-02

After the user unlocked and allowed the Documents prompt, the installed companion and HTTPS project service restarted. A process sample located the initial wait in the native completion-receipt file read; allowing access cleared it. The browser preview reconnected with six project groups and the installed voice module bytes match source.

Verification found Python rewriting three bundled bytecode caches and invalidating the signed app's resource seal. The bridge now disables bytecode writes before importing local modules and passes the setting to its speech children. Installed/re-signed code was restarted; the signature remained valid after actual speech workers loaded. The 17 hub and 43 conversation checks pass.

The calendar continued renewing its existing Mac microphone session, so a separate diagnostic client was correctly refused. Its temporary credentials were revoked. The user chose **finish checks without switching the microphone**; respect that choice and leave the calendar's session intact. The live browser stays connected with its microphone paused. This restart verifies service/worker startup and packaging, not a new human voice, primary-speaker or latency acceptance check. No APK was installed and AND-10 remains open.


## Article-guided turn recovery — 2026-11-02

The user reports continued voice failure and supplies two articles about interruption and end-of-question detection. Read both; apply their combined acoustic/text/context/caption/recovery guidance without treating marketing latency claims as measurements. The Mac controller now holds explicit incomplete clauses and filler/acknowledgment-only segments, accepts short and indirect requests, captions low-confidence endpoints, and keeps Qwen warm when only a snapshot's spoken revision becomes obsolete. Fixed language selections are honored; automatic bilingual recognition remains available.

During automatic finalization, a bounded two-second pre-answer window can recover meaningful continued speech as the same question. It withholds the speculative answer, cancels its generation, restores the original audio plus new words, and rejects late text/audio. Manual Finish closes that window. This is not speaker identification or unrestricted follow-up authorization. Playback still needs manual Talk interruption while echo cancellation is unverified. Voice requests get a shorter source-validated assessment and smaller disclosed history/task selection; full checklist review/counts remain intact.

Verified: 60 new turn-recovery/caption/language/race checks plus existing voice, endpoint, privacy, routing, portal and checklist suites. Real installed-model synthetic evaluation passed 11/11 chosen sentence cases, joined English/Chinese turns, unfinished one-second pauses and two same-question repairs with exactly one final reply. A separate installed-provider exact-project request returned a concise assessment with three valid history references in 11.33 seconds. This is not human accuracy, speaker isolation, reliable conversational latency or full-duplex acceptance. AND-10 remains open. Updated Mac modules are backed up, installed and signed; no calendar rollout. The current live preview was reopened for the user's voice check, whose outcome must be recorded separately.


The subsequent human check failed again: the user reported missing words/no answer and confirmed speaking close to the MacBook. A private direct microphone check bypassed wake/turn logic: Qwen and Whisper both recognized English/Chinese greetings; no progress question was verified. First PCM arrived about 8.7 seconds after starting that helper, so initial audio readiness is a measured issue. Wake phrases had excluded Hello Motchi, which the direct diagnostic heard. The preview also refused to renew an expired test even after explicit Talk.

Fixed those concrete gaps: Talk waits for PCM before its listening acknowledgment; Hello/Hi and a Chinese pronunciation variant are in the local keyword set; an unknown short name does not auto-submit a question outside a pending project choice; explicit local Talk can start another five-minute test while polling cannot renew it. Preserve the global pause and exact-device restriction. This is not main-speaker identification, proof of natural human conversation, or permission for calendar rollout. Do not mark AND-10 complete or describe the failed human check as passed. Raw diagnostic audio/results remain outside Git.

The final synthetic run also woke on two quiet greeting variants and rejected two unaddressed English/Chinese speech samples. These four selected fixtures do not measure real-world false activation or speaker filtering. The live preview showed Preparing before actual audio readiness, but no new human project-question success was established. Recording is globally paused again, its temporary device exception removed, and the preview remains open with the microphone off. No calendar update was installed.

## Conversation continuity repair — 2026-11-13 (source and staged candidates)

The user reports that answering Motchi's “Agent HUD or Agent Hunt” clarification
with “Agent HUD”/“H, U, D.” produces no useful follow-up. The supplied screenshot
shows a repeated filesystem-project choice. Source inspection found that project
routing ran before conversational context; the voice path concatenated the old
ambiguous request with `Project: <reply>`, and the native page discarded the
returned project choices. Provider reconnection after 120 idle seconds and session
rotation after 12 turns replayed only four recent messages. This explains a
reproducible continuity failure; it is not a measurement of human ASR accuracy.

The canonical source now keeps short answers with the preceding conversation,
binds a project clarification to its original question and offered IDs, resolves
names/ordinals or explicit choice buttons, rejects stale/cross-chat choices, and
shares this path between typing and voice. Explicit project switches, independent
questions, cancellation, work drafts and original agent/approval owners retain
their own routes. Recent discussion is scoped per chat and replayed as up to 24
complete messages within 16,000 characters. It remains in memory and bounded;
this is not durable unlimited conversation memory or automatic task dispatch.

Verified: 21 discussion/session tests, 80 project routing/history checks, 37 voice
privacy/routing checks, 30 follow-up checks, 18 latency/isolation checks, 71 turn
recovery checks, 11 HUD conversation tests, 31 Codex question checks and 34 project
memory/lifecycle checks. Isolated browser fixtures verify typed/voiced project
choices, exact click payloads, no work/approval dispatch, and the existing unified
question/result/role presentation. HUD TypeScript/web/native build and strict
signatures pass; 65 staged companion resources match canonical source. The build
retains the pre-existing nonfatal Rust debug-symbol stripping warning.

Two signed candidates and review evidence are in the continuation workspace's
`work/conversation-continuity/`. They are **not installed**; the main plugin cache
is unchanged. Runtime inspection found no pending live question or approval and
two disconnected owned chats, but an open voice conversation. Restart confirmation
was requested because that in-memory discussion would be cleared. The received
reply did not clearly authorize a restart, so installation remains pending. Preserve the running apps, existing candidates and all pending work.
The user-facing report is `outputs/motchi-conversation-continuity.md` in that
workspace. Human conversation acceptance, provider response latency and durable
conversation memory remain open. No roadmap/checklist completion changed (68/87).

## Installed continuity and smoother short replies — 2026-11-13

The user explicitly authorized restart and asked to improve conversation smoothness.
This supersedes the unresolved restart confirmation above. The continuity repair
is now installed in both signed apps and the main plugin cache. A subsequent
native-service refinement is also installed: the pause detector retains ordinary
Motchi question context across follow-up activation and explicit Talk. Short
answers such as “HUD”, “H, U, D.”, yes/no and Chinese choices can complete after a
stable normal pause even with an uncertain acoustic score. “Why?”, “Go on” and
“继续” work as explicit follow-ups to a preceding response. Fillers, unfinished
clauses, new wake-only sessions and unrelated short names retain their holds.
Dismissal, project-context invalidation and live-agent targeting clear/separate the
ordinary discussion expectation. No voice permission or work dispatch was added.

Verified: 11 voice-continuity tests (including the six new short-reply groups),
21 discussion/session tests, 80 project routing checks, 71 turn-recovery checks,
30 consecutive-turn/playback checks, 37 voice-routing/privacy checks, 27 Mac voice
checks, 31 Codex question checks and 18 discussion latency/isolation checks. A real
configured-provider synthetic discussion asked “Agent HUD or Agent Hunt?”, resolved
“H, U, D.” as Agent HUD, and answered “Why?” correctly after forced provider idle
reconnection. The three responses took 4.52, 5.52 and 5.22 seconds. This is text
provider continuity evidence, not human microphone/ASR or end-to-end voice latency.

Final runtime verification confirms 65 installed and cached resources matching
source, both strict app signatures, a fresh conversation ownership lease, no pending
questions/approvals and two disconnected owned chats. Saved settings, managed
identities, work receipts and HUD configuration are preserved. The saved microphone
preference is now **paused** (already paused before this rollout); it was not
reenabled. There is therefore no new capture-health or human voice acceptance claim.
Keep Conversation Open and Natural pause remain selected. Current character choice
is preserved. Both full rollback copies and one-time scripts are retained privately
under the continuation workspace's `work/conversation-continuity/` and
`work/conversation-smoothness/`. Do not rerun installers. The current report is
`outputs/motchi-conversation-continuity.md`. Checklist remains 68/87; long-term
conversation memory, low response latency and broad acoustic acceptance stay open.

## Typed Codex replies and acknowledgment repair installed — 2026-11-13

The user reported that typing in Motchi did not submit to Codex, then supplied a
live screenshot of “Desktop reply identity did not match.” Their actual diagnostic
answer arrived in this Codex chat while Motchi marked it uncertain. The installed
Codex handler validates the follower method and returns its inner result; the
upstream question adapter incorrectly expected the full method envelope and one
extra result layer. The repair accepts the observed unwrapped shape plus the older
explicit envelope. Request-ID correlation, original owner and exact nonempty turn
ID remain required. Wrong explicit methods, owners, turns and malformed receipts
remain uncertain. Only ordinary-question acknowledgments changed; no replay or
permission decision was sent, and earlier uncertain receipts remain preserved.

The shared composer also had two independently reproduced defects: question words
or punctuation silently changed Reply into a Motchi discussion, and delivery errors
were hidden in the unified view after clearing the text. Reply now sends literal
wording; helping with the question is an explicit action. Errors are visible,
duplicate clicks are blocked, and typed drafts bind to their exact chat/question.
Queued/uncertain answers retain wording through a missing card and service restart,
with copy/open-chat recovery and actual owner error reasons. An expired question
still requires the original-chat route; this does not add arbitrary follow-up
dispatch to completed turns or durable unlimited discussion memory.

Installed both signed apps and the main plugin cache, followed by a HUD-only
acknowledgment correction that kept the native conversation service running.
Fresh preflights found no live requests or active owned tasks before replacement;
the first HUD-only attempt stopped before mutation on a transient pending snapshot.
All 65 native/cache resources match source; settings, layout, managed identities,
work receipts and uncertain question receipts are preserved. Microphone stays paused.
Evidence: 15 Python adapter/receipt tests, 31 existing Codex question checks, three
browser suites, 12 upstream Desktop tests (including five real framed-socket
question delivery scenarios), web/native builds and strict signatures. A genuine
diagnostic question was imported and answered through Motchi before the final
receipt correction; a new human acknowledgment after that correction is unverified.
No synthetic live answer was sent. Checklist stays **68/87**.

Continuation evidence: `work/question-reply/`, `work/question-receipt/` and
`outputs/motchi-question-reply-fix.md`. Both rollout scripts are one-time only.
The scoped shipped-artifact investigation uses REA parent evidence
`ev_ad6c7ad98e193fb2e6214575f336910c2e373ba1dd5c96da3456a044183e8445`;
the report separates static evidence, live receipt observation and fixture results.

## Unified coordination and local speech rebuild — 2026-11-13

The user wants one Motchi voice/text interface for incoming agent questions/results
and outgoing answers/tasks, using Agent HUD's original messaging and paper-plane
behavior. Clear explicit tasks route automatically; ambiguous destinations need
clarification. Roles and independent task-finished/monitoring notification settings
are required. The latest voice decision is **local/open-source speech only; no paid
cloud voice API**. The existing configured Codex text provider remains. Tailscale
sign-in is deferred; phone disabled/unpaired; T3 Code evaluation-only.

Source and signed candidates are ready in `work/conversation-rebuild/` in the
continuation workspace. A private allowlisted action calls the same `AgentMessages`
owner with a fixed Motchi sender. Original queues, receipts and flight events remain.
The backend lock is released before delivery; bounded socket workers and independent
rotating receipt polling prevent slow sends from blocking question ownership.
Exact-project/chat routing uses enabled task categories and explicit agent names.
Unavailable named agents never silently select another provider. Ambiguous choices
retain the literal task and token; explanation actions cannot resolve those choices.
The read-only answer model has no send tool. Durable at-most-once receipts preserve
uncertain outcomes without replay. Automatic routing covers existing reachable
chats; fresh-chat creation retains the reviewed fallback.

The popup adds an editable paper-plane draft, stable operation IDs, task choices and
120 visible in-memory messages. New settings default on for automatic clear-task
sending, task-finished notices and monitoring notices. Quota answers use fresh
provider readings; unavailable/stale remains unknown. Turn completion and token
usage never imply project completion or model allowance.

Local speech now uses one extracted endpoint policy, contextual short replies,
patient pauses and bounded PCM streaming into one native audio engine. Adaptive
buffering checks production headroom before early playback. Cancellation/partial
failure never repeats a partly spoken answer in another voice. Shorter warm/friendly
style instructions improve measured warm synthesis. See `docs/LOCAL_CONVERSATION.md`
for GitHub research: retain installed Qwen3-ASR, Smart Turn and Qwen3-TTS 1.7B/MLX on
the 8 GB M2. Warm first chunks took 0.930–1.006 seconds; full generation took
3.556–4.488 seconds. Cold generation still took 22.234 seconds. These are synthetic
synthesis measurements, not actual native playback onset or end-to-end human voice
timings. The 0.6B model download failed and was not activated.

Verification: 94 HUD Python tests including 16 focused rebuild checks; six expressive
checks; existing voice/privacy/recovery/continuity suites; five native socket tests;
four browser suites; TypeScript/web/native builds; Swift normal and silent-stream
self-tests; strict signatures and 67 candidate resource matches. The settings
screenshot was visually inspected. Earlier literal Codex-answer/ack repairs remain.

Rollout is **installed in both signed apps and the main plugin cache**. The first
preflight stopped before mutation because new unrelated Codex questions arrived.
Once those cleared, a fresh preflight confirmed no live requests, completed owned
tasks and no HUD drafts; the existing restart authorization was used. All 67
resources and both executable hashes match the candidates. Settings bytes, layout,
managed identities, work receipts and uncertain question receipts are preserved.
The HUD owns the single character with a fresh lease; current character stays
`motchi`. Microphone remains paused/idle. Live shared message discovery returns
four reachable chats, all projected as message targets. Quota answers retain actual
provider availability. A later live question imported normally after startup;
no synthetic answer/message was sent. Private rollout and verification evidence,
full rollback locations and the one-time journal are in `work/conversation-rebuild/`.
Do not rerun its installer. Checklist stays **68/87**. Durable memory, broad agent
parity, automatic fresh-chat delegation and human voice/wake/latency acceptance
remain open. User report: `outputs/motchi-conversation-rebuild.md`.

## Passive Agent HUD-style notices installed — 2026-11-13

The user clarified that routine project updates should use small text bubbles with
the agent icon/name and what finished. Only requests needing a response or explicit
user actions should open the full conversation. Completed replies previously shared
the full-answer opening queue; checklist celebrations and inbox review/blocker
entries could also expand the conversation automatically.

These paths now use a separate non-activating compact notice with existing Agent
HUD provider artwork, dark rounded styling, project title and result excerpt.
Notices last eight seconds, pause on hover, and offer Dismiss or exact-notice/chat
Open conversation. They cannot activate capture, send work or answer a request.
Actual questions/approvals retain the original owner and attention policy. Late
text/voice answers no longer reopen dismissed conversations; full replies remain
available. Completed-result deduplication survives restart. Settings switches remain.

Installed native companion and 68 main-cache resources after no-live-request checks,
paused/closed voice and completed exact owned turns. The original HUD process stayed
running, preserving connections and any unsaved drafts. No HUD binary change was
needed: the shared companion owns the new notice surface. Settings, layout, identities
and delivery receipts are preserved; microphone remains paused. One-time rollout,
rollback and verification: continuation `work/passive-notices/`. Do not rerun it.

Swift self-tests cover wake/late-answer policy, response requirements and attributed
payloads. Browser checks verify real Codex/Claude icons, no automatic opening/input,
explicit exact-notice open/dismiss, safe text and Reduce Motion. Both screenshots were
visually checked. Signatures/resources verify; no synthetic live answer, message,
approval or microphone activation was sent. Wake accuracy remains a separate human
check. Checklist stays **68/87**. Report: `outputs/motchi-passive-notices.md`.


## Saved-answer recovery inside Motchi and GitHub review — 2026-11-13

The user identified the unwanted Open Codex redirect as an old “delivery uncertain”
warning or saved answer. Historical recovery now stays in Motchi: saved wording
and its question appear with Review follow-up, opening an editable new message to
the exact agent chat. Only Send follow-up submits through the existing Agent HUD
message owner/queue. It does not answer an expired request or mark the previous
receipt confirmed. Original question receipts and saved wording remain intact;
no automatic retry, synthetic answer or permission decision was sent.

Existing unfinished message drafts and sending/queued/uncertain receipts block
overwrite. Disconnects and intervening questions/approvals disable follow-up
submission, with current capabilities included in the UI render key. A receipt
without saved wording can start an empty draft. Live replyable questions take
priority over unfocused observer cards. The web preview now includes the existing
sendAgentMessage control route; unsupported live permissions retain their original
owner/interface. Follow-up card contrast follows the selected HUD palette.

Installed the shared native conversation resources and main plugin cache; the HUD
uses that same conversation and stayed running with its connections/drafts intact.
Both exact owned tasks were freshly confirmed completed, with no live requests at
preflight. All 68 resources, both signatures/executable hashes, preferences,
managed identities, work/question receipts, layout and message outbox verify.
Three live samples show paused/idle capture, collapsed conversation, a fresh owner
lease and a reachable exact chat for the historical recovery. Validation: 31 Python
tests, three browser suites including offline/disconnect/request races and duplicate
submission, plus visual review. Actual human follow-up delivery remains untested;
no live message was sent. Checklist remains **68/87**.

One-time rollout, rollback and verification are under the continuation workspace's
`work/inline-replies-upstream/`; never rerun its installer. User report:
`outputs/motchi-inline-replies-and-github.md`.

GitHub review: Motchi is private, remote main at `9172590`, local HEAD `4826306`
one commit ahead plus substantial pending source changes. The remote tree lacks
several recent installed bridge/notice modules. Agent HUD main `3650823` is 49
commits ahead of Motchi's pin `d14bc43`; its ordinary Codex reply adapter still has
the wrapper expectation repaired locally. Preserve that patch. No commit/push or
upstream upgrade was performed. See `docs/GITHUB_ORGANIZATION.md` for immutable
sources, edition/build layout, the prototype-only CI gap and proposed cleanup.
Tailscale remains deferred, phone disabled/unpaired and T3 evaluation-only.


## GitHub source checkpoint 0.19.0 — 2026-11-13

The user explicitly requested updating the Motchi GitHub repository with a smart
digital calendar folder, a plugin folder containing Motchi HUD, and a SKILL.md
covering the combined plugin/HUD. The canonical plugin path remains
`plugins/progress-pet/`; `smart-digital-calendar/` now owns the Android application,
calendar edition manifest and build entry point. The shared Mac engine remains in
the plugin. Legacy calendar build/preview commands delegate to the new source;
source tests and current guides use the new paths. No installed data, signing
identity, pairing, checklist or application runtime was migrated or reset.

The plugin root `SKILL.md` covers the companion and Motchi HUD, linked by a new
`skills/motchi/SKILL.md` discovery entry through the existing manifest. Both plugin
manifests now use 0.19.0 and describe the unified product. The calendar APK and
exported edition versions keep their independent versioning. Root/plugin/calendar
READMEs show the source boundaries and distinguish the native HUD from the separate
Electron prototype. The source checkpoint also includes the pending local
character, question/receipt/recovery, local voice, routing and passive-notice fixes
already documented above; runtime receipts/transcripts, apps and caches are excluded.

Validation: 94 HUD unit tests, 8 Codex edition tests, 18 agent edition tests including
the official MCP protocol, and 7 marketplace packaging tests pass (127 total).
Both new skills pass the skill validator using the existing development environment.
Calendar verification passes 51 preview HTTP/voice checks, 10 handoff checks, 26 UI
checks, 24 appearance checks, 10 playback checks and main-work/reply-feedback suites.
New and legacy build/preview help routes work; manifests, relative entry links,
shared host paths and all 145 Python source parses pass. The move preserves 32
Android source files (with existing Windows line-ending normalization); only the
shared Mac import path in preview_live.py changed. No APK build/install or native
app restart was performed for this source organization. Checklist stays 68/87,
microphone Pause is preserved, and human voice/delivery acceptance remains open.

## Shared UI, unified settings and microphone controls — installed 2026-11-13

The user requested matching Motchi/HUD interfaces, unified settings, usage display
and smoother microphone toggles. Both installed apps and the main plugin cache
now use the shared Agent HUD palette/settings CSS and a conversation adapter.
The HUD has one sidebar with direct companion pages instead of nested settings
navigation. Main-companion settings preserve the requested page when opening the
HUD. Global HUD appearance reaches the native conversation and embedded pages;
changes do not reload a focused role draft. Existing companion appearance values
are retained. See `docs/SHARED_UI.md` for the retained Swift/WebKit boundary and
experimental per-screen appearance limitation.

Microphone controls acknowledge exact request IDs, show Starting/Pausing and
visible failures, and allow Pause while capture is starting. Capture is signaled
before wake-model teardown; bounded helper shutdown avoids the prior two-second
wait per process on the UI path. A failed explicit start persists Pause. Both
surfaces use the same service; no paid voice service was added or capture enabled.

Installed signed candidates after fresh no-live-request/no-draft checks and
completed exact old owned turns. Preflight stopped before mutation on the absent
old registry and an incomplete large snapshot; both checks were corrected before
rollout. Current runtime has no managed-chat registry file; absence was preserved,
not reconstructed from history. Earlier backups remain. All 73 native/cache
resources, final executable hashes and strict signatures verify. Saved companion
preferences, microphone Pause, work/question receipts and outbox are preserved;
the HUD owns the existing husky. A live acknowledgment probe made no capture
command and confirmed paused/not running.

The requested Show numbers switch was enabled through the running HUD's normal
Display settings (no draft created). Readback confirms saved/on and no unsaved
layout. The sole saved presentation change is the active screen's showsNumbers
false → true. Token usage was already enabled. Codex uses a custom provider with
no ChatGPT-plan quota; no remaining allowance was invented.

Validation: 99 Python integration tests, five socket tests, 73 microphone/lifecycle
checks, 21 conversation-rendering checks, five browser suites, built-HUD sidebar/
transport/theme/draft checks, Swift self-tests and visual review pass. Native live
settings show the shared sidebar, saved voice choices and Microphone off. Human
wake/startup/acoustic acceptance remains open. Checklist remains **68/87**.
One-time rollout/rollback evidence is in continuation `work/unified-ui/`; never
rerun its installer. Report: `outputs/motchi-shared-ui.md`. Product source is local
and uncommitted after GitHub checkpoint 0.19.0; this task did not push a release.

## HUD conversation surface and account connections — 2026-11-14

The user clarified that the desired conversation design is the translucent black
HUD hover panel, not the opaque settings palette. The native bubble now uses the
pinned HUD ground/ink/divider rules without backdrop blur, a thin project selector,
neutral compact controls and fewer nested cards. A validated short HUD lease carries
the active screen's appearance, transparency, panel width and spacing into Swift/
WebKit. Reading links to Display. Style changes retain the composer DOM/caret;
settings keep their opaque shared cards. Source guide: `docs/SHARED_UI.md`.

Settings → Agents adds account access beside existing API controls and a distinct
account-limit section. New **Sign in with ChatGPT** uses the official Codex CLI
OAuth API in an isolated Motchi CODEX_HOME with file-owned credentials. **Use account
for Motchi** selects it for the next read-only discussion turn and registers its
home with the existing HUD quota reader; the configured provider remains selectable.
Switching refuses an active answer and does not migrate live tasks or approval
owners. No failed account request falls back to paid API. Other common agents have
official client opening and supported upstream quota/web-sign-in routes; this is
not universal subscription OAuth or a replacement for each agent's own login.

Free/paid plan limits display provider-reported windows, remaining percentages,
plan, reset and freshness; unknown is not zero/unlimited. Official Claude, GitHub,
Cursor and Antigravity docs were fetched and reviewed. OpenAI docs returned 403;
Codex 0.163.0's generated protocol and a real signed-out isolated account/read were
verified instead. No static Codex entitlement or fixed prompt allowance is claimed.
See `docs/ACCOUNT_CONNECTIONS.md` for supported paths and remaining acceptance.

Both app bundles and main plugin cache are installed with **75** matching resources,
strict signatures and matching executable hashes. Existing preferences/presentation,
question/work receipts, outbox and absence of the old managed registry are preserved.
Mic stays paused. The new account service reports configured/notConnected without
creating an account home, starting OAuth, sending an agent message or running a turn.
The original read-only local question remains with its original Codex owner.

The one-time installer timed out waiting for a fresh screen/pet anchor acknowledgment
after both apps launched. CUA reports **Mac locked**. File/service recovery audit
passes and conversation ownership is fresh, but the screen presentation lease is
expired and native on-screen verification remains pending until unlock. The user
was asked to unlock; do not rerun the installer or call visual acceptance complete.
Rollback, journal and audit are in continuation `work/hud-surface-accounts/`.

Validation: 112 Python integration tests (110 full-suite plus two additional switch
ownership cases), 13 account tests total, TypeScript checks, Swift self-tests/builds,
five conversation/browser suites and built-HUD simulated login/free-quota/mode-switch
checks pass. Real OAuth completion and subscription-backed answer generation need a
user login; no acoustic acceptance was attempted. Checklist stays **68/87**. Product
source remains local/uncommitted after the published 0.19.0 checkpoint; no new push.

## Free-account and paper-plane capability audit — 2026-11-14

The user asked how other agents can sign in on free plans, report quotas and use
paper-plane messages. Source and official-documentation audit is recorded in
`docs/FREE_PLAN_CONNECTIONS.md`, covering all 33 pinned client entries. Current
delivery supports Codex, Claude Code, Antigravity and existing DeepSeek Harness
sessions; account/quota detection for other clients is not message support.
Only Codex sessions were reachable during inspection. The observed Copilot free
educational quota was cached/stale, not a verified fresh remaining balance.

Antigravity documents a baseline allowance and has a delivery adapter. Copilot
documents limited Free access through its CLI/SDK; an SDK message adapter is a
proposal. Cursor has account login and quota reading but needs a session adapter
and compatible permission handling. Current Qwen OAuth docs require Plus/Pro;
older free-OAuth claims must not be repeated. Claude's free website account is
not listed as Code entitlement. Remaining entries retain provider-specific and
unverified eligibility labels. Hermes's Nous reader can report usable credits
without paid-service access; that alone does not prove model entitlement.

Proposed settings distinguish Signed in, Quota available and Messaging ready,
with exact account/session binding and no silent paid-API fallback. No adapters,
sign-ins or live messages were added by this research. No apps restarted, hooks
changed or capture started; microphone remains paused. Checklists unchanged.
The HUD presentation lease is now fresh again, but no screen inspection occurred;
the preceding native visual-verification requirement remains open.

## Account linking and incoming status — installed 2026-11-14

The user chose account sign-in, quota checking and incoming activity first;
additional outgoing paper-plane adapters are deferred. Settings → Agents now
offers official Sign in, Link account and refresh, Setup guide, account/limit
status and Incoming messages. Claude uses its official Code login when available;
Copilot uses GitHub CLI's browser login for quota identity; Cursor/Antigravity use
their installed apps; Hermes adds a Nous OAuth credential without selecting a
different model provider; Qwen opens its official /auth flow. Existing quota-only
website login controls remain. Missing clients/unsupported quota remain explicit.

User-initiated linking refreshes for up to two minutes, enables Copilot's existing
quota reader when needed and restores Live status if off. It never enables
approval opt-ins or trusts hooks. Merely opening Settings launches no login.
Account IDs, retired profiles, sign-out/errors, expired reset windows and readings
older than 15 minutes are handled distinctly. Incoming status shows observed
client chats, hook state, supported questions and available received results;
it does not infer a billing account for chats whose logs do not establish one.
Copilot/Cursor/Qwen/Hermes native clarification reply parity still needs adapters.

Installed the signed **HUD-only** candidate after checking no live requests,
owned tasks or unsaved HUD drafts. An initial preflight stopped before mutation
on projection age; a fresh observation allowed rollout. Native Motchi retained
the same process/executable and all **75** source/cache resources. Settings/layout,
managed-registry absence, question/work receipts and outbox are preserved. No
new account login or agent message was sent; microphone remains paused.

Live native Settings verified the existing GitHub account as
`free_educational_quota`, with **0% used / 100% remaining**, reset
2026-12-01T00:00:00Z, observed 2026-11-14T15:54:30Z. The account-link/refresh control
works; no Copilot chat is currently observed. No universal free capacity is
inferred. The shared native conversation was also inspected on the unlocked Mac:
the HUD surface/lease is active and Escape returns to the collapsed state. This
resolves the previous native visual-verification pending state; actual new-account
OAuth and human speech acceptance remain open.

Validation: eight account-state tests, eight native connection/receiver tests,
TypeScript, frontend/native builds, built-interface login/quota/error/incoming
fixtures, pinned Cargo dependency patch and signatures pass. Source remains
uncommitted; no GitHub push or checklist gate change (**68/87**). One-time rollout,
rollback, review and evidence: continuation `work/account-linking/`; do not rerun
its installer. Report: `outputs/motchi-account-linking.md`.

## Connection-first settings and sale preparation — 0.20.0, 2026-11-15

The user requested account-first setup, a bug audit, an Agensi sales package, paired
HUD/companion updates and a GitHub update. Other agents do not uniformly expose
OAuth, free-plan execution, quota or cloud history. The existing official client/
quota-site/API integrations retain their truthful capability boundaries.

Settings now leads with connection, reported limits/recent local client history,
then roles/configuration. Disabled-agent sign-in controls stay reachable and linking
restores monitoring. Existing account or saved API/client configuration unlocks setup;
installed-only clients and old sessions do not. Explicit sign-out locks new settings,
while a quota outage keeps established setup. Native role saves recheck a fresh HUD
projection, preserving unrelated roles/drafts and allowing disable/removal. Roles
remain routing preferences, not execution permission. Global privacy/mic/display
controls remain accessible. Conversational quota answers now reject stale, retired,
signed-out and past-reset readings like the account page.

Both locally signed apps and the main plugin resource cache are installed at native
release 0.20.0. All 76 resources, executable sections/signatures, saved settings,
managed-registry absence, question/work receipts and outbox verify. No owned tasks,
live questions, active outgoing sends or unsaved HUD/role drafts existed at fresh
preflight. An initial raw executable-hash check stopped before mutation because
code signing changes metadata; Mach-O section comparison then verified identical
executable content before rollout. Microphone remains paused; no account login,
real agent answer/message or capture was sent. One-time evidence/rollback:
continuation `work/sale-package/`. Never rerun its staging/install scripts blindly.

The native screen check is pending: CUA reports the Mac locked after installation.
The user was asked to unlock. File/service checks pass with fresh ownership. Check
screen/anchor and appearance after unlock before clearing pendingVisualVerification.

Fixed HUD/native version metadata and replaced generic upstream update text with
Motchi paired-release guidance. The pinned open HUD had no active update feed; no
wrong-app automatic download was found. There is still no native auto-updater or
public download channel. A new fail-closed production packager requires clean
portable app inputs, matching versions/publisher, Developer ID/hardened runtime and
notarization; current personal launch configs/ad-hoc apps are rejected.

Agensi rules rechecked 2026-11-15 still exclude installed plugins/binaries. Skill
0.4.0/protocol 2 is a six-text-file review candidate with a separately disclosed
native runtime. Prepared listing, media fixtures, source archive, update guide and
release blockers; seller inquiry is drafted, not sent. No upload/publication/sale.
No valid production Apple signing identity is installed. Portable first-run setup,
clean-customer upgrade, real OAuth/question/voice acceptance and Agensi eligibility
remain blockers. Do not call this package commercially ready. Calendar stays separate,
Tailscale deferred/T3 unconnected; canonical checklist remains **68/87**.

Validation for 0.20.0: 114 HUD/service Python tests, 18 shared-agent tests including
the official MCP client, 8 Codex-edition and 7 older Agensi-packaging tests, 11 TS
account/setup tests, 8 native tests and 2 release-boundary tests pass (168 total).
Also passed TypeScript, frontend/native builds, native self-tests, 21 conversation
checks, seven browser suites, skill validation and fresh pinned-source preparation.
Known Tao/rust-objcopy build warnings remain; these are development builds. No human
voice, fresh OAuth or real cross-agent answer was used as a regression test.

## 0.20.0 installed visual follow-up — 2026-11-15

After the user unlocked the Mac, native screen inspection verified the HUD's
0.20.0 Live footer, connection-first account layout, Agent roles navigation and
paired-update guidance with the unconfigured updater. No settings were saved.
Read-only service evidence showed a fresh HUD anchor/conversation lease, the HUD
owning the husky, paused microphone/idle voice and one live question. Its original
owner remains unchanged.

The user then confirmed opening Motchi's conversation bubble. Selecting the exact
installed companion still timed out after earlier ScreenCaptureKit capture and
noWindowsAvailable failures. Native bubble visual verification remains incomplete;
keep pendingVisualVerification true. The inspection tool is the blocker, not the
locked Mac or an outstanding request for the user to open the bubble. No restart,
message, answer, microphone capture or account sign-in occurred. Partial evidence
is recorded in continuation work/sale-package/unlock-visual-verification.private.json.
The sealed creator-review archive and product binaries remain unchanged. No sale
or roadmap acceptance gate changed; canonical checklist remains **68/87**.


## Claude account detection and visible Copilot allowances — 2026-11-15

The user reported Claude not linking after login, a Sign in button beside an
already linked GitHub account, and missing Copilot quota. The generic client
launcher always rendered Sign in. Claude's desktop reader also discarded a
successful authenticated account when the usage response had no numeric windows;
HTTP refusals fell through to an unrelated missing-Claude-Code message.

Installed a HUD-only correction. Linked accounts now offer their official sign-out
route and Refresh account, with native credit/request quantities near the top.
Claude retains authenticated identity when a successful usage response omits limits;
explicit error payloads and refusals cannot establish a connection. Desktop 401/403
errors now name quota access. A bounded read of Claude's last-known account metadata
can show Desktop account detected and open its account controls during outages;
this weaker evidence never becomes verified authentication, quota or role access.
Sign-out opens the official app/CLI flow and waits for subsequent account readings;
opening it alone does not mark the account signed out or delete credentials.

Live inspection confirmed a Claude desktop Free session, then both Claude and
GitHub linked in the installed HUD with sign-out controls. Claude returned an
authenticated account but no readable quota windows; its plan was not reported by
the reader and no allowance was invented. Copilot's fresh credit allowance and
reset are visible. Temporary quota-access/network failures occurred before the
successful readings. No login, logout, agent message or answer was performed.

Both HUD-only rollouts preserved the same native companion process/executable,
its saved work draft, settings/layout, receipts, outbox, registry absence and
microphone Pause. All 76 source/cache/native assets still match. Final one-time
rollout/rollback evidence is in continuation work/account-state-repair/refinement/;
the initial candidate and rollout remain in its parent. Never rerun these installers.
Validation: 13 account-state tests, 30 Claude reader tests, three native login/logout
tests, built-interface browser checks, type/build/signature checks and clean pinned
source preparation pass. The earlier native conversation screen limitation remains
separate. No checklist/sale gate changed; the sealed creator archive is unchanged
and predates this fix. Include this source increment in the next sale package.

## Open conversation, observed usage and desktop Hermes — installed 2026-11-15

The user requested open discussion across chats, explicit new task chats,
noninterrupting additions to ongoing tasks, researched Free-plan limits and use of
the existing desktop Hermes. They explicitly chose Hermes as a task agent, not as
Motchi's own conversation model. Account/Portal monitoring remains available.

The composer defaults to All chats with shared recent typed/voice discussion.
This chat or an explicit named chat uses its available history. Passive selection
does not pin a new task. New task chat prepares a separate Codex draft; an explicit
natural-language new-chat request resolves its project and first task before
starting. Missing/ambiguous information stays a clarification. Existing drafts,
uncertain receipts and question owners are retained, including on connected agent
chats; a blocked new draft leaves its typed text in the composer. Managed Codex
additions use the exact active turn's existing steering route. Other supported HUD
routes queue additions after the current turn. New-chat receipts retain a returned
exact destination for follow-ups; uncertain creation is never automatically replayed.

Claude's official Free policy was checked: session limits reset every five hours,
but message capacity varies with demand and has no published fixed denominator.
The account page links that policy and displays observed recent local usage,
counting visible session trees once. Local logs do not cover all website/other-device
activity or reliably attribute billing accounts. They cannot produce an invented
remaining allowance. Existing authenticated quota readings remain authoritative.
Stale previously connected accounts retain Refresh/sign-out controls.

GitHub's earlier 0% meant used. The saved existing quota display preference is now
remaining; live installed UI confirms 200/200 credits and 100% remaining. Other
settings/layout values were preserved. Claude's live desktop account was detected
but its fresh quota reader was unavailable during this inspection; the UI reports
that state and does not require an assumed new login.

Hermes defaults to Existing desktop setup. Explicit Hermes work opens the installed
interactive `hermes chat --in … --query-file …` in Terminal, preserving its configured
model, credentials and native approval flow. The prompt is a private file, never
shell-interpolated; no bypass/trust flags are added. A launch receipt is not task
acceptance. This does not inject into an existing Hermes chat or give its native
questions/permissions Claude/Codex reply parity. Real Hermes task execution remains
unverified. Motchi's configured Codex conversation model stays unchanged.

Both locally signed 0.20.0 apps and the main plugin cache are installed. Fresh
preflight had no owned tasks, live requests, active outbox deliveries or unsaved
HUD drafts. The existing persisted native work draft was backed up and preserved
exactly. All 78 runtime resources/cache files, both executable hashes/strict
signatures, saved settings/layout, managed-registry absence, receipts and outbox
verify. Microphone remains paused/idle; fresh ownership and snapshot checks pass.
Later requests kept their original owners. No test sent a live task, message,
answer, permission decision or microphone audio.

Installed native UI inspection verified Claude policy/coverage, Hermes desktop
selection plus account option, Copilot remaining quota and the companion's shared
surface with All chats/New task chat controls. This resolves the earlier native
screen-verification blocker. One question changed to its existing disconnected
fallback during inspection; its answer was not touched. Live question delivery,
fresh OAuth and human voice acceptance remain separate unverified cases.

Validation: 124 HUD/service Python tests, 14 account-state tests, 30 Claude reader
tests, three native account tests, TypeScript, frontend/native builds, strict
signatures and five browser suites pass. Earlier 37 Codex control, 80 project
routing/history and 30 bilingual follow-up checks also passed for this increment.
Fresh pinned-source preparation reproduces the affected HUD sources/assets.
One-time rollout/rollback and validation evidence: continuation
`work/open-conversation/rollout-3/`; never rerun its installer. Earlier candidates
remain uninstalled. Report: `outputs/motchi-open-conversation.md`.

Source publication includes only product code, tests and documentation. The sealed
sale archive is unchanged and is not commercially ready. Calendar, Tailscale and
T3 settings are unchanged; no roadmap acceptance gate changed (68/87).

Publication follow-up: implementation commit `80412c9` is saved locally. The
authorized GitHub push failed to connect to github.com:443; a read-only remote
check and a bounded push retry also timed out. Do not claim this increment is on
GitHub yet. The local installation and validation above are complete. Resume the
normal non-force push when GitHub becomes reachable; preserve these commits.

## Claude Free observer, unified notices and Android phone preview — 2026-11-15

User requested a real Free-plan balance/reset workaround, all HUD notices through
Motchi without separate popup icons, removal of the bubble tail, and an Android
workflow like Jazzen Chen's phone/watch demonstration. Research found Claude Free
message responses can expose actual usage/reset windows when `/usage` is empty.
Built an independent narrow Chrome/Native Messaging observer; see
`docs/CLAUDE_FREE_QUOTA.md`. It saves quota metadata only, verifies Free-plan
organization, handles SSE/Connect and keeps original observation times. Paid/unknown
plans and expired data cannot become a fabricated Free allowance. The HUD reader,
last-observed labels and countdown are installed. The extension is packaged but
**not enabled**; permission to load the unpacked Chrome extension was requested.
No live Free quota reading or test prompt has occurred. Desktop-only Claude messages
do not update this browser observer; live acceptance remains pending.

Quota/account/hook notices now share Motchi's passive bubble and persistent bounded
Updates history, with fresh lease/ID acknowledgment and original-UI fallback.
Source attribution stays inside the bubble. The triangular conversation tail is
removed for all dock positions. Original agent question/approval owners remain.

Added `plugins/progress-pet/hud-companion/android/` with a separate `io.motchi.phone`
APK. Explicit conversation pairing enables read-only Motchi discussion, existing
HUD paper-plane messages, offered new chats and supported ordinary answers, using
stable phone operations plus original receipts. Status-only credentials never gain
control. Unknown delivery cannot replay; a missing operation is closed before a
late POST can execute. Android on-device transcription requires 12+ and a supported
installed recognizer; typing works on 8+. Offline TTS is explicit. Foreground
updates/limits/notices work through the Mac service. No background push, Wear OS,
iCloud bridge or universal remote permission support. The reference's mobile source
is private; no claim of copying it or matching paid Remote. APK compiles, is locally
release-signed with a separate private key and passes lint; physical-phone network,
speech and agent-message acceptance remain unverified.

Both desktop apps and main cache are installed at development 0.20.0. Fresh
preflight had no owned tasks, live questions/approvals or pending outgoing sends.
All 79 resources, signatures, settings, identities, receipts and the existing
persisted work draft verify. The user already had a running Tailscale status
listener and one paired phone at inspection (newer than this chat's earlier deferred
setup); its token/device/config/code records were preserved and retain status-only
scope. No Tailscale Serve change, new pairing, microphone activation or live message
was performed. Microphone remains paused/idle. Do not rerun the one-time rollout:
continuation `work/quota-phone-notices/final/` records backup and installation.
The Mac was locked during final CUA inspection; installed screen verification is
pending. User was asked to unlock. No roadmap acceptance gate changed (68/87).

Validation: 145 Python tests, 69 Claude reader tests, account/native tests,
TypeScript, native build/self-tests, six browser suites, quota decoder/observer
fixtures, release APK build/lint and fresh pinned-source preparation pass. Android
lint retains translation/deprecation warnings; no commercial-ready claim. Upstream
Agent HUD remains pinned. Existing Agensi archive remains unchanged and predates
this increment. Source-only GitHub publication is authorized; record its actual
result separately. Report: continuation `outputs/motchi-quota-phone-notices.md`.

Publication completed: implementation commit `131c216` was pushed to GitHub `main`,
including the earlier pending `80412c9`/`ca08085` commits. Remote publication is no
longer blocked. Only source, tests and documentation were committed; APKs, native
bundles, signing keys, browser observations and private receipts remain local.


## Observer activation and Android/iPhone home-screen app — 2026-11-16

The user approved enabling the Chrome observer, confirmed unlocking the Mac,
selected an installable Android app and identified an Honor Magic7 while asking
for broader Android/iPhone compatibility. The existing signed Android APK remains
available and unchanged. Added an installable home-screen web client at `/phone/`
inside the HUD plugin; the calendar stays separate. See
`plugins/progress-pet/hud-companion/PHONE_APP.md` for setup and compatibility targets.

Chrome visibly confirmed the local Claude Free observer enabled. Its native host
is registered to the exact extension origin; native framing and invalid-payload
rejection verify. Claude's new tab stopped at a human-verification challenge. No
chat prompt was sent, quota consumed, login automated or live allowance captured.
Browser-native delivery and the user's next ordinary completed Claude browser
message remain necessary for actual quota acceptance. This supersedes the prior
packaged-but-not-enabled status; desktop-only activity still cannot update it.

Before rollout the native Motchi bubble was visually verified with the shared
HUD surface, no triangular tail and microphone paused. The original live question
was shown with its owner and not answered by testing. The new phone surface adds
All chats discussion, exact question replies, offered new chats, ongoing-task
messages through the existing queue, project checklists, limits, notices and
reviewed receipts. It keeps unavailable destinations explicit and never replays
uncertain sends. A reload checks the same operation; expiry/revocation recovery
preserves its receipt before a new pairing. Browser pairing uses a separate
Secure/HttpOnly/SameSite cookie; no bearer is returned in that browser flow.
Existing APK bearer and status-only cookie access remain compatible.

Explicit Record/Finish/Cancel uses the phone microphone and uploads bounded mono
PCM through private Tailscale HTTPS to the Mac's installed offline Qwen recognizer.
It produces an editable transcript and cannot submit work or enable the Mac mic.
There is no cloud speech fallback, wake capture or automatic spoken reply in this
web client. Backgrounding stops capture; an upload already accepted may finish
locally, with its result discarded and temporary audio removed. Typing remains
available. Native Android offline recognition and TTS are unchanged. Current
Chrome and iOS/iPadOS 16+ Safari are web compatibility targets; WebKit desktop
fixtures are not physical iPhone validation. No IPA, TestFlight or watch app.

Both locally signed 0.20.0 desktop apps and the main plugin cache are installed.
Fresh preflight had no owned tasks, live questions/approvals, active outbox sends
or working phone operations. All 88 runtime/cache resources, executable hashes,
strict signatures, settings/layout, saved work draft, receipts/outbox, absent
managed registry and phone database records/scopes verify. The existing phone
retains status-only access; no code was issued or pairing silently upgraded.
Tailscale Serve configuration was not changed. Microphone remains paused/idle.
The running service serves phone assets and refuses unauthenticated control/audio.
A fresh conversation lease verifies. After rollout the Mac relocked, so the final
installed phone-settings screen check remains pending; the earlier bubble check
above is complete. Keep these two visual checks distinct.

Validation: 154 Python integration tests; focused 32 phone tests after the final
voice-state addition; Chromium and WebKit phone workflows/layouts at 320–768px;
legacy status dashboard; shared settings/microphone/draft browser suite; typecheck,
frontend/native build, native self-tests and strict signatures pass. Phone voice
fixtures use synthetic PCM, not a real microphone. Local Qwen configuration is
present; human speech quality, physical Honor/iPhone pairing/mobile-data behavior
and real agent question delivery remain open. No checklist/sale gate changed;
canonical completion remains **68/87** and the sealed Agensi archive is unchanged.

One-time rollout/rollback and validation evidence are in continuation
`work/phone-cross-platform/`; never rerun its installer. Earlier candidates and
records remain intact. Report: `outputs/motchi-phone-and-observer-update.md`.
Source-only GitHub publication is authorized; its actual commit/push result is
recorded in that report and the private publication journal.

Sign-in follow-up: the user reported Claude open and signed in. The Chrome profile
with the observer first retained a stalled challenge tab; after one reload its
visible tab title became “App unavailable in region | Claude by Anthropic.” No
quota metadata file has arrived. The exact sign-in surface is being clarified;
do not treat this as a verified failed login or a quota reading. Extension files
match source; native host matches apart from its intended absolute-Python shebang,
registration and rejection of an empty payload pass. No prompt was sent.

The installed HUD Connections page now exposes the Android/iPhone guidance,
separate status/conversation controls and the preserved status-only device in its
accessibility tree. No code was issued and no settings changed. The screenshot
caught a window transition and is not layout evidence. Microphone stays paused.
Details are in continuation `work/phone-cross-platform/signin-followup.private.json`.
The implementation remains published as `6870707`; no product code changed in
this follow-up and no acceptance/checklist gate changed.


## Dismissed question popup repair — 2026-11-16

The user reported repeated question bubbles after dismissal while completing
Claude sign-in. Fixed three presentation paths: refresh absence/reappearance no
longer clears an exact request's dismissal or notice history; native presentation
suppresses duplicate queued snapshots before acknowledgment; a routine review or
blocker in a project with an older question no longer opens that question.
Only a currently available, eligible question/approval can interrupt. Close,
Escape, outside-click dismissal and hiding the island persist dismissal for the
visible chat's exact requests. Explicit reopening still shows the unanswered
requests; new request IDs remain eligible. Dismissal never answers, resolves,
retries or takes ownership of a request. Exact-entry attention actions no longer
wait for source discovery before saving. Delivery fingerprints are unchanged.

The companion and main plugin cache are installed; Motchi HUD uses the updated
shared conversation and its original process stayed running. A fresh preflight
found no live questions/approvals, owned tasks, outgoing work or phone operations.
All 88 assets, executable/signatures, settings/layout, saved drafts/receipts,
absent managed registry and phone pairing/scopes verify. The Mac microphone stays
paused. Native opening and Escape dismissal were observed on the installed UI.
A new real Codex question then opened once. Clicking Close kept it collapsed over
nine fresh runtime samples spanning 40 seconds; the exact request remained pending,
dismissed and unhandled, with its original HUD owner. No message or answer was sent. Claude sign-in is left to the user; no
allowance is inferred from it. Canonical checklist stays 68/87.

Validation: five new dismissal/reconnect/atomicity tests, 16 existing HUD delivery
ownership tests, 74 planning/attention checks, 14 source-question checks, 60
conversation lifecycle checks, native presentation sequence self-tests, and two
browser suites for replies/notices pass. Native fixtures cover repeated snapshots,
source disappearance, stale catalog rows, routine reviews, new questions and
another chat's unseen approval. The live dismissal check above verifies the
installed close path without consuming or answering the request. One-time installation/rollback and live evidence:
continuation `work/question-dismissal/`; never rerun the installer. Report:
`outputs/motchi-question-dismissal-fix.md`. Source publication is authorized;
record its actual result separately.


## Question source handoff, Claude web and phone connections — 2026-11-16

The user again reported dismissed questions reappearing, confirmed Claude web
sign-in and requested Skill Library workflows. Used its panel and the installed
systematic-debugging, test-driven-development and verification-before-completion
skills without changing skill enablement.

Live history identified a second cause beyond the earlier native duplicate gate:
the same Codex question alternates between local-history and HUD projection IDs.
HUD card IDs also rotate with owner/creation metadata. New presentation-only
identities bind the original question call and subquestion to unchanged wording
and choices, scoped by project/chat/provider. Actual answer IDs and original-owner
checks remain unchanged. Both readers now yield one notice; source reconnection
or owner rotation cannot discard its dismissal. New calls, changed wording/options
and different chats still notify. Legacy exact-source notice history migrates
without deleting it; delayed dismissal follows its replacement entries. Closing
never answers, retries or resolves the agent's request.

Ten new regression cases first reproduced the failing handoff/migration paths.
All 15 attention unit tests, 154 HUD integration tests, 74 planning/attention checks,
14 source-attention checks, 31 Codex-question checks, 17 dog-hub checks, 25 history
checks, native self-tests, staged strict signature checks and diff checks pass.
The signed native-only candidate contains 88 resources. The new one-time installer
in continuation `work/question-handoff/` stopped at fresh preflight because another
Codex chat had a live question; no runtime/cache mutation occurred. Installation
and live acceptance are pending. Preserve the HUD process, original request owner,
saved drafts/receipts, phone credentials and paused microphone when a safe window
arrives. Existing restart authorization applies; no new permission is needed.

Claude's Chrome tab now visibly shows the signed-in Free-plan welcome and the
enabled observer with site access. The earlier region-error page is gone. The HUD
reports a current connected Free account, but no readable quota window; no observer
metadata has arrived. Login alone does not expose remaining allowance or reset
time. No test prompt was sent. A normal user response stream carrying explicit
limit metadata is still needed to qualify the observer end to end.

The user reaffirmed one Motchi for agent notifications, questions and work routing.
Current roles can route clear user tasks to supported reachable destinations and
queue additions to ongoing work. Automatic multi-step delegation remains separate
implementation/acceptance work; discussion alone must not launch unrelated tasks.
Self-delegation is scoped to a user-requested goal, not independent new goals.

Agent HUD's iPhone QR uses direct LAN HTTPS with certificate pinning and a five-minute
one-use invitation; Tailscale is an optional alternate route. Its phone feed is
read-only. Android can implement that protocol on the same reachable network.
Current Motchi APK and home-screen clients instead use private Tailscale HTTPS and
their separate scoped control API. No LAN control adapter, relay, invitation or
scope upgrade was made. See `docs/PHONE_CONNECTIONS.md`. Physical phone and human
voice acceptance remain open; canonical checklist stays 68/87.

## Integrated Motchi control and encrypted phone transport — 0.21.0, 2026-11-16

The user explicitly requested Skill Library auditing, seamless Motchi/HUD integration,
central notifications, removal of Tailscale setup, Claude quota access and an Agensi
sale package. Remote access is required; the user has no hosting and requested a
recommendation. Applied the library's audit, systematic debugging, test-driven
verification and parallel-agent workflows. The library configuration was preserved.

Both desktop apps and the main plugin cache now run **0.21.0**. Starting the installed
HUD quietly starts/reuses the companion, and disconnected embedded settings offers
Reconnect Motchi without remounting its document or retrying failed writes. The
existing local launch configuration had legacy `--replace:true`; this one flag was
disabled while project/lock/app identities stayed unchanged, so automatic startup
cannot terminate another request owner. The source-handoff dismissal repair staged
in the preceding entry is included. Routine/history-only notices respect the
original `islandAlert:false`; the result queue evicts the oldest observed result,
not a newly inserted result based on chat-ID sorting. Original delivery/approval
owners, uncertain receipts, saved drafts and microphone Pause are preserved.

Phone & connections replaces the duplicate upstream Local Network page. New phone
setup contains no Tailscale action. Android 0.2.0 uses directly reachable pinned TLS
or an outbound Mac/public HTTPS relay. Both paths carry authenticated AES-256-GCM
packets, separate HKDF request/response keys, 256-bit one-use five-minute invitations,
scoped 30-day devices, revocation and durable encrypted duplicate receipts. A lost
acknowledgment does not dispatch an action again. Original phone-control operation
IDs, reviewed sends, status-only scope and no tool-approval route remain authoritative.
The TLS handshake, worker counts, payload/audio sizes, relay polling and response
reads are bounded. CryptoKit, Java and WebCrypto vectors agree. Keys are not sent to
the relay; browser code served by that relay remains a trust boundary. iPhone uses
the home-screen web client through the relay, not direct self-signed LAN TLS; no
native iPhone/watch release was made. Existing legacy phone rows/scopes were kept,
not silently migrated/upgraded; fresh encrypted pairing is required for new clients.
No new invitation/pairing, Tailscale Serve change or phone installation occurred.

A deployable single-node pilot relay, Caddy config and systemd service are included.
Recommended starting point: DigitalOcean Ubuntu LTS 1 GiB VPS (listed US$6/month),
a domain and Caddy HTTPS. Domain/backups/operations cost extra. No hosting account,
paid resource, public endpoint or relay deployment exists. The pilot's operator
key is not a multi-customer enrollment service. Production enrollment, operations
and physical cellular/sleep/revocation tests remain required. MHUD-08 keeps its ID
and unchecked state, with acceptance updated to the user's encrypted Android/iPhone
remote scope. Canonical checklist remains **68/87**; no sale gate is closed.

Claude observer 0.2.0 was deliberately installed/reloaded under the previously
approved extension permissions. Native host registration and its absolute Python
interpreter were preserved. It performs bounded read-only same-origin account/usage
checks and still observes normal response-stream metadata. The native quota reader
now considers fresh account-bound browser observations before a failed desktop cookie
request. It invalidates changed/signed-out/ambiguous/expired readings and never
assumes a reset restored allowance. The live browser visibly shows signed-in Claude
Free and enabled site access. The latest fresh HUD account read is connected with
no failure, but **Claude returned no readable numeric window and no browser metadata
record arrived**. Remaining allowance/reset-time access is not accepted as working.
No prompt was sent to consume quota; no number was invented or message-count estimate
presented as a provider quota. Browser UI inspection was intermittent; the final
read-only screenshot confirmed the signed-in empty composer, not a usage reading.

Verification: 181 HUD Python integration tests; real HTTP relay+Mac SecurePhone tests
cover encrypted pair/read, exact replies, reconnect and lost acknowledgments without
duplicate dispatch; 1,036 Rust workspace tests, 173 TypeScript tests and native
self-tests/build/signature checks pass. Browser tests include Chromium/WebKit mobile
workflows, Java/WebCrypto crypto vectors, bounded audio responses and embedded settings
reconnect preserving drafts. Android build/lint (zero errors) and real-TLS/crypto JVM
fixtures pass, with the same local signing certificate as 0.1.0. These fixtures are
not physical-phone or human voice acceptance. Release/package checks and exports
are separately recorded in the creator-review report.

Fresh rollout preflights found no owned work, live questions/approvals, outbox sends
or active phone operations. All **92** native/source/cache resources, both bundle
signatures and versions, saved settings/layout/drafts/receipts and original phone
records/scopes verify. HUD-only startup successfully launched the companion. A small
native-only refinement removed legacy status-page Tailscale wording and kept the HUD
process running. Microphone remains paused/idle. Installed UI confirms 0.21.0 Live,
one Phone & connections page and one sleeping husky. The native conversation bubble's
visual opening remains unverified because CUA timed out/noWindowsAvailable; do not
ask the user again to unlock for this inspection-tool limitation. No live send,
answer, approval or capture was used as a test.

One-time rollout/backup/evidence: continuation `work/integrated-control/final/` and
`work/integrated-control/legacy-copy/`; never rerun their installers. Observer evidence
is under `work/claude-browser-quota/rollout-20261116/`. Android 0.2.0 APK is an uninstalled
local candidate in continuation outputs. Agensi skill remains 0.4.0/protocol 2; the
creator archive is review/source material, not the marketplace upload. Marketplace
eligibility for the required native runtime, portable customer installation,
Developer ID/notarization, production remote deployment and human acceptance remain
open. No seller message, upload, deployment or sale was performed. Source publication
is authorized and its actual revision is recorded in the continuation report.

## Desktop acceptance and targeted repairs — 2026-11-16

The user paused phone work and requested the Skill Library's collections for
central notifications/questions, project Q&A/progress, genuine paper-plane tests,
role routing, quotas and local Hermes before Agensi submission. Applied relevant
Superpowers debugging/testing/verification, Karpathy, Matt Pocock documentation and
Ponytail audit workflows. Existing phone code/scopes are preserved and excluded
from current sales claims. The user has only Claude Free browser access.

See `docs/DESKTOP_ACCEPTANCE.md` for the verified matrix and remaining blockers.
Actual Motchi-route Codex creation/reply, a subsequent ordinary question answer
and a while-running queued follow-up completed in an isolated test chat. The
question roundtrip required opening that exact background chat to restore its
Desktop reply owner; automatic background import is not accepted. The first
independent start remains uncertain and was never replayed. An isolated Hermes
Terminal launch produced no observed session/marker; it is launch-only evidence,
not successful execution. No unrelated chat received a test message or answer.

The source and installed shared companion now prevent named-agent/disabled-role
misrouting, classify tests/testing correctly, explain configured desktop Hermes
independently of Portal sign-in and restore explicitly opened results in the
correct conversation after collapse. Passive updates do not reopen results.
The native-only 0.21.0 resource repair kept the HUD process/original owner running.
All 92 source/runtime/cache assets and signatures verify; saved preferences,
drafts, receipts/outbox and original phone records/scopes remain. Microphone is
paused. Native UI opens from HUD and visibly shows the exact test result and an
acknowledged answer. Original selection, auto-follow and All chats were restored.
One-time rollout and backup journal: continuation `work/desktop-acceptance/rollout/`;
never rerun its install or message-test scripts.

Claude observer received genuine Free metadata but no numeric quota; region and
quota-access restrictions persist. No Claude Code destination exists, so no
Claude↔Codex live exchange passed. Native Copilot refresh reported allowance/reset
but unresolved billing identity; a separate CLI response must not be merged with
it. Codex/Hermes may share one configured API balance, not separate plan allowances.
No guessed Claude free-message cap or reset was introduced.

Live project Q&A/follow-up/progress rendering passed for the historical parent
folder named Motchi (704/948 at observation). Canonical repository progress is a
separate 68/87, currently absent from the chat-derived catalog. Both checklists
were preserved. No roadmap gate changed; phone MHUD-08 stays paused and unchecked.
186 Python integration tests and focused progress/report/completion/lifecycle/UI
suites pass; Chromium/WebKit cover exact result reveal/reopen and quiet notices.
The prospective Agensi workflow is 0.5.0/protocol 2, with a desktop quickstart,
installer audit, release gates and future Code2video storyboard. Customer sale
remains blocked; no marketplace upload, seller message, paid service or video.


## Four agent blockers — installed 0.21.1, 2026-11-17

The user prioritized automatic Codex question connections, Claude Free routing and
quota, actual desktop Hermes output, and Copilot quota identity, explicitly using
Superpowers, Karpathy Guidelines, Matt Pocock and Ponytail. Phone work remains
paused. Relevant debugging, regression testing, bounded parallel review, minimal
changes and verification workflows were applied. No marketplace upload or sale.

New Codex Desktop starts now load the exact created chat once through its normal
validated UUID route, wait up to 12 seconds for its original IPC owner, and dispatch
the first turn through that owner. Only absent-owner/discovery timeouts before
mutation bytes are retried; post-dispatch uncertainty is preserved without replay.
An unlocked real new-chat trial automatically started, asked a genuine ordinary
question through Motchi, accepted the exact scripted answer and returned its exact
confirmation. No manual chat navigation was used. Two earlier locked trials left
created empty chats and durable uncertain receipts; neither was replayed. Locked
startup and window-focus behavior remain unqualified; this route selects/loads the
created chat rather than promising invisible background work.

The user confirmed approving Hermes's native Motchi hook prompts. The original
launched task then completed with its exact expected marker, finish_reason stop
and no tool calls using its existing configured model. No launch was retried and
no agent wrote trust records. New read-only launch diagnostics explain outstanding
hook consent. A bounded read-only SQLite reader supplies the literal completed
answer for the exact observed session/project/profile/turn, excluding pending,
child/internal, tool, stale and unfinished output. It reads at most 32 observed
sessions, the last 64 rows per session, and 12,000 characters per answer. The shared
conversation selects the newest result by original timestamp and prefers literal
text over a same-turn generic completion. Installed shared and native snapshots
contain the original exact marker. Native Hermes question/approval replies and
arbitrary running-session injection remain unsupported; Portal login is separate.

Copilot quota identity is resolved: GitHub's public profile rejected the version
used by the internal quota endpoint. The profile now uses 2022-11-28; quota keeps
2025-04-01. Fresh quotas require a positive profile identity from the same selected
credential; profile failure no longer creates a machine-home fallback identity.
The installed collector and UI show Account linked, 200/200 credits remaining
(0% used / 100% remaining), reset 2026-12-01 00:00 UTC. This verifies the quota
account only, not billing attribution of historical execution chats.

Claude is still externally blocked. Current browser inspection shows “App unavailable
in region”; desktop quota access returns 403 and no numeric window/reset exists.
Claude Free website login is not a supported Claude Code paper-plane destination,
so no Claude↔Codex live exchange passed. Observer 0.3.0 adds metadata-only regional
availability for the exact public error page, with a 180-second TTL and navigation
time that is never renewed by focus/heartbeat. A newer authenticated read wins;
independent sign-out/transient failure types remain intact. Source, extension files
and native receiver were updated with backup and original registration/interpreter
preserved. Chrome's extensions page remained blank to inspection even after a page
reload, so the extension Reload action and active browser 0.3.0 are unverified.
Original Claude tab was restored. No prompt, login/logout or region bypass occurred.

Final verification: 195 Python integration tests; 1,069 Rust workspace tests from
the clean prepared tree; three observer/browser suites; frontend type/build,
native self-tests, paired builds and strict signatures pass. A nonfatal existing
rust-objcopy debug-strip warning does not change the successful exit status. Private
probe instrumentation remains outside canonical source and the shipping build.

Both locally signed apps and main plugin cache are installed at 0.21.1. Fresh safe
preflights found no owned task, live question/approval or outgoing/phone work before
restart. All 92 source/runtime/cache resources, saved preferences/layout/drafts,
managed identity absence, receipts/outbox and phone records/scopes verify. HUD-only
startup launched Motchi with a fresh lease. Native executable code was reused;
microphone remains paused/idle without a new permission prompt. Installed UI shows
0.21.1 Live, linked Copilot allowance, selected desktop Hermes and the shared native
conversation. The exact Hermes result's screen rendering was not separately tested.
No new answer/message was sent during installed inspection. Canonical checklist
remains 68/87; no gate was closed. One-time rollout/backup/live evidence is in the
continuation workspace under work/four-blockers/final; never rerun installers or
send probes. The earlier candidate and old instrumented build tree are preserved
but must not be installed. Only regenerable incremental compiler cache from this
task was removed to make room for the safe rollout.

DESKTOP_ACCEPTANCE.md, ACCOUNT_CONNECTIONS.md, the desktop quickstart and release
readiness now distinguish these repaired paths from Claude, human acceptance,
portable customer installation, production signing/notarization and Agensi native
runtime eligibility gates. Existing sealed packages retain their original contents;
Code2video, customer publication and phone qualification remain deferred. Source
publication is authorized; its actual commit is recorded in the continuation report.


## Bounded agent-message tests — 2026-11-17

The user explicitly authorized Codex-origin messages to linked agents, return
messages for the same task, and free-plan feasibility checks using Karpathy
Guidelines. Phone remains paused and the microphone remains disabled/idle.
No product code, account/provider settings, trust, role assignments or app
installation changed.

A real HUD send to the existing isolated Codex test chat completed. That agent
called the reply tool and created a return message. The exact return subsequently
arrived in the source chat, and its HUD receipt is now done, confirming the full
round trip. Only Codex destinations were in the
live paper-plane session list. Claude Free browser/desktop sign-in still does not
supply a Claude Code destination.

With the user's VPN active, the signed-in Claude Free desktop chat accepted one
bounded arithmetic prompt through visible computer control and returned the exact
expected marker. Codex relayed that observed answer through HUD to the isolated
Codex chat, which returned the expected follow-up value. This establishes a real
UI-assisted Claude Free relay, not a newly implemented Motchi transport or a
Claude-origin HUD tool call. The configured Codex provider is not a verified free
plan, so free-to-free autonomous exchange remains unverified.

A new isolated Hermes task launched through the existing local_hermes.start route
returned its exact expected marker, finish_reason stop and zero tool calls. Both
the installed shared conversation bridge and native Motchi snapshot contain the
literal answer. Existing model/provider configuration was preserved; no free
inference entitlement or arbitrary-session reply adapter is implied.

Copilot's web chat opened, but the Mac locked before its browser identity could be
matched to the HUD's linked free educational quota account. No browser prompt was
sent. The fallback official temporary CLI 1.0.112 probe failed before startup with
ENOSPC during extraction. Its staging self-cleaned; the task-created npx directory
was removed and its exact tarball cache entry evicted. No unrelated files or caches
were deleted. After unlock, the browser still exposed no usable composer and no
browser send occurred.

A subsequent isolated official Copilot SDK 2.0.0-preview.2 experiment succeeded.
It used the existing GitHub CLI login, verified the same account linked in Motchi,
and received the actual earlier Claude Free result. Explicit auto model selection
returned the exact expected incremented result, with zero tool calls or permission
requests. Empty mode, disabled configuration discovery, an empty tool set and a
denying permission handler prevented unrelated work; API/environment credential
overrides were removed. No global client, production adapter or account setting
was installed. The initial SDK model list was empty despite successful explicit
auto execution; do not infer failed entitlement from that list alone.

A read-only resume of the exact completed test session refreshed its quota without
another prompt. At 2026-11-17T08:33:48.671Z the SDK reported educational plan (edu),
isFreeUser false, 200-credit entitlement, 99.9% remaining, and reset December 1 at
00:00 UTC. The separate usedRequests field was rounded to zero. Preserve the
provider's remaining percentage and do not generalize educational eligibility to
ordinary Copilot Free. This session check did not refresh the older HUD cache.

The additional Copilot-to-Claude Free return remains unsent. Claude search did not
find the original test chat; an isolated New chat opened, but native screen control
intermittently reported noWindowsAvailable and left its composer visibly empty.
No Send or Return submission occurred. This does not establish a quota rejection.
Earlier Claude Free-to-Codex and native Codex round trips remain verified.
Installed paper-plane discovery still lists only Codex destinations. A Copilot
managed-session adapter, reliable Claude UI adapter and broader Hermes follow-up
adapter remain implementation work; no production route was added in this test.

Current official Claude authentication, Copilot plans/CLI/SDK docs were fetched;
unknown entitlement and quota remain unknown. Detailed test boundaries and private
receipt locations are in the continuation report outputs/motchi-agent-message-tests.md.
The earlier Claude native-route refusal remains valid; only its later UI-assisted
route succeeded. Canonical checklist and release gates are unchanged.

## Share kit and vendor-neutral skill — 2026-11-17

The user requested immediate GitHub publication and a forwardable SKILL.md/ZIP
with pictures, current capabilities, installation and use instructions. They
specified Motchi plus Motchi HUD only, excluding the full repository, and requested
all-computer installation and connections to any AI agent. The latter is a target,
not an established capability: the shared Python MCP core supports macOS, Windows
and Linux, while the integrated native Motchi/HUD interface remains macOS-qualified.
The older separate Electron prototype is not substituted for feature parity.
Universal GUI installation is still open and no existing release gate was closed.

Added distribution/ under the plugin: a vendor-neutral Motchi skill 1.0.0 for
runtime 0.21.1/protocol 2, concise capability boundaries, explicit recipient setup,
source-only packaging and original-renderer/sample-HUD pictures. The skill can be
read by any Markdown-capable agent; live tools require that host's supported local
MCP or HUD adapter. Website-only chat cannot attach merely by reading a skill.
The share licence permits recipients to use and forward this creator-provided
preview while preserving third-party notices and existing component licences.

The exporter creates separate skill, small MCP-runtime and scoped Motchi/HUD-source
ZIPs inside an illustrated share kit. It excludes repository history, private state,
personal apps, credentials, model downloads, the calendar product, Android client,
relay deployment and the unrelated Electron prototype. Native internal phone modules
remain only where required by the current build; no phone setup is enabled. The
offline HTML guide embeds its pictures and distinguishes developer source setup
from a production installer. No app restart, account configuration or microphone
change occurred. Copilot/Claude relay experiments are not advertised as installed
paper-plane adapters.

Extracted archive checks pass: integrity hashes, path/privacy exclusions, arbitrary
agent identity, protocol 2's 21 tools, isolated project registration/plan and rejection
outside configured roots, plus closure of all 92 native runtime assets. The new
skill validates. Pictures render the current husky code and built 0.21.1 HUD with
synthetic data. Fresh-recipient GUI installation and Windows/Linux native acceptance
were not performed. Exact publication revision and final archive hashes are recorded
in the continuation workspace's share-kit publication record.

## Illustrated sharing guide and platform/agent audit — 2026-11-17

The user asked to model Motchi's description on the current agent-hud-open README,
check macOS/Windows/Linux support and each agent's Free-plan usability, and provide
one complete forwardable folder. The source, illustrated guide and root README now
lead with Motchi/HUD pictures, purpose, current features and installation, with
separate per-agent eligibility, quota, messaging and actual-test status.

Reviewed Agent HUD main f847cb771179e2fe546c54a5c5d634daef9ba5a2 and its 0.6.6
release assets/notes. Upstream has macOS downloads plus unsigned Windows/Linux test
packages; Linux release notes explicitly disclaim real-desktop testing. Its public
source/release hook gap and Linux compositor restrictions remain material. Motchi
keeps pin d14bc43 and its local repairs: four delivery providers, not the newest
upstream twelve. No upstream upgrade or platform port was performed. Integrated
Motchi GUI remains the tested Apple Silicon Mac development setup; portable MCP
source is not Windows/Linux GUI parity or fresh-recipient installation acceptance.

The new AGENT-COMPATIBILITY.md covers all 33 pinned registry entries, plus Claude
Free and Windsurf, with official plan sources and dated evidence. Current Copilot
Free CLI/app access, Antigravity baseline, Cursor limited Free and Qwen paid OAuth
requirements were fetched. Claude Code authentication excludes Free chat as a Code
entitlement. Codex official pricing/auth pages returned HTTP 403, leaving current
Free entitlement unverified. Earlier Claude Free UI relay and educational Copilot
SDK tests remain experiments, not installed plane adapters. No new model message,
login, quota probe or free-to-free automation test occurred in this task.

Share guide revision 2 / neutral skill 1.0.1 now exports ready-to-use folder layouts
alongside the separate ZIPs: motchi/, motchi-mcp-runtime/ and motchi-hud-source/.
The offline HTML embeds its pictures, renders reference links and provides working
section navigation. A small scoped MCP config generator uses the recipient's
Python/project paths, creates a new export directory, and never edits client
settings or overwrites an existing config. It uses the pinned official MCP 1.26.0
package. Generated local configs must not be forwarded as the clean master kit.
The source archive includes its installation, agent/platform guides and notices;
calendar, phone client/relay deployment, history, private state and personal apps
remain excluded. External upstream/build dependencies still require internet.

Validation: skill frontmatter, archive hashes/privacy/path checks, 92 native asset
closure, arbitrary agent identity/project/plan checks, desktop/mobile HTML rendering
and all guide anchors pass. An isolated official MCP stdio client loaded 21 tools
through generated settings, accepted the selected project and rejected an outside
folder. Unicode/space paths and TOML/JSON equivalence pass; invalid identity creates
no output, and an existing config is preserved. No installed app/cache changed,
no runtime restart, microphone or phone changes, and no checklist/release gates
were closed. Windows/Linux native acceptance and a portable customer GUI installer
remain open. Publication SHA and final ZIP hashes belong to the continuation
workspace's work/share-guide-20261117/publication.json record after publication.

## Windows text workbench and cooperative messages — 0.22.0 source, 2026-11-17

The user requested Windows usability through native CI, free-account messaging
using the existing Copilot educational account, visible sending, enquiry timeout
repairs, separate DSH-style enquiries/editable instructions, GitHub publication
and a new forwardable kit. VPN-dependent agents are excluded; phone and voice
capture stay paused. The installed Mac apps/cache remain 0.21.1 and were not
restarted or changed. Existing owners, drafts, receipts and approval connections
remain in place. No canonical roadmap/checklist gate is closed.

Source now adds a shared native text workbench, frozen Windows MCP runtime and
26-tool cooperative mailbox protocol. Exact project/agent/chat/run identities,
leases and immutable operation IDs preserve ownership; uncertain messages never
replay. Original-owner question answers, progress, proposals, saved roles and
editable instructions use the shared store/host. MCP questions show their agent
and choices; role guidance is readable in context. Mailbox replies addressed to
the user join Motchi's passive update feed. A fresh native notice cannot be hidden
by older MCP messages. Separate read-only enquiries retain bounded context,
questions and failures without steering a task. Queue waiting, active provider
progress and a hard answer ceiling replace the earlier single timeout.

Review repairs cover lost receipt uncertainty, exact receipt reconciliation,
repeated Windows husky opening, pre-send question rejection, drafts edited during
pending requests, visible MCP updates and stale enquiry recovery. Shared Python
regressions (215), frontend type checks, browser workflow checks and skill
validators pass. Extracted MCP/config, archive privacy/hashes and offline
illustrated-guide checks pass. An actual independent Codex enquiry returned its
expected answer after correcting quoted MCP disable-override names.

A live official-SDK Copilot educational peer read, acknowledged and replied to an
authorized Codex paper plane. This verifies the cooperative tools on that account;
it does not establish ordinary Copilot Free entitlement or bundle a permanent
Copilot execution host. Claude/VPN-dependent tests were skipped. No test sends
were replayed. Source implements a tool-capable-host route, not website automation.

Windows release CI run 44095011659 passed for source
85f61e2dda82c212a50f015fb24a12a772b10c6c. The normal installed NSIS app passed
actual WebView2 startup/navigation, repeated husky opening, saved drafts after
reload, retained missing-provider enquiries, an original-owner MCP question/answer,
an edited paper-plane send/return and the returned text in Motchi's central updates.
Native tests and the frozen 26-tool MCP checks, including Unicode paths, also pass.
These are synthetic local Windows peers, separate from the live Copilot educational
test on Mac. Physical Windows and real-account GUI acceptance remain open.
WebView2 150+ ignores debug environment arguments on
elevated CI runners; the test harness uses Microsoft's documented app-scoped HKLM
policy on the disposable runner, removed afterward. No such policy is installed
in Motchi or on the user's Mac. Physical Windows/provider acceptance is separate.

The scoped share exporter now supports an unsigned Windows installer only with
matching version/hash and successful installed UI/MCP evidence. Skill 1.1.0 / guide
revision 3 covers setup, enquiries, editable drafts, all registry/free-plan limits
and manual updates. A portable Mac installer, Linux GUI, Windows voice, universal
free-plan adapters and Agensi commercial qualification remain open. The final
publication/package and Windows evidence are recorded by the continuation report.
Git transport failed after its initial branch push; the GitHub API fallback checks
blob/tree/commit hashes and uses non-forced ref updates. Earlier local commits are
preserved on the original branch; current work is on codex/windows-release.

Final sharing export and publication: the Windows installer was downloaded from
the successful run, its native screenshot inspected and its SHA-256 recorded as
0cc675ca21025bf71253654eb61cea2ca6fb9a49762bef3229b7b55237a7f31f.
The 76,761,311-byte Motchi-and-HUD-0.22.0-sharing.zip contains 219 checked files,
181 scoped source files, skill 1.1.0, the 26-tool MCP core, illustrated offline guide
and the unsigned Windows installer with CI evidence. Archive SHA-256:
e0cfe21c628a6c4a957d97299943b1106771fdbae424e05441237038db51b160.
The ZIP's sourceBaseCommit is d9576de9b81d89050487e370d2df586654157a72;
this completion note changes no packaged product files. Exact archive/hash/privacy,
extracted MCP/config and desktop/mobile guide checks pass. GitHub main was advanced
without force from d3de5de to d9576de and independently verified, then this
completion ledger was published. The continuation publication.json records the
final main SHA. Installed Mac apps/cache remain 0.21.1; no runtime restart,
microphone/phone change or marketplace submission occurred. Existing archives
are preserved. Physical Windows, ordinary Free-plan exchanges, Linux GUI, portable
Mac installation and commercial qualification remain separate open work.


## Motchi Hub, shared roles and concise guide — 0.23.0 candidate, 2026-11-18

The user renamed the product Motchi Hub, requested roles inside Agents, first-use
coordinator/model and role suggestions, and role-based dispatch with explicit
recipient overrides. The coordinator is not an implicit execution fallback.
Tasks entering Motchi or a host using the supplied skill share the routing policy;
unrelated external chat input is not intercepted. Account login alone is not an
execution connection. Existing roles, settings, owners, drafts and uncertain receipts
are preserved. The microphone and phone work remain paused.

Source adds a shared routing policy, an Agents coordinator/roles section and a
task composer. Clear tasks resolve their assigned agent; ambiguity asks for a
choice and unavailable assignments remain unsent. Explicit follow-up instructions
retain the selected task owner. Native original receipts are observed in bounded
round-robin batches without replay; exact transcript turn completion is labeled
agent turn ended, while task-finished announcements require qualified completion
evidence or a nonempty all-completed MCP plan. Monitoring, destination/purpose and
finished announcements use the existing passive Motchi feed and saved preferences.
MCP now exposes 27 tools including delegate_task. Standalone enquiries honor the
selected Codex coordinator/model; other coordinators use their tool-capable host.

The illustrated guide is 305 words with five renderer/sample-data pictures and
four steps. Optional detailed compatibility/install pages remain separate. Skill
1.2.0 and guide revision 4 cover runtime 0.23.0. Visible Hub branding preserves
technical executable/storage IDs (Motchi HUD.exe, io.motchi.hud) and Agent HUD
attribution. The exporter requires a matching new Windows installer and installed
UI/MCP evidence; the older 0.22 archive remains intact.

Local validation: 258 HUD Python tests and 22 desktop/MCP tests passed before
the final observer refinement; 98 affected Python tests passed after it. Typecheck,
frontend build, native Swift compile/self-test, Workbench, Hub setup, account-linking
and embedded-settings browser checks pass. Account testing caught duplicate React
sibling keys introduced by adding roles; distinct keys repaired the actual stale
account controls. Native original-owner observer and policy tests await Mac/Windows
CI. Final review's legacy/canonical notification conflict is resolved by keeping
canonical projected Hub flags at the presentation boundary. No new live agent,
account or voice test was performed. Installed Mac apps/cache remain 0.21.1 until
a separately journaled safe rollout; no roadmap/checklist gate is closed.

The first candidate Mac CI build passed. Windows CI correctly rejected an
accidental inclusion of the Mac-only fcntl bridge tests; those run on the Mac
job, while shared routing stays on Windows. A production-path regression check
also found temporary native stores diverging from the canonical MCP/Workbench
store. Native routes now reuse the existing adapter store, and the Rust bridge
reads the actual Mac settings/inbox paths. Isolated production-construction tests
verify saved roles, manual-send preference, notices and receipts share one store
without copying or resetting any existing database. The 126 affected tests and
13 agent/official SDK tests pass locally. New matching CI artifacts are required
before installation or packaging.


Paired local Mac rollout is now installed from CI source
52bba81c2fd5d955dba9298d24490fb8fbc95da2. The Mac job in run44135164554 passed
its native messaging/desktop checks, Python routing tests, Swift self-test and
frozen 27-tool MCP check. Artifact SHA-256 matches GitHub's digest. The one-time
rollout and rollback evidence are in the continuation workspace
work/hub-release-20261118/rollout; never rerun after its rollout-started journal.
A first preflight stopped before mutation on saved role drafts; the installer
then preserved those drafts byte-for-byte in the original WebKit stores and
backup instead of discarding or applying them. Both bundles/cache, all95 shared
resources, strict signatures, original settings/receipts/identity/phone scopes
and fresh conversation ownership verify. Native and Hub now share the canonical
agent store. Monitoring and finished announcements remain enabled; microphone
remains disabled/idle. Screen review is pending because CUA reported the Mac
locked. Do not claim native visual verification. Windows installation acceptance
and final distribution remain pending until the matching run completes.

Windows installed acceptance then exposed a strict mailbox-claim comparison of
a display-only timestamp across the native JSON boundary. A one-ULP timestamp
roundtrip reproduces the rejection. Claims now compare exact delivery identity,
recipient, text, revision, status, receipt and task metadata, then send the saved
row; the presentation timestamp is excluded. Tampering and consumed-claim replay
regressions remain rejected. The 68 affected tests pass. Existing uncertain sends
are preserved and never retried; a rebuilt artifact must pass native acceptance.


## Motchi Hub 0.23.0 — final native acceptance and installed repair, 2026-11-18

Matching CI run 44139778843 passed on source 119a63b9ae99023caab4c63c396c9aaf30d96689.
The Windows installed WebView2 test verified ordinary question answer delivery,
edited paper-plane send/return, central updates, saved drafts and failed enquiries,
roles inside Agents, role-directed task delivery and monitoring/sent/finished
announcements. Frozen Windows MCP exposes 27 tools and supports Unicode paths.
The native screenshots were inspected. These are isolated synthetic local peers,
not a new real-account or physical Windows test. The existing Copilot educational
round trip remains separate evidence; universal Free-plan messaging is not claimed.
The unsigned Windows x64 installer SHA-256 is
c5ece93c3c908d4ee6c090a8ee7b8e8f6e6ff264592a104005625610c2dcbd37.

The matching Mac repair is installed in both apps and the main plugin cache.
The guarded one-time refinement is recorded in the continuation workspace at
work/hub-release-20261118/mailbox-refinement; never rerun its installer.
Fresh preflight found no live requests or owned tasks requiring preservation of
the old process. All 95 resource hashes, both executable hashes/strict signatures,
the canonical agent store and fresh conversation ownership verify. Saved role and
work drafts, settings, receipts, identities and phone scopes are preserved. Monitoring
and completion announcements are enabled. Microphone remains disabled/idle; no
live agent message, synthetic user answer, voice capture or phone action was sent.
The new installed Mac screen remains visually unverified: the last CUA observation
reported the Mac locked. Keep pendingVisualVerification true.

The shorter picture-led guide and skill cover only Motchi and Motchi Hub. The current
export is a developer preview, not a signed/notarized universal installer or Agensi
sale submission. Mac recipient setup requires a developer build, Windows uses the
unsigned x64 installer, and Linux has the portable MCP core only. Phone work and the
video demo remain deferred. Canonical roadmap and existing checklists are unchanged.


Final 0.23.0 sharing folder and ZIP are exported with sourceBaseCommit
c98294337e1a8b1311c07b4e6d370b03d8c20d68. The ZIP is 77,420,216 bytes,
contains 234 checked files and 189 scoped source files, and has SHA-256
735015aa0af7b0fca06fa930ac39a55eb9200e8fda00ac445f5497f62b423de3.
Archive/member/manifest integrity, privacy/scope and matching Windows installer
checks pass. The extracted MCP/config checks pass with 27 tools, Unicode paths,
no-overwrite behavior and project scope rejection. The four-step/five-picture
HTML guide passes desktop and mobile rendering without overflow or broken images
or links. Skill validation passes. No personal runtime state is included.
GitHub main was non-forcibly advanced to c982943 and independently verified;
this final completion note changes no packaged product files. Final main revision
is recorded in continuation work/hub-release-20261118/publication.json.
The share ZIP is outputs/Motchi-and-Hub-0.23.0-sharing.zip in that workspace.
Earlier 0.22 deliverables and all rollback bundles remain. Agensi upload, video,
physical Windows, installed Mac visual acceptance and portable production Mac
installation remain separate open work.

## Motchi Hub guide refresh — 2026-11-18

The sharing guide was reduced to about 100 prose words (roughly one-third of the
previous guide) and now uses ten visuals: Motchi, Hub, Agents/roles, task routing,
Enquiries, Paper planes, updates and Windows screens. `package.py` records guide
revision 5. The DSH-style workflow remains inside Motchi's single workbench and
conversation; Enquiries are read-only side discussions and Paper planes are editable
follow-ups. No second sidebar was added.

After a safe restart with no live questions/approvals, the installed Mac pair's
settings socket returned. Fresh verification again shows version 0.23.0, 95 matching
resources, strict signatures, canonical agent store, fresh ownership, preserved
settings/drafts/receipts/phone scopes, monitoring/completion notices enabled and
microphone paused. The installed screen remains visually unverified because the last
screen-control observation was locked. Windows acceptance remains the successful
CI run 44139778843; no runtime source changed in this guide-only refresh.

## Motchi dog click recovery — 2026-11-18

The user reported that clicking the visible dog no longer opened its conversation.
The native process, bridge and leases were healthy. A direct existing `.talk`
request reopened the conversation without restarting either app; subsequent Close
and dog clicks worked. The Hub button's `opening` latch could wait forever for an
expanded heartbeat if the conversation opened and closed between observations.
The extra MCP/engine pairs belonged to the Codex app-server and owned no HUD
listening socket; they were not terminated.

Source now bounds that latch to three seconds, restores the observed resting
pose and ignores delayed responses from older attempts. An actual React component
fixture failed on the old source and passes after the change, including missed
visibility, a hung response, stale rejection, rapid clicks, already-open reuse,
single-character visibility and Windows' direct-open acknowledgment. Type checking,
frontend/native builds and strict signatures pass. The Hub-only repair is installed;
its helpers/resources are unchanged. The first post-launch check arrived before
HUD initialization; independent read-only verification then confirmed the installed
hash, signatures, exact pending native questions, persisted settings/drafts/receipts
and the unchanged native process/executable. No question was answered or message sent.

Installed screen verification passes: click the dog, close quickly, click again,
and keep the conversation visible. The microphone remains paused and phone work
remains paused. No companion restart was needed. Continuation one-time rollout,
backup and live evidence are in `work/click-open-20261118/`; never rerun its
installer. Canonical checklist states are unchanged. Earlier sharing archives
predate this repair and remain preserved.


## Paper-plane animation clarification — 2026-11-18

The user means Agent HUD's agent-to-agent flight between provider marks, including
the reply flight, not the small floating Send indicator in Motchi's workbench.
Upstream README at current HEAD 7558962a9b8c1c478cb77d22860fdce6a826e74c describes
the envelope folding, curved plane flight and return. Its FlightLayer.tsx is
byte-identical to Motchi's pinned prepared renderer. The native HUD message owner
already publishes hud:flight; HUDSurface passes it into HUDScene/FlightLayer.
The separate cooperative MCP mailbox does not itself publish that native event;
do not claim universal route coverage from the shared renderer alone.

A corrected isolated Codex → Claude Code → Codex animation preview uses the actual
renderer, provider marks and unchanged story keyframes. It sends no live message
and is not a Claude Free capability test. No production animation code, runtime,
settings, microphone or question/approval connections were changed. Scratch and
verification are in continuation work/agent-flight-demo-20261118/; the earlier
composer-indicator preview is superseded for this request.

## Conversation-first coordinator update — 2026-11-18

The user wants Motchi to coordinate other agents, query projects independently,
and open into an uncluttered conversation without scrolling past administration.
The native main view now focuses on the conversation and fixed composer. Project
selection, progress tools, historical receipts and notices live in the optional
“项目 · 记录” panel; current question failures remain inline. New questions do not
erase conversation history. Reopening returns to the latest exchange, while
automatic scrolling respects a person reading older messages.

Chinese imperative routing preserves the literal task, handles repeated addressed
names, and recognizes explicit recipients before role defaults. Unavailable or
ambiguous recipients remain unsent; this does not grant unrestricted autonomous
orchestration. Read-only discussions receive bounded project/role/connection facts.
Checklist permission failures become unknown progress with an actionable issue;
available history, other projects and agent delivery survive inaccessible optional
legacy checklist files. No raw filesystem exception is presented as an answer.

Focused native routing, coordinator permission, discussion, Hub routing, continuity
and store tests pass, together with the legacy discussion checks and conversation,
continuity and shared-settings browser suites. The 380×420 and 480×650 conversation
screenshots are fixtures, not installed-screen acceptance. Frozen workbench/MCP,
native self-test, signed builds and strict signatures pass. The prior uncommitted
dog-click repair and all pending source were preserved. No real agent message,
answer, approval or phone operation was sent; neither checklist changed.

IMPORTANT: the one-time rollout under continuation work/conversation-first-20261118
has started and replaced both installed apps and the main plugin resources. Never
rerun install.py. Independent read-only verify.py confirms 95 installed/cache
resource matches, both executable hashes/signatures and preserved saved settings,
drafts and receipts. However startup is not accepted: the native snapshot times
out and the fresh conversation-owner lease is absent. Hub snapshots/settings remain
responsive. macOS TCC logs explicitly show active Documents-folder and microphone
prompts for the changed local signature; the user was asked to handle them. This
requires actual user action, not elapsed time or repeated installation. CUA also
reports cgWindowNotFound; do not repeatedly ask the user to unlock the Mac.

Microphone was user-enabled before this rollout, superseding older paused notes.
That preference is preserved, but capture currently reports running:false and
pcmReady unavailable; wakeReady alone is not voice acceptance. No permission was
bypassed and no voice preference was changed. The rollout journal retains the
backup at Backups/conversation-first-20261118-185728. review.json installed:false
means final runtime verification is unfinished, not that old apps remain installed.
verification.private.json records installedFilesVerified:true/runtimeReady:false.
After the user's permission response, inspect the existing processes, snapshot,
owner lease, actual capture and native view before finalizing installation. No
commit, push or new sharing archive was made for this update. User report:
continuation outputs/motchi-conversation-first-20261118.md.

### Permission follow-up and final acceptance — 2026-11-18

The user replied “已允许，继续检查”. The above blocked startup status is now
superseded. Both signed installed apps/cache retain all 95 resource matches, exact
executable hashes, saved preferences, persistent drafts, receipts/outbox and paired
phone device/token/scope rows. The existing Hub process stayed PID 61735. The older
native process 61749 exited with SIGKILL according to system logs during follow-up;
opening the exact installed app restored native PID 92287. No historical installer,
file replacement, trust bypass or permission decision was replayed.

The native snapshot now returns 24 sessions across 18 project directories and the
Hub snapshot and native conversation-owner lease are fresh. Snapshot payloads are
about 16.7 MB: successful reads took 3.33–11.36 seconds; the first audit's three-second
timeout was too short, and some separate settings-socket reads ended incomplete.
Final read-only verification succeeded on its first snapshot attempt in 4.63 seconds
with a suitable receive window. Large snapshot transfer/latency remains a performance
opportunity; do not interpret this as complete access to every source or history.

Actual installed CUA inspection now passes. The exact native app opens into the
conversation and fixed composer without administration above it. “项目 · 记录” opens
with real project/checklist data, then closes back to the clean conversation. The
window is left visible with records collapsed. pendingVisualVerification is false.
Microphone stays user-enabled. Five consecutive checks show running/pcmReady,
wakeReady, no issue and audio age 3–64 ms; this verifies capture only, not human wake
accuracy or smooth long conversations. No test typed/sent a message, answer or
approval. Original question ownership and no-replay rules remain intact.

The one-time rollout was finalized independently in installation.private.json;
review.json now records installed:true/runtimeReady:true. Do not rerun install.py.
Verification, installed-view and capture evidence are in the same continuation
work/conversation-first-20261118 folder. The report was updated. Source remains
uncommitted with the earlier click repair; existing checklists, paused phone scope
and prior sharing packages are unchanged.

## Interaction, voice and missing Hub artwork — 2026-11-19

The user reported an acknowledgment misrouted as work, replies behind a dismissed
bubble, a different-sounding “让我看看” filler, interrupted speech and empty Hub
provider circles. The repairs are installed in both Mac apps and the main cache.
Clear literal tasks keep existing role routing; model-labeled draftWork cannot
promote “对/yes” into an instruction. Literal Chinese/English Open Motchi Hub
commands use local navigation without a project/model lookup. A final native gate
repair accepts open-scope ask before project discovery, preserves exact owners for
agent/question/approval actions, and returns stale-target errors visibly. This
also fixes the frontend/native mismatch discovered after the first resource repair.

Dismissal stops playback locally and invalidates the service turn. Hidden/retired
turn audio is rejected; a fresh wake opens the bubble first. Audio callbacks verify
their current player identity. Separate spoken processing fillers are disabled.
Standard macOS Tingting/Samantha is the default speech engine; neural/expressive
models remain selectable. Full utterances are synthesized before standard playback.
An isolated Chinese probe generated 6.25 seconds of audio in 13.71 seconds. Earlier
expressive probes failed after partial output at 72.93/160.27 seconds; do not claim
instant or acoustically accepted conversation. No paid speech service was enabled.

Hub mark canvases invalidate pixels on restoration/resize and show fallback artwork
on context loss. CUA verified six installed provider icons recovered. The Hub
consumed an explicit local Open settings request, but later native-window CUA calls
failed with timeout/cgWindowNotFound. Final settings and typed-command screen
acceptance remain pending, independently of the verified icon recovery.

31 interaction/native-routing/continuity Python tests, 55 speaker/cancellation checks, six
expressive tests, Swift native/silent-audio self-tests and three browser suites
pass. Native/cache resource count is 95; both executable hashes and strict
signatures match. Settings, stored drafts, receipts, identity/phone records and
both checklists are preserved. No live agent message or synthetic answer was sent.
The last native-only rollouts kept Hub PID 51081; see the final audit for the native PID.

IMPORTANT: continuation work/interaction-repair-20261119 has an initial rollout,
recovery, resource refinement, native-routing and bridge-routing refinements already journaled.
Never rerun any installer. Read review-final.json and verify-final.py. Installed
files verify, but runtime acceptance is NOT complete: project snapshots time out
and capture reports enabled/idle, running:false, despite wakeReady. TCC logs confirm
fresh microphone prompts for the final signature; user input was requested through
the async question. Documents access should follow their intended project scope.
Do not infer permission from an earlier signature or from elapsed time. The service
settings socket and conversation lease are fresh. Final human voice acceptance
remains open. Source stays uncommitted; no new package, push or sale qualification.
Report: continuation outputs/motchi-interaction-repair-20261119.md.

Final production-entry regression also caught the service resolving the old selected
agent chat before open discussion reached local navigation. Open-scope ask now goes
directly to its discussion router; exact agent replies still resolve their owner.
The production handle_action test passes with failing old-chat/snapshot stubs.
The additional resource-only rollout is journaled under bridge-routing/; do not
rerun it. It preserves the unchanged Hub and saved state. The same async system
permission question remains pending for the final signature.

## Particle conversation surface — installed 2026-11-19

The user requests a sound-reactive sphere, right-side user words, left-side Motchi
replies, fewer buttons and general conversation before choosing project context.
The conversation now uses a 220-point local canvas sphere inside its header, so
it remains visible when the Hub owns the outside desktop pet. Real microphone RMS
changes particle radius, glow and movement. Idle animation stops while the page
is hidden/dismissed and respects reduced motion. Character settings and the outside
launcher remain available independently of the conversation avatar.

The transcript uses the existing Hub colours, with user speech/captions on the
right and Motchi replies on the left. Only More and Close remain in the header.
More opens project tools, saved drafts/receipts, enquiries/paper planes and settings.
A newly requested work draft opens that review; historical drafts remain saved
without occupying the main chat. The old bubble pointer is removed. Pointer and
keyboard activation receive short press feedback; original question/approval IDs
and confirmation controls are unchanged. General chat remains the default, with
existing explicit project selection and project-aware discussion routes preserved.

Exactly three UI resources were installed in the native app and main plugin cache;
the running Motchi Hub process/executable was kept intact and uses this shared
conversation. The one-time rollout is under continuation
work/particle-conversation-20261119; never replay rollout.py install. All 95 shared
resources match source/cache, both signatures verify, four persisted draft entries,
settings, receipts/outbox and both checklists are retained. The only later saved-file
difference is the active screen's dock edge/offset; its current position was retained.
Fresh preflight found no owned task, live question/approval or pending delivery.
No real agent message, synthetic reply, permission decision or phone operation was sent.

Five browser suites pass against current staged resources, including native/Hub,
dark/light/narrow surfaces, exact question ownership, general-scope startup,
continuity, preserved drafts, live caption alignment, sound-reactive pixels,
keyboard/pointer feedback, reduced motion and suspension. Existing 7 interaction,
9 continuity and 55 speaker/voice checks also pass. Installed CUA accessibility
inspection confirms the particle image, General chat, two header controls, composer
and Pause microphone. Screenshot/subsequent UI inspection hit the existing CUA
timeout, so screenshot acceptance is not claimed. Three live capture checks show
running/pcmReady, no issue and fresh conversation leases (audio age 203–492 ms).
Human acoustic/long-conversation acceptance remains open. The older native project
snapshot still times out at 25 seconds; that runtime gate remains open separately.

Motchi Hub is a coordinator with supported native message routes and cooperative
MCP mailboxes, not a universal autonomous task loop. A web/free-plan login or a
saved role does not establish an executable destination. Agents must expose a route
or open/poll the cooperative mailbox. Live settings currently overlap the review
category across Claude, Codex and OpenCode; ambiguous role routes intentionally ask
for clarification. Claude Free still has no supported native paper-plane destination
in this build. No automatic plan/delegate/review loop was added or claimed here.
No GitHub push or new commercial/share package was produced for this UI change.

### General chat startup refinement and final audit

Ordinary open conversation no longer waits for the complete project/history
snapshot. It uses catalog metadata only to exclude an explicit project reference,
then provides general discussion without project history. Named projects, file/task
requests, project choices, pending task choices and question/approval explanations
retain full context and original owner checks. Typed/voice follow-up history is
preserved. The full-context open route also avoids a duplicate snapshot call.
The initial greeting now invites conversation instead of saying it is finding projects.
Ten interaction regressions (including a deliberately blocked snapshot), 24 discussion
checks, 15 native routing checks and four coordinator checks pass. No live model
prompt or task was used for this validation.

This refinement is installed under continuation work/particle-general-chat-20261119.
Its first launch had no desktop settings/voice service. A separate journaled same-build
recovery waited for both the native process and bridge helper to exit before reopening;
no files were reinstalled or work replayed. Startup/capture then recovered. The precise
transient service-start failure was not captured; do not label it a proven lock race.
Never replay rollout.py install or recover-startup.py. A Python import diagnostic
created unsealed bytecode; only those new files were moved into the private diagnostic
folder, restoring the original installed signature without a code/settings change.

Final audit: all 95 source/cache/native resources and both strict signatures match;
the Hub process and executable are unchanged. Four saved drafts and settings are
preserved. The live continuation checklist was updated by its existing automatic
reviewer and retained; the canonical checklist, saved preferences, receipts and
outbox did not change. Three microphone checks show running/pcmReady, no issue,
10–62 ms audio age and fresh conversation leases. Full project snapshot verification
still times out; general chat's independent route has regression evidence but no
new live-provider/human conversation acceptance. Installed screenshots remain blocked
by CUA timeout, while the initial installed accessibility inspection and source-page
screenshots confirm the new layout. No commit/push or share package was made.

## Three product levels and particle head — 2026-11-19

The user now defines three separate products: agent-only Motchi Companion,
single-agent Smart Calendar/App, and multi-agent Motchi Hub. New top-level
`motchi-companion/` and `motchi-hub/` join existing `smart-digital-calendar/`.
Their contracts, guides and packaging are separate. Existing shared native/Hub
implementation stays in `plugins/progress-pet/`; technical paths and installed
state are preserved. The old native-dependent “agent companion” edition remains
as a compatibility entry, not the new level-one product. Calendar universal-device
support and strict single-agent isolation are unqualified; phone work stays paused.
See docs/PRODUCT_LEVELS.md and docs/CONVERSATION_REVIEW_2026-11-19.md.

Companion is a new concise, runtime-free 1.0.0 skill. Hub has a separate 1.0.0
external-MCP workflow candidate and scoped developer share export. Agensi's current
official eligibility/packaging/protection/update pages were fetched and read on
19 November: installed plugins are not offered; external MCP dependencies must be
declared; binary installers cannot be uploaded as a skill. The Companion export
is submission material, not approval. Hub's full app sale still needs production
identity/installers, customer acceptance and resolution of remaining runtime gates.
No listing, marketplace upload, price or seller message was made. GitHub and Agensi
updates remain separate from installed-runtime updates.

The shared conversation now has explicitly right-aligned user wording/cards,
left-aligned Motchi answers, distinct opposite-side gutters and a particle husky
head with ears, mask, eyes and muzzle. Gentle motion follows real microphone RMS;
reduced motion and hidden-state suspension are retained. Browser fixtures cover
normal/narrow layouts, wrapped user text, voice captions, two header controls,
preserved drafts, exact request owners, continuity and local navigation. Both new
skills validate; deterministic separate text exports pass archive checks.
Additional tests: 10 interaction, 15 native routing, four coordinator, 80 project
routing/history checks; modified Python parsing and diff checks pass. No real task,
agent answer, permission decision or model-consuming test was sent.

Both UI files are installed in the native app and main cache, used by the running
Hub. All 95 resources, executable content and both strict signatures match. Hub
PID 735 stayed running; four saved drafts, settings and receipts/outbox are retained.
The continuation checklist changed under its existing automatic reviewer and was
preserved; the canonical checklist and roadmap were not changed. Fresh owners are
present and no question was pending at verification. Full snapshot timeout remains
known and was not retested as part of this UI-only rollout. Installed screen
inspection timed out; source screenshots are explicitly fixtures, not live evidence.

The first preflight stopped on a stale Hub snapshot before mutation. A subsequent
stop timed out before replacement; a native inspection attempt coincided with a
new old-build launch. A guarded recovery rechecked request stores and the startup
helper's read-only children, waited for native/helper exit, then completed the two
file installation. Do not infer a proven underlying startup race. One-time evidence
is in continuation work/product-separation-20261119; never replay rollout.py or
resume-installation.py after their journals. The saved microphone setting remains
enabled, but live capture is stopped: system logs explicitly show a fresh TCC
microphone prompt for this updated local signature. The user has been asked to
Allow; capture/human voice acceptance is pending, not claimed from wakeReady.

The user subsequently allowed the fresh microphone prompt. Three post-permission
samples now verify running/pcmReady, wakeReady, no issue and PCM age 17–299 ms.
This supersedes the pending-capture status above; human acoustic acceptance remains
separate. Installed screenshots are still unverified because screen inspection
failed. The final one-time installation journal records runtime readiness and that
visual limit; no new restart or message was needed after permission.


## Friendly face, immediate voice intake and cooperative flights — 2026-11-19

The user reports microphone movement without recognized words, wants speech as the
normal input while Motchi is open, and rejects repeated voice-versus-click choices.
The conversation avatar is now a soft mint/cream puppy with rounded ears, dark eyes,
small highlights, cheeks, blinking, breathing and a sound-reactive particle halo.
It is a filled illustrated face with particles, not the old hollow particle mask.
Reduced motion and hidden-state suspension remain. Duplicate Answer by voice
buttons are removed; exact choices, reply ownership and permission controls remain.
Opening a visible conversation requests listening once only when the already-enabled
local desktop microphone is idle. It never undoes Pause or takes the paired-device
owner. Clicking the text composer reserves input for typing; leaving an empty
composer resumes listening. Dismissal retains the existing wake-only behavior.

A proven caption blocker was VoiceCompanion.run calling the complete project/history
snapshot before returning even a partial transcript or entering the general discussion
router. Project lookup is now exclusive to the legacy project-only fallback. Captions,
general discussion and exact question replies use their own routes. Endpoint analysis
publishes the checked transcript before calling Smart Turn; optional pause-model failure
uses the existing conservative text/silence rules. No microphone, cloud-ASR or speaker
filter preference was changed. The spoken-answer instruction also removes input-mode
questions. A pending scroll-to-bottom callback no longer overrides manual reading.

The Hub now projects newly committed cooperative mailbox messages into Agent HUD's
existing hud:flight event. User-originated and agent-originated sends/replies use the
same letter/fold/curved-flight/unfold sequence. Native messages retain their original
flight publisher, so no duplicate is added. The projection deduplicates exact message
IDs, ignores startup history, stale observations, drafts and uncertain/failed statuses,
and never sends or acknowledges mail. Missing/hidden provider marks, including two
chats of the same provider, get two temporary labelled endpoints. Animation reflects
a queued message, not completed work. This adds no autonomous planning/permission
policy and does not make unsupported free-account clients executable destinations.

Validation: 5 new caption/automatic-open regressions; 25 focused voice tests; 37 voice
routing/privacy, 27 microphone, 20 desktop lifecycle, 71 turn recovery, 10 voice handoff,
55 speaker/cancellation and 80 project/history checks; 15 workbench tests; 2 Rust
mailbox-flight projection tests; TypeScript/build/signature checks. Browser suites
cover the new face and input behavior, exact question replies, continuity, reading
position and both-direction flights using the real renderer. Two older browser
fixtures were updated for the existing Projects and records drawer; the scroll
fixture exposed and verified the scroll race repair. A screenshot timeout under
load passed on retry with a bounded longer capture timeout. No real cross-agent
message, answer or approval was sent. Synthetic local Qwen ASR matched English and
Chinese reference sentences in 1.84 s and 3.97 s after 11.07 s warm-up; these numbers
are not human microphone accuracy or Doubao parity.

Both apps and six shared native/cache resources are installed under continuation
work/friendly-voice-flights-20261119. Never replay install.py after its rollout
journal. All 95 source/native/cache assets and both signatures verify. The first
candidate manifest predated final resource re-signing; final signed-candidate bytes
match the installed native executable, and the manifest records both hashes.
Four saved drafts, settings and receipts/outbox were preserved. The continuation
checklist advanced under its existing automatic reviewer and was retained; no
checklist was reset. Three
post-start samples show enabled/running/pcmReady/wakeReady, no issue, audio age
6–898 ms. The live conversation ownership lease is fresh. Installed native screen
inspection timed out; source-rendered visuals are verified, not installed screenshots.
Human voice/room and long-conversation acceptance remain open. The full project
snapshot timeout is separate and has not been claimed fixed. Phone work stays paused.
No sale qualification or marketplace submission changed. The isolated 10-second
flight demo is in continuation outputs/motchi-friendly-voice-flights/; it is not a
recording of real agent delivery. GitHub publication status is recorded separately
in that stage's publication journal; do not infer a successful push from installation.

The final passive-guard refinement explicitly excludes legacy tracking presentations
from automatic listening. It has its own staging/one-time journal under the same
stage's passive-guard/; never replay either installer. The Hub executable is identical
to the already tested paired build; only the shared native dialog resource changes.
The Hub's embedded settings-only page does not run conversation presentation.

Final guard verification matches all 95 assets and both signed candidates; saved
state and enabled capture remain intact (PCM age 8 ms, wakeReady, no issue). The
3-second conversation owner lease was observed fresh, with one loaded-machine
sample 20 ms past expiry; no pending question existed. Keep real reply/long-voice
acceptance open. Pointer-feedback fixture assertions now dispatch and inspect the
220 ms animation in the same browser evaluation to avoid load-dependent expiry.

## Hub general conversation and new projects — installed, 2026-11-19

User scope is Motchi Hub only, with free/open-source components and no new paid
service. General conversation must span tasks; new chats/projects must not force
selection of an existing project. Phone work remains paused. See HUB_OPEN_CHAT.md
for examples, boundaries and the component comparison. Existing model credentials
and billing mode were not changed; this is not a claim that an existing API is free.

The screenshot failure was reproduced: pending project clarification consumed a
scope correction, all work required an existing project, and polite new-project
creation had no route. Open Hub now uses cached discovery plus locally registered
project metadata without waiting for the full snapshot. Named project enquiries
still retrieve scoped history; actual delivery/approval owners revalidate live.
Literal general-scope corrections clear only the conversation routing state.
Polite English/Chinese creation registers a local Hub Projects folder, with no
shell, external sidebar registration, Git initialization or task launch. Invalid
paths, symlinks and unrelated existing folders are refused. New unnamed-project
tasks use General tasks; the first task after named creation uses that folder.
New chat asks for its first task rather than replaying an old task/draft. Roles,
unavailable recipients, manual-send mode and original receipts stay authoritative.
Generic project/chat labels such as “help” no longer capture ordinary help requests.

Used the already installed Superpowers debugging/TDD/verification workflows and
Karpathy Guidelines. GitHub API confirmed Superpowers, Sherpa-ONNX, Pipecat and
LiveKit repositories/licenses; README review confirms local streaming bilingual
options in Sherpa. Sherpa is the recommended next voice experiment, not installed.
No framework/model download, paid API test, real agent message, answer or approval
was sent. Voice engine is unchanged. Latest preflight found microphone disabled,
superseding the earlier enabled state; that disabled preference was preserved.

Validation: 305 Hub Python tests pass; 80 project/history and 18 latency/isolation
checks; real-page conversation fixture; 17 isolated regression tests loaded from
the installed native resources (bytecode disabled). No human acoustic acceptance
or real new-task delivery is claimed. The first install attempt stopped before
mutation because the running Hub was an older scratch candidate under continuation
work/click-open-20261118. Fresh safe preflight allowed stopping that exact process
and the native helper, then starting the canonical installed app. The old candidate
is retained but unregistered from Launch Services; ~/Applications/Motchi Hub.app
now points to the canonical app. Hub executable itself was already current; three
shared native/cache resources changed. All 95 resource hashes, signatures, fresh
ownership and current installed host verify. Four drafts, settings and delivery
receipts were preserved. Continuation checklist changed during verification and
was retained, never reset. Installed screen inspection timed out; visual acceptance
remains open. One-time evidence/backup journals are under continuation
work/open-hub-chat-20261119; never rerun its installer after the rollout journal.
No new marketplace qualification, package or GitHub publication is claimed.

## One installed Hub and live Codex/Copilot exchange — 2026-11-19

The user requested one latest Hub on this Mac and a real Codex → Copilot → Codex
paper-plane demonstration. The canonical installed Hub and its Applications
shortcut are retained; exactly one Hub UI process is running. The native companion
is still a required dependency. Sixty-four historical build/rollback Hub bundles
were unregistered and renamed from `.app` to `.motchi-backup`, without deletion or
executable changes. Their exact restoration map is in continuation
work/single-hub-demo-20261119/archived-apps.private.json. Old installer paths are
therefore historical: never replay their installers. No restart, microphone change,
draft/receipt reset or product-code modification was required for this cleanup.

An isolated official Copilot SDK peer used the existing educational account and
the installed Motchi cooperative mailbox implementation. Codex sent a tiny pricing
function for review; Copilot called read, acknowledge and reply tools and corrected
addition to multiplication, returning 21 for quantity 3 and price 7. Codex read and
acknowledged the exact reply. Both receipts are persisted in the shared store,
with the original request replied and its return received. Copilot's result is also
recorded for central Motchi display; actual display/speech was not visually verified.
The SDK session was stopped normally. This was a temporary connected SDK peer, not
a newly installed permanent Copilot execution adapter or a proof of ordinary Free
plan entitlement. Quota was checked before and after; the account reported edu,
non-billable premium requests and overage disabled. The included allowance changed
from 97.1% to 97.0% remaining; no new paid service was enabled.

Actual mailbox sends enter the installed folding-plane event pipeline. The existing
verified animation movie remains a sample replay, not a screen recording of this
exchange. Private receipt evidence is under continuation work/single-hub-demo-20261119.

The user selected **transfer to an eligible assigned backup; wait if none is
available** for quota exhaustion. This records the desired default, not an active
scheduler. Code review found no automatic reset resume or unfinished-task transfer.
See QUOTA_RECOVERY.md for the required stopped-owner/checkpoint/allowance/receipt
guards. Existing roles, connection settings, tasks and original approval owners
remain unchanged. No checklist, GitHub publication or sale-readiness claim changed.

## Conversation redesign discussion — 2026-11-20

The user requests discussing a unified Motchi Hub system prompt covering identity,
purpose, response method and uncertainty. They also request conversation context,
compression above 2,000 tokens into requirements/done/remaining memory, a frontend
retaining only memory and the recent four original messages, SSE/fetch incremental
text with a blinking cursor, a Send/Stop control, retained partial answers marked
stopped, regenerate, and name-triggered voice interruption. Similar pronunciations
of Motchi/莫奇 should now be accepted; this supersedes the older narrow-name-only
preference. Persistent microphone Pause is not revoked by this design request.

Source inspection confirms existing instructions are spread across the discussion
controller and styles. DiscussionSessions receives deltas but returns the finished
answer; recent conversation is bounded to 24 messages/16,000 characters, without
the requested rolling memo. The native conversation uses WebKit IPC while its HTTP
fallback uses ordinary JSON fetch. Playback explicitly suspends keyword detection,
so broader spelling alone cannot provide voice interruption during speech.

The concrete Chinese design/system-prompt draft is in continuation
outputs/motchi-hub-conversation-design.md. It proposes treating memory as historical
context rather than privileged instructions, merging/replacing the prior memo,
keeping precise action/question receipts separately, cancellation by generation ID,
and regenerating answers without repeating actions. Recent four messages versus
four rounds and local archival of compressed originals were asked for clarification.
The user subsequently selected the most recent four rounds (normally eight messages)
and local backend archival of older originals, available for history lookup but not
resent to the model by default. The draft reflects these confirmed choices.
Other architecture details remain design proposals; no runtime/source feature,
microphone setting or task connection was changed in this discussion. Automatic
quota recovery remains open.

## Shared Motchi policy and review handoffs — installed, 2026-11-20

The user wants independent side enquiries, additions to ongoing tasks, suggestions
to assigned specialists and the same prompt every time Motchi is invoked. Shared
file review should minimize redundant chat context. See HUB_COORDINATION.md.

Added one versioned motchi_prompt.py policy. Native discussion sessions and the
legacy CLI answer route use it as developer instructions, separately from user
history. A policy hash change rotates the session before its next turn. The
portable MCP initialization exposes the same core policy with the appropriate
host boundary, plus read-only get_motchi_instructions; plugin/distribution/Hub
skills request it on invocation. External hosts retain native identity/permissions
and may need to reconnect to discover the tool. No external host adoption is
inferred from changing the local skill files.

The policy distinguishes enquiries, additions, new tasks and question answers.
Reviews use the assigned connected specialist and compact goal/worktree/version/
paths/acceptance handoffs. The reviewer reads the relevant files read-only; the
developer owns fixes. Upstream Agent HUD README confirms message-only transfer,
shared project files and idle queuing with explicit steering on supported clients.
No upstream upgrade or new agent adapter was made; browser-only Claude Free is
still not an executable reviewer. This is not an autonomous review/fix scheduler.

Validation: 309 Hub Python tests, 18 discussion latency/isolation checks, 80
project/history checks, skill validation, signed inactive candidates and frozen
workbench/MCP initialization plus policy-tool checks pass. Both installed apps
and the main plugin cache now include the increment; 96 resources match source.
Four drafts, settings, managed-registry absence, original receipts and 24 protected
database tables remain unchanged. Microphone remains disabled/paused.

Before rollout, the native process was alive but its settings socket refused
connections and its presentation lease had expired. There was no active model
child, owned task, live question/approval, queued work or phone operation. The
already-authorized safe restart restored the settings connection and fresh
conversation lease; its original startup failure cause is not established.
Exactly one canonical Hub UI process remains. Candidates/backups use
.motchi-backup, preserving the prior single-launchable-Hub cleanup. One-time
installation/rollback/verification evidence is under continuation
work/shared-prompt-20261120; never replay its journaled rollout.py.

No live model question, agent message, answer or approval was sent. No new UI or
human acoustic acceptance is claimed. The agreed rolling memo/2,000-token compression,
four rounds with local original archive, SSE/incremental display, Stop/Regenerate,
name-triggered voice interruption and quota recovery remain pending. No checklist
gate, GitHub publication, package or sale-readiness status changed.

## Durable conversation and coordinated review loop — installed, 2026-11-20

User requested completion of the agreed development → dedicated review → original
developer fixes → verification loop, 2,000-token memo compression, latest four
rounds/eight messages with local original archive, streaming, Stop/Regenerate and
near-name voice interruption. Latest side-chat steering requires every inter-agent
handoff routed through Motchi to use native/cooperative Paper Plane with receipts
and animation. Use the existing canonical checkout, reviewer read-only and developer
writes; no new global shared folder or broad permission grant. The user deliberately
quit Hub; that closed preference and microphone Pause remain authoritative.

Installed policy 2026-11-20.2 in both canonical 0.23.0 bundles and the main plugin
cache. ChatStore archives originals/partials locally and keeps four visible rounds.
The existing text model merges older conversation above 2,000 o200k BPE tokens;
this is a trigger, not a total prompt cap, and other providers' counts are explicitly
an estimate. Offline MIT tiktoken/vocabulary are packaged. Failed compaction keeps
originals/prior memo and exposes incomplete coverage. Native bridge events and
POST/fetch SSE share one generation controller. Portable Workbench output persists
incrementally but its display uses existing polling. Stop cancels the exact answer,
retains its partial and rejects late deltas. Regeneration is read-only and cannot
replay task/question/approval actions; already-committed delivery receipts survive.

The durable workflow pins exact agents/chats and the shared file checkpoint,
requests dedicated review, returns fixes to the original developer and requires a
verification report before completion. Offered native new chats bind their start
receipt once and reuse that destination. Native exact-turn structured reports support
clients without the new MCP tools; cooperative clients use workflow_checkpoint and
report_workflow_stage. Missing/malformed reports remain waiting with an issue.
Idle/turn-end never advances a stage. File changes invalidate review; cancellation
cannot race a new cooperative send or be undone by a late report. Three repair rounds
then require user review. Existing role settings were preserved, including overlapping
legacy coding/review assignments; ambiguous/offline destinations need resolution,
not a silent coordinator fallback. Browser-only account sign-in is still insufficient.

Mac microphone/playback now share VoiceProcessingIO for acoustic echo cancellation.
Name-only wake can cancel a typed/voice answer at its exact conversation; supported
nearby English/Chinese pronunciations and five validated phonetic aliases were added.
Playback without an echo reference retains self-wake suppression. Local speech and
saved voice/speed preferences remain; no paid voice service or capture was enabled.
Physical wake accuracy, echo cancellation and long human conversations remain open.

Verification: 362 Hub Python tests, 1,080 Rust and 200 JavaScript tests, seven native
conversation browser suites, Workbench UI, two skill validators, native self-test,
build/type checks and strict signatures pass. Re-ran the updated 37 wake and 59
lifecycle cases. Independent frozen MCP exposes 32 tools. The installed frozen
controller passed an isolated five-stage new-chat/review/fix/review/verify sequence,
including duplicate exact receipts. This was a transport/controller fixture, not
live model obedience or a real inter-agent task. Frozen testing caught and fixed a
missing task_lifecycle packaging dependency. Full upstream tests caught an existing
Windows-brand fixture mismatch; the reproducible Motchi overlay now matches the
Windows bundle ID. No Windows hardware/CI claim is added by this Mac run.

All 104 app/cache resources, 96 frozen sidecar files, executable hashes/signatures,
offline tokenizer and native self-test verify. Four drafts, settings, original
receipts, managed-registry absence and 24 protected DB tables are preserved. No
production task, question answer, approval or agent message was sent. The UI briefly
reopened through Launch Services during checks; origin beyond that was not established.
Fresh preflight found no active work/request/capture and it was safely closed again.
Installation preserved that closed state. Rendered source UI passed; the installed
screen/human acoustic and live autonomous-loop acceptance remain open.

One-time build/rollout/rollback journals: continuation work/full-conversation-20261120.
Never replay its rollout.py after rollout-started.private.json. Candidates/backups
remain .motchi-backup, retaining one launchable Hub. Rebuildable compiler caches were
cleaned to make disk space; source, state and historical application backups remain.
Details: HUB_COORDINATION.md and continuation outputs/motchi-full-conversation-20261120.md.
No roadmap/checklist gate, GitHub publication, release package, quota recovery,
phone/relay work or sale-readiness status changed.

Final recipient refinement: the Hub composer also honors an explicitly named developer
over the saved coding role while leaving reviewer/testing roles pinned. Its regression
and the installed frozen cycle pass. A concurrent external Codex→OpenCode cooperative
receipt advanced during the first refinement rollout; the strict state comparison
rolled back only application/cache files, leaving the receipt intact. The separately
journaled retry preserves immutable plane IDs/content and permits only normal forward
receipt progress. The final installed refinement is under
work/full-conversation-20261120/explicit-recipient-retry. Never replay either refinement
installer; the first has rollback.private.json and the retry has successful install
and verification journals. All original receipts/drafts/settings remain preserved.

## Included Copilot allowance and quota-stop evidence - source, 2026-11-21

The user asked to work on supported agent connections and quota fallback,
deferring installer/update work to a later prompt. The opt-in Copilot SDK
preview checks the actual signed-in GitHub account and its included session
allowance before replying to an exact Paper Plane. The text-only connection is
excluded from role dispatch. It records terminal typed quota failures separately
from uncertain attempts. A completed reply can be delivered again from its
saved text after the original sender reconnects, without another model call.

An isolated SDK read verified the existing educational plan and current
included allowance with zero model prompts. Ordinary Copilot Free, additional
agent ports and live backup dispatch remain open. The shared prompt now states
the agreed backup policy without implying automatic recovery. No runtime
rollout or installer/update work was performed.


## Claude Desktop Free and OpenCode Paper Planes — live, 2026-11-21

The user authorized bounded real Codex↔Claude Desktop Free and Codex↔OpenCode
checks, leaving installers/updates deferred. Existing dirty Copilot preview,
quota-policy and conversation/workflow source was preserved. No source-runtime
upgrade, build, installer, commit, push, marketplace or new model service occurred.

Claude Desktop was visibly signed in to Free. Its config had one unrelated vault
filesystem MCP and no existing Motchi server under another name. Added exactly one
Motchi entry pointing to the installed frozen stdio runtime, scoped only to an
isolated test project. A backup and exact comparison confirm the unrelated config
was preserved. Claude was idle before its normal quit/relaunch to discover tools.
It discovered 32 tools, opened an exact-chat/test-run mailbox, read and acknowledged
a short Codex plane, and sent a real reply with original reply_to. Codex read and
acknowledged that return. Native one-time tool approvals stayed in Claude; no
trust database was written. This supersedes the older operator-relay-only result.

Claude's separate filesystem tool denied the test file outside its allowed vault.
No broad folder grant was added. Local Motchi record access is not filesystem
access, and this connection is not yet a qualified shared-workspace reviewer.
It also does not provide numeric Free quota or automatic idle-chat injection.

OpenCode 2.3.0's official mcp add command configured only the isolated project
(mcp.servers shape). A separate exact session used github-copilot/auto, leaving
other ongoing OpenCode sessions untouched. Account identity matched the existing
educational account. SDK quota before/after reported edu, non-billable premium
requests, positive allowance and overage disabled.
OpenCode's model-cost estimate is not evidence of a bill. Ordinary Free remains
untested. No paid API fallback was used.

OpenCode discovered Motchi, read/acknowledged the plane and returned an exact
reply. Its first response carried the bootstrap's no-read restriction into the
next check, so a new explicitly scoped follow-up separated the file-access test.
OpenCode then actually read the one four-line fixture and returned it via another
original-receipt reply. Local SHA-256 before/after matched. All six planes across
three exchanges have the expected project, sender, recipient, reply chain and
received/replied states; no test message remains queued. The test session ended
succeeded/idle. This proves cooperative pickup and the one shared-file checkpoint,
not unattended idle delivery or full autonomous development/review acceptance.

Existing receipts and the native folding-plane projection were reused, with no
animation source changes or synthetic delivery statuses. No installed animation
screen check was made. A Hub process was observed running at the final check;
this task did not launch/restart it or enable the microphone. The native companion
was not running. Do not repeat the earlier closed-Hub assumption as current state.

Read docs/PAPER_PLANE_ROUTES.md for v0.6.9 port assessment: Pi/OpenCode observers,
completion-hook clients' turn boundaries, Qoder CLI rewake, missing OpenCode 2
outgoing sender attribution upstream, and Windows hook limitations. No broad
upstream port was performed. Manual relays must be labelled manual and cannot
forge existing acknowledgments. New project-scoped configurations remain available;
mailbox leases naturally expire and need explicit renewed pickup. Role settings,
original question/approval owners, unrelated drafts/receipts and existing checklists
were not changed. Evidence: continuation work/paper-plane-20261121, including
verification.private.json; report: outputs/motchi-paper-plane-20261121.md.

## Configurable role prompts and Hermes Personal Assistant — source, 2026-11-21

The user wants an optional system prompt per role, custom roles generated from
their purpose and duties, and Hermes assigned to calendar, task list and second
brain work. Agents settings now edits and toggles each role prompt separately
from assignments. Add role creates an editable local draft without a model call
and adds the saved role to the task composer. The six existing specialist
prompts default off. Personal Assistant defaults on and maps to Hermes unless
the user changes or clears the assignment.

New task handoffs include the enabled prompt as task instructions. Workflows
pin the enabled prompts at start alongside their participants. Native clients
retain their own system settings and permissions. Personal Assistant routes
through the existing Mac Hermes launcher where available. Hermes uses its
configured calendar, tasks and notes access; Motchi does not add any permission
or account. The launcher receipt stays distinct from task completion.

364 Hub Python tests passed, the isolated Chromium fixture verified settings
and custom role selection, and a frozen Workbench build passed prompt generation
and preset discovery in an isolated store. Hermes launch was verified with
fixtures; no real calendar, tasks or notes were accessed. The installed desktop
app was not replaced. Installer/update work and the published release remain
deferred. No roadmap acceptance gate changed.

## Live Qwen captions, streamed replies and task progress — source, 2026-11-21

Local Mac Qwen now decodes rolling PCM snapshots during an active turn and
displays revisable captions in the user's bubble. Only finalized speech is
submitted. Complete questions stream visible answer text with public activity
phases and an insertion cursor. The HTTP route uses SSE, Mac uses WebKit
events, and Workbench uses Tauri event forwarding from its Python worker.
Stop keeps the received partial and rejects late chunks. Local speech still
plays from the finalized answer.

Handoffs request agent-authored plans. Progress is scoped to the exact chat
or acknowledged delivery, with a ring, unfinished steps and a fresh agent
estimate when supplied. Multiple deliveries to the same mailbox keep separate
plans. The ring counts steps. Missing or stale plans leave progress unknown,
and stale or blocked plans omit the ETA. Neither a delivery receipt nor turn
end is treated as project completion.

The local installed Qwen 0.6B 8-bit recognizer emitted text 130–417 ms after
warmed one-second synthetic English/Chinese snapshots were submitted. This
excludes microphone buffering and speaker checks. Native-page and Workbench
Chromium fixtures and the fresh pinned Workbench build passed. Human dictation
and live agent plan reporting still need acceptance. No live account task sent,
microphone activated, or apps installed in this increment.

## Local microphone service repair and task ETA — 2026-11-21

The installed Mac Hub companion started without its microphone controller or
settings socket when legacy calendar listener configuration was absent. Combined
Hub startup now uses a local-only service in the existing voice settings/model
folder in that case. The fallback skips automatic phone listener resume.
An unavailable voice service also returns an immediate acknowledgement with the
original Start request ID so the button can display the error.

The two-file repair is installed in the canonical Mochi.app. The companion
restarted gracefully after confirming no owned task, live request, or voice turn.
Strict code signature, the live settings socket and preserved preferences
verified. Hub PID stayed the same, phone listeners stayed off and microphone
Pause was preserved. Audio capture still needs a real Start press. Local
ad-hoc signing may require a fresh macOS microphone permission grant. Rollback
copy and single-use journal: continuation work/microphone-local-service.a0olV7.

ETA support is tested in source. Every task card shows an ETA range or the
specific state that prevents a forecast. Prefer a current agent report, then
observed start-to-completion times from at least three successful recent runs
with matching agent/project/steps. Early runs use a low-confidence range of
1 to 8 minutes per remaining step, or 5 to 30 minutes for newly observed work
without a plan. This is an estimate of remaining work. Queued or blocked tasks
show the waiting reason. History begins accumulating when the new runtime
observes step transitions. Lag or sparse plan updates limit accuracy.

376 Hub Python tests, native and Workbench browser fixtures and the Workbench
frontend build passed. ETA and the preceding live-caption/reply work still
await a paired runtime install. No protected workflow, original approval
owner or roadmap acceptance checkbox was changed.

## Hub developer kit and visual product page — 2026-11-21

The Hub-only 0.23.0 developer kit includes the updated Apple Silicon build
source, agent skill, portable MCP, and an offline product page. The page uses
Motchi screenshots with sample data to show progress/ETA, Paper Plane
follow-ups, and role assignment. Agent HUD's public site and README informed
the screenshot-first structure. The standard share export now includes the
page and its four images.

The packaged Apple Silicon Hub compiled. Swift companion self-test, 376 Hub
Python tests, Workbench build and typecheck, frozen and portable MCP handshakes
with 32 tools, ZIP integrity and checksum verification passed. Chromium
checked the page at 1440, 390 and 360 pixels, including keyboard navigation
and offline guide links. A fresh recipient install, Windows build for this
snapshot and production signing remain unverified. No app installation,
publication, or marketplace submission occurred. Deliverables are in the
continuation workspace under outputs/motchi-hub-downloads.

## Orchestra team routing and mailbox renewal — 2026-11-25

The user wants Motchi to start Orchestra when a project task arrives, choose a
team based on its intended work, support custom teams, and renew mailbox leases
without a user prompt. The source implementation selects a named team, unique
keyword match, or project default and starts with planning. The stdio MCP
connection renews leases for its own opened mailboxes. The Hub renews its
workflow return mailbox. Installed-provider acceptance, revision snapshot
sharing and free-tier routing remain open in [the plan](ORCHESTRA_PLAN.md).

## Default Paper Plane handoffs — 2026-11-22

The user chose Paper Plane as the default for inter-agent handoffs and replies.
The shared policy names the exact native or cooperative recipient and preserves
the original receipt. An unavailable route leaves the handoff unsent and any
existing draft intact. Screen reading and UI pasting are excluded as automatic
fallbacks.

The routing parser now treats Claude Desktop and Claude Code as distinct
explicit recipients. For Claude Desktop, an expired mailbox prompts a check-in
from the intended chat. An isolated native conversation test verifies that
with Codex and Claude Code available, the handoff stays unsent until that
Claude Desktop mailbox reopens, then queues to its original ID. This change
is in source. No live send, connector change or desktop restart was made.

## Shared agent checkpoint workflow (2026-11-22)

The user chose the Motchi checkout root as the shared agent entry folder.
Agents start at `AGENTS.md` and read `docs/CHECKPOINTS.md` for the last
confirmed checkpoint and one next action. Update that ledger at wrap-up.
Use BabelTele for long agent handoffs and checkpoint summaries. The ledger
records the remaining Claude Desktop access and mailbox checks.

## Notch placement and Free quota badge (2026-11-22)

The user asked to keep Motchi and the agent marks visible beside the notch.
The Hub places Motchi left of the camera housing and the marks beside it,
with space on the left for overflow. A confirmed exhausted Free quota shows
a minus badge in Notch and Simple modes. Hover shows the provider's local
reset time, or that the time is unavailable. An expired reading stops
showing the badge until there is new evidence.

The prepared frontend builds and passes the focused browser check. Native
macOS verification is pending. The live Claude Desktop quota source returned
HTTP 403 and supplied no reset reading.

The user then asked to use Claude Desktop's visible Free-message downtime
notice as evidence. With existing macOS Accessibility access, the Hub reads
the deadline from the limit banner beside the composer. The mark's tooltip
shows time remaining and the next available local time, even without a
numeric quota reading. The parser and browser fixture cover the observed
8:50 PM notice, an expired deadline, and the absence of numeric quota data.
The macOS executable built and linked the banner reader. Installed-app
verification is pending.

## Motchi Hub 0.23.1 developer preview (2026-11-22)

The paired local Mac apps restarted at 0.23.1. Both signatures verify, the
settings socket responded, and the native conversation lease recovered.
The notch browser test, 16 native Paper Plane routing tests, and the frozen
macOS MCP handshake with 32 tools passed. The native Claude banner hover
still needs live verification with Accessibility access. The earlier
Windows run failed before installer verification.

On November 23, the 0.23.1 Windows installer installed and opened WebView2.
The clean-run enquiry failed because the native host supplied `sessions: null`.
Treating that input as an empty list restores the Codex setup message. The
patched workbench passed the full installed WebView2 suite in Actions run
`45042610492`, including questions, Paper Planes, roles, and task completion.
The test used the original installer with its workbench replaced on the runner.

## Separate Mac startup (2026-11-23)

The user wants ChatGPT startup to open Motchi Hub only. Hub no longer starts
the native Progress Dog companion. Its conversation button opens Workbench
when Progress Dog is stopped. Companion settings reconnect to an already
running companion. The local ChatGPT watcher targets the Hub bundle ID.
The watcher launched Hub while ChatGPT was open, with Progress Dog and its
old launcher stopped. Native lifecycle and browser reconnect tests passed.

## Google CLI account setup (2026-11-24)

The user chose Gemini CLI for Gemini Code Assist work accounts and Antigravity
CLI for eligible free, Google AI Pro, and Google AI Ultra accounts. Motchi
Settings lists both clients separately. Sign-in launches the corresponding
official CLI, and client detection is independent of authentication. The
existing Antigravity IDE entry is separate. The signed Mac Hub update is
installed and both entries were verified in its live Settings. Gemini CLI was
detected. Antigravity CLI requires installation through its setup guide.
Google authentication, in-Hub chat for the two CLIs, and Windows runtime
verification remain pending.

The follow-up Mac build shows Gemini with its brand icon and distinguishes
Code Assist eligibility from personal Google plan eligibility in Settings.
The Antigravity desktop app opens through its existing entry. Antigravity CLI
launches the separately installed `agy` client, so both entries remain.
The Motchi launcher opened Gemini CLI 0.36.0 and the user reported a sign-in
failure. The underlying authentication error is unavailable. The frontend
build, account tests, signed install, and live settings check passed.

The user then chose to remove the standalone Gemini CLI from Motchi and the
Mac. Antigravity CLI is now Gemini agy in Motchi. Its Settings and HUD share
the existing CLI quota source, separate from the Antigravity desktop quota
view. The branded resting mark, animated hover, reduced-motion behavior, and
exhausted badge clearing at reset passed browser checks. The signed Mac
install detected agy 1.5.16, and the default status-line connection was saved.
Live quota was unavailable after refresh. Homebrew removed its automatic
Gemini dependencies, including its Node installation. The existing local
Node 26.8.1 remained executable.

The user supplied a cloud-with-eyes HUD reference. Gemini agy now shrinks
from its idle sparkle into a small cloud with two dark eyes and the Gemini
palette on hover or keyboard focus. Browser checks passed in Simple and
Notch mode, including reduced motion and quota reset. The signed Mac update
installed and restarted.

The user requested one general Gemini usage circle. The Simple HUD now draws
one Gemini agy ring for the highest usage among visible, unexpired quota
windows. The browser fixture verified one ring with multiple reported
windows and an expired window. The signed Mac update installed and restarted.

The user set Gemini agy's hover scale to 90% and asked for half-speed motion.
The fade now takes 300 ms and the size transition 420 ms. The browser test
verified the cloud width and both durations. The signed Mac update restarted.

The user reported multiple rings in the live HUD and asked for a slower
crossfade and Codex-style settings. The dock renderer now caps Gemini agy
at one ring without an arc tween. The sparkle crossfades into the cloud in
600 ms, with an 840 ms size change. Gemini agy Settings uses the shared role
editor and retains its account limits. Browser checks passed for fresh and
stale windows and for saving a role purpose. The signed Mac update installed
and live Settings exposed both sections. Role assignment still requires
a reachable Gemini agy task route.

The user asked for agent account buttons to show sign-out when signed in.
Gemini agy now checks its official model listing, independently of quota
data, and launches with the enabled macOS HTTPS proxy. Codex's separate
Motchi account uses the official logout RPC, and website quota rows offer
one action at a time. Frontend, browser, native, and companion account
tests passed. Both signed Mac updates were installed. The live Hub showed
Gemini agy signed in with a Sign out button. No live sign-out was performed.

The user requested an Enabled toggle like Codex's. Gemini agy now has a
saved switch, enabled by default. Off hides its HUD mark and excludes
Gemini agy from new role routing. Browser account and HUD checks passed.
The signed Mac update restarted and reported the setting enabled. A macOS
capture error interrupted the live Settings check.

On 2026-11-25 the user requested a token refresh button in the HUD usage
panel and a spin during Gemini agy's hover crossfade. The footer's Refresh
usage control requests fresh account readings through the existing host action.
The Gemini sparkle spins once as it shrinks and fades into the upright cloud.
Browser checks passed in Notch and Simple modes, including refresh retry and
reduced motion. The signed Mac update is installed and connected. Clicking
Refresh usage in the installed floating window was verified in the follow-up.
It targets the clicked HUD agent and stays pending until the account result
arrives. A manual Gemini agy refresh runs CLI /usage even when saved reports
exist. Its identity-free live reading is stored under the CLI home. In the
signed Mac build, the Gemini agy button reported success after four live
windows were observed at 12:27:23 Asia/Shanghai, following an earlier callback
at 11:15:24. The weekly allowance displayed 92% remaining.

The user requested automatic Gemini agy quota refresh like Codex. When
enabled and the CLI is installed, Gemini agy now uses the shared account
worker at startup and on the normal account schedule. The idle interval is
300 seconds plus scheduler spread, with the existing request spacing and
retry rules. Turning Gemini agy off stops live CLI sampling. The signed Mac
update fetched fresh CLI readings at 13:48:35 and 13:54:28 Asia/Shanghai
without a HUD click. The five-minute stale indicator appeared briefly before
the scheduled reading arrived.

The user requested consistent settings colors, ZaoAPI-only OpenCode models,
and an editable chat project. Embedded settings now share the Hub palette.
The signed Mac companion's settings service works after restoring matching
routing dependencies. The Hub header saves an explicit project link per
chat and uses it for new enquiries, task drafts, and the checklist rail.
New chats open unlinked. On this Mac, OpenCode's local provider allowlist
contains only ZaoAPI, with its existing GPT-6.1 Sol model selected.

On 2026-11-25 the user chose Antigravity's retractable chat sidebar and
graphite conversation design for Motchi Hub's main window. The signed Mac
update uses live Workbench data, including recent enquiries, linked
projects, assigned task progress and drafts scoped by chat. Settings
opens from the sidebar. Browser tests covered navigation and persistence,
and both sidebar states were verified in the installed app. The microphone
button opens the existing Mac Companion voice surface. Runtime skill
attachments and shared desktop/Companion transcripts remain separate work.

The user corrected the Hub design to match the latest served Antigravity
prototype. The Mac update uses the prototype's split bubbles, sidebar,
composer controls and compact agent rail with live records. Obvious
task requests prepare an editable Paper Plane draft for explicit approval.
The Motchi icon opens the existing native Companion bubble and launches
Companion in the background when needed. The full Hub has its own app
entry point. A live click with Companion running opened the bubble while
the Hub was closed. The subsequently installed cold-start readiness wait
still needs a live cold-start check.

On 2026-11-25 the user asked Motchi Hub to use Antigravity's Skill
Library and Project Checklists design and palette. Both Mac copies were
updated. The gallery browses Motchi's bundled skill documents. Project
checklists show the store's overall progress and real task statuses.
Browser checks covered filtering, inspection and all three checklist
columns. Both galleries opened in the installed app. Runtime skill
fetch and GitHub import were feasibility questions and remain unimplemented.
The user then requested automatic BabelTele between agents. Both signed Mac
Hub copies now format recognised handoff and reply fields for native labelled
delivery and cooperative MCP reads. Sender tools prompt for BabelTele prose.
The original text remains available for history and receipts. Verified a
two-process MCP send and linked reply in an isolated project. The follow-up Attach
Skill button opens Antigravity's switch gallery. Selected skills appear
as removable composer chips scoped to the current chat draft. The installed
picker opened with five bundled skills. Browser checks verified selection,
removal, and chat isolation.

The user wants Paper Plane support for installed desktop agents, starting
with Kimi Desktop. Kimi Code's CLI discovery did not cover the installed
Kimi Work app. Motchi now has a separate Kimi Desktop page with app detection,
project-scoped stdio configuration, and exact mailbox visibility. The
installed helper passed an isolated round trip and the signed Hub update
restarted. Kimi Work has not yet loaded the connector in a real task.

## Hub-only source cleanup (2026-11-25)

The user asked for Motchi Hub, Companion, and Calendar to be treated as
separate applications and for the cleanup to cover Hub. The standalone
Hub source archive contains the desktop overlay and required shared runtime.
The desktop catalog now contains the Hub, Orchestra, and progress skills.
The portable MCP export and frozen workbench use one runtime file list.
The Hub source guide maps the implementation by capability, including the
standalone task progress and ETA component. See the checkpoint ledger for
the verified Mac build and pending Windows checks.

## Hub battery use (2026-11-26)

The user reported high Motchi Hub battery use. A short sample with the desktop
Hub closed showed the launcher and MCP helpers mostly idle. Workbench and
embedded Settings now suspend periodic refreshes on hidden pages and refresh
on return. Settings skips its hidden conversation canvas. Workbench creates or
renews its Paper Plane mailboxes when the lease is missing, expired, or within
90 seconds of expiry. Source checks passed in Python and Chrome. Installed Mac
energy measurements are pending.

## Motchi conversation coordination (2026-12-08)

Implemented in isolated checkout `codex/hub-conversation-coordination` from
`71617d5` (`plane:a1003779132be11c252601de9cc46d3e`):
- Added calibrated routing and folder-confirmation backend (`chat_coordination.py`)
  wired into `chat_workbench.py`, `chat_handoff.py`, `workbench.py`, and
  `dog_bridge.py`. Implicit specialist reads (e.g., School 42 queries) route
  Hermes-first via Motchi Link Paper Plane only when calibrated confidence >= 0.90
  AND the agent has approved capability (`personal_assistant` / `hub_source_policies`)
  AND an active reachable route; UI badges and confidence alone never grant access.
- Distinguished discovered vs reachable vs authorized route status in `snapshot().agentRoutes`
  and `Workbench.tsx` (replacing misleading `"Live"` pill labels), added link
  follow-ups (`link to Hermes right now?`), preserved the ask-which-calendar rule,
  and reconciled both named-agent Paper Planes and Orchestra workflows (`chatWorkflow`)
  back into the same originating chat turn with collapsible traces (`traceCollapsed`).
- Added durable ask-before-mkdir folder confirmation (`pendingFolder` + `confirmFolder`)
  previewing subfolder name and exact `Projects` root before filesystem creation,
  enforcing root boundary, symlink/traversal/duplicate guards, and replay idempotency.
- Verified with 172 Hub Python tests, 43 wake/state/mailbox/hermes tests, and
  8 Codex packaging tests (`test_paid_files_are_only_canonical_text_and_resolve_references`
  in `editions/agents/tests/test_package.py` remains an unrelated baseline failure;
  frontend TS/Rust build awaits host toolchain).

## Hub /compact and sidebar Delete chat (2026-12-09)

Implemented in isolated checkout `codex/hub-compact-delete` from
`f78ffb2b1afdb29bf83adea971280bf5c508c407`:
- Added local on-demand `/compact` (`chat_runtime.compact(..., force=True)`,
  `chat_runtime.compact_command`, `chat_workbench.compact`, `workbench.call('chat_compact')`,
  `dog_bridge.compact_chat`, plus `Workbench.tsx`, `dialog.html`, `motchi_workbench.rs`,
  and `CompletionPet.swift` wiring). Runs locally without creating a `chat_turns`
  row or Paper Plane, preserves recent 4 turns, archive history, pending handoffs,
  decisions, and unresolved confirmations, and handles nothing-eligible and failure
  recovery cleanly.
- Added sidebar `Delete chat` action rows in `WorkbenchNavigation.tsx`, `Workbench.tsx`,
  and `workbench.css` for both recent non-project chats and project-folder chats,
  reusing `clearDialog` + `clearChat` (`chat_clear`), confirming exact chat title,
  cleaning thread draft/attachment/skill state, falling back cleanly to a sibling
  project chat or General Chat, keeping General Chat's `Clear history`, and honoring
  active-turn guards.
- Verified with 459 Hub Python tests (including `test_chat_compact_and_delete`),
  8 Codex packaging tests, and `node --check` on extracted `dialog.html` JS.
- Codex preserved automatic compaction during ordinary answers and allowed the
  desktop bridge to wait for a manual summary. The combined source passed
  460 Hub tests and TypeScript checks.
