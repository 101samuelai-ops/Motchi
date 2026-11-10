# Progress reports and native characters — 2026-11-10

The native Mac companion now keeps a selected project when a question says
“overall” or “整体”. Explicit all-project questions still produce an overview.
An active request uses its own exact run's published plan. After that run ends,
it returns to the project checklist and recorded remaining priorities. Idle
status never completes unchecked tasks.

When a tracked Codex run has no structured plan, a bounded background review can
recover concrete assistant commitments from that run's public messages. Every
step has an exact commitment quote; non-pending statuses also require an exact
assistant outcome quote. Sources from another run, user completion statements,
missing quotes and outcomes older than the commitment are rejected. Structured
plans win. Recovered plans are labelled “Reviewed conversation plan”; missing or
partial plans remain unknown. The review cache is private and keyed by project,
chat and run. It does not modify the overall checklist or invent access to other
agents' history. Semantic interpretation still depends on the configured model;
exact quote validation is not independent proof that an implementation works.

Simple progress/checklist questions return recorded facts without waiting for a
new answer-model call or checklist reconciliation. Pending review is stated in
the reply. Remaining work follows recorded priorities and dependencies. Deeper
explanation, recommendations, changes over time and ordinary conversation retain
the existing AI history-analysis path. This improves status latency; it does not
promise instant model reasoning or change speech recognition.

Settings → Character now offers the original Motchi, Shiba, Husky and cat. The
original remains the default. Transparent SVG artwork shares listening,
thinking, speaking, entrance and dismissal behavior. Selection persists and
invalid settings fall back to Motchi. Switching preserves project, chat, drafts,
pending permissions and microphone state. Completion announcements use the same
chosen character, with the existing top-right placement and 1.5-second lifetime.
Reduce Motion applies to the shared animations.

A native startup stall was reproduced: synchronous receipt access blocked the
main thread before the app event loop. Project and receipt checks now run on a
serial background queue. Fresh catalog counts are checked before announcing a
completion. A blocked file can still prevent data availability, but it no longer
blocks native startup, the menu or Stop. macOS file permissions remain required.

## Verification

- Before the update, the selected-project “overall progress” question took
  **9.590 seconds** and incorrectly returned **nine** project cards.
- **32** evidence/recovery/routing/fast-report checks pass, including Chinese
  “进度怎么样/如何” status phrasing and analytical improvement questions. In isolated
  requests, the recorded status path returns within 100 ms, with no model call
  and no reconciliation wait. This is a fixture measurement, not end-to-end voice.
- A real provider review of the current tracked conversation returned one broad
  repair/export commitment, with its exact assistant quote, in **9.063 seconds**.
  It did not claim that absent granular steps were published or completed.
- Staged-source regressions pass: 31 request-progress, 67 discussion, 16 latency
  and 49 conversation/settings checks, plus tracking, attention, history and
  checklist suites. The original nine pending spoken-reply edits are excluded.
- Four-character browser checks cover persistence, invalid selection, animation
  states, completion announcements, Reduce Motion, narrow layouts and preservation
  of project/draft/approval/microphone state. Progress and settings UI fixtures pass.
- Native Swift builds and passes all 21 self-tests. A real isolated FIFO test
  holds a receipt open indefinitely: the app starts and responds to Stop in
  **0.54 seconds**, without any project bridge or microphone.
- Shared native MCP/export and Codex-edition suites pass (18 and 8 tests).
- The scoped Mac runtime is installed with its existing identifier, launch
  configuration, pairing, microphone preference and private state preserved;
  strict ad-hoc signature verification passes. The native popup is opened.
- After the user allowed file access, the service was restarted for the changed
  Wi-Fi address and recovered all nine project groups. Final live reports return
  only the selected project: **0.093 seconds** for English and **0.064 seconds**
  for Chinese current-request status (0/3 recorded steps). An ended request
  correctly uses its **11/13** overall checklist and returns only its **two**
  unfinished tasks in **0.067 seconds**. These timings cover the service and
  answer delivery; speech recognition and synthesis are not included.
- Microphone capture is enabled/running with fresh audio (**59 ms** age) and no
  reported issue. The installed popup is reopened. No calendar APK update or new
  human speech-accuracy trial is claimed.

Agensi publication, production signing and independent platform/agent acceptance
remain separate release gates. GitHub source changes do not publish to Agensi.
