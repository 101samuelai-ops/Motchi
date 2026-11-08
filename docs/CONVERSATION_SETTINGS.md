# Conversation controls and Settings

The user chose **automatic answers after a pause, continued follow-ups, and editable confirmation before additional Codex work**. “That’s all” / “就这样吧” and End this conversation return to wake-name listening. Pause microphone stops capture. The continuous conversation preference is enabled by default; turning it off retains the previous bounded follow-up opportunity. Natural uses existing sentence/acoustic cues; Patient requires at least two seconds of quiet as well as completion cues. Incomplete clauses keep listening. The per-question 60-second cap remains.

## Settings

| Section | Working controls |
| --- | --- |
| General | Native automatic chat following and project refresh; existing Android quick access |
| Voice & conversation | Continued follow-ups, Natural/Patient pause, Chinese/English/auto, spoken replies, concise/balanced answers, End conversation |
| Character | Existing dog, motion; dashboard greeting rotation |
| Projects | Unfinished-only default and priority/recorded ordering |
| Connections | Current capabilities, refresh/open Codex; existing authenticated Android pairing |
| Appearance | Native forest/dark/light and text size; dashboard retains all three layouts and personal colours |
| Privacy | Microphone controls, recognition-provider explanation, explicitly clearing visible messages while preserving work receipts and project records |

Voice/checklist preferences use authenticated `/v1/settings`, strict validation and a private atomically saved file. Unsupported settings and failed writes do not apply. A stale microphone heartbeat cannot overwrite the saved language. Visual preferences belong to each UI. No cosmetic autostart switch, alternate character roster or arbitrary approval controls are claimed.

## Work and checklist behavior

Ordinary native questions now share history-backed discussion and intent detection with the main dashboard. Requested work becomes an editable draft with the exact destination. Sending to an owned running chat retains the existing `expectedTurnId` steering and pending-request guard. A tracked-only chat offers a clearly confirmed new connected chat. Draft creation sends nothing. Stable operation IDs deduplicate confirmed instructions; a lost/restarted native creation receipt is never replayed automatically. No live task was created for testing.

Explicit checklist answers show overall remaining project tasks with priority reasons, even while a separate current-request progress card is active. Ready critical/high-priority work and dependency-unblocking work precede less important or blocked work; without recorded priority the UI labels the recorded-order fallback. Validated AI next-step recommendations can lead the requested list. Completed tasks remain stored and included in total completion counts. Current-request plan steps remain separate from the overall checklist; dashboard edits use the latter’s IDs and revision.

## Verification and limits

Source checks exercise bilingual automatic-pause answers, follow-ups after 75 seconds, repeated names, goodbye, pause, exact project switching, stale audio, settings validation/persistence, failed writes, priority ordering and concurrent/uncertain work confirmation. Authenticated API checks cover settings access and rejection. Isolated browser checks exercise all seven Settings sections, saved controls, compact layout, native drafts and restart uncertainty, plus correct overall-checklist editing during a running request. Existing conversation, progress, Codex control, HTTP, tracking and UI regressions remain part of the release checks. Swift self-test and Kotlin/unit/lint checks pass.

These are controller and UI checks, not a new human acoustic accuracy test. Existing output suppression remains; this is not full duplex or speaker identification. Broader voice acceptance remains AND-10. Calendar installation is deferred at the user’s request. Unrelated pending short-spoken-reply changes are excluded from the release.

## Mac rollout

The exact scoped release is installed and signed in the existing Mac app, with matching resource bytes and the compiled native bridge. Seventeen relevant Python suites pass, plus the two real-browser fixture suites, shipped JavaScript regressions, Swift’s 21 self-tests and Android Kotlin/unit/lint checks. An installer path error restored the previous app before the corrected installation; no source state or tasks were lost.

The service rediscovered nine project groups. Shared preferences persisted and read back correctly, and the original values were restored after the check. The microphone remained enabled with fresh audio (79 ms age at the final observation). A real Chinese checklist request returned a validated AI answer in **16.0 seconds**, with three suggestions linked to unfinished task IDs and all **124 remaining tasks** from the observed **516-item** project checklist. These counts are a runtime snapshot, not the repository roadmap count. The active-request progress retained its independent scope. The initial live trial exposed an unsupported active-request recommendation path: explicit overall-checklist recommendations now validate against overall task IDs, with a useful remaining-count fallback when the provider is unavailable.

The live preview is reopened with the microphone preference intact. A new human trial of automatic pauses, later follow-ups and bilingual dismissal has been requested; do not infer its outcome from controller fixtures. Calendar deployment remains deferred.

The user’s new human trial reported that “就这样吧” was recognized but did not dismiss. The correction removes ordinary acoustic-confidence gating for a stable whole-utterance goodbye and also checks the exact cached caption revision during capture. After 1.2 seconds of quiet it closes locally even if the endpoint model is uncertain/unavailable; resumed speech invalidates the shorter goodbye. Chinese “那/好了/好的” prefixes are accepted without matching negations, quoted text or task-completion statements. Bilingual low-confidence, cached-caption and resumed-speech regressions pass. The user subsequently confirmed “It closes automatically now” for the installed Chinese goodbye correction. This verifies that dismissal trial; it does not establish universal acoustic accuracy or speaker filtering.
