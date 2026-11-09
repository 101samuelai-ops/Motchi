# Local Codex source skill

The GitHub source skill includes Python, Swift and the embedded conversation UI.
Codex executes its launcher to build a small native helper. The helper creates
the dog window and uses the system microphone after opt-in. It is a separate
local process alongside Codex, not an injection into Codex's own UI or built-in pet.

Requirements: local macOS, Python 3.9+, Swift command-line tools, installed Codex
CLI with the user's working sign-in/provider. Apple Silicon is the current voice
target. Do not claim Windows support from the separate Electron prototype.

Use the real extracted skill directory in these commands:

```sh
python3 /absolute/skill/scripts/motchi.py doctor
python3 /absolute/skill/scripts/motchi.py open --project /absolute/project
python3 /absolute/skill/scripts/motchi.py show --project /absolute/project
```

`prepare` builds without launching; `snapshot` reads available Codex project
records without enabling capture or calendar networking. Doctor checks
prerequisites, not a real microphone or model answer. An already running native
companion is reused without migrating its edition or resetting its microphone.

For a fresh Codex launch the private conversation state is
`~/Library/Application Support/Mochi/codex`. The calendar's `Mochi/android` pairing
and preferences are retained separately. Shared project checklist files remain
the source of project progress. Only one native dog hub should run at once.
Switch editions only when controlled tasks and approvals are no longer pending.

Voice is optional setup on first use. Use `configure_qwen.py`, `configure_wake.py`
and `configure_smart_turn.py` from the supplied runtime with their `--root` set to
the Codex support folder. Inspect each helper's `--help` first. Model downloads
and dependencies are separate from the skill package. Do not install them or
reuse another edition's microphone consent silently. Enable microphone in the
dog menu after setup; Pause persists and quitting stops capture.

The local helper is ad-hoc signed during source setup. This is not a notarized
consumer installer. First use can require macOS microphone/file permissions and
Input Monitoring for global mouse shortcuts. A skill cannot grant these.

Agensi text delivery does not carry this local runtime or authorize saving paid
files as an installation. Use a separately supplied supported runtime connection;
if absent, state that setup is required. Do not promise that loading the paid
text alone creates a dog window.
