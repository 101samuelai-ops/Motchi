# Motchi

Motchi brings agent questions, answers, project progress and explicit task messages
into one companion. This repository contains two product folders:

| Product | Source | Start here |
| --- | --- | --- |
| **Motchi plugin + Motchi HUD** | [`plugins/progress-pet/`](plugins/progress-pet/) | [Combined SKILL.md](plugins/progress-pet/SKILL.md) · [Plugin setup](plugins/progress-pet/README.md) |
| **Smart Digital Calendar** | [`smart-digital-calendar/`](smart-digital-calendar/) | [Calendar setup](smart-digital-calendar/README.md) |

The plugin source version is **0.19.0**. The calendar keeps its independent APK
version and package identity. GitHub is the source distribution; this update does
not publish a prebuilt app, install an APK or restart a running companion.

```text
Motchi/
├── smart-digital-calendar/
│   ├── README.md
│   ├── edition.json
│   ├── build.py
│   └── android/                  Android application, assets and Gradle build
├── plugins/
│   └── progress-pet/             Motchi's existing plugin ID
│       ├── SKILL.md              Motchi + Motchi HUD shared workflow
│       ├── .codex-plugin/        Codex plugin manifest
│       ├── skills/
│       │   ├── motchi/           Discoverable combined skill entry
│       │   ├── completion-pet/   Native companion and shared Mac engine
│       │   └── progress-pet/     Project checklist workflow
│       ├── hud-companion/        Motchi HUD, Agent HUD overlay and build tools
│       ├── editions/             Codex/agent exports; calendar compatibility entry
│       ├── desktop/              Separate Electron prototype
│       └── tests/
├── docs/                         Product decisions, setup and verification
├── ROADMAP.md                    Acceptance checklist
└── .agents/plugins/              Local plugin marketplace registration
```

## Motchi plugin and HUD

The native Mac companion and HUD share one conversation with agent/chat attribution.
Supported live questions accept answers there; historical uncertain answers retain
their receipts and offer an editable new follow-up. Agent roles guide explicit tasks
through reachable chats. Routine completion/monitoring notices stay compact; their
notification settings are independent. Local voice and wake behavior remain subject
to the documented human acceptance limits.

Start with the plugin's [SKILL.md](plugins/progress-pet/SKILL.md). The HUD source
and pinned upstream build live in [hud-companion](plugins/progress-pet/hud-companion/README.md).
Permission ownership, drafts and uncertain delivery are preserved. An observed
agent or quota does not imply that every client supports control or messaging.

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
Electron prototype are separate; the existing desktop GitHub workflow targets the
prototype. Repository visibility remains private.
