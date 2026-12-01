import { useEffect, useState, type CSSProperties } from "react";
import { Check, CircleAlert, RefreshCw } from "lucide-react";
import type { Snapshot } from "@agent-hud/protocol";
import { Button } from "@agent-hud/ui/components/button";
import type { Language } from "@agent-hud/ui/format";
import { geminiAgyId } from "../scene/GeminiAgyQuota";

type Request = { vendor?: string; started: number };
type Status = "idle" | "pending" | "fresh" | "failed";

function resultOf(snapshot: Snapshot, request: Request): Status {
  const agy = request.vendor === geminiAgyId;
  const provider = agy ? "antigravity" : request.vendor;
  const readings = snapshot.providers
    .filter(row => !provider || row.id === provider)
    .map(row => row.accountStatus)
    .filter(status => status !== undefined);
  const settled = readings.filter(status => (status.attemptedAt ?? 0) >= request.started);
  const fresh = agy
    ? snapshot.quotas.some(quota => quota.vendor === geminiAgyId && quota.status !== "stale"
      && Date.parse(quota.observedAt ?? "") >= request.started)
    : settled.some(status => status.status === "ready" && Date.parse(status.checkedAt ?? "") >= request.started);
  if (fresh) return "fresh";
  return settled.length > 0 && settled.length === readings.length ? "failed" : "pending";
}

export function RefreshUsageButton({ snapshot, vendor, language, style, refresh }: {
  snapshot: Snapshot;
  vendor?: string;
  language: Language;
  style: CSSProperties;
  refresh: (vendor?: string) => Promise<unknown>;
}) {
  const [request, setRequest] = useState<Request>();
  const [failedRequest, setFailedRequest] = useState<Request>();
  const state = !request ? "idle" : failedRequest === request ? "failed" : resultOf(snapshot, request);
  useEffect(() => {
    if (!request || state !== "pending") return;
    const timer = setTimeout(() => setFailedRequest(request), Math.max(0, request.started + 120_000 - Date.now()));
    return () => clearTimeout(timer);
  }, [request, state]);
  const zh = language === "zh";
  const label = zh ? "刷新用量" : "Refresh usage";
  const pending = state === "pending";
  const failed = state === "failed";
  const status = pending ? (zh ? "正在读取用量…" : "Refreshing usage…")
    : state === "fresh" ? (zh ? "用量已更新" : "Usage refreshed")
    : failed ? (zh ? "刷新失败，请重试" : "Refresh failed. Try again.") : "";
  const Icon = state === "fresh" ? Check : failed ? CircleAlert : RefreshCw;

  async function requestRefresh() {
    const next = { vendor, started: Date.now() };
    setRequest(next);
    try {
      await refresh(vendor);
    } catch {
      setFailedRequest(next);
    }
  }

  return <>
    <Button
      variant="ghost"
      size="icon-sm"
      aria-label={label}
      aria-busy={pending}
      title={status || label}
      disabled={pending}
      onClick={() => void requestRefresh()}
      style={style}
    >
      <Icon aria-hidden="true" style={{ width: 14, height: 14 }} strokeWidth={1.7} />
    </Button>
    <span role="status" className="sr-only">{status}</span>
  </>;
}
