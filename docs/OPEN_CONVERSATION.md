# Open conversation, task routing and observed usage

Implemented 2026-11-15. The desktop composer starts in **All chats**. Selecting a
chat, or switching to **This chat**, scopes discussion to that destination. A
passive completion notice does not choose a task destination. Named chat questions
retrieve that chat’s available history; project-wide checklists remain labeled as
project evidence. Short follow-ups retain their discussion context.

**New task chat** prepares a separate Codex task without discarding typed text.
“Open a new chat” also has a direct route: Motchi asks for an ambiguous project or
missing first task, then uses the original HUD start-session offer, or its existing
managed Codex connection. A recent exact work draft can supply the first task only
after that explicit new-chat instruction. Durable operation receipts prevent
replaying uncertain starts. General discussion cannot grant permission.

Explicit additions to a selected/named Motchi-owned Codex task use `turn/steer`
with the expected turn ID and the existing checklist reconciliation. Other
reachable paper-plane chats queue the instruction until the current turn is free.
Queue acceptance is not current-turn execution or task completion. Ambiguous
projects/chats still need a choice. Questions and approvals retain their owners.

## Desktop Hermes

Settings → Agents → Hermes separates **Existing desktop setup** from **Account /
Portal**. Desktop setup is the default requested by the user. An explicit Hermes
task uses the installed `hermes chat --in … --query-file …` in Terminal. Its existing
model, tools, credentials and ordinary approval prompts remain in Hermes. The
launcher never adds trust/bypass flags, resumes an unrelated chat, or changes
Motchi’s own text model. Account login and Portal credit readings remain available.

This is a local interactive task launch, not full Hermes paper-plane parity. The
receipt says launched until separate activity is observed; native Hermes questions
and permissions remain in Hermes. Motchi monitors the local history exposed by the
existing HUD reader. It does not inject into an already running Hermes desktop chat.

## Limits and usage

GitHub’s original 0% represented **used**; 200/200 remaining represents **100%
remaining**. The existing General → Quota percentage setting supports both views.
Native credit quantities remain provider readings rather than token conversions.

[Claude’s Free-plan policy](https://support.claude.com/en/articles/8114491-get-started-with-claude#h_9498037714),
checked 2026-11-15, specifies a session-based limit resetting every five hours. The
message allowance varies with demand, and other limits may apply. There is no
published fixed message/token capacity. The [usage explanation](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
also describes effects from conversation length, model, features and effort.

The account page shows that sourced policy and continuously updated **Observed local
usage** from the existing HUD ledger. Parent session totals already include their
children, so visible trees are counted once. Coverage is recent local history;
website-only chats, other devices and billing-account identity may be unavailable.
It does not fabricate a remaining percentage or reset clock from this incomplete
history. Provider quota windows remain authoritative when available. Stale account
readings keep Refresh/sign-out routes; only explicit sign-out requires login again.

Tests use temporary projects and mocked transports. No regression test sends an
actual task, answer or permission decision. Local installation evidence lives in
the continuation workspace; real Hermes launch/model acceptance remains untested.

Both desktop apps and the main plugin cache were updated and verified on
2026-11-15. Installed UI inspection confirms the shared conversation controls,
Hermes desktop selection, the published policy and GitHub's remaining allowance.
Saved work drafts, settings, question/work receipts and the paused microphone
survived the update. Tests cover exact-turn additions and preserve newly typed
text when an earlier draft or uncertain delivery still needs review.
