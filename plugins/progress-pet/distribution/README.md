![Motchi — resting until you need it, ready when a question arrives](media/motchi.png)

![Motchi HUD — connected agents and their assigned roles](media/motchi-hud.png)

# Motchi + Motchi HUD

**Your agents keep working. Motchi keeps you in the conversation.**

A small husky on your desktop brings supported agent questions, answers and project
updates to one place. Open Motchi HUD for the details: connected agents, roles,
sessions and available quotas. Use text first, with optional local voice on Mac.

The pictures show the actual Motchi renderer and built 0.21.1 HUD with sample data.
This is a **developer preview**. The integrated interface runs on the tested Apple
Silicon Mac setup; Windows and Linux currently get the shared MCP core only.

[Install and connect](INSTALL.md) · [Agent and free-plan checklist](AGENT-COMPATIBILITY.md) · [Mac / Windows / Linux](PLATFORMS.md) · [Current limits](CAPABILITIES.md)

## One companion. One conversation.

Keep working while Motchi watches supported agent activity. Routine completion and
monitoring updates arrive as a small attributed bubble. A question that needs your
answer opens the conversation, showing who is asking and which project it concerns.
Reply there through a supported connection; closing a question leaves it unanswered.

Ask “What is unfinished?”, “What needs my attention?” or “Show this project's
checklist.” Motchi uses recorded project evidence and distinguishes a finished
agent turn from a finished project. General discussion does not lock you to one chat.

## Let agents work together.

Use the paper plane to send a reviewed message to an exact reachable chat. For
example, ask another connected Codex chat to review a change, then return its
findings. A real Codex-to-Codex round trip has passed. Claude Code, Antigravity and
DeepSeek Harness have conditional delivery adapters; each needs its own eligible,
connected client. A Claude Free website login is a different connection.

Messages normally wait for a safe delivery boundary. Receipts distinguish queued,
completed, failed and uncertain sends. A skill or a visible agent logo alone does
not make an unreachable chat messageable.

## Give each agent a job.

In **Settings → Agent roles**, assign responsibilities that match your setup:
Developer, Reviewer, Researcher or another role you choose. Clear explicit tasks
can route through enabled, supported connections; ambiguous destinations need
clarification. Hermes can use an existing desktop configuration for task execution
and result collection without switching its model provider.

## Know what is left.

See provider-reported allowances and resets where available, alongside observed
activity. Free accounts can be used when the actual agent and connection permit
it. Motchi does not supply AI credits or convert a free chat login into paid API
access. Missing quota stays unknown, never zero or unlimited.

The [agent checklist](AGENT-COMPATIBILITY.md) covers every entry in Motchi's current
registry, with separate messaging, quota and free-plan status. The newest upstream
Agent HUD has more messaging adapters; those are not automatically in this build.

## Open the folder and start here.

1. Extract the **entire outer ZIP**. Open `START-HERE.html` for this illustrated
   guide, including the compatibility tables and setup steps, without internet.
2. For an agent connection, use the ready-to-copy `motchi/` skill folder and
   `motchi-mcp-runtime/`. Install Python and the pinned MCP dependency, then generate
   a config for your selected project. Setup needs internet for dependencies.
3. For the full interface on Mac, follow the developer build instructions using
   `motchi-hud-source/`. There is no prebuilt customer app in this preview.
4. Run the first-use checks in the installation guide before sending real work.

| Included | Use |
| --- | --- |
| `START-HERE.html` | Complete offline illustrated guide; start here |
| `SKILL.md`, `motchi/`, `motchi-skill.zip` | Agent-neutral instructions; use the folder or your host's skill importer |
| `motchi-mcp-runtime/` and its ZIP | Portable Python MCP connection and config generator |
| `motchi-hud-source/` and its ZIP | Only Motchi + HUD source; no full repository or calendar |
| `AGENT-COMPATIBILITY.md` | Per-agent checks, free access and real test boundaries |
| `PLATFORMS.md`, `INSTALL.md` | Platform comparison and recipient setup |
| `MANIFEST.json`, `SHA256SUMS.txt` | Exact package scope, source revision and file checksums |

## What to send to a friend

Send the outer ZIP, not a copy of your installed apps, account files or project
state. The recipient uses their own accounts and chooses their own project folders.
The supplied skill works with compatible Markdown/skill hosts; live tools also
require local MCP support or an implemented HUD adapter. A web-only chat cannot
connect to the computer by reading `SKILL.md` alone.

Suggested introduction:

> Motchi is a husky desktop companion for agent questions, project progress and
> supported task messages, with Motchi HUD for roles and quotas. Open START-HERE.html
> after extracting the ZIP. This preview includes the skill, portable MCP core and
> Mac GUI source. Free accounts work where the client supports them; see the agent
> table. It is not yet a one-click Mac/Windows/Linux app installer.

Built on pinned [Agent HUD](https://github.com/jazzenchen/agent-hud-open) source with
Motchi's shared companion and workflow. Third-party notices travel with the source.
Phone access, the separate calendar and the later video demo are outside this kit.
