# Local runtime and MCP setup

This is creator/developer setup, outside the paid Agensi ZIP. It prepares local
software. It does not install Agensi instructions, grant hooks or purchase AI.
Use a supported Mac for the dog/voice; Python MCP can run headlessly elsewhere.

## Prepare the native companion

Use Python 3.12, macOS Swift command-line tools, and the customer's installed Codex
with a working answer provider. Extract the **source** ZIP to a private local
folder. Select an existing project. From that extracted skill folder:

```sh
python3 scripts/motchi.py prepare --project /absolute/project
python3 scripts/motchi.py open --project /absolute/project
```

This builds the existing Swift/Python native helper; signing is local ad-hoc,
not production Developer ID/notarization. Existing active Motchi is reused without
silent replacement. If it is an older/combined edition, close it through its menu
before deliberately opening the new helper. Do not silently stop a calendar session.
Run `doctor` and MCP `get_companion_status` to distinguish a live updated adapter
from a legacy process. `prepare` does not start the microphone or launch the app.

Voice/settings use the native Codex edition's private `Mochi/codex` state. Local
Qwen/keyword/turn models and microphone permission are separate first-use setup;
existing calendar model/settings files are not copied automatically. Use the
native microphone/settings controls. Independent voice/general discussion uses
the configured Codex answer backend; connecting Claude or Cursor to MCP does not
replace it. The new shared-agent SQLite state is under `Mochi/agents` on macOS,
`%LOCALAPPDATA%/Motchi/agents` on Windows or `$XDG_DATA_HOME/Motchi/agents` on Linux.
Project checklist files are imported read-only; manual native edits use shared
state once a folder is registered. Keep the shared state location the same for
native/MCP consumers; custom `--state` is for isolated/headless testing.

## Connect an agent

Create a separate Python environment and install the official dependency:

```sh
python3 -m venv /absolute/motchi-env
/absolute/motchi-env/bin/python -m pip install 'mcp==1.26.0'
```

Configure a local **stdio** server in the host's supported MCP settings. Substitute
real absolute paths and the host's agent slug; grant only the selected project
roots. Add more `--project` arguments only for deliberately shared projects.
Never use the entire home folder merely to avoid configuring roots.

Codex local configuration example:

```toml
[mcp_servers.motchi]
command = "/absolute/motchi-env/bin/python"
args = ["/absolute/motchi-agent-companion/scripts/motchi.py", "mcp", "--agent", "codex", "--project", "/absolute/project"]
```

For hosts whose configuration uses an `mcpServers` JSON object (including Claude
Code and Cursor), the corresponding server entry is:

```json
{
  "mcpServers": {
    "motchi": {
      "command": "/absolute/motchi-env/bin/python",
      "args": ["/absolute/motchi-agent-companion/scripts/motchi.py", "mcp", "--agent", "claude-code", "--project", "/absolute/project"]
    }
  }
}
```

Use `cursor` for Cursor, or another stable lowercase slug for another local host.
Consult the installed host's official docs for configuration location/scope/trust:
[Codex MCP](https://developers.openai.com/codex/mcp/),
[Claude Code MCP](https://code.claude.com/docs/en/mcp),
[Cursor MCP](https://cursor.com/docs/context/mcp).
These examples describe the transport; acceptance in those actual hosts is still
an explicit release check. No host settings are modified by this repository's exporter.

Load the creator-owned skill in the host for local testing. An eventual buyer must
load protected instructions through authorized Agensi access, not clone this
private repository or save purchased files to disk. The host calls `get_capabilities`,
registers a project, publishes a plan/evidence and displays its answer. The user
confirms extra work in Motchi; the active host polls and acknowledges it. Ordinary
questions use `ask_user` / `wait_for_reply`; native permissions stay in the host.
