# Project memory and reliable question replies

Implemented 2026-11-10 for the native Mac companion. The historical workspace checklist is retained; the repository roadmap is now 47/79 complete (32 open).

## Questions beside Motchi

Each ordinary question has its own choices, Type a reply and Answer by voice. Choice clicks retain exact question/chat identities even when several questions are pending. Voice capture binds the question before recording; English/Chinese option labels and ordinals can answer it directly. Other wording is an editable draft requiring Send reply. Expired, cancelled, answered, changed and wrong-project targets cannot accept a late voice answer. Short yes/second/第二个 replies can finish after the normal pause when an ordinary question is explicitly targeted. Permission controls are separate.

Motchi MCP ask_user/wait_for_reply, owned Codex requestUserInput and supported shared-agent questions have real reply routes. Built-in Codex request_user_input(_async) observations retain their choices but require the original Codex control: there is no verified public external response route. Skill instructions direct new ordinary questions through Motchi. This update does not fabricate native tool responses or replace an already asked question.

## Project memory

The existing per-project Store persists goal, audience, current milestone, priorities, constraints and definition of done. Ideas and accepted/rejected/deferred/superseded/open decisions are separate from task commitments. Exact visible source quotes and chat/message IDs are validated before automatic updates. Only user evidence establishes agreed project facts/decisions; assistant proposals can be uncommitted ideas. A current decision retains its identity and history, and old evidence cannot resurrect a superseded approach.

Settings → Projects provides scoped review, edit and forget. Explicit corrections win over inference; forgetting erases remembered values/quotes and retains a tombstone against historical replay. Source conversations remain intact. Bilingual explicit commands include show project memory, remember goal: …, update constraints: …, forget goal, 查看项目记忆, 记住目标：… and 忘记目标. Ambiguous project scope requires a choice. Discussion receives bounded current memory and can cite its stored records; omitted memory/history is not claimed inspected.

A one-time schema migration requeues retained history in bounded batches. It preserves existing task IDs, sources and user corrections, then resumes incremental checkpoints. Existing sources unavailable to Motchi remain unavailable. Catch-up is asynchronous and visible; installation does not mean every historical message has already been reclassified.

## Checklist lifecycle

Explicit deferral/resumption changes active scope. Expanded acceptance keeps the task ID and reopens it. Replacement retains the old task as superseded and links its new unchecked outcome. Verified regressions can reopen completed work. Completion older than scope changes cannot check off newly expanded work; deferral cannot silently unblock a dependent task.

Deferred and superseded items remain in history outside active counts and default unfinished lists. Current-request progress still uses the exact AI plan; named milestone membership and separate implementation/verification/acceptance stages remain open. Replacements undo atomically only while both affected records are unchanged. Undo and manual corrections resist historical replay. Native/shared-agent imports preserve inactive status; these changes do not add generic MCP lifecycle or memory mutation tools.

## Verification

- 34 isolated project-memory/lifecycle checks cover scope, source evidence, decisions, corrections, forgetting, revision conflicts, migration, counts, dependencies and Undo.
- 31 question checks include an actual waiting MCP call receiving a recognized Chinese choice, plus expiry, duplicate, project and observer boundaries. Short bilingual replies are exercised in the 64-case conversation suite.
- 23 affected Python regression suites pass: history/checklists, progress/reports, discussion, actual Codex JSON-RPC/HTTPS controls, microphone ownership, cancellation, continuous conversation and caller focus.
- Native question-card and project-memory UI tests exercise real DOM controls, multiple question IDs, spoken drafts, stale memory edits and exact-project saves. Existing progress and Settings/draft UI checks pass.
- The native Swift helper builds and its self-tests pass. Four updated skills validate. Shared-agent/Codex source-export and official SDK checks pass (18 + 8); portable engine checks retain imported inactive task behavior.
- Three synthetic live-provider samples match 18/18 expected actions, with zero missed actions, false additions, unsupported completions, invalid evidence or duplicate actions in those samples. Times: 14.63 s memory/lifecycle, 15.71 s mixed-history, 13.00 s same/different. Fixtures and evaluator are committed; local result files contain synthetic data only. This small sample is not a production accuracy rate. Checklist views also expose bounded correction/Undo counts, labelled as counts rather than accuracy.

The previously pending spoken-summary correction is included and regression-tested: speech retains the concise assessment, next step and caveat; oversized output falls back explicitly instead of being truncated.

## Rollout boundary

The exact runtime assets and rebuilt native helper are installed and signed. After restart, microphone capture was enabled/running with pcmReady and 23–63 ms observed audio age; ten project groups, including the test question’s project, exposed memory views with no catalog issue. The user answered “Voice reply worked” to a real Motchi MCP question, and wait_for_reply returned that exact human answer to this Codex run. This verifies the live reply route and user-reported voice success; it does not replace broad acoustic accuracy tests. Calendar installation and Agensi publication remain separate. Real acoustic recognition and two-person filtering still require their existing field acceptance checks.
