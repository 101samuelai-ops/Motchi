/** Account readings and incoming chats have separate identities and readiness. */
import type { Provider, Snapshot } from "@agent-hud/protocol";
import type { Text } from "../SettingsPrimitives";

export function freeLinkLabel(agent: string, t: Text) {
  switch (agent) {
    case "claude":
    case "claude-desktop":
      return {
        label: t("Desktop Free tested", "桌面免费版已验证"),
        detail: t("Claude Desktop Free passed a local MCP round trip. Claude Code requires eligible Code access.",
          "Claude 桌面免费版已通过本地 MCP 往返测试。Claude Code 需要符合条件的 Code 使用权限。"),
      };
    case "codex":
      return {
        label: t("Free · native route", "免费版 · 原生连接"),
        detail: t("Local Codex is included with ChatGPT Free. Motchi supports native handoffs. A Free-account round trip is still pending.",
          "ChatGPT 免费版包含本地 Codex。Motchi 支持原生交接，免费账户往返测试尚未完成。"),
      };
    case "antigravity":
      return {
        label: t("Free · CLI MCP option", "免费版 · CLI MCP 可用"),
        detail: t("Google offers a free Individual plan. Qualify free handoffs through the official Antigravity CLI's local MCP tools. The legacy IDE route has separate restrictions.",
          "Google 提供免费个人套餐。使用官方 Antigravity CLI 的本地 MCP 工具验证免费交接。旧版 IDE 路线另有限制。"),
      };
    case "copilot":
      return {
        label: t("Free · MCP route", "免费版 · MCP 连接"),
        detail: t("Copilot Free includes the CLI, which supports local MCP. Motchi verified a round trip on an educational account. Ordinary Free still needs a live test.",
          "Copilot 免费版包含支持本地 MCP 的 CLI。Motchi 已验证教育账户的往返连接，普通免费账户仍需实测。"),
      };
    case "gemini-agy":
      return {
        label: t("Free · MCP route", "免费版 · MCP 连接"),
        detail: t("Antigravity CLI supports local MCP. Connect a mailbox in the signed-in CLI and check its model allowance. A Free-account round trip is still pending.",
          "Antigravity CLI 支持本地 MCP。请在已登录的 CLI 中连接收件箱，并检查模型额度。免费账户往返测试尚未完成。"),
      };
    case "cursor":
      return {
        label: t("Free · MCP unverified", "免费版 · MCP 未验证"),
        detail: t("A compatible Cursor Agent chat can use local MCP. Motchi has yet to verify tool access and a round trip on the Free plan.",
          "兼容的 Cursor Agent 聊天可使用本地 MCP。Motchi 尚未验证免费套餐的工具权限与纸飞机往返。"),
      };
    case "pi":
      return {
        label: t("Native port pending", "原生接入待完成"),
        detail: t("Agent HUD supports idle Pi sessions through its observer. Motchi's pinned backend lacks that adapter. Model access depends on the provider.",
          "Agent HUD 可通过观察器连接空闲的 Pi 会话。Motchi 当前后端尚未接入该适配器，模型权限取决于提供商。"),
      };
    case "trae":
    case "trae-cn":
    case "workbuddy":
    case "zcode":
    case "qoder":
    case "qoder-cn":
    case "qoder-work":
    case "kimi":
      return {
        label: t("Native port pending", "原生接入待完成"),
        detail: t("Newer Agent HUD builds support delivery through client hooks. This Motchi build lacks that native adapter.",
          "新版 Agent HUD 支持通过客户端钩子传送消息。此 Motchi 版本尚未接入该原生适配器。"),
      };
    case "opencode":
      return {
        label: t("MCP · free models vary", "MCP · 免费模型有变动"),
        detail: t("OpenCode passed a local MCP round trip with Copilot educational allowance. A tool-capable free model can use the same route when available.",
          "OpenCode 已使用 Copilot 教育额度通过本地 MCP 往返测试。可用且支持工具调用的免费模型可走同一路线。"),
      };
    case "hermes":
      return {
        label: t("MCP · local model option", "MCP · 可用本地模型"),
        detail: t("Hermes supports local MCP and local models. This route can run without a provider key using a tool-capable local model. The live local-model round trip is pending.",
          "Hermes 支持本地 MCP 与本地模型。支持工具调用的本地模型可在无需提供商密钥的情况下使用此路线。实际往返仍待验证。"),
      };
    case "kimi-desktop":
      return {
        label: t("MCP · Free unverified", "MCP · 免费版未验证"),
        detail: t("Kimi Work supports local MCP. Motchi verified its mailbox protocol in isolation, and the live task still needs available account allowance.",
          "Kimi Work 支持本地 MCP。Motchi 已单独验证收件箱协议，实际任务仍需账户有可用额度。"),
      };
    case "openclaw":
    case "omp":
    case "kilo":
    case "cline":
    case "roo-code":
    case "goose":
      return {
        label: t("Provider-dependent", "取决于提供商"),
        detail: t("Account, API key or local model eligibility depends on the configured client and provider.",
          "账户、API 密钥或本地模型的使用资格取决于配置的客户端和提供商。"),
      };
    case "glm":
    case "minimax":
    case "ark":
      return {
        label: t("Model plan only", "仅模型套餐"),
        detail: t("Paper Planes are addressed to the chat client that uses this model plan.",
          "纸飞机发送给使用此模型套餐的聊天客户端。"),
      };
    case "qwen":
      return {
        label: t("Paid Qwen sign-in", "通义登录需付费"),
        detail: t("Qwen Code OAuth requires Plus or Pro. Other model providers have their own eligibility.",
          "Qwen Code 的 OAuth 登录需要 Plus 或 Pro。其他模型提供商有各自的使用条件。"),
      };
    default:
      return {
        label: t("Free unverified", "免费版未验证"),
        detail: t("Paper Plane compatibility on a free account is unverified for this client.",
          "此客户端使用免费账户收发纸飞机的能力尚未验证。"),
      };
  }
}

export function observedAt(value: string | null | undefined): number | null {
  if (!value) return null;
  const at = Date.parse(value);
  return Number.isFinite(at) ? at : null;
}
export function recentReading(value: string | null | undefined, now: number): boolean {
  const at = observedAt(value);
  return at !== null && at <= now + 60_000 && now - at < 15 * 60_000;
}
export function accountView(snapshot: Snapshot, source: Provider, now = Date.now()) {
  const providers = new Set([source.id, source.accountStatus?.webSignIn?.provider].filter(Boolean));
  const all = (snapshot.accounts ?? []).filter(a => providers.has(a.provider));
  const accounts = all.filter(a => a.current !== false);
  const retired = new Set(all.filter(a => a.current === false).map(a => a.id));
  const windows = snapshot.quotas.filter(q => providers.has(q.vendor) && (!q.accountId || !retired.has(q.accountId)));
  const balances = snapshot.billing.filter(b => providers.has(b.vendor) && (!b.accountId || !retired.has(b.accountId)));
  const signedOut = source.accountStatus?.failure === "signedOut";
  const failed = source.accountStatus?.status === "error";
  const freshAccount = accounts.some(a => !a.stale && recentReading(a.checkedAt, now));
  const linked = source.enabled && !signedOut && !failed && freshAccount;
  const quotaFresh = (q: typeof windows[number]) => !signedOut && !failed && q.status !== "stale"
    && recentReading(q.observedAt, now)
    && (!q.resetAt || (observedAt(q.resetAt) ?? 0) > now)
    && (!q.accountId || accounts.some(a => a.id === q.accountId && !a.stale && recentReading(a.checkedAt, now)));
  const sessions = snapshot.sessions.filter(s => s.source === source.id);
  const hook = snapshot.connection.clientHooks?.clients?.find(c => c.source === source.id);
  const questions = snapshot.approvals.filter(q => q.source === source.id && q.kind === "question");
  return { accounts, windows, balances, signedOut, linked, quotaFresh, sessions, hook, questions,
    canManageAccount: !signedOut && accounts.some(a=>observedAt(a.checkedAt)!==null),
    live: source.enabled && snapshot.sourcePreferences?.[source.id]?.live !== false,
    accountLabel: !source.enabled ? "Monitoring off" : signedOut ? "Sign in again" : linked ? "Account linked"
      : accounts.length ? "Account needs refresh" : "No account linked",
    quotaLabel: windows.some(q => quotaFresh(q) && typeof q.usedPercent === "number" && Number.isFinite(q.usedPercent) && q.usedPercent >= 0 && q.usedPercent <= 100)
      ? "Limits available" : windows.length ? "Last reported limits" : balances.length ? "Balance reported" : "Limits unavailable",
  };
}

/** Setup evidence only: never an execution entitlement or permission grant.
 * An expired quota does not discard an established client/API configuration. */
export function configurationAccess(snapshot: Snapshot, source: Provider, now = Date.now()) {
  const view = accountView(snapshot, source, now);
  if (source.id === "hermes" && source.discovery?.configured) return {ready:true, label:"Existing desktop Hermes configuration · Portal account is separate"};
  if (view.signedOut) return {ready:false, label:"Sign in again before changing this agent’s settings."};
  const knownAccount = view.accounts.some(a => {
    const at = observedAt(a.checkedAt);
    return at !== null && at <= now + 60_000;
  });
  if (knownAccount) return {ready:true, label:view.linked ? "Account connected" : "Previously connected account · refresh its current limits"};
  if (source.accountStatus?.configured) return {ready:true, label:"Saved API credentials · usage depends on the provider’s reading"};
  if (source.discovery?.configured) return {ready:true, label:"Existing client configuration · account entitlement and limits are not verified"};
  return {ready:false, label:"Connect an account, or configure this agent’s API/local provider in its official client, then refresh."};
}

/** Report the provider's native allowance without converting credits to tokens. */
export function allowanceText(q: Snapshot["quotas"][number]): string {
  const n = (q as typeof q & {nativeUsage?: {used:number;capacity:number;unit:string}}).nativeUsage;
  if (n && ["credits", "requests"].includes(n.unit) && Number.isFinite(n.capacity) && n.capacity > 0 && Number.isFinite(n.used)
      && n.used >= 0 && n.used <= n.capacity) {
    const format = (v: number) => Number(v.toFixed(2)).toLocaleString();
    return `${format(n.capacity - n.used)} of ${format(n.capacity)} ${n.unit} remaining`;
  }
  const used = q.usedPercent;
  return typeof used === "number" && Number.isFinite(used) && used >= 0 && used <= 100
    ? `${Number((100 - used).toFixed(1))}% remaining` : "Remaining unavailable";
}

/** Recent local history, never an account-wide subscription meter. Parent rows
 * already include child usage; count each visible tree once. */
export function observedUsage(snapshot: Snapshot, provider: string) {
  const sessions=snapshot.sessions.filter(s=>s.source===provider);
  const ids=new Set(sessions.map(s=>s.id));
  const roots=sessions.filter(s=>!s.parentId||!ids.has(s.parentId));
  const tokens=roots.reduce((sum,s)=>sum+(Number.isFinite(s.tokens)&&s.tokens>=0?s.tokens:0),0);
  const checked=sessions.map(s=>observedAt(s.lastMessageAt??s.updatedAt)).filter((v):v is number=>v!==null);
  return {chats:sessions.length,tokens,lastActivity:checked.length?Math.max(...checked):null};
}

export const claudeFreePolicy = {
  url:"https://support.claude.com/en/articles/8114491-get-started-with-claude#h_9498037714",
  text:"Claude Free has a session limit that resets every five hours. Its message allowance varies with demand, and other limits may apply. Claude publishes no fixed message or token total.",
  checked:"2026-11-15",
};
