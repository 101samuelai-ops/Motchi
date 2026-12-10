import { useEffect, useState } from "react";
import { HUDArtwork } from "../HUDArtwork";
import type { HUDVendor } from "../model";
import { geminiAgyId, geminiAgyPrimaryQuotas } from "./GeminiAgyQuota";
import "./gemini-agy-mark.css";

export function GeminiAgyMark({ vendor, size, hovered, animate = true }: {
  vendor: HUDVendor;
  size: number;
  hovered?: boolean;
  animate?: boolean;
}) {
  const [, tick] = useState(0);
  const now = Date.now();
  const exhausted = geminiAgyPrimaryQuotas(vendor.quotas).filter(quota =>
    quota.status !== "stale" && (quota.usedPercent ?? 0) >= 100 &&
    (!quota.resetAt || Date.parse(quota.resetAt) > now));
  const nextReset = Math.min(...exhausted.flatMap(quota =>
    quota.resetAt ? [Date.parse(quota.resetAt)] : []));
  useEffect(() => {
    if (!Number.isFinite(nextReset)) return;
    const timer = setTimeout(() => tick(value => value + 1),
      Math.min(2147483647, Math.max(1, nextReset - Date.now())));
    return () => clearTimeout(timer);
  }, [nextReset]);

  return <span className="gemini-agy-mark" data-agy-exhausted={exhausted.length > 0 || undefined}
    data-agy-hovered={hovered || undefined} data-agy-animate={animate}
    style={{ width: size, height: size }}>
    <span className="gemini-agy-art"><HUDArtwork source={geminiAgyId} size={size} /></span>
    <span className="gemini-agy-cloud" aria-hidden="true">
      <span className="gemini-agy-cloud-eyes" />
    </span>
    {exhausted.length > 0 && <span className="gemini-agy-limit" role="img"
      aria-label={exhausted.map(quota => `${quota.name}: 0% remaining`).join(", ")}>−</span>}
  </span>;
}
