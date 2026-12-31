import { useEffect, useState } from "react";
import { HUDArtwork } from "../HUDArtwork";
import type { HUDVendor } from "../model";
import "./gemini-mark.css";

export const geminiId = "gemini";
export const geminiName = "Gemini";

export function GeminiMark({
  vendor,
  size,
  hovered,
  animate = true,
  working = false,
  waiting = false,
}: {
  vendor: HUDVendor;
  size: number;
  hovered?: boolean;
  animate?: boolean;
  working?: boolean;
  waiting?: boolean;
}) {
  const [, tick] = useState(0);
  const now = Date.now();
  const exhausted = vendor.quotas.filter(
    (quota) =>
      quota.status !== "stale" &&
      (quota.usedPercent ?? 0) >= 100 &&
      (!quota.resetAt || Date.parse(quota.resetAt) > now),
  );
  const nextReset = Math.min(
    ...exhausted.flatMap((quota) =>
      quota.resetAt ? [Date.parse(quota.resetAt)] : [],
    ),
  );
  useEffect(() => {
    if (!Number.isFinite(nextReset)) return;
    const timer = setTimeout(
      () => tick((value) => value + 1),
      Math.min(2147483647, Math.max(1, nextReset - Date.now())),
    );
    return () => clearTimeout(timer);
  }, [nextReset]);

  const liveState = waiting
    ? "waiting"
    : working
      ? "working"
      : exhausted.length > 0
        ? "exhausted"
        : "idle";

  return (
    <span
      className="gemini-mark"
      data-gemini-state={liveState}
      data-gemini-exhausted={exhausted.length > 0 || undefined}
      data-gemini-hovered={hovered || undefined}
      data-gemini-animate={animate}
      style={{ width: size, height: size }}
    >
      <span className="gemini-art">
        <HUDArtwork source={geminiId} size={size} />
      </span>
      <span className="gemini-cloud" aria-hidden="true">
        <span className="gemini-cloud-eyes" />
      </span>
      {exhausted.length > 0 && (
        <span
          className="gemini-limit"
          role="img"
          aria-label={exhausted
            .map((quota) => `${quota.name}: 0% remaining`)
            .join(", ")}
        >
          −
        </span>
      )}
    </span>
  );
}
