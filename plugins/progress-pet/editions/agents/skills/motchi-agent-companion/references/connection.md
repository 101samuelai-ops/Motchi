# Connection and compatibility

Read this for first setup, an unavailable companion or a host-specific action.

The local Motchi MCP uses standard stdio and protocol 2. A connection is configured
with one agent slug and explicit project roots. Register folders inside those roots;
a different client cannot access a project merely because another registered it.
This is local process isolation, not protection against malicious same-user code.
Do not bind this interface to an unauthenticated network service.

| Component | Current support |
| --- | --- |
| Common project/checklist/context/draft/question tools | Official MCP Python SDK; local stdio host with tool calling; tested by protocol client |
| Animated native dog, unified conversation, voice and Settings | Existing macOS native runtime; a running updated Codex-edition helper is required |
| Independent typed/voice answers in that helper | Currently uses the customer's existing configured Codex answer provider; needs working Codex/provider setup |
| Answer produced by another agent | `display_message` queues that agent's answer beside the dog; does not automatically speak it or connect its model to voice |
| Claude Code, Cursor, other MCP agents | Connection setup is documented; full host acceptance demonstrations are still pending |
| Windows/Linux | Python state/MCP source is portable; no native dog/voice parity claimed for this edition |
| Native Codex controls | Existing owned-chat and trusted synchronous-hook routes only; other tracked chats retain truthful handoffs |
| Claude Free browser | Website account only; not Claude Code, its local MCP host or its paper-plane message adapter |
| Hermes/local clients | Verify actual installed client, configured provider and reported route; detection alone is not delivery acceptance |
| Phone and calendar | Phone work paused; both excluded from the desktop launch claim |

Before use, the customer separately prepares/opens the native helper, configures
local speech models and opts into microphone access. A local source distribution
can build the helper with Swift; that still creates a native application process.
It is not an injected widget inside Codex/Claude/Cursor and is not a web dashboard.
Use the runtime's setup guide outside the paid skill for installation. Do not
write MCP settings, trust hooks, install dependencies or enable the microphone
merely because the skill was loaded.

The runtime's `get_capabilities` is authoritative for callable actions;
`get_companion_status` reports a short-lived heartbeat. Registering a project does
not launch the native helper, supply a model, enable recording or grant native
permissions. A legacy running Motchi can be detected/reused by the launcher but
may lack the shared-agent adapter; confirm the MCP heartbeat after opening it.
Do not silently terminate or migrate the user's calendar-connected app.

Generic agents supply public history through `record_update`. Only that received
history is available to their MCP connection. The native Codex observer retains
its own local history adapter. Full-history access, always-on background reasoning,
remote approvals, speaker identity, full-duplex interruption and universal host
control are not implied by connection success.

A customer loads this paid workflow in the agent authorized through Agensi. Other
processes receive project events/results only. Do not share Agensi tokens, load
protected text into another model host, save a purchased skill to disk or reconnect
another client without considering Agensi's account rules. Eligibility of the
required companion must be settled before a full-experience sales claim.
