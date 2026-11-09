# Native Codex connection

This edition reuses native Mac Motchi. Its optional stdio MCP server is
`mochi_mcp.py`. A local plugin package can register it; copying a standalone
SKILL.md does not register tools. Use tools only when actually exposed by Codex.

The native server has two tools:

- `ask_user`: ordinary clarification with `question`, real absolute
  `project_path`, descriptive `project_name`, optional `options`, and `thread_id`
  only if the calling chat's actual ID is known. Read the live schema for limits.
- `wait_for_reply`: continue the same pending question using its `question_id`.
  Pending/expired/cancelled is not an answer. Closing the popup does not decide it.

These are not the 13 tools of the separate portable desktop prototype. Do not
invent progress publication, arbitrary reply relay, settings or approval tools.
Native project monitoring reads supported local Codex history; dog conversations
use the configured Codex provider. Codex-chat answers do not automatically appear
in the dog's bubble.

The native UI can start a confirmed controlled Codex task, steer its exact active
turn, or start a follow-up in its owned idle chat. A tracked-only chat needs
confirmation to create a connected task in the same project. Direct injection
into arbitrary existing chats is unsupported.

Real permission replies require a live owned-task RPC or the optional synchronous
user PermissionRequest hook. The latter needs explicit installation and genuine
Codex `/hooks` review/trust. A new source package never installs/trusts it by
itself. Unsupported native filesystem/network cards remain in Codex. Request IDs
expire on disconnect, cancellation or task completion; replay is forbidden.

Agensi may load this workflow through its authorized connection. Keep paid
instructions/tokens inside that invocation; project outputs can persist. Loading
paid text does not configure this MCP server or start a companion. Required-local-
runtime marketplace eligibility remains a seller-review question, not an assumed
exception to Agensi's rules.
