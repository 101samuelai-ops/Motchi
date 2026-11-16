# Current Agensi review target: Motchi Agent Companion

The [2026-11-16 creator review](CREATOR-REVIEW-2026-11-16.md) supersedes this older
offer's distribution assumptions: one Motchi/HUD experience and encrypted phone
access locally and remotely without Tailscale are required. It contains the updated
unsent eligibility question, listing draft, official pricing and remaining gates.
Neither the installed development apps nor the creator ZIP is a customer installer.

Canonical skill: [motchi-agent-companion 0.4.0](../../../editions/agents/skills/motchi-agent-companion/SKILL.md).
Protocol: 2. This supersedes the Codex-only submission target while retaining the
existing native Mac dog. The calendar and Electron prototype are excluded.

## Proposed listing

**Name:** Motchi Agent Companion (availability must be checked in Creator Studio).

**Summary:** Discuss your projects beside Motchi, see evidence-backed progress and
unfinished priorities, and review additional work before sending it to a connected
AI agent.

**Needs access to:** separately available native macOS Motchi runtime with shared
MCP protocol 2; a compatible local stdio MCP host; explicitly selected project
folders and visible history; local speech models and optional microphone permission
for wake-name voice; the customer's configured Codex AI connection for independent
native voice answers. Agent-generated MCP text answers use that host's own model.
No AI credits, calendar APK, universal native approvals or Windows native companion
are included in this edition. See the canonical feature matrix before making claims.

The animated dog and voice are essential to the intended product. Paid text alone
cannot create them. No false promise of perfect recognition, speaker identity,
full-duplex speech or acceptance in every host. Price, screenshots, rights and
customer setup must be finalized after eligibility and host demonstrations.

## Build the review upload

```sh
python3 plugins/progress-pet/editions/agents/package.py --format agensi --output work/motchi-agent-agensi-0.4.0.zip
```

Exactly six UTF-8 text files, one SKILL.md. No scripts/runtime, executable helpers,
models, dependencies, plugin manifests, MCP configuration, private state or tokens.
The source/runtime export is separate and must not be uploaded as this paid ZIP.
File layout/size compliance is not an eligibility decision.

## Required seller clarification — prepared, not sent

Agensi's [published rule](https://www.agensi.io/docs/what-you-can-sell) says:

> Anything that must be installed on the buyer's machine, such as Claude Code plugins, hooks, slash commands or MCP server settings, can't be sold yet.

It separately permits skills teaching use of external MCP servers with disclosed
dependencies. We need a decision on this specific required-runtime arrangement:

> May a paid Agensi workflow use a separately available local Motchi companion
> for its essential animated dog, optional voice and MCP project state? Only six
> protected instruction/reference text files are supplied through Agensi. The
> buyer's authorized MCP agent consumes the skill; the companion receives project
> data and answer outputs, not paid instructions or Agensi credentials. The skill
> does not install plugins/hooks, write MCP settings, export paid files, distribute
> binaries through Agensi or require an outside checkout/unlock code. The native
> runtime is an explicitly disclosed prerequisite. Is that permitted under the
> external-MCP rule and installed-plugin exclusion?

No custom Agensi authenticated host is required by this edition. Do not forward
paid instructions to Motchi's independent answer-provider processes. No seller
message, purchase, upload or publication has occurred. If eligibility is rejected,
keep the existing app/source and revisit distribution; do not disguise installed
software as a text skill.

## Release and updates

Current gating items: required-runtime eligibility; actual Agensi loading and
reference delivery; fresh-customer microphone/provider setup; advertised host
workflows; official signed downloads; rights, media and pricing. The current
standard-client/native-fixture checks do not complete those gates.

GitHub remains private creator source. After edits, bump the canonical source
version, run checks and export a fresh ZIP. Upload/review it in Agensi Creator
Studio; buyers receive the latest approved skill on their next authorized load.
GitHub pushes do not update Agensi automatically. Companion/runtime fixes require
a separate compatible software release; calendar APK updates stay independent.
No extra checkout, unlock code or refund restrictions are added.

Official rules checked 2026-11-15:
[eligibility](https://www.agensi.io/docs/what-you-can-sell),
[packaging](https://www.agensi.io/docs/packaging),
[protected work](https://www.agensi.io/docs/protect-your-work),
[connections](https://www.agensi.io/docs/mcp-server),
[updates](https://www.agensi.io/docs/updates).

The complete current creator handoff is [RELEASE-0.20.0.md](RELEASE-0.20.0.md).
