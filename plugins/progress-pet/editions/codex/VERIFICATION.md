# Codex edition verification — 2026-11-09

Source skill version: 0.2.0. Native Mac runtime, separate from the Electron prototype.

Passed on this Mac:

- Skill-creator validation and all packaged relative documentation links.
- Eight new tests: local service without LAN discovery/certificate/socket,
  persistent Pause, independent extracted imports, complete source allowlist,
  bridge edition routing/pairing rejection, real extracted MCP handshake/tool list,
  text-only Agensi export, deterministic archives
  and rejection/exclusion of unsafe/unlisted sources.
- Existing 51 Android portal checks, 20 desktop voice checks, 16 microphone-policy
  checks, 17 paired-wake checks and 49 conversation/settings checks against the
  isolated staged source. The working tree including the preserved pending voice
  edits also passes its 19 paired-wake cases.
- Full native helper build from the extracted source skill outside the repository;
  launch configuration explicitly selects Codex and never replaces a running app.
- Native helper ad-hoc signature verification and all 21 native self-tests
  (bridge decoding, shortcut, placement, answer delivery and announcement timing).
- Calendar edition build entry point reaches the existing Android build options.

The Codex source ZIP includes 40 source/text files; the optional plugin wrapper
adds its two configuration files. The Agensi candidate contains exactly five
text files from the canonical skill. Each build emits a hash/member manifest.
Generated ZIPs, helpers, temporary projects and state are outside version control.

These checks do not demonstrate a fresh customer's microphone permissions,
speech-model setup, real bilingual recognition, AI-provider latency, complete
host compatibility or Agensi eligibility. The existing live dog and calendar
were not restarted or migrated. Local fresh-install voice state starts paused
and has separate model configuration. DIST-10 records the remaining customer trial.

Commands from the repository root:

```sh
python3 -m unittest discover -s plugins/progress-pet/editions/codex/tests -p 'test_*.py' -v
python3 plugins/progress-pet/tests/check_android_portal.py
python3 plugins/progress-pet/tests/check_desktop_voice.py
python3 plugins/progress-pet/tests/check_microphone_policy.py
python3 plugins/progress-pet/tests/check_wake_portal.py
python3 plugins/progress-pet/tests/check_conversation_controls.py
```

To repeat the source-build check, export/extract the local skill into a temporary
folder, run its `scripts/motchi.py prepare --project /temporary/project`, and run
the returned helper executable with `--self-test`. This does not start recording.
