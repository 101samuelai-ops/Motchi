import type { Quota, Snapshot } from "@agent-hud/protocol";

export const geminiAgyId = "gemini-agy";
export const geminiAgyName = "Gemini agy";

export function isAgyAccount(account: NonNullable<Snapshot["accounts"]>[number]) {
  return account.source === "antigravity_cli" ||
    (account.provider === "antigravity" && account.label === "Antigravity CLI");
}

export function isAgyQuota(quota: Quota) {
  return quota.source === "antigravity_cli" ||
    (quota.vendor === "antigravity" && quota.account === "Antigravity CLI");
}

/** Gemini agy's HUD badge and ring track Gemini model windows, not 3rd-party
 * Claude/GPT buckets, so exhausting Claude/GPT does not mark Gemini as ended. */
export function geminiAgyPrimaryQuotas(quotas: readonly Quota[]): Quota[] {
  const gemini = quotas.filter(quota =>
    quota.id.includes(":gemini-") || /\bgemini\b/i.test(quota.name));
  return gemini.length ? gemini : [...quotas];
}

export function geminiAgyHUD(snapshot: Snapshot, installed: boolean): Snapshot {
  if (snapshot.settings.geminiAgyEnabled === false) {
    return {
      ...snapshot,
      quotas: snapshot.quotas.filter(quota => !isAgyQuota(quota)),
      accounts: snapshot.accounts?.filter(account => !isAgyAccount(account)),
    };
  }
  const quotas = snapshot.quotas.map(quota => isAgyQuota(quota)
    ? { ...quota, vendor: geminiAgyId } : quota);
  if (!installed && !quotas.some(quota => quota.vendor === geminiAgyId) &&
      !snapshot.settings.antigravityCliSettings?.length) return snapshot;
  const provider = { id: geminiAgyId, name: geminiAgyName, detected: true,
    enabled: true, notice: null, sessions: 0 };
  const accounts = snapshot.accounts?.map(account => isAgyAccount(account)
    ? { ...account, provider: geminiAgyId } : account);
  return { ...snapshot, quotas, accounts, providers: [...snapshot.providers, provider] };
}
