# Motchi · three products

![Motchi inside one agent](motchi-companion/media/companion.svg)
![Motchi Hub conversation — sample data](motchi-hub/media/conversation.png)

| Level | Folder | Purpose | Current status |
| --- | --- | --- | --- |
| **1 · Companion** | [motchi-companion/](motchi-companion/) | Motchi inside one AI chat; questions, tasks and progress | Standalone text skill; Agensi submission candidate |
| **2 · Smart Calendar / App** | [smart-digital-calendar/](smart-digital-calendar/) | Device interface for one agent | Existing Android client; universal device support and strict agent isolation pending; work paused |
| **3 · Hub** | [motchi-hub/](motchi-hub/) | One Motchi connecting several agents | Desktop developer preview; supported routes only |

## Choose and use

**Companion:** load its skill in your agent. Say “Motchi, follow this project.”
No desktop installation. Free/paid use depends on that agent's skill access and allowance.

**Calendar / App:** an existing Android client with a paired Mac service. Android,
iPhone, Mac, Windows and Linux parity is a future target, not an available universal installer.

**Hub:** connect supported clients, assign roles in **Agents**, then ask Motchi.
Questions, progress, task messages and available quotas share one overview.
Your words appear right; Motchi answers left.

## Install and download

| Product | Mac | Windows | Linux | Mobile |
| --- | --- | --- | --- | --- |
| Companion skill | Host-dependent | Host-dependent | Host-dependent | Host-dependent |
| Calendar / App | Paired host | No qualified client | No qualified client | Existing Android calendar; iPhone pending |
| Hub | Apple Silicon developer build | x64 text preview; prior native CI evidence | MCP source only | Paused |

[Hub install](plugins/progress-pet/distribution/INSTALL.md) · [Agent and free-plan checklist](plugins/progress-pet/distribution/AGENT-COMPATIBILITY.md)

```sh
python3 motchi-companion/package.py --output /path/to/new-companion.zip
python3 motchi-hub/package.py --format share --output /path/to/new-hub-folder
```

Exports exclude repository history, calendar code, private state and credentials.
Each recipient supplies their own accounts. No AI credits are included.

## Agensi

Companion is a runtime-free skill candidate. Hub has a separate external-MCP
workflow candidate; **the full installed Hub app is not an Agensi skill download**.
[Companion submission](motchi-companion/MARKETPLACE.md) · [Hub release blockers](motchi-hub/MARKETPLACE.md)

## Development

The three folders are product entry points with separate packaging. Existing shared
native/plugin/Hub implementation remains in `plugins/progress-pet/` for compatible
build paths; it is **not** the new agent-only Companion. Calendar source stays in its
own folder. [Boundaries](docs/PRODUCT_LEVELS.md) · [History audit](docs/CONVERSATION_REVIEW_2026-11-19.md)

Read [AGENTS.md](AGENTS.md), [memory](docs/MEMORY.md), [roadmap](ROADMAP.md) and
[baseline](docs/BASELINE.md) before changes. Motchi Hub incorporates pinned
[Agent HUD](https://github.com/jazzenchen/agent-hud-open); retain its licences.
Technical IDs and existing installed paths remain for compatibility.
