# Motchi creator handoff — 2026-11-15

**Status: prepared for review, not ready to accept customer payments.** Product
source/HUD release: 0.20.0. Agensi skill: 0.4.0, protocol 2. The complete native Mac
product includes Motchi and Motchi HUD; the calendar is separate. All private
runtime state, customer credentials, speech weights and compiled apps stay outside
the paid text ZIP and Git source.

## Current Agensi requirements

Reviewed the official pages on 2026-11-15:
[eligibility](https://www.agensi.io/docs/what-you-can-sell),
[packaging](https://www.agensi.io/docs/packaging),
[submission](https://www.agensi.io/docs/submit-on-the-website),
[review](https://www.agensi.io/docs/review-and-approval),
[protection](https://www.agensi.io/docs/protect-your-work),
[updates](https://www.agensi.io/docs/updates).

- Agensi sells skills/skill packs via MCP, **not installed plugins**. Its explicit
  exclusion includes plugins, hooks and MCP settings that must be installed locally.
  It allows skills for external MCP servers with dependencies disclosed. The specific
  required-native-runtime arrangement in [the prepared seller question](README.md)
  has not been approved. Do not market the desktop app as an Agensi-delivered skill.
- Website ZIP: at most 50 MB/1,000 files; agent upload: 5 MB/100 text files; at most
  50 skills. Our candidate has exactly six UTF-8 files and one SKILL.md. It contains
  no executable, dependency bundle, installation script, plugin manifest or MCP config.
- Frontmatter must have name; include description for selection. Only text reaches
  the buyer's agent. Paid loads are protected by Agensi's license; outputs may enter
  Motchi, protected instructions and Agensi credentials may not.
- Listing: unique name up to 60 characters, summary up to 300, Markdown description,
  compatibility/dependencies, actual demonstration, limitations/FAQ, up to 3 categories.
  Square logo: recommended 512×512 and under 5 MB. Up to 6 screenshots, each under
  10 MB. Label test fixtures accurately; they are not live customer proof.
- Paid price minimum $1; subscriptions minimum $5/month; connect creator payouts.
  Creator identity, price and payout details must be supplied by the owner.
- No outside checkouts/paid upsells/unlock codes or custom refund terms. Agensi's
  guarantee applies. New listings receive a security scan, AI review and human review.

## Copy-ready draft listing

**Name:** Motchi Agent Companion (check uniqueness in Creator Studio).

**Summary:** Keep project progress, supported agent questions and your next steps in
one friendly desktop conversation. Motchi's workflow skill connects your compatible
agent to a separately prepared local Mac companion and Motchi HUD.

**Description:**

Motchi brings an animated companion and an agent overview together on your Mac.
This skill teaches a compatible MCP agent to maintain evidence-backed checklists,
explain project progress and ask ordinary clarifying questions beside Motchi.
Supported native questions and completed replies retain their original agent and
project. Routine completion/monitoring can use quiet attributed notices.

Connect each agent in Motchi HUD using its supported official account login, API
credentials or existing local provider configuration. Review reported limits and
recent client activity, then assign roles. Accounts can report free or paid plans;
Motchi does not create an entitlement or invent a remaining quota when it is absent.
API credits are separate. Account sign-in does not import website chat histories.

Type or use optional local speech in the same conversation. Speech setup requires
local models and microphone opt-in; recognition and response timing depend on the
Mac, environment and answer provider. Voice accuracy and smoothness are not guaranteed.
The account used for the independent Motchi answer provider is separate from each
agent's existing work. Your own eligible accounts/API services supply model access;
this purchase includes no AI credits.

**Needs access to / compatibility:** separately prepared native Motchi + Motchi HUD
on Apple Silicon macOS; Python/Codex and supported local agent clients; protocol-2
stdio MCP host; user-selected project folders. Optional local speech model setup and
microphone permission. No ready-to-install public signed runtime exists yet, so this
is a draft prerequisite description, not a customer installation promise. No Windows,
Linux or Android companion parity is included. Calendar is a separate product.

**Limitations:** local client history only; bounded recent native discussion context;
provider-specific quota support; no universal OAuth/approval/message adapter. Native
paper-plane delivery currently supports Codex, Claude Code, Antigravity and existing
DeepSeek Harness sessions. Other providers may offer account/usage/monitoring only.
Uncertain sends remain visible and are never automatically replayed. Roles do not grant
permissions. Original native approval owners remain in control.

**Suggested categories:** Productivity; Agents & Orchestration; Project Management.
**Tags:** project-progress, agent-coordination, macos, local-voice, checklists.
**Use cases:** review unfinished project work; answer a supported agent question;
check reported allowance; assign agent responsibilities.

**FAQ:**

- Does this include AI subscriptions? No. Bring a supported account/API/local setup.
- Does every free plan work? No. Provider/client eligibility varies and can change.
- Does it read all my web chats? No. It uses supported local client history and
  explicitly supplied MCP context.
- Can I answer all approvals? No. Only supported live routes; other requests stay
  with the original owner.
- Does Agensi install the Mac apps? No. Agensi delivers protected text to the agent.
  The required runtime arrangement needs eligibility confirmation before launch.
- Do updates cost extra? Agensi delivers the newest approved skill to existing owners.
  Native updates are a separate paired app release. No extra unlock purchase is added.

**Changelog for skill 0.4.0:** Updated the workflow for shared Motchi/HUD settings,
connection-first setup, truthful free/paid/API quotas, local-client history, passive
notices and current message-route limits. Keeps original approval owners, uncertain
receipts and the local microphone preference. Native runtime release 0.20.0 is separate.

## Assets and evidence

The creator review folder contains a six-file upload ZIP and its manifest, a separate
source archive, an original-art square logo, sanitized interface fixtures, the bug
report, this listing draft and update instructions. Do not upload the enclosing
creator/source archive to Agensi. Do not present the fixture screenshots as real
account balances or claim they satisfy fresh-customer acceptance. Record a real
clean-customer demo before publishing the advertised end-to-end native experience.

## Remaining release gates

1. Agensi's decision on the disclosed native prerequisite (seller question prepared,
   not sent); creator name/price/payouts and rights sign-off.
2. Portable first-run runtime/dependencies, stable production app identity, Apple
   Developer ID signing, hardened runtime, notarization/stapling and official downloads.
   No valid production signing identity is available on the development Mac.
3. Clean-Mac install + paired upgrade/rollback; real sign-in/quota and ordinary question
   delivery for each advertised host; human bilingual wake/turn-taking/voice acceptance.
4. Actual Agensi protected load/reference delivery and the final real request/result
   demo. No submission, seller message, purchase or publication has occurred.

Use [the paired native release guide](../../../release/README.md) for source, app
and skill update procedures. GitHub stays private unless its owner changes visibility.
