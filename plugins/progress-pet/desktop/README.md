# Motchi Desktop — development prototype

An independently installed Electron companion with a local Python project store and stdio MCP server. It does not replace or modify the existing native Mac companion. Its state is separate (`MotchiDesktop` in the OS application-data directory); the microphone is off on a new installation.

The commercial release is **not ready for sale**: required-companion eligibility and custom Agensi client authorization must be confirmed, Windows/human voice acceptance must pass, and official signed/notarized distribution must be configured. See [release gates](RELEASE.md) and [the seller question](../marketplace/agensi/SELLER_REVIEW.md).

## Run from source

Use Node 22+ and Python 3.12. From this directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
npm ci
.venv/bin/python scripts/prepare_legacy.py
MOTCHI_PYTHON="$PWD/.venv/bin/python" npm start
```

Windows PowerShell uses `.venv\Scripts\python.exe`; set `$env:MOTCHI_PYTHON` to its full path before `npm start`. Dependencies for local speech are separate. On Windows, install the English/Chinese system speech voices under Language & region before enabling spoken replies.

The source owner can use `npm start -- --dev-skill=<absolute path to your own SKILL.md>` for development. This flag is ignored in packaged builds. A development source is **not** a marketplace entitlement; purchased skill content must never be exported to create such a file.

## First use

1. Add the project folders you permit Motchi to read. Only their `.progress-pet.json` files are imported, read-only; there is no automatic access to all agent histories.
2. In Connections, choose your existing Codex CLI connection, or explicitly configure an HTTPS chat-completions endpoint, model and your own API key. Provider usage is billed by your provider. Codex must already be signed in/configured and discoverable in your application environment.
3. Connect Agensi once the paid skill and this companion arrangement are approved and live. The host uses system-browser OAuth/PKCE, system-encrypted credentials and in-memory skill loading. Agensi currently allows one active client per account; connecting this host may disconnect another agent client. Live OAuth/entitlement acceptance remains unverified.
4. Export the local MCP configuration from Connections. Configure it in an agent that supports local stdio MCP, then restart that connection. See [agent integration](INTEGRATION.md).
5. Set up local speech, explicitly enable the microphone, then test wake, question, follow-up and goodbye. Pause stops capture and persists across restarts. Dismissing the dog leaves enabled wake listening running.

The dog opens from the tray or Ctrl/Cmd+Shift+M. Optional double right-click is under General; macOS may require Input Monitoring. The listener is passive and does not suppress normal context-menu clicks. Routine announcements appear at the primary screen’s top right for 1.5 seconds including dismissal. User questions and pending clarifications remain interactive.

## Voice setup

Audio stays local: a bilingual Sherpa keyword detector plus Silero speech detection gates addressed audio. Qwen3-ASR runs on supported Apple Silicon Macs; multilingual whisper.cpp is the Windows adapter. Completed pauses use speech activity plus English/Chinese text cues. Unfinished clauses wait; Talk and Finish remain available. This is **not** speaker identification, a speech-accuracy guarantee or full-duplex interruption.

Create a private model directory outside the repo. Apple Silicon example:

```sh
.venv/bin/python scripts/setup_speech.py --root <private-model-directory> --install-wake --install-qwen
```

Windows: use Python 3.12, install the official native [whisper.cpp release](https://github.com/ggml-org/whisper.cpp/releases), and obtain its small **multilingual** model following [upstream instructions](https://github.com/ggml-org/whisper.cpp/tree/master/models). Verify the trusted upstream model digest; `.en` models do not support Chinese. Then:

```powershell
.venv\Scripts\python.exe scripts/setup_speech.py --root <private-model-directory> --install-wake --whisper-executable <absolute-whisper-cli.exe> --whisper-model <absolute-ggml-small.bin> --whisper-sha256 <trusted-upstream-sha256>
```

Select that directory under Voice → Configure local speech models. Existing Mac model configurations can be reused by selecting their directory; configs are copied but model files are not moved. Configuration import leaves recording paused. Installation downloads only explicitly requested runtimes/models, with pinned keyword/VAD hashes and a pinned Qwen revision. No model weights are in source control or the marketplace ZIP. Review each upstream model/runtime license before redistribution. Windows dependencies and latency require a native acceptance trial.

## Data and behavior

- One project per canonical approved folder. Missing checklists remain unknown. Current-run plans never inflate the overall checklist.
- Agents explicitly supply visible messages, source quotes and coverage. Answers use bounded supplied history and checklist evidence; absence of context is disclosed. There is no hidden-reasoning extraction.
- Automatic review runs only when an AI provider and authorized skill source are configured. Failed reviews remain pending and report an error. Disable automatic reviews under Projects; reviews use your AI connection.
- Manual status corrections are protected. Undo is revision-checked; removed inferred outcomes have tombstones against exact reinference.
- Work is an editable draft. Confirmation can add a separate pending task or extend a selected existing task. The exact connected agent/run must explicitly pick it up. A queued instruction is not proof of acceptance; a lost receipt is uncertain and never replayed automatically.
- Agent clarification replies are supported; new-runtime MCP does not answer native agent permission cards. The existing Mac companion’s supported Codex approval/steering routes remain separate.
- The UI keeps current-conversation messages in memory; project evidence, corrections and delivery receipts persist locally. Clear visible conversation does not erase project evidence. Ambient audio is not archived; temporary ASR files are deleted after recognition/cancellation.

## Verify and build

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
npm test
MOTCHI_PYTHON="$PWD/.venv/bin/python" node tests/ui.cjs
.venv/bin/python scripts/build_service.py
npm run dist:mac
```

Build Windows on Windows with Python 3.12 x64, Node x64, `scripts/build_service.py`, then `npm run dist:win`. Cross-building an installer on a Mac does not verify Windows runtime behavior. The UI fixture opens real Electron with isolated synthetic project data and a loopback fake provider; it never records or sends work to a live agent. Review `test-results/companion.png` and `settings.png`.

After packaging, run `node tests/packaged.cjs <packaged-executable>` with `MOTCHI_PYTHON` set to the build Python. This launches the actual native app and frozen project service with isolated data, checks Settings and unknown progress, and confirms that microphone Pause works and development skill loading is disabled. Run the MCP test again with `MOTCHI_MCP_BIN` pointing to the frozen `motchi-mcp` executable. The native GitHub workflow performs both checks; no microphone or paid account is used.

For a local Mac review image without the optional downloaded DMG helper, first run `npm run pack -- --mac`, then `.venv/bin/python scripts/build_dmg.py --development`. This uses native macOS image tools and explicitly applies ad-hoc signing.

If browser release downloads fail, the CI workflow uses `scripts/prepare_electron.py` to fetch the exact official Electron version through `gh`, validate its release checksums and prepare the native npm runtime. Pass `-c.electronDist=node_modules/electron/dist` to the builder to reuse it. Windows packaging tools can be seeded with `scripts/cache_build_tools.py --cache <absolute-cache-path>` and the same `ELECTRON_BUILDER_CACHE`; their checksums match the locked builder's toolsets. These helpers require GitHub CLI access and do not install software globally.

Builds without configured distribution identities are developer prototypes. Do not tell customers to bypass Gatekeeper or device restrictions. Production signing, notarization, download hosting and updates are gated in [RELEASE.md](RELEASE.md).
