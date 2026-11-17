![Motchi resting and ready to answer](media/motchi.png)

![Motchi HUD agent roles](media/motchi-hud.png)

# Motchi + Motchi HUD

**One place for your agents, questions and project progress.**

Motchi is a small husky companion that brings supported agent questions and
results into one conversation. Motchi HUD gives you an overview of connected
agents, available limits, roles and messages. The pictures use the actual character
renderer and built HUD with sample data; they contain no personal accounts.

## What you can do today

- Answer supported agent questions beside Motchi, with the agent and project named.
- Ask what changed, what is unfinished and what needs your attention.
- See recorded project checklists and current-task progress.
- Send reviewed paper-plane messages to supported reachable chats.
- Assign roles and route clear explicit tasks where a connection supports delivery.
- View real provider-reported quota and resets when available.
- Use an existing desktop Hermes setup for supported task launch/result collection.
- Start with text and optionally configure local Mac voice.

This preview does not include AI credits. Your agent accounts and configured
providers remain responsible for their own access and usage.

## Choose the right file

| File | Purpose |
| --- | --- |
| `SKILL.md` / `motchi-skill.zip` | Vendor-neutral agent instructions; import the skill ZIP or provide the Markdown file to a compatible host |
| `motchi-mcp-runtime.zip` | Small Python connection runtime for local MCP hosts on macOS, Windows or Linux |
| `motchi-hud-source.zip` | Motchi + HUD source only, for the currently qualified Mac interface; no calendar or whole GitHub checkout |
| `START-HERE.html` | Illustrated guide that opens offline in a browser; easy to forward |
| `SHA256SUMS.txt` / `MANIFEST.json` | Integrity hashes and exact scope/version information |

**Compatibility:** the skill is agent-neutral and the MCP core is portable. The
complete animated Motchi/HUD GUI is currently qualified on macOS, not on every
computer. There is no universal drag-and-drop installer in this package. A
web-only agent needs a supported local connector before it can use your computer.

## A useful first conversation

After installation and connection, ask your agent:

> Use Motchi for this project. Check the connection first, show me what is
> unfinished, and send ordinary questions to Motchi. Ask before choosing an
> ambiguous task destination.

Then click Motchi, ask “What needs my attention?”, and send one reviewed message
to an exact reachable test chat. Check its receipt before relying on automatic
task routing. The guide below covers installation, current limits and daily use.

The share kit is a developer preview, not an Agensi listing or a production
customer installer. The existing Mac installation is verified separately;
fresh-recipient setup and full Windows/Linux GUI parity remain open.
