# Motchi HUD and conversation companion

**0.22.0 update:** the shared text workbench adds independent enquiries, editable
instructions and cooperative MCP paper planes. Windows has a native installer
preview; its actual installation checks are documented in the
[platform guide](../distribution/PLATFORMS.md). Local voice remains Mac-only.
The dated descriptions below record earlier Mac milestones.

The existing native island and the pinned Agent HUD host are both available.
The full source host was built and locally installed on 2026-11-12; live visual,
voice and broader-agent qualification remain open. See [native host verification](NATIVE_HOST.md).

## Plugin entry point and current conversation

This HUD is part of the [Motchi plugin](../README.md). Its shared
[SKILL.md](../SKILL.md) covers the companion and HUD together. The calendar is a
separate [product folder](../../../smart-digital-calendar/README.md).

The latest shared conversation retains visible chat history, imports supported
agent questions, preserves uncertain answers and offers exact-chat follow-ups.
Roles route explicit tasks through the original HUD message owner. Passive notices
identify the agent/project without expanding chat. The detailed dated checks below
record earlier milestones; the canonical memory/roadmap track later changes.

## Included

Settings → Agents provides official client sign-in, Link account and refresh,
reported account limits and incoming-chat status. Copilot uses GitHub CLI sign-in
for its existing quota reader; quota-only website logins keep their own controls.
The interface distinguishes fresh/stale limits, missing clients and unsupported
question connections. See [account setup and current limits](../../../docs/ACCOUNT_CONNECTIONS.md).
Outgoing paper-plane adapters for additional agents remain a separate phase.

- A freely movable 128 × 64 native island for one agent, remembered position and docking edge,
  display bounds recovery, menu/Settings Hide and Show, and a resting character.
  Release the icon area within 26 points of an edge to snap: left/right becomes
  64 × 128, top/bottom remains horizontal. Each additional visible agent adds 24 points. Drag away to float again. The dog and
  icons remain upright; conversations open inward, and a low floating island
  opens its conversation above. The usable screen area leaves room for the Dock
  and menu bar. General settings can reset the position and docking orientation.
- The island uses Agent HUD's provider marks without visible names or status words.
  Codex chats and explicitly registered MCP agent identities supply the badges;
  project titles never imply an agent. The selected agent leads, with up to three
  visible icons. Hover for all names and tracked-chat counts.
  Unknown agents use a generic mark. Empty project folders do not invent an agent icon.
  A displayed mark does not add discovery, control or approval capabilities.
- One attached conversation, with a bounded adaptive height. Wake opens it once;
  repeated wake calls update the conversation. Goodbye collapses it to the island.
- Existing character choices, listening meter/captions, processing speech,
  bilingual follow-ups, tones/speed, Reduce Motion, and persistent microphone Pause.
- Contextual progress before the explanation; ordinary chat has no permanent
  progress meter. Current request plans and overall checklists retain their
  separate evidence rules. Unfinished checklist ordering is preserved.
- Exact Codex question choices and natural voice replies in the same bubble and
  composer as discussion. The current exchange replaces visible history; incoming
  questions replace older chat. Multiple requests have an explicit question picker. Existing reviewed work drafts and supported approvals are reused.
- A separate persistent Codex discussion connection with `motchi_project_context`
  and `motchi_find_evidence` dynamic read tools. The normal external-agent MCP
  interface stays unchanged. Discussion cannot confirm or execute its own drafts.
- Direct English/Chinese goodbye variants, plus model interpretation for other
  conversational endings. Quotes, task completion and implementation requests
  cannot use that semantic dismissal route.

After the user's first trial reported failed dismissal, the live service showed
fresh microphone input but caller rejection. A bounded **local closing-command
fallback** now checks clear whole-utterance goodbyes after a stable pause, even if
speaker matching is uncertain/rejected. This only closes the local conversation;
other rejected words remain undisplayed and cannot reach discussion or actions.
It does not run for cloud recognition, agent-question replies, stale captures,
playback or processing. During processing, call Motchi's name to interrupt first.
Caller matching is not identity authentication. Human retest confirms dismissal works; response speed still needs improvement.

## Run and configuration

```sh
python3 plugins/progress-pet/skills/completion-pet/scripts/completion_pet.py \
  --project /absolute/project --prepare-app --hud
```

Open the returned app. Reuse one existing hub; do not start competing microphone
owners or replace an app with live owned work/approval requests. The installed
update preserves app identity, pairing, microphone helper and saved settings.
Rollback uses the saved prior app, or prepare the existing presentation without
`--hud`. Microphone Pause is independent of hiding the island.

Answers inherit the user's configured Codex model, provider and authentication.
Codex-supported API-key providers are configured there, rather than copying keys
into the island. A generic key from an arbitrary service is not a universal API.
MCP provides data and actions, not the answer model itself.

The persistent discussion has at most six retained scoped threads, renews each
after twelve turns, limits dynamic reads to six per turn, and interrupts failed
or cancelled turns without automatic replay. Its sessions are ephemeral and
unsubscribed on eviction. External plugins/apps, shell execution and browser
tools are disabled for this discussion. Fresh scoped public context wins over
old answers. Progress/action metadata still passes existing evidence validation.
Ordinary prompts now carry a small project index rather than every retrieved transcript.
Detailed history and memory remain available through the scoped reads before
project-specific claims. The fixture initial payload shrinks by over 90%; this
is a payload check, not a measured end-to-end latency improvement. Partial
structured JSON is not presented as a verified streamed answer.

## Work and approvals — 2026-11-12

The conversation has a **Run task** shortcut beside its composer. It opens the
existing editable work review for the selected chat, with confirmation before
delivery. Tracked Codex chats use the existing new connected chat route; MCP
agents keep their own draft/pickup route. An existing task receipt opens without
resending uncertain work. Pending questions or approvals block new work.

**Review approval** brings the selected chat's request into view. Requests with
a live supported reply owner retain their actual Allow once/Deny controls and
exact request identity. Observer-only native requests retain **Review in Codex**.
Permission details wrap within the bubble; ordinary conversation text makes no
permission decision. These controls do not change the read-only phone dashboard.

## Unified voice update — 2026-11-12

Caller matching defaults to Relaxed (.30 match / .18 clear mismatch), with the
prior Balanced thresholds selectable. Every bounded speech window still checks
for a different voice; accepted follow-ups never drift the caller reference.
Short uncertain speech is retained. Public recorded same-speaker segments scored
.849, .780 and .322: all pass Relaxed; the last is below Balanced's .50 threshold.
This is fixture evidence, not a real two-person accuracy acceptance.

Ordinary connected questions capture the exact project/question at activation.
Freeform spoken answers preserve the full text; explanations leave the question
open, and ambiguous choices remain editable. Cancellation/replacement cannot
redirect speech to another question. Observer-only Codex questions remain unsent
drafts because they have no supported external response route. The local installed
app-server schema was inspected; live official docs were inaccessible (HTTP 403).
Approvals retain their existing supported explicit controls.

## Verification

- Swift compilation and native self-tests pass, including offscreen recovery
  and negative-coordinate display placement, four-edge docking, detachment,
  inward expansion and floating-island overlap prevention.
- Eleven new controller tests cover scoped tools, follow-up reuse, cancellation,
  bounded sessions, direct/semantic endings, caller-rejected closing commands,
  stale speech, processing, cloud and exact-question boundaries.
- Shipped-controller UI tests pass for resting/open states, no repeated entrance,
  contextual progress, exact question options/voice routing, hide controls,
  layout, light/dark and Settings. Existing question-card regression passes.
- `tests/docking.cjs` checks the shipped interface at the actual horizontal and
  vertical sizes, control hit targets, inward bubble placement, Chinese typing,
  Settings/reset and absence of resting-layout overflow. Docked fixture screenshots
  were visually reviewed. These checks use an isolated headless browser and never
  open the microphone. Set `MOTCHI_HUD_ASSETS` to staged runtime resources; optionally
  use `PLAYWRIGHT_PACKAGE=playwright-core` and `MOTCHI_TEST_BROWSER` for an existing
  test runtime/browser. `tests/ui.cjs` uses the same optional overrides.
- `tests/agents.cjs` checks metadata-only identity, alias grouping, selected and
  attention order, duplicate suppression, unknown/empty states, multiple-agent
  horizontal/vertical layout and decoding of all 30 provider marks. Runtime
  package tests verify the icon module and license/notices travel with the source.
- Existing discussion (78), lifecycle (60), request progress (31), settings/work
  controls (60), caller (55), Mac microphone (27), turn recovery (71), desktop
  voice (20), microphone policy (16) and edition packaging (13) checks pass.
- Two synthetic questions through the real configured Codex provider returned
  correct source quotes via the scoped tool and retained the follow-up. They took
  11.97 s and 10.28 s. These are provider timings, not speech latency guarantees.
- The signed local app runs with one bridge. The native island was captured at
  292 × 72; ten project groups returned without a catalog issue. A real recorded
  progress request returned one project card in 0.25 s, including polling overhead.
  Capture was running with `pcmReady` and 62 ms audio age during diagnosis.
- The user confirms wake opens the island. Their initial goodbye trial failed;
  the local fallback correction passes the above tests and is installed. Human
  dismissal retest now passes: the user confirms it returns to the resting island,
  but reports slow responses. The user also confirms real dragging and requests
  side docking. The signed update is installed; the user confirms docking and
  drag-away detachment both work. The restarted service restored ten projects and
  fresh microphone audio. Real multi-display dragging and perceived latency remain
  open. The follow-up agent-label update is installed and visually captured; all
  56 resources match source. After the user allowed microphone access, capture
  resumed with pcmReady audio at 86 ms age and bilingual wake readiness, without
  a capture/catalog issue. This is permission recovery, not a new voice-latency trial.

Fixtures and screenshots remain in ignored local `work/hud-review/`; they are not
customer data bundled into the product. No calendar APK or marketplace upload
is part of this prototype.

## Native host and remaining qualification

`prepare_upstream.py` stages the exact public source revision with a narrow Motchi
overlay. `build_upstream.py` packages the original runtime, engine, MCP relay,
frontend and notices into a separate Mac app. The existing companion owns voice,
project state and its conversation. A short local presentation lease attaches
that conversation to the primary HUD and restores the original island if the
host stops. No microphone preference or agent hook configuration is changed by
staging or building. The source host retains its own optional quota LAN sharing;
Motchi calendar pairing remains separate.

The original settings, provider discovery, usage/statistics, session views,
messages, hook and customization implementations are included. Account access,
agent controls and extra platforms need their own qualification. Supported
Motchi question routes accept natural voice; observed Codex desktop questions
without a return route remain explicitly unsent drafts. Importing all upstream
history/plans into Motchi's canonical checklist is not complete. Activity reads
are scoped and cannot check tasks off. See the [capability ledger](CAPABILITIES.md).

Reference: [Agent HUD Open](https://github.com/jazzenchen/agent-hud-open), reviewed
at `d14bc43fe117f2f5d4e9143d5ebcf92c62225a66`. The CSS, resting character artwork
and native integration are Motchi code. `hud-agents.js` adapts the upstream artwork
identity/tint map; `hud-agent-artwork.js` embeds the original 30 provider PNGs as
data URLs without changing their bytes. `HUD-THIRD-PARTY-NOTICES.txt` retains
provenance, modifications, hashes, MIT icon notices and the upstream attribution
record; `AgentHUD-LICENSE.txt` carries Apache-2.0. These files are bundled in the
runtime and source export. Provider branding remains its owners' property. The new host includes the pinned upstream discovery, usage and delivery runtime.
Clawd sprites are excluded and are not used.

## Experimental local additions

- [Claude Free observed quota and reset time](claude-free-observer/README.md)
- [Android phone conversation app](android/README.md), separately paired from the existing status dashboard and digital calendar

Both keep the original agent message/approval owners. See the linked guides for activation and verification limits.
