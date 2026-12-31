import { useId } from "react";
import { BotMark } from "../BotMark";
import { botState } from "../bots/bot-state";
import type { HUDRect } from "../geometry";
import type { HUDVendor } from "../model";
import { QuotaExhaustedBadge, QuotaResetTooltip, useFreeQuotaStatus } from "./QuotaExhaustedBadge";
import { GeminiMark, geminiId } from "./GeminiMark";

const markSize = 24;
const gap = 7;
const step = markSize + gap;

function NotchAgentMark({ vendor, light, bots, animate, open }: {
  vendor: HUDVendor;
  light: boolean;
  bots: boolean;
  animate: boolean;
  open: (key: string) => void;
}) {
  const status = useFreeQuotaStatus(vendor);
  const tooltip = useId();
  return <button type="button" className="hud-agent-mark motchi-notch-agent"
    data-flight-mark={vendor.key}
    aria-label={vendor.name} aria-describedby={status ? tooltip : undefined} onClick={() => open(vendor.key)}>
    {vendor.key === geminiId ? (
      <GeminiMark vendor={vendor} size={18} animate={animate}
        working={vendor.working > 0} waiting={vendor.waiting > 0} />
    ) : (
      <BotMark source={vendor.name} size={18} light={light} enabled={bots}
        state={botState({ look: vendor.waiting ? "permission" : vendor.working ? "plain" : "idle" })} />
    )}
    {status && <QuotaExhaustedBadge status={status} />}
    <QuotaResetTooltip status={status} id={tooltip} />
  </button>;
}

export function NotchAgentMarks({ strip, width, vendors, light, bots, animate, wings, open }: {
  strip: HUDRect;
  width: number;
  vendors: HUDVendor[];
  light: boolean;
  bots: boolean;
  animate: boolean;
  wings: { head: number; tail: number };
  open: (key: string) => void;
}) {
  const right = strip.x + strip.width + wings.tail + 13;
  // Leave room for the Motchi touch target on the left of the camera housing.
  const left = strip.x - Math.max(64, wings.head + 13);
  const rightColumns = Math.max(0, Math.floor((width - right - 6 + gap) / step));
  const leftColumns = Math.max(0, Math.floor((left - 6 + gap) / step));
  const rightCount = leftColumns ? Math.max(rightColumns, vendors.length - leftColumns) : vendors.length;
  const top = strip.y + Math.max(0, (strip.height - markSize) / 2);
  const renderSide = (side: "left" | "right", items: HUDVendor[], columns: number, x: number) => {
    if (!items.length || !columns) return null;
    const tracks = Math.min(columns, items.length);
    const rowWidth = tracks * step - gap;
    return <div className="motchi-notch-agents" data-side={side}
      style={{ left: side === "right" ? x : x - rowWidth, top, gap,
        gridTemplateColumns: `repeat(${tracks}, ${markSize}px)` }}>
      {items.map((vendor) => <NotchAgentMark key={vendor.key} vendor={vendor}
        light={light} bots={bots} animate={animate} open={open} />)}
    </div>;
  };
  return <>
    {renderSide("right", vendors.slice(0, rightColumns ? rightCount : 0), rightColumns, right)}
    {renderSide("left", vendors.slice(rightColumns ? rightCount : 0), leftColumns, left)}
  </>;
}
