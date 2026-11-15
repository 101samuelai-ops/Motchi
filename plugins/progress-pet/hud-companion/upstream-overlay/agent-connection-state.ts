/** Account readings and incoming chats have separate identities and readiness. */
import type { Provider, Snapshot } from "@agent-hud/protocol";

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
