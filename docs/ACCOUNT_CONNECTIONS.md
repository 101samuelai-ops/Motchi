# Account connections and limits

For the per-agent free-plan audit, complete client inventory and proposed
paper-plane integration flow, see [Free-plan connections](FREE_PLAN_CONNECTIONS.md).

Motchi HUD Settings → Agents now puts account access alongside the existing API
credential controls. These are distinct billing methods. A consumer chat login
is not automatically permission to use that vendor's API or coding agent.

## Account state and sign-out

A linked account replaces Sign in with its official sign-out control and Refresh
account. GitHub uses the interactive GitHub CLI logout flow; apps such as Claude
open their own account controls. Signing out may affect other tools sharing that
login. Opening the client does not itself confirm sign-out. Motchi never deletes
credentials to simulate it.

Claude desktop and Claude Code can have separate accounts. A successful desktop
account response remains linked even if Claude returns no readable usage windows,
including the observed Free desktop session. Its remaining allowance stays unknown.
A 401/403 quota refusal is reported as such, not as a missing Claude Code engine.
During an outage, saved desktop metadata may show **Desktop account detected**;
this is weaker evidence than a verified sign-in and does not unlock roles or imply
usable quota. A website chat account does not grant Claude Code entitlement.

Current allowance appears beside the connection controls. Provider-reported credits
or requests show the remaining quantity and capacity; unknown capacity falls back
to a valid percentage. These quantities are not converted into model tokens.

## Codex / Motchi conversation

Settings → Agents → Codex → Motchi conversation connection offers:

- **Configured provider / API**: the existing Codex provider and model configuration.
- **Sign in with ChatGPT**: official Codex app-server OAuth in a separate local
  `accounts/codex-chatgpt` profile under Motchi's application-support directory.
  Codex owns the credentials. Motchi does not copy existing auth files or accept
  a pasted access token. The browser opens only after the user's Sign in action.
- **Use account for Motchi**: selects that account for the next read-only Motchi
  discussion turn and adds its profile to the HUD's existing Codex account reader.
  **Show in HUD** can add quota monitoring without selecting the account for chat.
- **Use configured provider**: switches Motchi back without deleting either login
  or the previous API configuration.

Switching is refused while Motchi is answering. Existing agent conversations keep
their exact provider, account, request identities and approval owners. This control
changes Motchi's discussion engine; it does not migrate or reauthenticate existing
agent tasks. Recent discussion context still follows the existing bounded replay.
An expired account produces an error, never a silent fallback to paid API billing.
No API requests, work or microphone capture are initiated by selecting a method.

The public account projection contains plan, account label, observation time and
reported windows only. Remaining percentage is 100 minus a valid reported used
percentage; absent, malformed or failed readings remain unavailable. A model pool
is kept separate from other pools. Switching profiles does not pool allowances.

## Other agents

Settings → Agents now provides **Sign in**, **Link account and refresh**, a
**Setup guide**, account/limit status and an **Incoming messages** section.
Authentication remains with the official client; Motchi opens only fixed client
commands or verified app destinations after the user clicks Sign in.

| Agent | Sign-in control |
| --- | --- |
| Claude | Official `claude auth login` when the Code engine exists; otherwise the installed Claude app. The account reader still needs the Code engine. |
| GitHub Copilot | Official `gh auth login --hostname github.com --web`. This connects the GitHub identity used by the existing quota reader, whose first credential source is GitHub CLI. It does not install or sign in a separate Copilot execution session. |
| Cursor / Antigravity | Opens the installed official app for its account login. Antigravity must stay running for its service reading. |
| Hermes | Official `hermes auth add nous --type oauth`, adding a Nous Portal credential without selecting a different model provider. Other Hermes backends retain their own accounts. |
| Qwen Code | Opens the installed client, where `/auth` starts its official account flow. Current docs require Plus/Pro; Motchi has no Qwen subscription quota reader yet. |
| Windsurf / TRAE | Opens the installed app. Windsurf has no standalone adapter in this pinned registry; TRAE website quota login remains separate from client execution. |
| Qoder / Qoder CN / QoderWork / TRAE / TRAE CN / WorkBuddy | Existing **Quota sign-in** controls use the provider's own website in the HUD's isolated sign-in window. They connect usage readings only. |

Missing clients show setup guidance and disable the unavailable launch. Existing
accounts can still be linked/refreshed. No client is installed automatically.
Other providers retain their supported API/account forms and explicit unavailable
states; no universal OAuth or quota implementation is claimed.

Sign in and Link account and refresh start up to two minutes of checks while that
settings page remains active. Stop checking stops this polling, not the official
client's login. For Copilot, either action enables the existing GitHub quota reader
with visible explanatory text. Linking also restores Live status if disabled; it
does not change completion-reminder preferences, permission opt-ins or hook trust.
Simply visiting a page does not start login or enable quota access.

The returned account identity and its own quota windows are displayed together.
Retired-account windows are excluded; signed-out/error readings cannot look fresh.
Readings older than 15 minutes or past their reset are marked **Last reported**.
Balances remain distinct from subscription allowances, including free accounts.

Incoming status lists exact recent client chats, installed/active callback state,
supported pending questions and counts of results already received by Motchi.
It uses the existing conversation receiver and original question owners. Current
session logs generally do not establish an account-to-chat billing association;
the UI does not invent one from the visible account. Copilot, Cursor, Qwen and
Hermes native clarification questions still lack Claude/Codex reply parity.
Connection settings opens Agent plugins without silently changing its switches.

Existing upstream account readers supply plans, percentages, reset times and
freshness. Account display does not imply message delivery or execution support.
Quota-only website sign-in is labeled separately: it reads limits but cannot
stand in for the agent's own execution login. Free or paid clients can coordinate
through the existing message queue when their exact chat supports that route.
Unsupported providers continue to show unavailable; no screen-scraped password,
subscription-to-API proxy, undocumented token exchange or universal login is added.

## Plan evidence reviewed 2026-11-14

| Agent | Free / baseline | Paid | Source and remaining-usage rule |
| --- | --- | --- | --- |
| Codex | The installed official protocol recognizes a `free` plan; that enum alone does not prove current access eligibility. | The signed-in account reports its plan and usage windows. | [Official authentication](https://developers.openai.com/codex/auth) and [pricing](https://developers.openai.com/codex/pricing) returned HTTP 403 in this environment, so no unverified static entitlement or message cap is claimed. Codex CLI 0.163.0 generated protocol schemas and a real signed-out `account/read` check verify the implemented API. |
| Claude Code | The official authentication page does not list the free Claude chat plan as a subscription login for Code. | Pro, Max, Ultra, Teams and Enterprise are listed. Console login/API billing is a separate route. | [Authentication](https://code.claude.com/docs/en/authentication), fetched successfully. Usage depends on account/model/context; use the installed client's authenticated reader rather than inventing a fixed message count. |
| GitHub Copilot | Free/Student have credit allowances; free access has feature/model restrictions. | Pro, Pro+, Max, Business and Enterprise have different credit allowances and policies. | [Plans](https://docs.github.com/en/copilot/get-started/plans), fetched successfully. HUD reads the actual account, including free educational quotas; the observed capacity is account-specific, not a global free-plan promise. |
| Cursor | Free Agent/Chat usage is limited. | Current plans include a weekly pool; legacy plans may retain monthly pools. Third-party models and additional credits depend on tier. | [Pricing](https://cursor.com/docs/account/pricing), fetched successfully. Do not hardcode an old Pro request count or assume all models share identical entitlement. |
| Antigravity | Non-Pro/Ultra baseline quota refreshes weekly. | Pro and Ultra have larger quotas with five-hour refreshes and weekly restrictions; additional AI credits are distinct. | [Plans](https://antigravity.google/docs/plans), fetched successfully. The provider describes task/capacity-dependent limits; read its model windows. |

Plan pages and offers change. The UI links to official details and always treats
a fresh account reading as the evidence for remaining allowance. Other providers'
current free/paid eligibility has not been independently qualified in this update.
API token totals, list-price cost estimates, and subscription limits are never
converted into one another.

## Verification boundaries

Tests use synthetic OAuth/status responses, an isolated signed-out official CLI,
mocked browser transports and temporary files. They verify URL restrictions,
profile isolation, no inherited OpenAI key override, cancellation, exact login
completion identity, free/unknown/exhausted/multiple limit pools, mode persistence,
closed-service handling, live draft preservation and built-HUD controls.
Real user OAuth completion and subscription-backed model output require the user
to sign in; they are not claimed as tested. The microphone remains paused.

The account-linking increment was installed as a HUD-only update on 2026-11-14.
Eight account-state tests, eight native tests, TypeScript, frontend/native builds,
the built-interface flow and strict signatures pass. A live check of the existing
GitHub account returned `free_educational_quota`, 0% used, reset
2026-12-01T00:00:00Z, observed 2026-11-14T15:54:30Z. This is that account's reading,
not a general free-tier capacity promise. No Copilot chat was observed, and no
new OAuth login, model turn or message was sent. The native companion kept its
process and all 75 resources/cache hashes; saved state and microphone Pause remain.

## Connection-first setup — 0.20.0

Settings → Agents now presents Connect, Account limits/recent client history, then
Roles/settings. Account login, API credential forms, extra account homes, quota
sign-in and monitoring recovery remain reachable when ordinary configuration is
locked. Linking a disabled provider enables its monitoring before refresh. It does
not enable approval hooks or send messages.

Configuration requires an observed current account or existing saved API/client
configuration. The latter is labeled as configuration, not verified subscription
entitlement. Explicit sign-out locks new configuration. A temporary quota failure
does not discard the established setup or saved roles. Undetected/installed-only
clients cannot masquerade as signed-in accounts; old sessions alone do not unlock.

Role changes are checked again by the native settings service against a fresh HUD
projection. Unchanged saved roles are retained, and disabling/removing a role stays
possible without account access. The UI keeps unfinished role drafts. Global display,
privacy and microphone controls are not gated by an AI account. This onboarding is
not an authorization boundary against code running as the same OS user.

Conversational limit replies also reject signed-out, stale, retired-account and
passed-reset readings. They never infer remaining allowance from token usage.

## Variable limits and desktop Hermes — 2026-11-15

See [open conversation and usage](OPEN_CONVERSATION.md). Claude Free policy is
shown with its official source and review date, alongside observed local usage.
Local token history is not an account-wide remaining subscription allowance.
An old successful account reading retains account-management controls without
claiming it is a fresh authentication reading.

Hermes can use its existing local provider setup as a task agent. Its independent
Portal account is optional for credit monitoring; Portal sign-out does not erase
local-provider configuration or roles. New local tasks open Hermes’s interactive
Terminal client, preserving its credentials and approvals. Native question replies
and injection into arbitrary running Hermes desktop sessions are not implemented.

## Verified identity and local results — 0.21.1, 2026-11-17

Copilot now verifies the selected quota credential against GitHub's public profile
endpoint using its supported API version. The quota endpoint retains its own
version. A fresh allowance requires a positive profile identity from that same
credential; failed profile verification produces an identity-unavailable reading
instead of attributing it to the computer's home folder. The installed UI shows a
linked account with 200 of 200 credits remaining, resetting 2026-12-01 at 00:00 UTC.
That is 0% used and 100% remaining. This establishes the quota account, not which
account paid for historical Copilot chat execution.

The original local Hermes acceptance task completed after the user reviewed and
approved its native hook prompts. Motchi's installed bounded SQLite reader now
returns its exact final answer through the shared conversation. It requires the
observed top-level completed session, exact project and current turn timestamps;
pending, unfinished, tool and child messages cannot masquerade as the answer.
Older completion notices no longer overwrite the latest result. Trust decisions
remain in Hermes, and no new approval or arbitrary-session injection adapter is
implied. Desktop setup remains selected; Portal/account monitoring stays available.

Claude Free remains blocked in this environment: the actual browser shows
“App unavailable in region,” the desktop quota connection returns 403, and no
numeric quota/reset window is available. Free website sign-in does not establish
Claude Code execution access. Observer 0.3.0 adds a short-lived region diagnostic
without collecting account or message data on the public error page. Older error
tabs cannot refresh that status forever or override a newer authenticated account.
Its files and native receiver are updated, but Chrome's extension Reload could
not be inspected; active browser version 0.3.0 is not yet verified. No prompt,
login/logout, region bypass or numeric quota estimate was used.
