// LOCKED-UI: simple-bot-icon (see docs/ui-design/UI_LOCK.md — do not alter without explicit user request)
import type { CSSProperties } from "react";
import { AGENT_ARTWORK, MOTCHI_HUB_ICON } from "./agentArtwork";

declare global {
  interface Window {
    MOTCHI_AGENT_ARTWORK?: Record<string, string>;
  }
}

export interface AgentBrand {
  artworkKey: string;
  color: string;
  label: string;
  darkInk?: boolean;
}

const AGENT_BRANDS: Record<string, AgentBrand> = {
  claude: { artworkKey: "claude", color: "#D97757", label: "Claude", darkInk: false },
  codex: { artworkKey: "chatgpt", color: "#10A37F", label: "Codex", darkInk: true },
  chatgpt: { artworkKey: "chatgpt", color: "#10A37F", label: "Codex", darkInk: true },
  antigravity: { artworkKey: "antigravity", color: "#4285F4", label: "Antigravity", darkInk: false },
  gemini: { artworkKey: "antigravity", color: "#4285F4", label: "Gemini", darkInk: false },
  hermes: { artworkKey: "hermes", color: "#F472B6", label: "Hermes", darkInk: true },
  cursor: { artworkKey: "cursor", color: "#38BDF8", label: "Cursor" },
  opencode: { artworkKey: "opencode", color: "#94A3B8", label: "OpenCode" },
  qwen: { artworkKey: "qwen", color: "#615CED", label: "Qwen" },
  deepseek: { artworkKey: "deepseek", color: "#4D6BFE", label: "DeepSeek" },
  kimi: { artworkKey: "kimi", color: "#8B7CF6", label: "Kimi" },
  copilot: { artworkKey: "copilot", color: "#93C5FD", label: "Copilot" },
  motchi: { artworkKey: "motchi", color: "#E2E8F0", label: "Motchi" },
};

export function resolveAgentBrand(agent: string): AgentBrand {
  const key = agent.trim().toLowerCase().replace(/^@/, "");
  if (AGENT_BRANDS[key]) return AGENT_BRANDS[key];
  for (const [alias, brand] of Object.entries(AGENT_BRANDS)) {
    if (key.includes(alias)) return brand;
  }
  return { artworkKey: key, color: "#A78BFA", label: agent || "Agent" };
}

export type AgentMotionState = "idle" | "speaking" | "verifying" | "waiting" | "approved" | "failed";

const STATE_OUTLINE: Record<AgentMotionState, { border: string; glow?: string }> = {
  idle: { border: "rgba(255,255,255,0.12)" },
  approved: { border: "#34d399", glow: "0 0 0 3px rgba(52,211,153,0.22)" },
  failed: { border: "#fb7185", glow: "0 0 0 3px rgba(251,113,133,0.26)" },
  verifying: { border: "#38bdf8", glow: "0 0 0 3px rgba(56,189,248,0.22)" },
  waiting: { border: "#fbbf24", glow: "0 0 0 3px rgba(251,191,36,0.24)" },
  speaking: { border: "#a78bfa", glow: "0 0 0 3px rgba(167,139,250,0.28)" },
};

export interface SimpleBotIconProps {
  agent: string;
  size?: number;
  framed?: boolean;
  speaking?: boolean;
  state?: AgentMotionState;
  className?: string;
}

/**
 * Renders the canonical Motchi Hub agent mark from window.MOTCHI_AGENT_ARTWORK
 * (hud-agent-artwork.js) with unified Simple Mode state outlines (approved green,
 * failed red, verifying cyan, waiting amber, speaking brand/violet, idle hairline).
 */
export function SimpleBotIcon({
  agent,
  size = 18,
  framed = false,
  speaking = false,
  state,
  className = "",
}: SimpleBotIconProps) {
  const brand = resolveAgentBrand(agent);
  const resolvedState: AgentMotionState = state ?? (speaking ? "speaking" : "idle");
  const outline = STATE_OUTLINE[resolvedState];
  const src =
    brand.artworkKey === "motchi"
      ? MOTCHI_HUB_ICON
      : (typeof window !== "undefined" ? window.MOTCHI_AGENT_ARTWORK?.[brand.artworkKey] : undefined) ??
        AGENT_ARTWORK[brand.artworkKey];

  const cssState =
    resolvedState === "speaking"
      ? "talking"
      : resolvedState === "waiting"
        ? "thinking"
        : resolvedState;

  const iconEl = src ? (
    <img
      src={src}
      alt=""
      aria-hidden="true"
      width={size}
      height={size}
      className={`mh3-bot-img${brand.darkInk ? " is-dark-ink" : ""}`}
      style={{
        width: size,
        height: size,
        borderRadius: Math.max(3, Math.round(size * 0.24)),
        objectFit: "contain",
        display: "block",
      }}
    />
  ) : (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      style={{ display: "block" }}
    >
      <rect
        x="3.5"
        y="4.5"
        width="17"
        height="15"
        rx="5"
        stroke={brand.color}
        strokeWidth="1.9"
        fill={`${brand.color}1f`}
      />
      <circle cx="9.5" cy="12" r="1.5" fill={brand.color} />
      <circle cx="14.5" cy="12" r="1.5" fill={brand.color} />
      <path d="M12 2.5v2" stroke={brand.color} strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );

  if (!framed) {
    return (
      <span
        className={`mh3-bot ${className}`.trim()}
        data-agent-state={cssState}
        data-agent-id={brand.artworkKey}
        style={{ width: size, height: size }}
      >
        {iconEl}
      </span>
    );
  }

  const box = size + 12;
  const borderCol = resolvedState === "speaking" ? brand.color : outline.border;
  const frameStyle: CSSProperties = {
    width: box,
    height: box,
    borderRadius: Math.round(box * 0.3),
    border: `1.5px solid ${borderCol}`,
    boxShadow: resolvedState === "speaking" ? `0 0 0 3px ${brand.color}38` : outline.glow,
    background: "#14171f",
    display: "grid",
    placeItems: "center",
    flexShrink: 0,
  };

  return (
    <span
      className={`mh3-bot ${className}`.trim()}
      data-agent-state={cssState}
      data-agent-id={brand.artworkKey}
      style={frameStyle}
      title={`${brand.label} (${resolvedState})`}
    >
      {iconEl}
    </span>
  );
}
