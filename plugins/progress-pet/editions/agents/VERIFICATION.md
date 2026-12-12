# Shared native-agent verification — 2026-11-09

Source 0.3.0, protocol 2. The existing native Mac dog is the UI, not the portable
Electron prototype. Tests use isolated temporary folders/state and do not send
instructions to real projects, enable microphones or restart the installed app.

Verified:

- Eighteen new Python/official SDK/package cases cover fixed agent identity,
  per-connection folder and symlink isolation, event idempotency, exact source
  evidence, protected corrections/Undo, no-change review coverage, read-only
  legacy imports, persistent comments/messages, exact questions and expiry,
  editable confirmed additions, concurrent one-time pickup, uncertain receipts,
  ended runs, native routing, snapshot-only heartbeat isolation, six-file paid export and extracted runtime imports.
- Real official MCP client initializes, lists all 21 tools, rejects invalid
  arguments, registers an unknown-named host and receives an exact clarification
  answer. It does not approve a native permission.
- Native HTML/JS with the real shared-store backend renders an agent answer and
  50% recorded plan before prose; retains a draft edit across snapshots; confirms
  exactly once; displays uncertainty without replay; retains seven Settings
  sections. Screenshot inspected. No duplicated answer after repeated snapshots.
- Existing 21 portable engine/MCP tests and eight Codex-edition tests pass.
- Working-tree native regressions: 51 Android portal, 20 desktop voice, 16
  microphone-policy, 19 paired-wake, 49 conversation/settings, 31 progress-scope
  and 78 project-discussion checks pass. Existing conversation/progress UI fixtures
  pass. Pending unrelated spoken-reply changes remain outside this release scope;
  the final staged source is checked separately before commit.
- Skill-creator validation passes. The paid tool table covers all 21 real tool
  names, references resolve within the six-file package, and repeated exports
  are deterministic. Runtime/dependencies/hooks/configuration/state are excluded
  from the paid export.

The isolated staged source, excluding the nine pre-existing pending files, also
passes all 18 new tests, 21 portable-engine tests and eight Codex-edition tests.
The portable voice tests require the staged native scripts on PYTHONPATH (or the
normal prepared legacy dependency copy); the first attempt lacked those modules,
and the run with the declared source dependency passes. Native regressions on
that staged source pass 51 portal, 20 desktop voice, 16 microphone-policy, 17
paired-wake, 49 conversation/settings, 31 progress-scope and 67 discussion checks.
All three native UI fixtures pass against that same snapshot.

The 47-file source ZIP was extracted outside the repository. Its launcher builds
the native helper with Codex local-only configuration, passes strict ad-hoc
signature verification and all 21 native self-tests. The extracted launcher also
passes a real official SDK initialization/21-tool listing/project registration/
display-queue exchange. No installed app or calendar was restarted or migrated.
The six-file Agensi ZIP is 11,662 bytes; manifest checksums bind both artifacts to
their exact source members. No generated artifacts are committed.

Protocol tests and UI fixtures do not establish fresh-customer voice accuracy, provider latency, production signing,
Windows native UI parity, Claude Code/Cursor acceptance or marketplace eligibility.

## Repeat

Use a Python environment containing `mcp==1.26.0` and PyYAML for skill validation.
For the existing portable test suite, prepare its legacy dependencies or set
PYTHONPATH to `plugins/progress-pet/skills/completion-pet/scripts`.
From the repository root:

```sh
python -m unittest discover -s plugins/progress-pet/editions/agents/tests -p 'test_*.py' -v
NODE_PATH="/path/to/prepared/node_modules/.pnpm/node_modules" node plugins/progress-pet/editions/agents/tests/ui.cjs
python plugins/progress-pet/editions/agents/package.py --format agensi --output work/motchi-agent-agensi-0.3.0.zip
python plugins/progress-pet/editions/agents/package.py --format source --output work/motchi-agent-source-0.3.0.zip
```

Extract the source into a temporary folder, run its `scripts/motchi.py prepare
--project /temporary/project`, then `codesign --verify --deep --strict` and the
returned helper executable's `--self-test`. This does not launch microphone capture.
