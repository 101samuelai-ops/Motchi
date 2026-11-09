# Motchi for Codex

Canonical skill: [SKILL.md](skills/motchi-codex/SKILL.md). This source skill opens
the native animated dog, conversation, microphone controls and project features
alongside Codex. It does not open the calendar dashboard or require an APK.

The skill launches supporting code. On first use that code builds a native Mac
helper from Swift and Python; customers need the documented local prerequisites.
It is not a custom widget installed into Codex's built-in conversation UI.
The full Electron application is not required.

From the repository root:

```sh
python3 plugins/progress-pet/editions/codex/skills/motchi-codex/scripts/motchi.py doctor
python3 plugins/progress-pet/editions/codex/package.py --format skill --output work/motchi-codex-skill-0.2.0.zip
python3 plugins/progress-pet/editions/codex/package.py --format plugin --output work/motchi-codex-plugin-0.2.0.zip
```

The source-skill ZIP contains one self-contained `motchi-codex/` folder, including
an allowlisted source runtime. For creator/local testing, extract it into
`~/.agents/skills/` and invoke `$motchi-codex` in Codex. The repository authoring
folder can also be symlinked there; its launcher resolves the original shared
runtime. Neither procedure applies to exporting Agensi-protected instructions.

The optional plugin ZIP wraps the same skill and registers the existing native
stdio question tools. It includes no automatic hooks or approval trust. A
standalone skill install does not register MCP automatically. Register that plugin
through a supported private Codex marketplace if those tools are wanted.

Use `open --project /actual/project` to build and launch, `show` to reopen a running
dog, and `prepare` to build without starting it. The launcher reuses a live dog
without altering its microphone or replacing active work. First opt-in and local
models belong to this edition's support folder. See [setup](skills/motchi-codex/references/setup.md).

The existing launcher's default combined mode is preserved. To switch an existing
live installation to the separated Codex mode, finish controlled work, quit its
dog, then use this skill's launcher. No calendar pairing/preferences are deleted.

Agensi gets a different, **text-only** export from the same canonical instructions:

```sh
python3 plugins/progress-pet/editions/codex/package.py --format agensi --output work/motchi-codex-agensi-0.2.0.zip
```

It excludes scripts, native helper sources, app bundles, MCP settings, models and
Android files. Required-runtime eligibility is unresolved. See
[current seller notes](../../marketplace/agensi/codex/README.md) before submission.

Official format references: [Codex skills](https://developers.openai.com/codex/skills/)
and [plugins](https://developers.openai.com/codex/plugins/).
