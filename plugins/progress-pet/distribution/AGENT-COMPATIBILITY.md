# Agent and free-plan checklist

Registry audit **17 November 2026**, targeted live follow-up **21 November 2026**; runtime **Motchi 0.23.0**. This is a source audit plus the
recorded live tests below, not a fresh login/test of every provider. Native account/adapter evidence applies to the existing Mac setup unless stated.
The Windows installer and frozen MCP are tested separately from account entitlement;
see the platform guide.

**✓ Verified** means the named workflow completed in a real test. **Conditional**
means code exists but the recipient must supply an eligible, reachable client.
**Monitor only** means discovery/activity or a quota reader exists; it does not
supply paper-plane delivery. **Experimental** means a separate test succeeded but
the route is not installed as a HUD adapter. **Unknown** is not a failed test or
zero allowance. A row can have different statuses for different features.

## Start with these agents

| Agent | Usable in Motchi now | Free account / billing | Quota and reset visibility | What was actually checked |
| --- | --- | --- | --- | --- |
| **Codex** | **✓ Verified** exact-chat paper-plane send and return; supported question replies and task routes | Uses the actual Codex account/configured provider. Ordinary Free entitlement was not verified; do not promise free Codex for every recipient | Account-reported windows when readable; custom API providers may have no ChatGPT quota | Real Codex round trip and receipt. Tested provider was not established as a Free plan |
| **Claude Code** | **Conditional** messaging with eligible Code login, its HUD plugin and Send messages enabled | Claude Free chat alone does **not** grant Code access. Official docs list paid subscriptions or separately billed API/Console access | Code account usage windows when authorized; not every account exposes them | Delivery code inspected; no eligible live Claude Code chat in the test setup |
| **Claude Desktop Free** | **✓ Verified cooperative local MCP send/return** in a selected test chat; no automatic idle-chat injection | **Free plan tested** in Claude Desktop, without an API key or upgrade. Browser-only login is a separate route | Numeric remaining quota/reset remains unverified; message transport does not supply it | Claude called read, acknowledge and send with the original `reply_to`; Codex received the return. Existing filesystem access denied the selected test file, so shared-workspace review remains unqualified |
| **Claude Free web** | UI-assisted manual relay only in the tested setup; local Desktop MCP does not connect browser chats | Free browser chat depends on account/region/allowance. No remote connector deployed here | Observer needs provider-emitted metadata; no invented remaining count | Historical operator relay, not a browser-origin MCP round trip |
| **Antigravity** | **Conditional** existing send/start adapter; sign in and keep its local service running | **Baseline access without Pro/Ultra is documented**; account/region/model eligibility still applies | Model windows from local service; baseline refreshes weekly, paid windows differ | Adapter and official plan docs inspected; no baseline-account message round trip performed |
| **GitHub Copilot** | **✓ Quota and cooperative paper-plane round trip** through a tool-enabled host; no bundled permanent Copilot execution host | **Free tier includes CLI/app access** under current official docs. Student eligibility is separate. Ordinary Free execution in Motchi is **untested** | Linked account credit allowance and reset reader; genuine remaining percentage must not be inferred from rounded request totals | SDK read → acknowledge → reply tool calls, task + identity + quota verified on an educational account (`edu`, `isFreeUser: false`). This does not prove ordinary Free-plan delivery |
| **Cursor** | **Monitor only** for HUD messages; generic Motchi MCP can be configured in a compatible client | **Free Agent/Chat with limited usage is documented**; selected models/CLI features depend on account | Reader for account usage/current period; requires readable login | Source/docs checked. No Cursor Free paper-plane test; newer upstream's limited adapter is absent from Motchi's pin |
| **Hermes desktop** | **✓ Verified** separate task start and completed answer through existing desktop setup | Hermes software can be used without buying Motchi credits; **inference depends on its configured provider**. Local-model setup is possible, untested here | Nous Portal reader only where applicable; no universal quota for every Hermes backend | Existing desktop task returned its exact answer to Motchi, using configured DeepSeek. No free inference or arbitrary live-session plane parity claimed |
| **DeepSeek Harness** | **Conditional** delivery to an existing open Harness session; client plugin and Send messages required | Free DeepSeek web chat is a separate product; Harness trial/free access **not verified** | API balance / Harness wallets; not website-chat message quota | Adapter inspected; no independent Harness round trip in this test |
| **Qwen Code** | **Monitor only**, plus generic MCP where supported; no installed plane adapter | Current official OAuth docs require **Qwen Plus/Pro**. Other providers/local endpoints depend on their own configuration. No historical free-OAuth allowance promised | No Qwen subscription quota reader in this Motchi build | Current authentication docs and pinned source checked; no live entitlement/message test |

**Free access is not the same as Motchi messaging support.** The strongest free
candidate with an existing native delivery adapter is Antigravity's documented
baseline, but it still needs a real account test. Copilot Free is documented, but
its educational account has now completed the shipping cooperative mailbox protocol through an isolated official SDK host. A recipient must connect their own compatible host; merely signing in does not start one. Claude Free
can answer in its own UI, but its automatic Motchi route and numeric quota remain
unresolved. A fully autonomous exchange between two ordinary Free plans is **not verified**.
The user selected the educational account and excluded VPN-dependent tests.

### Adapter follow-up, 21 November 2026

The pinned native send adapters cover Codex, Claude Code, Antigravity and
DeepSeek Harness. Newer public Agent HUD documents additional adapters for
Cursor, TRAE, WorkBuddy, ZCode, Qoder, Kimi Code, Pi and OpenCode. Some deliver
only at the recipient's next turn boundary, and some receive without sending.
Keep these constraints when comparing or porting an adapter. A reader for quota,
chat history or running processes does not establish any of these delivery
capabilities. See [Agent HUD v0.6.9 messaging](https://github.com/jazzenchen/agent-hud-open/blob/v0.6.9/README.md#let-your-agents-talk-to-each-other).

An optional [Copilot SDK connector](../hud-companion/copilot-peer/README.md)
now uses its signed-in account and provider-reported included allowance for
text-only Paper Plane replies. The read-only check reached the existing
educational plan and confirmed allowance. Ordinary Free execution still needs
a real account round trip. This source preview does not supply workspace tools
or an automatic fallback route.

## Remaining entries in the current registry

These rows complete the **33-entry pinned registry**, including model-plan rows
that are not chat agents. All are source-audited; only explicitly named workflows below are live-qualified.
“No plane” means no direct native-client adapter. The new cooperative mailbox can
be configured in a local MCP-capable host, but those rows are not live-tested
mailbox integrations.
A client may still use the generic skill/MCP core if its host supports local MCP.

| Agent / provider | Current use and paper plane | Quota source | Free-plan check |
| --- | --- | --- | --- |
| Grok CLI (`grok-cli`) | Monitoring; no plane | xAI API credits / applicable reported account data | Consumer Free chat does not grant API credits; no free execution test |
| Grok Bot (`grok-bot`) | Monitoring; no plane | Saved account/cache, weekly or trial windows when supplied | Actual account entitlement only; general free access unverified |
| OpenClaw (`openclaw`) | Monitoring/configured-provider discovery; no plane | No universal OpenClaw quota | Depends on provider or local model; free inference unverified |
| ZCode (`zcode`) | Monitoring/hooks where supported; no plane | No dedicated quota reader | Free eligibility unverified |
| CodeBuddy (`codebuddy`) | Monitoring/hooks where supported; no plane | No dedicated CodeBuddy quota | Free eligibility unverified; WorkBuddy limits are not interchangeable |
| WorkBuddy (`workbuddy`) | Monitoring; no plane | Website sign-in reader; package/reward expiry | Can show returned free grants; execution/login not live-qualified |
| OpenCode (`opencode`) | **✓ Verified local MCP cooperative round trip on OpenCode 2.3.0**; native idle-delivery port not installed | OpenCode Go reader is separate; tested model used Copilot included educational allowance | Provider determines cost. Existing educational account tested; ordinary Free remains untested |
| Kimi Code (`kimi`) | Monitoring; no plane | Coding-plan reader | Consumer Free chat is not proof of coding entitlement |
| Pi (`pi`) | Monitoring; no plane | Configured-provider accounting | Depends on provider/local model; no free inference test |
| Qoder (`qoder`) | Monitoring; no plane | Separate website quota sign-in | Actual free grants/tier only; execution unverified |
| Qoder CN (`qoder-cn`) | Monitoring; no plane | Regional website quota sign-in | Regional eligibility unverified; do not share identities implicitly |
| QoderWork (`qoder-work`) | Monitoring; no plane | Qoder-family credits where reported | Actual grants only; shared credit pools must not be counted twice |
| TRAE (`trae`) | Session monitoring; no plane | Separate website account reader | Actual entitlement only; free execution unverified |
| TRAE CN (`trae-cn`) | Session monitoring; no plane | Regional website account reader | Regional free eligibility unverified |
| Devin (`devin`) | Monitoring; no plane | CLI-cached usage with original observation time | Free eligibility unverified; stale cache is not fresh quota |
| GLM Coding Plan (`glm`) | Model-plan row; message its consuming host agent | Coding-plan reader | Depends on actual plan; not a separate free chat connection |
| MiniMax (`minimax`) | Model-plan row; message its consuming host agent | Coding-plan key reader | Plan/API/trial eligibility separate and unverified |
| Volcengine Ark (`ark`) | Model-plan row; message its consuming host agent | `arkcli` account/plan reader | Reported entitlement only; no free execution test |
| Kilo Code (`kilo`) | Monitoring; no plane | Provider/relay accounting where available | Selected service/provider determines costs; no universal free pool |
| MiMo Code (`mimocode`) | Monitoring; no plane | No dedicated account quota | Free eligibility unverified |
| Oh My Pi (`omp`) | Monitoring; no plane | Configured-provider accounting | Depends on provider/local model; free inference unverified |
| Factory Droid (`droid`) | Monitoring/hooks where supported; no plane | Reader requires a Factory API key | OAuth alone does not qualify this quota path; free eligibility unverified |
| Cline (`cline`) | Monitoring; no plane | ClinePass reader; other backends separate | Provider/ClinePass entitlement; no generic free allowance |
| Roo Code (`roo-code`) | Monitoring; no plane | No universal reader | Depends on configured model/provider |
| Goose (`goose`) | Monitoring; no plane | No universal reader | Depends on provider/local model; free inference unverified |

**Windsurf:** Motchi has an Open client shortcut, but no standalone registry,
quota or paper-plane adapter in this pin. Do not label it connected from that
shortcut. **Any other agent:** reading the skill is possible; actual local MCP
support and tools must be checked. No automatic adapter for arbitrary websites.

## Check your own account before relying on it

1. Sign in through the official client or select your existing desktop configuration.
2. In Motchi Hub, check **account linked**, **quota available** and **messaging ready**
   independently. Record the plan, model pool, observation time and reset if given.
3. Use an isolated test chat. Explicitly request one short message and reply; inspect
   the exact destination and receipt. A visible session is not proof of delivery.
4. Test one ordinary clarification via Motchi; answer it and confirm the same agent
   continues. Dismissal is not an answer. Unsupported permissions stay in their owner.
5. Assign roles only after the relevant route passes. Keep automatic dispatch off
   until that test. Unknown or exhausted quota must not trigger paid API fallback.

Fixed advertised limits cannot measure remaining allowance: other sessions share
pools, models cost different amounts, and offers change. Show the provider's actual
remaining data and reset, or Unknown. Motchi cannot reconstruct a reliable universal
Free quota by counting observed messages.

## Evidence and official plan sources

Source capabilities come from Motchi's pinned Agent HUD registry and delivery enum,
plus Motchi's Hermes bridge and cooperative MCP. Targeted live checks span 18–21 November 2026; historical
usage values are evidence only, not a recipient's current quota.

- [Pinned 33-entry registry](https://github.com/jazzenchen/agent-hud-open/blob/d14bc43fe117f2f5d4e9143d5ebcf92c62225a66/src/crates/agents/src/agent.rs)
- [Pinned four-provider delivery adapter](https://github.com/jazzenchen/agent-hud-open/blob/d14bc43fe117f2f5d4e9143d5ebcf92c62225a66/src/crates/platform/src/delivery/mod.rs)
- [Claude Code authentication and eligible accounts](https://code.claude.com/docs/en/authentication)
- [Copilot plans, including Free and CLI/app access](https://docs.github.com/en/copilot/get-started/plans)
- [Copilot CLI setup](https://docs.github.com/en/copilot/how-tos/copilot-cli/cli-getting-started)
- [Cursor plans](https://cursor.com/docs/account/pricing)
- [Antigravity baseline and paid refresh windows](https://antigravity.google/docs/plans)
- [Qwen Code authentication](https://qwenlm.github.io/qwen-code-docs/en/users/configuration/auth/)
- [Hermes project and provider setup](https://github.com/NousResearch/hermes-agent)
- [Codex pricing](https://developers.openai.com/codex/pricing) and [authentication](https://developers.openai.com/codex/auth): these pages returned HTTP 403 during this audit, so they did not establish current Free eligibility. Confirm it in the official client/account.

Successful official page retrieval verifies the published plan description; it
does not verify a particular user's account, region, entitlement or Motchi adapter.

See [Paper Plane routes](../../../docs/PAPER_PLANE_ROUTES.md) for the Claude Desktop/OpenCode setup, separate file-access checks, and v0.6.9 port boundaries. These connection checks do not upgrade the pinned host or qualify a new release package.
