> Superseded product naming (19 November 2026): the new agent-only Companion is
> `motchi-companion/`; the multi-agent desktop product is `motchi-hub/`.
> This older native-dependent edition is preserved for compatibility. Use the
> root README for current packaging and sale status.

# Motchi agent companion

Current shared skill: [motchi-agent-companion/SKILL.md](skills/motchi-agent-companion/SKILL.md),
source **0.5.0**, MCP protocol **2**. This extends the existing native Mac Codex
companion to compatible local MCP agents. The current launch scope is desktop;
phone work is paused and excluded. The calendar stays separate; the older
Codex-only package and Electron prototype remain available in their own folders.

The skill covers the current dog/conversation workflow, evidence-backed plans and
checklists, source-aware project/general discussion, comments, ordinary questions,
editable confirmed work and Settings. See the complete [feature inventory](skills/motchi-agent-companion/references/features.md)
and [compatibility boundary](skills/motchi-agent-companion/references/connection.md).

The native Mac dog consumes the same transactional project state as 21 standard
MCP tools. Agent answers can appear in its existing bubble. Confirmed additions
are picked up by the exact active agent/chat/run; acceptance is distinct from
completion. The native Codex permission/control routes are retained, not exposed
as universal approve/deny tools. Generic agents supply their visible history and
perform review at work boundaries; connecting MCP alone does not inspect every chat.

**Current limits:** the native UI/voice remains macOS-only. Independent native
voice answers still need the customer's configured Codex answer connection.
Another host can supply its own text answer through MCP. Claude Code/Cursor and
other host end-to-end acceptance are not inferred from standard-protocol tests.
Windows/Linux MCP portability is not native desktop parity.

## Source and exports

[Setup](SETUP.md) documents the local creator/runtime setup. Do not distribute the
private repository to buyers. Signed official downloads remain a release gate.

```sh
python3 plugins/progress-pet/editions/agents/package.py --format source --output work/motchi-agent-source-0.5.0.zip
python3 plugins/progress-pet/editions/agents/package.py --format agensi --output work/motchi-agent-agensi-0.5.0.zip
```

The source ZIP includes allowlisted native source, the three phone PNG icons and local launchers. The Agensi
ZIP contains only six text files: one skill, four references and its license.
The packager excludes code, runtime, models, MCP settings, hooks and private state
from the paid export; each artifact has a hash manifest. [Seller notes](../../marketplace/agensi/agents/README.md)
explain the unresolved required-runtime eligibility. A source commit is not an
Agensi upload or approval. [Verification](VERIFICATION.md) records actual checks.

Choose a new output name for every export; existing archives and manifest sidecars
are preserved. Both manifests explicitly say `customerInstaller: false`. The source
export has no Agensi upload-size promise and is not the complete HUD/customer app.
The text-only upload still enforces the smaller 100-file/5-MB boundary.

Edit the canonical skill here, bump its source version and exporter, validate,
then export a reviewed Agensi ZIP. Companion code updates travel separately and
must keep protocol compatibility. Customer state stays outside source; no migration
or restart of the existing calendar-connected app occurs during packaging.
