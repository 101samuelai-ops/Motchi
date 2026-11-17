![Motchi resting and ready to answer](plugins/progress-pet/distribution/media/motchi.png)

![Motchi Hub agent roles](plugins/progress-pet/distribution/media/motchi-hub.png)

# Motchi + Motchi Hub

**Your agents keep working. Motchi keeps you in the conversation.**

Motchi is a husky desktop companion for supported agent questions, project progress
and task messages. Motchi Hub brings connected agents, roles, activity and readable
quotas together. The pictures use the real renderer and built HUD with sample data.

[Start here](plugins/progress-pet/distribution/README.md) · [Install](plugins/progress-pet/distribution/INSTALL.md) · [Agents and free plans](plugins/progress-pet/distribution/AGENT-COMPATIBILITY.md) · [Mac / Windows / Linux](plugins/progress-pet/distribution/PLATFORMS.md)

## One place for questions and progress

- Answer supported agent questions beside Motchi, with agent/project attribution.
- Ask what changed, what is unfinished and what needs attention; see recorded plans
  and checklists with evidence rather than treating every finished turn as a project.
- Receive compact completion and monitoring notices with separate notification controls.
- Send reviewed paper-plane messages to supported reachable chats and track receipts.
- Assign roles, route clear explicit tasks through enabled connections, and ask when
  the destination is ambiguous. Use existing desktop Hermes for supported tasks.
- Read provider-reported quotas and resets where available; keep unknown limits visible.
- Start with text; optional local Mac speech needs separate models and microphone consent.

## Which agents work?

| Agent | Current Motchi status | Free-plan boundary |
| --- | --- | --- |
| Codex | Real paper-plane round trip verified; supported questions and tasks | Tested provider was not established as Free |
| Claude Code | Delivery adapter available with eligible Code client/plugin | Claude Free chat does not grant Code access |
| Claude Free | Manual UI-assisted relay tested; no production plane adapter | Free chat worked; numeric quota/reset still unavailable in tested setup |
| Antigravity | Conditional message/start adapter | Baseline access documented; live baseline round trip untested |
| Copilot | Quota and cooperative tool-based round trip verified on educational account | Free CLI/app documented; tested account was educational, not ordinary Free |
| Hermes desktop | Task launch and completed result verified | Model-provider access/billing remains separate |
| Cursor, Qwen and other registry clients | Monitoring/MCP varies; not universal plane support | See the complete per-agent checklist |

The [full checklist](plugins/progress-pet/distribution/AGENT-COMPATIBILITY.md)
covers all 33 pinned registry entries, plus Claude Free and Windsurf. A linked
account, a quota reading and a message destination are separate capabilities.
Motchi supplies no AI credits and makes no blanket Free-to-Free automation claim.

## Platforms and downloads

**0.23.0 developer preview.** Windows now has a native text workbench and frozen
MCP server; the share kit's CI evidence records the exact tested installer. The
paired Mac companion uses a developer source build. Linux has the portable MCP
source, with no qualified GUI. Windows voice and physical-device acceptance remain
open. See the platform guide before choosing a package.

Independent enquiries discuss progress in a separate read-only Codex conversation.
Editable instructions and cooperative mailboxes let supported agents pick up
messages at their own safe work boundaries, with visible paper-plane receipts.

The forwardable folder contains an offline illustrated guide, agent-neutral skill,
MCP runtime/config generator and scoped Motchi/HUD source, plus the Windows installer when included. It excludes the calendar,
repository history, credentials, private state, personal apps and downloaded models.
Recipients use their own accounts. See [installation](plugins/progress-pet/distribution/INSTALL.md).

To reproduce the share ZIP from this source, choose a new output directory:

```sh
python3 plugins/progress-pet/distribution/package.py --output /absolute/new/Motchi-share
```

The script creates the folder and adjacent ZIP with hashes. This is the developer
sharing package, not an Agensi submission or a prebuilt all-OS app. Repository access
is private; the creator can forward the exported folder independently.

## Source organization

| Product | Source | Guide |
| --- | --- | --- |
| Motchi + Motchi Hub | `plugins/progress-pet/` | [Share guide](plugins/progress-pet/distribution/README.md) · [Combined plugin skill](plugins/progress-pet/SKILL.md) |
| Smart Digital Calendar | `smart-digital-calendar/` | [Separate calendar setup](smart-digital-calendar/README.md) |

Motchi builds on pinned [Agent HUD](https://github.com/jazzenchen/agent-hud-open)
source with its own companion and workflow. Upstream's latest features are not
implicitly included; preserve its licences and the bundled third-party notices.

## Smart digital calendar

The Android app has its own [source and build](smart-digital-calendar/README.md).
It connects to the shared Mac service through opt-in authenticated HTTPS. Moving
its source does not change signing keys, package IDs, installed data or pairing.

## Development and verification

Read [AGENTS.md](AGENTS.md), [memory](docs/MEMORY.md), [roadmap](ROADMAP.md) and
[baseline](docs/BASELINE.md) before product changes. See [source organization and
Agent HUD architecture](docs/GITHUB_ORGANIZATION.md) and
[local voice setup and measured limits](docs/LOCAL_CONVERSATION.md).

`.progress-pet.json` mirrors the roadmap's stable task IDs. Completion percentages
count accepted checklist items; they do not measure effort or shipping readiness.
Private runtime state, chat transcripts, credentials, model downloads, built apps
and compiler caches are not source files.

Technical names such as `progress-pet`, `mochi`, `local.mochi.*` and macOS
`Application Support/Mochi` remain for compatibility. The old calendar build and
preview commands delegate to the new folder. Native Mac plugin builds and the
Electron prototype are separate; the `motchi-windows.yml` workflow tests the integrated Windows product;
the older desktop workflow targets the prototype. Repository visibility remains private.
