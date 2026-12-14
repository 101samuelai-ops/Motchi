import { CircleMinus } from "lucide-react";
import { createContext, useContext, useEffect, useState } from "react";
import type { Snapshot } from "@agent-hud/protocol";
import { countdown } from "@agent-hud/ui/format";
import { useFormat } from "@agent-hud/ui/format-context";
import type { HUDVendor } from "../model";
import "./motchi-mark-status.css";

export const QuotaAccounts = createContext<Pick<Snapshot, "accounts" | "claudeDesktopFreeUntil">>({});

export function useFreeQuotaStatus(vendor: HUDVendor) {
  const { accounts, claudeDesktopFreeUntil } = useContext(QuotaAccounts);
  const { language } = useFormat();
  const [tick, refresh] = useState(0);
  const now = Date.now();
  const desktopReset = vendor.key === "claude" && claudeDesktopFreeUntil != null &&
    Number.isFinite(claudeDesktopFreeUntil) && claudeDesktopFreeUntil > now
    ? claudeDesktopFreeUntil : null;
  const exhausted = (accounts ?? []).flatMap((account) => {
    if (account.plan?.toLowerCase() !== "free" || account.stale || account.current === false)
      return [];
    const windows = vendor.quotas.flatMap((quota) => {
      if (quota.accountId !== account.id || quota.status === "stale" ||
          quota.allModels === false || (quota.usedPercent ?? 0) < 100)
        return [];
      const reset = Date.parse(quota.resetAt ?? "");
      return Number.isFinite(reset) ? (reset > now ? [reset] : []) : [null];
    });
    return windows.length ? [{ account, windows }] : [];
  });
  const nextReset = Math.min(desktopReset ?? Infinity, ...exhausted.flatMap(({ windows }) =>
    windows.filter((reset): reset is number => reset !== null),
  ));
  useEffect(() => {
    if (!Number.isFinite(nextReset)) return;
    // Refresh the downtime label when its displayed minutes change or the limit ends.
    const remaining = nextReset - Date.now();
    const delay = desktopReset === null ? remaining : (remaining % 60_000 || 60_000);
    const timer = setTimeout(() => refresh((value) => value + 1),
      Math.min(2147483647, Math.max(1, delay)));
    return () => clearTimeout(timer);
  }, [desktopReset, nextReset, tick]);

  const zh = language === "zh";
  if (desktopReset !== null) {
    const time = new Intl.DateTimeFormat(zh ? "zh-CN" : undefined,
      { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(desktopReset);
    const downtime = countdown(Math.ceil((desktopReset - now) / 60_000) * 60);
    return {
      label: zh ? "Claude Desktop 免费消息已用完" : "Claude Desktop · Out of free messages",
      details: zh ? [`剩余停用时间 ${downtime}`, `下次可用 ${time}`]
        : [`Downtime remaining ${downtime}`, `Next available ${time}`],
    };
  }
  const label = zh ? "免费额度已用完" : "Free allowance used up";
  const details = exhausted.map(({ account, windows }) => {
    const reset = windows.includes(null) ? null : Math.max(...windows.map((time) => time ?? 0));
    const time = reset === null ? null : new Intl.DateTimeFormat(
      zh ? "zh-CN" : undefined,
      { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" },
    ).format(reset);
    const status = time
      ? zh ? `重置时间 ${time}` : `Resets ${time}`
      : zh ? "重置时间未知" : "Reset time unavailable";
    return account.label ? `${account.label} · ${status}` : status;
  });
  return details.length ? { label, details } : null;
}

export function QuotaExhaustedBadge({ status }: {
  status: NonNullable<ReturnType<typeof useFreeQuotaStatus>>;
}) {
  return <CircleMinus className="motchi-quota-exhausted" data-quota-exhausted
    aria-label={status.label} role="img" size={14} strokeWidth={2.5} />;
}

export function QuotaResetTooltip({ status, id }: {
  status: ReturnType<typeof useFreeQuotaStatus>;
  id: string;
}) {
  if (!status) return null;
  return <span id={id} className="motchi-quota-tooltip" role="tooltip">
    <strong>{status.label}</strong>
    {status.details.map((line, index) => <span key={index}>{line}</span>)}
  </span>;
}
