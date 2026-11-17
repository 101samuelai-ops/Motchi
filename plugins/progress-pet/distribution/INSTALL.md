# Install and connect

This is a source/developer preview. The skill and shared MCP connection are
portable; the complete Motchi/HUD interface currently requires a Mac. Windows and
Linux users can connect the headless MCP core, but will not get this native GUI.
The separate old Electron prototype is deliberately not included as a substitute.

## 1. Load the skill into your agent

Use the already extracted `motchi/` folder, or import `motchi-skill.zip`. It contains one `motchi/` folder with `SKILL.md`, optional
Codex display metadata and this connection guide. Use the agent's supported skill
import, or provide `SKILL.md` as instructions if it has no skill importer.

For Codex's local skill directory, copy the whole `motchi` folder to
`~/.codex/skills/motchi` (on Windows, under your user profile). Preserve any existing
Motchi skill instead of overwriting it. Other agents use their own documented
skill location. Loading instructions does not install an app or connect MCP.

## 2. Set up the shared MCP connection — macOS, Windows or Linux

Install Python 3.12 from its official distribution. Keep the supplied
`motchi-mcp-runtime/` folder in a permanent location (or extract its standalone ZIP).
Open a terminal inside that folder. Create a dedicated environment:

macOS / Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python configure_mcp.py --agent my-agent --project /absolute/my-project
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe configure_mcp.py --agent my-agent --project "C:/Projects/my-project"
```

The generator writes `config-my-agent/mcp.json` and `codex.toml` with your actual
Python and project paths. Merge only its Motchi entry into your client's supported
MCP settings; do not replace the whole settings file. It never edits a host, signs
in, starts an agent task, enables a microphone or overwrites an existing config
folder. Use `--output /absolute/new-config-folder` for another export. Generated
config files contain your own machine paths: keep them local.

For manual setup instead, in your agent's **local stdio MCP** settings, use your environment's Python as the
command and `runtime/agent_mcp.py` as the script. Replace every example path with
your actual absolute path. Give each agent a lowercase identity and explicitly
select project folders. Add another `--project` only for another permitted folder.

```json
{
  "mcpServers": {
    "motchi": {
      "command": "/absolute/motchi-mcp-runtime/.venv/bin/python",
      "args": [
        "/absolute/motchi-mcp-runtime/runtime/agent_mcp.py",
        "--agent", "my-agent",
        "--project", "/absolute/my-project"
      ]
    }
  }
}
```

On Windows use `C:/Users/you/.../.venv/Scripts/python.exe` and `C:/...` paths.
For Codex TOML, use the same `command` and `args` under `[mcp_servers.motchi]`.
For Claude Code, Cursor or another host, use its supported MCP import/configuration
interface. A cloud-only agent without local MCP cannot attach to this server.
Do not expose it publicly or put a home-directory-wide project root in the config.

Reload that MCP connection. Ask the agent:

> Use Motchi. Check capabilities and companion status, register this selected
> project and show its current checklist. Do not start a task yet.

Check that `get_capabilities` returns protocol 2 and 21 tools. A missing native
companion on Windows/Linux is expected: checklist/context operations can work, but
visual notifications, question presentation and voice require a running supported
companion. Ask questions in the host when it is unavailable. An MCP connection
does not grant access to other agents' existing chats.

## 3. Build the integrated Mac companion and HUD

This path requires an Apple Silicon Mac, Python 3.12, Xcode command-line tools,
Git, Node, pnpm, Bun, Rust and an installed/configured Codex client for Motchi's
discussion backend. Use several gigabytes of free disk space. The previously
verified build toolchain was Node 25.9, pnpm 11.22, Bun 1.4.4 and Rust 1.99.1.
Use the lockfiles; do not substitute random dependency versions to clear a failure.

Use the supplied `motchi-hud-source/` folder in a permanent private location (or
extract its standalone ZIP). Its root contains
`plugins/progress-pet/` only; it is not the whole GitHub repository. In that root,
build the companion for your actual existing project folder:

```sh
python3 plugins/progress-pet/skills/completion-pet/scripts/completion_pet.py \
  --project /absolute/my-project --edition codex --hud --prepare-app
```

The command prints `Desktop app ready: .../Motchi.app`. Keep that exact local path.
It does not launch or enable the microphone. Do not add `--replace` over live work.
Build the pinned HUD in new directories:

```sh
git clone https://github.com/jazzenchen/agent-hud-open.git agent-hud-source
git -C agent-hud-source checkout d14bc43fe117f2f5d4e9143d5ebcf92c62225a66
python3 plugins/progress-pet/hud-companion/prepare_upstream.py \
  --source agent-hud-source --destination motchi-hud-build
python3 plugins/progress-pet/hud-companion/build_upstream.py \
  --source motchi-hud-build --app 'Motchi HUD.app'
```

For a **new development installation only**, the existing host expects the pair at
`~/Library/Application Support/Mochi/Mochi.app` and
`~/Library/Application Support/Mochi/Motchi HUD.app`. Create that folder, copy the
locally built companion to the first path (preserving the `Mochi.app` compatibility
name), and the locally built HUD to the second. Do not overwrite an existing pair.
Locally ad-hoc sign the copied companion with:

```sh
codesign --force --deep --sign - "$HOME/Library/Application Support/Mochi/Mochi.app"
codesign --verify --deep --strict "$HOME/Library/Application Support/Mochi/Mochi.app"
codesign --verify --deep --strict "$HOME/Library/Application Support/Mochi/Motchi HUD.app"
open "$HOME/Library/Application Support/Mochi/Motchi HUD.app"
```

The HUD starts/reuses its companion. If needed, use **Reconnect Motchi** in its
settings. These are locally built development apps, not Developer ID/notarized
customer installers. Do not disable OS protections. Keep the Python environment,
project folder and source location available; the local launch configuration uses
their paths. A successful build is not a fresh-customer installation test.

## 4. Connect agents, then assign roles

Open **Settings → Agents**. Connect the actual account, API configuration or local
client you use. Review its connection, observed sessions and quota separately.
For Hermes choose **Existing desktop setup** to retain its existing provider.
Review any native hook trust prompt yourself. Linking quota does not enable tools.

In **Agent roles**, assign responsibilities such as Developer, Reviewer or
Researcher. Start with automatic sending off, verify one exact-chat message, then
enable clear-task routing if desired. The paper-plane destination must be reachable.
Claude Free sign-in is not a Claude Code destination. Unsupported routes remain
unavailable even when their account is visible.

## 5. Everyday use

1. Click Motchi. Ask “What is left in this project?” or “Show its checklist.”
2. A supported agent question names the agent/project. Choose or type an answer
   and press **Reply**. Check the delivery receipt; Close only dismisses it.
3. Open the paper plane, select the exact agent/chat, review the message, then Send.
   Running chats take queued messages when idle. Do not resend an uncertain result.
4. Ask “Add this requirement to the current task” and review the resolved target.
   Supported owned turns can accept steering; other routes use their queue or
   cooperative pickup. Motchi does not inject into every arbitrary chat.
5. Use completion/monitoring switches to control routine notifications. A finished
   turn is not necessarily a completed project.
6. Start with text. Local voice needs separately configured models and explicit
   microphone consent. Pause persists. Voice quality and latency depend on the setup.

## 6. First-use acceptance

- **Connection:** the host lists 21 Motchi tools; protocol is 2 and the configured
  agent ID matches. “Companion unavailable” is expected for the headless-only core.
- **Project:** register only your chosen test folder, publish a small plan and read
  it back. Unknown overall completion is valid until evidence is recorded.
- **Mac interface:** start HUD, click Motchi and confirm one shared conversation.
  Leave voice off for this first test.
- **Question:** explicitly ask your connected test agent to ask one ordinary
  question through Motchi. Reply and confirm that exact chat continues. Do not use
  a permission prompt as a synthetic test.
- **Messages:** with a supported reachable test chat, request one short paper-plane
  message and a return. Confirm both receipts; a queued receipt is not a completed reply.
- **Account:** compare the visible account/plan and timestamp to its official
  client. Missing quota is Unknown, not a reason to switch billing.
- **Roles:** assign a role to a tested connection and try one explicit task. Keep
  broad automatic dispatch off until its destination and results are reliable.

If no question arrives, check the companion heartbeat and the asking host's MCP
connection. If Reply cannot deliver, preserve the draft and original request; do
not replay an uncertain send. If an agent has no plane destination, check the
[agent table](AGENT-COMPATIBILITY.md) before reinstalling or signing in repeatedly.

## 7. Updates and removal

For updates, take a backup and wait until owned work, live questions/approvals and
unsent drafts are resolved. Replace a compatible pair deliberately; there is no
production automatic updater. Replacing a skill alone does not update the apps.
Keep project state and credentials on the recipient's machine.

To remove the standalone MCP integration, first let its pending questions/work
finish, then remove only the Motchi entry from that client and reload it. Remove
the copied skill through that host's normal mechanism. The runtime folder and its
virtual environment can then be deleted. Project checklists and saved application
state remain separate; do not delete them merely to uninstall the connection.
