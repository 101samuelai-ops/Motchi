// LOCKED-UI: simple-bot-icon (see docs/ui-design/UI_LOCK.md — do not alter without explicit user request)
import { useEffect, useState, type CSSProperties } from "react";
import { BotMark } from "@agent-hud/app/extension";
import { MOTCHI_HUB_ICON } from "./agentArtwork";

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
  available?: boolean;
  className?: string;
}

function usePageVisible(): boolean {
  const [visible, setVisible] = useState(
    () => (typeof document === "undefined" ? true : !document.hidden),
  );
  useEffect(() => {
    if (typeof document === "undefined") return;
    const onVis = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);
  return visible;
}

/**
 * Renders the canonical animated Simple Mode BotMark from @agent-hud/hud
 * (with full BotActor/ClawdActor motions, eyes, and hover reactions, auto-paused
 * when the window is hidden or an agent is unavailable) plus Motchi Hub state rings.
 */
export function SimpleBotIcon({
  agent,
  size = 18,
  framed = false,
  speaking = false,
  state,
  available = true,
  className = "",
}: SimpleBotIconProps) {
  const pageVisible = usePageVisible();
  const brand = resolveAgentBrand(agent);
  const resolvedState: AgentMotionState = state ?? (speaking ? "speaking" : "idle");
  const outline = STATE_OUTLINE[resolvedState];
  const markState =
    resolvedState === "speaking" || resolvedState === "verifying"
      ? "working"
      : resolvedState === "waiting"
        ? "asking"
        : resolvedState === "approved"
          ? "done"
          : "idle";

  const cssState =
    resolvedState === "speaking"
      ? "talking"
      : resolvedState === "waiting"
        ? "thinking"
        : resolvedState;

  const iconEl =
    brand.artworkKey === "motchi" ? (
      <img
        src={MOTCHI_HUB_ICON}
        alt=""
        aria-hidden="true"
        width={size}
        height={size}
        className="mh3-bot-img"
        style={{
          width: size,
          height: size,
          borderRadius: Math.max(3, Math.round(size * 0.24)),
          objectFit: "contain",
          display: "block",
        }}
      />
    ) : (
      <BotMark
        source={brand.artworkKey}
        size={Math.max(size, 16)}
        state={markState}
        staysBot
        enabled={pageVisible && available}
      />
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
