# Preserved Codex-only Agensi target

Superseded for current review by [Motchi Agent Companion](../agents/README.md).

The user has narrowed the marketplace product to the native Codex companion.
The smart-calendar Android app and the experimental cross-agent Electron app
are excluded. The earlier `../skill/motchi-project-companion/` source is retained
for history; it is not the current submission target.

The canonical [Codex skill](../../../editions/codex/skills/motchi-codex/SKILL.md)
is source version 0.2.0. Generate its five-file text-only review ZIP with:

```sh
python3 plugins/progress-pet/editions/codex/package.py --format agensi --output work/motchi-codex-agensi-0.2.0.zip
```

The upload contains exactly one SKILL.md, three text references and a license.
It carries no scripts, executable helpers, models, plugin manifests or MCP setup.
The complete local Codex source/plugin ZIPs are separate creator-side artifacts
and must not be uploaded as this Agensi listing.

## Proposed listing

Name: Motchi for Codex. Summary: Discuss your Codex projects with Motchi, maintain
evidence-backed unfinished checklists, and review additional work through your
configured animated dog companion.

Needs access to: native Mac Motchi runtime; locally installed Codex CLI and the
customer's AI connection; approved project folders/available local history;
optional local bilingual speech models and microphone permission. The optional
native MCP tools answer ordinary clarifications; they are not universal approval
or agent-control tools. This listing includes no AI credits, calendar APK,
Windows support or automatic export of paid files to disk.

The dog, unified bubble, voice, progress and Settings are essential features of
the companion used with this workflow. They require running local code. Do not
describe text loading alone as installing or starting them. Do not advertise
perfect voice accuracy, speaker identification or full-duplex speech.

## Required eligibility clarification

Agensi's [current rule](https://www.agensi.io/docs/what-you-can-sell) says:
"Anything that must be installed on the buyer's machine, such as Claude Code
plugins, hooks, slash commands or MCP server settings, can't be sold yet."
It separately allows skills teaching use of external MCP servers with disclosed
dependencies. Calling an installed runtime a script does not establish an exception.

Prepared seller question, **not sent**:

> Can a paid Codex-specific skill use a separately available local Motchi runtime
> for its animated dog and optional microphone conversation, while only protected
> instructions are delivered through Agensi? The skill does not install a plugin,
> save paid files, change MCP settings, add hooks or distribute binaries through
> Agensi. The local runtime is an explicitly disclosed prerequisite. Is this
> permitted under your external-MCP dependency rule and installed-plugin exclusion?

No custom Agensi host is required for this narrower proposal: Codex is the
authorized instruction consumer. It must not forward paid text or credentials
into Motchi's separate answer-provider runs. Those runs use the runtime's own
instructions and project data.

Packaging validation is not publication approval. Required-runtime eligibility,
actual buyer setup, rights/demo/pricing and Agensi review remain open. There is
no outside checkout, unlock code or separate refund policy. Upload a new reviewed
text ZIP through Creator Studio for updates; a GitHub push does not update Agensi.
Local runtime updates and calendar APK updates are separate releases.
