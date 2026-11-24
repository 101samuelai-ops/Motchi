import type { Quota, Snapshot } from "@agent-hud/protocol";

export const geminiAgyId = "gemini-agy";
export const geminiAgyName = "Gemini agy";

export function isAgyQuota(quota: Quota) {
  return quota.source === "antigravity_cli" ||
    (quota.vendor === "antigravity" && quota.account === "Antigravity CLI");
}

export function geminiAgyHUD(snapshot: Snapshot, installed: boolean): Snapshot {
  if (snapshot.settings.geminiAgyEnabled === false) {
    return {
      ...snapshot,
      quotas: snapshot.quotas.filter(quota => !isAgyQuota(quota)),
      accounts: snapshot.accounts?.filter(account => account.source !== "antigravity_cli" &&
        !(account.provider === "antigravity" && account.label === "Antigravity CLI")),
    };
  }
  const quotas = snapshot.quotas.map(quota => isAgyQuota(quota)
    ? { ...quota, vendor: geminiAgyId } : quota);
  if (!installed && !quotas.some(quota => quota.vendor === geminiAgyId) &&
      !snapshot.settings.antigravityCliSettings?.length) return snapshot;
  const provider = { id: geminiAgyId, name: geminiAgyName, detected: true,
    enabled: true, notice: null, sessions: 0 };
  const accounts = snapshot.accounts?.map(account => account.source === "antigravity_cli" ||
    (account.provider === "antigravity" && account.label === "Antigravity CLI")
    ? { ...account, provider: geminiAgyId } : account);
  return { ...snapshot, quotas, accounts, providers: [...snapshot.providers, provider] };
}
