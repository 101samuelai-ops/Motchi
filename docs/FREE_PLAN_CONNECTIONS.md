# Account login, quotas and paper-plane connections

Research checked 2026-11-14. This is a capability audit and proposed integration
design, not a release or a claim that new agents have been connected.

**Subsequent implementation:** The user approved account sign-in/quota linking
first, with outgoing paper-plane adapters deferred. The HUD-only account controls
are now installed; see [Account connections](ACCOUNT_CONNECTIONS.md). The table
below retains the researched message-adapter boundaries. Official client login
launch controls were verified with mocks, and an existing GitHub quota refresh
was verified live; new-account OAuth acceptance and broader native question
adapters remain open.

The desired flow is official account sign-in → account entitlement and quota →
an authenticated agent session → Motchi's existing paper-plane queue. Each step
needs its own adapter. A displayed account, usage graph, installed MCP server or
observed chat does not establish message delivery.

## What currently works

The pinned HUD engine supports paper-plane delivery to **Codex, Claude Code,
Antigravity and DeepSeek Harness**. It can start new sessions for the first three;
DeepSeek requires an existing open Harness session. Claude and DeepSeek require
their client plugin and the Send messages setting. Antigravity uses its running
authenticated local service. Only Codex chats were reachable during this audit.

The recently added Open client controls help users reach an official login. They
are not complete account-to-message integrations. Codex has a separate implemented
OAuth route for Motchi's own discussion engine; see [Account connections](ACCOUNT_CONNECTIONS.md).

## Main account choices

| Agent | Official account route and free eligibility | Existing quota reader | Paper-plane status / next step |
| --- | --- | --- | --- |
| Antigravity | Sign in inside its official app. Current plan docs describe a baseline allowance for accounts without Pro/Ultra. | Model quota windows from the authenticated local service. Baseline refresh is weekly; larger plans have different windows. | Delivery adapter exists. Connect a signed-in running client and discover its exact session. Best first candidate for a free end-to-end connection. |
| GitHub Copilot | Copilot CLI `/login` uses GitHub device OAuth. Official SDK can use those stored credentials; its documentation includes the limited Free tier. Account/org policies still apply. | Existing GitHub account reader reports actual plan and limits. | Adapter missing. Use the official Copilot SDK to create/resume Motchi-managed sessions and capture answers, questions and permission events. This does not establish access to arbitrary existing IDE chats. |
| Cursor | Official CLI `agent login` opens browser login; `agent status` checks it. The Free plan has limited Agent/Chat usage. Verify CLI/model entitlement for the signed-in account. | Existing saved-client-login reader, including usage summary/current period. | Adapter missing. Evaluate CLI sessions with structured output. Headless execution cannot ask interactive approvals, so it cannot yet satisfy every Motchi approval flow. Never solve that by globally forcing permissions. |
| Claude Code | Official client login. Current authentication docs list Pro, Max, Ultra, Teams and Enterprise; a free Claude website account is not listed as a Code entitlement. API/Console billing is separate. | Existing account usage windows. | Delivery exists for an eligible authenticated Code session with the HUD plugin and Send messages enabled. |
| Qwen Code | `/auth` → Qwen Account with Subscription. Current docs require a Qwen Plus or Pro subscription. Do not advertise historical free OAuth quotas. | No Qwen subscription reader in this pinned HUD. | Adapter missing. Official `qwen serve` provides HTTP/SSE and ACP sessions worth evaluating after quota/auth qualification. |
| DeepSeek Harness | Harness Platform credentials or an API key. Free web-chat access alone does not establish Harness entitlement. Free/trial eligibility was not verified. | API balance or separate Harness Platform wallets. These are not web-chat message allowances. | Existing open Harness sessions can receive messages with the plugin enabled. New-session creation is unsupported. |
| Hermes | Use Hermes's configured model-provider login. Official README describes Nous Portal subscription setup; free/trial eligibility must come from the account. A local-model configuration is a separate possible route. | Nous Portal reader only. It can display returned usable credits even when paid-service access is false; that does not prove a recurring free allowance or permission to run paid models. | Adapter missing. Validate an official session protocol before enabling the plane. Free open-source software alone does not include free hosted inference. |

The observed Copilot reading was a cached free educational account reading, about
21 hours old at inspection. Its capacity is neither a fresh remaining allowance
nor a promise for every free account. Refresh and bind the exact account before
showing it as available for a new connection.

## Complete pinned client inventory

The table covers all 33 entries in the pinned HUD registry. “No adapter” means
the current message engine cannot deliver to that client, even if monitoring,
quota, hooks or MCP are available. Unverified free eligibility must remain
unverified in settings until an official plan source or the user's account
establishes it.

| Client ID | Account / quota evidence in current source | Plane | Free-account treatment |
| --- | --- | --- | --- |
| `claude` | Official client account and usage reader. | Existing | Code subscription entitlement required as documented above. |
| `codex` | Official client account reader; isolated Motchi OAuth also implemented. | Existing | Actual account eligibility and reported model windows; no static promise from a protocol plan enum. |
| `deepseek` | API balance and Harness Platform wallets. | Existing session | Verify Harness entitlement; web chat is a separate product. |
| `antigravity` | Authenticated local service reports model quota. | Existing | Baseline plan documented; read actual remaining windows. |
| `cursor` | Client login and usage summary reader. | No adapter | Limited Free plan documented; verify selected CLI/model access. |
| `grok-cli` | xAI API-credit reader; Grok Bot account quota may cover related usage. | No adapter | Do not translate a consumer Grok login into API credits. |
| `grok-bot` | Saved account/cache reader with weekly/trial quota handling. | No adapter | Show account-returned entitlement; universal free eligibility unverified. |
| `copilot` | GitHub account reader; official CLI/SDK OAuth path documented. | No adapter | Free tier documented; same account allowance is shared with CLI/SDK use. |
| `openclaw` | Configured provider accounts; no dedicated universal quota reader. | No adapter | Depends on model provider or local model configuration. |
| `hermes` | Nous Portal account/credits only. Hermes owns token refresh. | No adapter | Use actual Portal access/credits or selected provider; no universal free pool. |
| `zcode` | Client discovery/monitoring; no dedicated account reader. | No adapter | Login/entitlement integration needs qualification. |
| `codebuddy` | Separate client from WorkBuddy; no corresponding dedicated account reader. | No adapter | Do not reuse WorkBuddy's quota as CodeBuddy entitlement without evidence. |
| `workbuddy` | HUD website quota sign-in; reader distinguishes free and paid packages and expiring rewards. | No adapter | Show actual free packages and expiries; execution requires its own client authentication. |
| `qwen` | Client sessions/hooks; no subscription quota reader. | No adapter | Current OAuth docs require Plus/Pro. |
| `opencode` | OpenCode Go coding-plan reader; not a universal reader for every configured model. | No adapter | Depends on selected provider/plan; qualify official free offers separately. |
| `kimi` | Kimi coding-plan reader; discovery includes existing client OAuth credentials. | No adapter | Coding entitlement needs validation; consumer chat allowance is separate. |
| `pi` | Model-provider account/configuration discovery; no universal Pi quota. | No adapter | Depends on selected provider or local model. |
| `qoder` | Qoder website sign-in for usage/credits. | No adapter | Actual account tier/grants; web quota sign-in does not log in the execution client. |
| `qoder-cn` | Regional Qoder website quota sign-in. | No adapter | Keep regional identity and grants distinct. |
| `qoder-work` | Qoder-family account reader/shared credits where reported. | No adapter | Bind the actual shared account rather than counting credits twice. |
| `trae` | HUD website sign-in for entitlements; does not read the app's execution login. | No adapter | Actual account allowance; current free entitlement not independently qualified. |
| `trae-cn` | Separate regional website sign-in/entitlements. | No adapter | Qualify the regional account independently. |
| `devin` | CLI-cached daily/weekly account status with original observation time. | No adapter | Preserve cache age; free eligibility unverified. |
| `glm` | Coding-plan billing reader; model provider rather than its own routable chat. | Target host agent | Use the coding plan's entitlement and the session of its consuming agent. |
| `minimax` | Coding-plan key reader; model provider. | Target host agent | Plan/API/free offers need separate qualification. |
| `ark` | `arkcli` owns authentication and reports plan quota; model provider. | Target host agent | Use reported entitlement; route through the consuming agent. |
| `kilo` | Client discovery; configured provider or relay accounting where available. | No adapter | Qualify selected service/credits; no universal free allowance. |
| `mimocode` | Client discovery; no dedicated account quota reader. | No adapter | Account integration and free entitlement unverified. |
| `omp` | Oh My Pi: configured provider accounting, no universal client quota. | No adapter | Depends on provider or local model. |
| `droid` | Factory reader currently requires a Factory API key; it does not consume the client's OAuth/keychain login. | No adapter | Add an account-backed quota route before claiming login-only limit support. |
| `cline` | ClinePass account usage reader; other model backends remain separate. | No adapter | Actual ClinePass/provider entitlement, not a generic free allowance. |
| `roo-code` | Client monitoring; no dedicated universal account reader. | No adapter | Depends on selected model provider. |
| `goose` | Client monitoring/configured provider; no universal Goose quota. | No adapter | Depends on provider or local model. |

Windsurf has an Open client shortcut in Motchi's account UI but is not a standalone
client in this pinned 33-entry registry. It requires separate account, quota and
message qualification before being presented as connected.

## Proposed shared connection flow

1. **Choose a billing route.** Account, API key, or local model where supported.
   Launch the official sign-in flow on the user's action. Let the client/SDK own
   credentials and refresh; never store passwords in Motchi's settings.
2. **Verify the exact account.** Bind identity, plan, allowed models and project.
   A client version can support login without the account being entitled to run
   the requested model. Remove unintended API/environment overrides from an
   account-backed process so billing does not silently change.
3. **Show quota independently.** Display provider-reported remaining units or
   percentage, reset time, model pool and observation time. Preserve unknown,
   stale, unavailable and exhausted states. Missing telemetry is not zero quota
   and does not itself make an otherwise supported session undeliverable.
4. **Connect a session.** Attach only through a supported official/client route,
   or create an explicitly labeled Motchi-managed session. Record provider,
   account, workspace and exact chat ID. SDK support alone does not let Motchi
   attach to every existing editor conversation.
5. **Use the existing paper-plane queue.** Wait for the target to be idle,
   preserve drafts and original approval owners, and track queued, accepted,
   running, answered, refused and uncertain outcomes. Replies and questions
   return to Motchi with the originating agent/project and exact request IDs.
   Do not retry an uncertain send automatically.
6. **Handle limits visibly.** Preserve the message when the provider rejects it
   for exhausted entitlement; show its reset or an actionable account error.
   Another agent can be chosen through the user's routing policy. Do not silently
   substitute paid API billing or claim more allowance by changing client names.

Settings should expose separate **Signed in**, **Quota available** and
**Messaging ready** states. Roles should select among capable reachable sessions.
User answers to a pending question must return to its original owner rather than
being rerouted to a different model. A background reply counts against the target
account just like a direct user turn; multiple clients can share the same pool.

## Proposed implementation order and acceptance

1. Qualify an Antigravity baseline account against the existing transport.
2. Add a Copilot SDK adapter and account-to-session identity binding.
3. Qualify Cursor CLI session continuity and interactive permission handling.
4. Add remaining providers individually when official session protocols and
   account eligibility are established. Keep quota-only rows clearly labeled.

For each new adapter verify: browser sign-in/cancellation, exact account binding,
quota freshness and free/exhausted/unknown cases, idle delivery, original question
and approval ownership, final-reply receipts, restart recovery without duplicate
sends, and no fallback billing. Use isolated mocked sessions first; an end-to-end
send requires an explicitly chosen real destination and user-authorized content.

This audit did not install clients, start sign-in, send messages, enable hooks,
restart apps or activate the microphone. Existing roadmap gates remain open.
The prior HUD presentation lease has recovered, but native visual acceptance
still requires an actual screen check.

## Evidence

Current pinned source: `d14bc43fe117f2f5d4e9143d5ebcf92c62225a66`.
Inspected files in the generated upstream checkout include
`src/crates/agents/src/agent.rs`, the registered account readers,
`src/crates/platform/src/delivery/mod.rs`, `delivery/starts/clients.rs`, and
`src/crates/messaging/src/{tools,words}.rs`. Source inspection verifies implemented
capabilities, not successful current account login or network acceptance.

Official sources fetched during this and the preceding account audit:

- [Antigravity plans](https://antigravity.google/docs/plans)
- [Copilot CLI setup](https://docs.github.com/en/copilot/how-tos/copilot-cli/cli-getting-started), [plans](https://docs.github.com/en/copilot/get-started/plans), [SDK](https://github.com/github/copilot-sdk), [SDK authentication](https://github.com/github/copilot-sdk/blob/main/docs/auth/authenticate.md)
- [Cursor CLI authentication](https://cursor.com/docs/cli/reference/authentication), [headless constraints](https://cursor.com/docs/cli/headless), [plans](https://cursor.com/docs/account/pricing)
- [Claude Code authentication](https://code.claude.com/docs/en/authentication)
- [Qwen authentication](https://qwenlm.github.io/qwen-code-docs/en/users/configuration/auth/), [Qwen serve](https://github.com/QwenLM/qwen-code/blob/main/docs/users/qwen-serve.md)
- [Hermes official repository](https://github.com/NousResearch/hermes-agent)

Offers and interfaces can change. Do not turn this dated table into hardcoded
message caps; runtime readers must retain provenance and observation time.
