# Desktop dog interaction and persistent listening

Updated 2026-11-05. This increment is installed on the Mac. Calendar installation remains deferred.

The user wants an animated dog, processing messages in its own speech bubble, wake-name activation of the existing double-right-click popup, and microphone capture throughout Motchi's running lifetime. The local preference is enabled on this Mac with the user's authorization. New installations remain opt-in.

## Behavior

- The installed companion maintains its microphone independently of browser polling. Closing the preview does not pause desktop listening. Quitting the companion closes capture.
- Explicit local Pause persists and blocks older paired clients from restarting Mac capture. Resume clears that local pause and claims the microphone when it is free. Existing active paired sessions are preserved during normal app startup.
- A failed microphone helper is retried with a bounded interval. Recovery preserves a paired session's project and language. macOS authorization, an unlocked session and an available input device are still required.
- Wake events call the same native `showReport()` path as double right-click. Follow-up questions do not replay the entrance. A final answer reopens a dismissed popup; pending questions and approvals keep their existing priority.
- Native and preview clients receive separate event queues. The native app owns playback for its local session and reports exact playback completion. The preview mirrors text without playing duplicate audio.
- Listening tilt, blink, tail movement, thinking motion, greeting bounce and speaking mouth movement follow actual conversation state. Reduce Motion disables decorative motion.
- First-person English/Chinese processing feedback rotates every four seconds inside the main speech bubble, then clears when the answer arrives. It does not enter saved answer history.

The local desktop control route still requires authentication and a connection originating on the Mac; paired LAN devices cannot use it to override the local pause policy. No microphone audio is written by the desktop controller, and it creates no network credential.

## Verification

Source checks pass: 20 desktop lifecycle/recovery/pause/event-isolation checks; 27 Mac voice, 30 follow-up, 56 local conversation, 48 preview, 16 microphone policy, 45 authenticated portal, 10 actual preview playback, 24 appearance, 18 native conversation UI and 21 Swift checks. Bilingual bubble-feedback cadence/cancellation checks, Python/JavaScript syntax and diff checks also pass.

The update is backed up, installed and signed under the existing app identity. After the user allowed microphone access, the installed service delivered fresh PCM with the local keyword detector ready. The final Resume check measured first PCM in 528 ms and an audio age of 53 ms; these are capture observations, not speech recognition or answer latency claims.

Live testing found and corrected two failures: a dead helper's retained owner prevented recovery, and an older calendar could restart capture after a local pause. After correction, two separate authenticated observations confirmed disabled capture following UI Pause. UI Resume restored live PCM. A real typed explanation displayed rotating first-person processing feedback and then its answer beside the dog, with the pending message hidden.

Capture remained active for 30 seconds with the preview server closed; four authenticated samples had fresh audio ages of 9–87 ms. Explicit activation reached the native top-right dialog, as recorded by its presentation log. The first human wake trial returned “No response,” and a bounded synthetic speaker-loop wake trial did not activate it; the later human retry confirmed that the popup appears, but reported no speech intake. Diagnostics confirmed fresh audio and recognition activity. Pending attention had suppressed native captions; this is corrected and installed, with a sound meter and Talk/Finish fallback controls. The user subsequently confirmed that both the native sound meter and recognized words appear. UI-02 is accepted for wake presentation and visible speech intake; this is not a new end-to-end answer-latency measurement. This increment does not establish speaker identification, full duplex, universal wake accuracy, Mac sleep/lock recovery or calendar voice acceptance. AND-10 and the broader PERS-03 acceptance criteria remain open.

## Development preview

With the configured Mac companion running, use `android/preview.py --live --desktop-voice --work-controls`. Preview credentials stay server-side and are revoked on normal close. The ordinary live/scoped-test preview retains its previous microphone lifecycle.

The failed human trial also prompted a native thread sample: repeated scans of an accumulating project snapshot occupied most UI-thread samples. JSON line framing now scans only each new chunk and decodes on a serial background queue. A fragmented 2 MB fixture plus the following voice event decoded in 94 ms, and a subsequent native thread sample no longer showed the scanning stall. This removes that measured UI bottleneck; it does not prove acoustic wake recognition.

## One desktop conversation

After confirming the native meter and words appear, the user asked for one clean chat box. The Mac popup now has one enclosing surface, one scrolling conversation and one composer. Voice captions appear as the current user turn; completed voice replies join typed messages in that same project conversation. Interim processing remains Motchi’s own live message and is removed when the final reply is recorded, avoiding a duplicate answer panel. In-memory voice replay/corrections retain one pair per turn, with exact-project routing and no forced scroll while reading older messages.

The project selector stays visible. Progress, checklist, sources and Codex work controls are inside the collapsed Project & checklist section. Pending real question/approval controls appear inline in the conversation; this layout does not create new approval capabilities. Talk and Pause remain accessible; Finish appears only during an active question. The dog entrance, dismissal and transparent native canvas are preserved.

Verified with 18 shipped-function cases and an isolated browser fixture at the native 570 × 590 size: Chinese live captions, completed voice history, a typed question with in-thread processing, final answer without duplication, inline permission discussion and expandable project tools. Fixture permissions/messages were simulated and caused no real approval or work submission. The signed Mac dialog matches source; after restart the local microphone was running with 103 ms audio age and the keyword detector ready. A follow-up runtime check loaded all nine project groups with 89 ms audio age and no capture issue; the live dashboard reconnected. The calendar was not updated. These layout checks do not claim new real-speech accuracy or answer latency acceptance.

## Conversation lifecycle and speech-bubble progress — 2026-11-08

The popup now uses the supplied dark-green speech-bubble shape, a left tail, large serif welcome, compact composer and one scrollable voice/text conversation. Repeated name events cannot restart listening or inference. Visible native chat presentation is idempotent, including shortcut and attention refreshes. Existing double-right-click, pending real approval controls, microphone pause and Reduce Motion remain available.

A completed “that’s all,” “goodbye,” “就这样吧,” “没事了” or equivalent bounded goodbye ends the conversation locally. It cancels that voice generation and delayed speech, clears the follow-up lease and dismisses the popup, retaining the wake microphone. A quote, negation, longer sentence about finished work or plain thanks does not dismiss. The processing-continuation path requires an unchanged completed pause before accepting a goodbye. Dismissal never answers a Codex permission or question. A fresh explicit name can start another conversation after the short queued-keyword drain.

Wake detection now uses Motchi/Mochi and 莫奇 pronunciations, with narrower transcript aliases, a 0.2 keyword threshold and two trailing blanks. Four local synthetic examples (Hey Mochi, Mochi, 你好莫奇, 莫奇) woke it; two unrelated English/Chinese examples, including 默契, did not. A stricter candidate missed bare 莫奇 and was corrected before installation. These six samples are smoke checks, not a human false-activation or speaker-recognition benchmark.

Progress answers expose cards derived from recorded project/checklist state. The server calculates percentages from completed/total, deduplicates project IDs, labels task-plan scope, reports pending review and leaves invalid/missing counts unknown. UI colours distinguish completed, active, input-needed and error. Cards are snapshots associated with the reply; later questions refresh the recorded state. General questions carry no unrelated progress cards. The dashboard preview shares the cards while retaining appearance settings.

The exact scoped release tree passes 504 counted controller, routing, provider, UI and Swift checks, plus the existing main-work, feedback, Android routing and appearance suites. Isolated browser fixtures verify the native-size bubble, English/Chinese typed and voiced progress, unknown progress, dismissal and compact layout. No fixture sends work or grants approval. Separate pending spoken-reply edits were preserved and excluded from this installation. Runtime verification follows below.

The existing Mac app was backed up, updated under the same identity and signed. Installed resources match the scoped release. After normal startup, all nine project groups reconnected, the microphone delivered fresh audio and the local keyword detector became ready. An authenticated Chinese progress request returned a real AI summary and exact-project recorded progress card in 11.78 seconds. The native open path was exercised three times in one visible conversation and logged one entrance; explicit conversation dismissal returned to idle with the microphone running (40 ms audio age). The popup was reopened for the user. This verifies the installed protocol/UI lifecycle, not a new human spoken goodbye/false-wake acceptance. AND-10 remains open; no calendar APK was installed.
