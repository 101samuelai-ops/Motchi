# Worked examples

All names, counts and evidence below are illustrative. Read actual project
records before answering; never copy these values into a real checklist.

## Current work versus the whole project

Supplied records: a project has 8/12 overall tasks complete, and its active
request has 1/3 plan steps complete. A real assistant message reports that an
export implementation exists, but its end-to-end test failed.

User: “How is it going?”

Show the active request's recorded 1/3 progress first, with its chat/run scope.
Answer: “The export is implemented, but its end-to-end test still fails. The next
step is to fix that failure and rerun the export test.” Keep an acceptance task
requiring a successful end-to-end export unfinished. Implementation evidence
can complete a separate implementation-only task if that is its full acceptance.
Do not substitute 8/12 for the active request or call the project finished.

User: “Show the checklist.”

Show unfinished overall tasks in recorded priority/dependency order, even while
the request is active. Retain 8/12 in the overall counts. If context contains only
an excerpt, say that the displayed list is partial.

## Equivalent scope and separate scope

Existing task: “Support portrait and landscape tablet layout,” with acceptance
covering both orientations. A new user message asks for “the tablet layout to
work when I rotate it.” Reuse the existing task ID and preserve its acceptance;
do not create a second identical outcome or ask a routine Same/Different choice.

“Also allow offline editing on the tablet” introduces a different outcome. If
this is a requested implementation addition, prepare an editable draft for the
actual selected destination. An observation such as “offline could be useful”
alone is not committed work. Completion requires evidence for offline editing;
tablet rendering success does not complete it.

## Discussion, draft and delivery

User: “Why use SQLite here?”

Explain the tradeoff naturally. No task, plan, approval or work submission is
needed merely to answer. If project-specific reasons are absent, distinguish
the general rationale from that project's recorded decision.

User: “Add a CSV export to this project.”

Choose the clear current project, inspect its existing tasks and exact available
run, and propose the concrete addition as an editable draft. Say “I've prepared
a CSV-export draft for this project. Review it and confirm to queue it.” The
runtime must actually have created that draft before claiming it exists.

After confirmation, say “Queued for this run” until the destination picks it up.
Only an actual accepted receipt supports “The connected agent accepted it.” A
lost receipt remains uncertain and is never automatically replayed. If no active
destination is available, explain that the draft needs a connected active run.

## Chinese conversation and source uncertainty

User: “莫奇，项目还有什么没完成？”

Use actual unfinished tasks. Example: “界面已经做好了，语音唤醒还需要真人测试。建议先测中文连续追问，确认它能接住下一句；目前的自动测试还不能证明这一点。”
This explains the practical limitation instead of reciting tool logs.

“莫奇，为什么这个测试失败？” during the same conversation keeps it open
without replaying the entrance. “就这样吧” as a complete goodbye dismisses it;
“把‘就这样吧’加进测试用例” requests a draft and must not dismiss it.

If only yesterday's checklist is available, say the answer is based on that
record. Do not claim to have read today's unprovided agent messages or mark
tasks complete from an absence of recent activity.
