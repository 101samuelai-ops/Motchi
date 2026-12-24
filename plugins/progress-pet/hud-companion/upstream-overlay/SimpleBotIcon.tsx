/**
 * Simple-Mode Reference Agentic Icons & Stationary Team Shapes for Motchi Hub.
 *
 * Mirrors Motchi Hub Simple Mode (`BotMark` / `bot-spec.ts` / `bot-eyes.ts` / `bot-signs.ts`):
 * - Uses strictly each agent's true brand color (zero unrelated decorative/status colors)
 * - Renders real agent artwork silhouettes (mask-tinted on canvas so black templates never vanish)
 *   or exact Simple-mode geometric bodies (Claude, OpenCode, DeepSeek, Cursor, rebuilt Motchi)
 * - Supports all 8 live states: idle, thinking, working, verifying, approve, not_approve, waiting, sleep
 * - Multi-agent team nodes render stationary shapes (1=circle, 2=capsule, 3=triangle, 4=square, 5+=pentagon)
 *   with SVG `stroke-dashoffset` marching-ants perimeter outlines (shape never rotates).
 */
import { useEffect, useRef } from "react";

export type AgentIconState =
  | "idle"
  | "thinking"
  | "working"
  | "verifying"
  | "approve"
  | "not_approve"
  | "waiting"
  | "sleep";

export interface SimpleAgentSpec {
  id: string;
  name: string;
  color: string;
  kind: "motchi" | "claude" | "opencode" | "deepseek" | "cursor" | "outline";
  artKey?: string;
  tint?: string | null;
  spin?: boolean;
  faceY?: number;
}

export const SIMPLE_AGENT_SPECS: Record<string, SimpleAgentSpec> = {
  motchi: { id: "motchi", name: "Motchi", color: "#E2E8F0", kind: "motchi" },
  claude: { id: "claude", name: "Claude", color: "#D97757", kind: "claude" },
  "claude-code": { id: "claude", name: "Claude", color: "#D97757", kind: "claude" },
  "claude-desktop": { id: "claude", name: "Claude", color: "#D97757", kind: "claude" },
  codex: { id: "codex", name: "Codex", color: "#10A37F", kind: "outline", artKey: "chatgpt", tint: "#10A37F", spin: true },
  openai: { id: "codex", name: "Codex", color: "#10A37F", kind: "outline", artKey: "chatgpt", tint: "#10A37F", spin: true },
  antigravity: { id: "antigravity", name: "Antigravity", color: "#4285F4", kind: "outline", artKey: "antigravity", tint: null, faceY: -0.14 },
  gemini: { id: "antigravity", name: "Gemini", color: "#4285F4", kind: "outline", artKey: "antigravity", tint: null, faceY: -0.14 },
  opencode: { id: "opencode", name: "OpenCode", color: "#F1ECEC", kind: "opencode" },
  deepseek: { id: "deepseek", name: "DeepSeek", color: "#4D6BFE", kind: "deepseek" },
  qwen: { id: "qwen", name: "Qwen", color: "#615CED", kind: "outline", artKey: "qwen", tint: null, spin: true },
  cursor: { id: "cursor", name: "Cursor", color: "#CBD5E1", kind: "cursor" },
  kimi: { id: "kimi", name: "Kimi", color: "#E2E8F0", kind: "outline", artKey: "kimi", tint: "#E2E8F0" },
  hermes: { id: "hermes", name: "Hermes", color: "#F8F8F9", kind: "outline", artKey: "hermes", tint: "#F8F8F9" },
};

export function resolveSimpleAgent(agentId: string): SimpleAgentSpec {
  const key = (agentId || "motchi").trim().toLowerCase();
  return SIMPLE_AGENT_SPECS[key] ?? {
    id: key,
    name: key.replace(/^./, (c) => c.toUpperCase()),
    color: "#E2E8F0",
    kind: "motchi",
  };
}

export function lifecycleToIconState(status: string): AgentIconState {
  switch ((status || "").toLowerCase()) {
    case "working":
    case "claimed":
    case "dispatched":
    case "active":
      return "working";
    case "verifying":
      return "verifying";
    case "completed":
    case "done":
    case "resolved":
      return "approve";
    case "failed":
    case "cancelled":
    case "struck":
      return "not_approve";
    case "blocked":
    case "uncertain":
      return "waiting";
    case "pending":
    case "ready":
      return "thinking";
    case "sleep":
    case "asleep":
      return "sleep";
    default:
      return "idle";
  }
}

const SIGN_ROWS: Record<string, readonly string[]> = {
  ellipsis: [".....", ".....", ".....", ".....", ".....", ".....", "#.#.#"],
  question: [".###.", "#...#", "....#", "..##.", "..#..", ".....", "..#.."],
  cross: [".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "....."],
  z: [".....", ".....", "#####", "...#.", "..#..", ".#...", "#####"],
  lines: [".....", "#####", ".....", "#####", ".....", "#####", "....."],
  check: [".....", "....#", "...#.", "#.#..", ".#...", ".....", "....."],
};

const tintedCache = new Map<string, HTMLCanvasElement>();
const loadedImages = new Map<string, HTMLImageElement>();

function getArtworkCanvas(artKey: string, tint: string | null | undefined): HTMLCanvasElement | null {
  const cacheKey = `${artKey}:${tint ?? "raw"}`;
  const cached = tintedCache.get(cacheKey);
  if (cached) return cached;

  const artworkMap = (window as unknown as { MOTCHI_AGENT_ARTWORK?: Record<string, string> }).MOTCHI_AGENT_ARTWORK;
  const src = artworkMap?.[artKey];
  if (!src) return null;

  let img = loadedImages.get(artKey);
  if (!img) {
    img = new Image();
    img.src = src;
    loadedImages.set(artKey, img);
  }
  if (!img.complete || !img.naturalWidth) return null;

  const off = document.createElement("canvas");
  off.width = 128;
  off.height = 128;
  const c = off.getContext("2d");
  if (!c) return null;
  c.drawImage(img, 0, 0, 128, 128);
  if (tint) {
    c.globalCompositeOperation = "source-in";
    c.fillStyle = tint;
    c.fillRect(0, 0, 128, 128);
  }
  tintedCache.set(cacheKey, off);
  return off;
}

function roundRectPath(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  if (typeof ctx.roundRect === "function") ctx.roundRect(x, y, w, h, r);
  else ctx.rect(x, y, w, h);
}

function drawSimpleEyes(
  ctx: CanvasRenderingContext2D,
  opts: { cx: number; cy: number; r: number; eyeW: number; eyeH: number; round: number; spread: number; color: string; state: AgentIconState; t: number; square?: boolean },
) {
  const { cx, cy, r, eyeW, eyeH, round, spread, color, state, t, square } = opts;
  let yaw = 0, pitch = 0, open = 1, happy = 0, crossed = 0;

  if (state === "idle") {
    const blink = t % 4.4;
    open = blink > 4.15 && blink < 4.32 ? 0.1 : 1;
    yaw = Math.sin(t * 0.7) * 0.16;
  } else if (state === "thinking") {
    yaw = Math.sin(t * 2.4) * 0.34;
    pitch = -0.18 + Math.cos(t * 2.4) * 0.08;
  } else if (state === "working") {
    yaw = Math.sin(t * 4.5) * 0.22;
    pitch = Math.sin(t * 3.0) * 0.08;
  } else if (state === "verifying") {
    yaw = Math.sin(t * 3.2) * 0.28;
    pitch = Math.sin(t * 1.6) * 0.16;
  } else if (state === "approve") {
    happy = 1;
  } else if (state === "not_approve") {
    crossed = 1;
  } else if (state === "waiting") {
    yaw = -0.15;
    pitch = -0.1;
  } else if (state === "sleep") {
    open = 0.11;
    pitch = 0.12;
  }

  const apart = spread * r * 1.9;
  for (const side of [-1, 1]) {
    const ex = cx + side * (apart / 2) + yaw * r * 0.42;
    const ey = cy + pitch * r * 0.45;
    ctx.save();
    ctx.translate(ex, ey);
    if (happy > 0.5) {
      const half = Math.max(1.8, eyeW * r * 0.9);
      const rise = half * 0.95;
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(1.4, eyeW * r * 0.65);
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(-half, rise * 0.4);
      ctx.quadraticCurveTo(0, -rise * 1.05, half, rise * 0.4);
      ctx.stroke();
    } else if (crossed > 0.5) {
      const reach = Math.max(1.8, eyeH * r * 0.34);
      ctx.strokeStyle = color;
      ctx.lineWidth = Math.max(1.4, eyeW * r * 0.6);
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(-reach, -reach); ctx.lineTo(reach, reach);
      ctx.moveTo(-reach, reach); ctx.lineTo(reach, -reach);
      ctx.stroke();
    } else {
      const w = Math.max(1.6, eyeW * r);
      const h = Math.max(w * 0.22, eyeH * r * open);
      ctx.fillStyle = color;
      roundRectPath(ctx, -w / 2, -h / 2, w, h, square ? 0 : Math.min(w, h) * round * 0.5);
      ctx.fill();
    }
    ctx.restore();
  }
}

function drawPixelSign(ctx: CanvasRenderingContext2D, signKey: string, x: number, y: number, cell: number, t: number) {
  const rows = SIGN_ROWS[signKey];
  if (!rows) return;
  const lit = Math.floor(t * 3.5) % 3;
  ctx.save();
  rows.forEach((row, ry) => {
    for (let rx = 0; rx < row.length; rx++) {
      if (row[rx] !== "#") continue;
      const isDim = signKey === "ellipsis" && rx !== lit * 2;
      const px = x + rx * cell;
      const py = y + ry * cell;
      ctx.fillStyle = "rgba(13,13,15,0.75)";
      ctx.fillRect(px - 1, py - 1, cell + 2, cell + 2);
      ctx.fillStyle = isDim ? "rgba(255,255,255,0.35)" : "#ffffff";
      ctx.fillRect(px, py, cell, cell);
    }
  });
  ctx.restore();
}

function paintSimpleBot(
  ctx: CanvasRenderingContext2D,
  agent: SimpleAgentSpec,
  state: AgentIconState,
  size: number,
  t: number,
  showRing: boolean,
  reducedMotion: boolean,
) {
  const dpr = window.devicePixelRatio || 1;
  const W = size, H = size;
  ctx.save();
  ctx.scale(dpr, dpr);
  ctx.clearRect(0, 0, W, H);

  const cx = W / 2, cy = H / 2;
  const R = W * 0.31;

  if (showRing) {
    ctx.beginPath();
    ctx.arc(cx, cy, W * 0.44, 0, Math.PI * 2);
    ctx.fillStyle = "#12151c";
    ctx.fill();

    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, W * 0.45, 0, Math.PI * 2);
    ctx.lineWidth = Math.max(1.6, W * 0.05);
    if (state === "approve") {
      ctx.strokeStyle = "#22C55E";
      ctx.globalAlpha = 0.95;
    } else if (state === "not_approve") {
      ctx.strokeStyle = "#EF4444";
      ctx.globalAlpha = 0.95;
    } else if (state === "working" || state === "verifying" || state === "thinking") {
      ctx.strokeStyle = agent.color;
      ctx.globalAlpha = reducedMotion ? 0.88 : 0.66 + 0.30 * (0.5 + 0.5 * Math.sin(t * 2.6));
    } else {
      ctx.strokeStyle = "#475569";
      ctx.globalAlpha = state === "sleep" ? 0.45 : 0.82;
    }
    ctx.stroke();
    ctx.restore();
  }

  let dx = 0, dy = 0, rot = 0, sx = 1, sy = 1;
  if (!reducedMotion) {
    if (state === "idle") {
      dy = Math.sin(t * 2.0) * (W * 0.012);
      sy = 1 + Math.sin(t * 2.0) * 0.025;
    } else if (state === "thinking") {
      rot = Math.sin(t * 2.4) * 0.08;
      dy = -Math.abs(Math.sin(t * 2.4)) * (W * 0.015);
    } else if (state === "working") {
      dy = -Math.abs(Math.sin(t * 6.5)) * (W * 0.038);
      sx = 1 + Math.sin(t * 6.5) * 0.04;
      sy = 1 - Math.sin(t * 6.5) * 0.04;
    } else if (state === "approve") {
      const hop = Math.max(0, Math.sin(t * 4.2));
      dy = -hop * (W * 0.055);
      sx = 1 - hop * 0.05;
      sy = 1 + hop * 0.06;
    } else if (state === "not_approve") {
      const phase = (t * 1.4) % 1;
      if (phase < 0.45) {
        dx = Math.sin(phase * Math.PI * 6) * (W * 0.045);
        rot = Math.sin(phase * Math.PI * 6) * 0.08;
      }
    } else if (state === "waiting") {
      rot = -0.1 + Math.sin(t * 2.2) * 0.04;
    } else if (state === "sleep") {
      dy = W * 0.025 + Math.sin(t * 1.4) * (W * 0.01);
      sy = 0.94 + Math.sin(t * 1.4) * 0.03;
    }
  }

  ctx.save();
  ctx.translate(cx + dx, cy + dy);
  ctx.rotate(rot);
  ctx.scale(sx, sy);
  if (state === "sleep") ctx.globalAlpha = 0.8;

  if (agent.kind === "claude") {
    const u = R * 0.34;
    ctx.fillStyle = agent.color;
    roundRectPath(ctx, -3.1 * u, -2.0 * u, 6.2 * u, 4.0 * u, u * 0.2);
    ctx.fill();
    const armLift = state === "approve" ? -0.5 * u : (state === "working" && !reducedMotion ? Math.sin(t * 10) * 0.35 * u : 0);
    ctx.fillRect(-4.1 * u, -0.3 * u + armLift, 1.0 * u, 1.1 * u);
    ctx.fillRect(3.1 * u, -0.3 * u - armLift, 1.0 * u, 1.1 * u);
    const legShift = state === "working" && !reducedMotion ? Math.sin(t * 12) * 0.25 * u : 0;
    ctx.fillRect(-2.6 * u, 2.0 * u + legShift, 0.75 * u, 1.1 * u);
    ctx.fillRect(-1.5 * u, 2.0 * u - legShift, 0.75 * u, 1.1 * u);
    ctx.fillRect(0.75 * u, 2.0 * u + legShift, 0.75 * u, 1.1 * u);
    ctx.fillRect(1.85 * u, 2.0 * u - legShift, 0.75 * u, 1.1 * u);
    drawSimpleEyes(ctx, { cx: 0, cy: -0.3 * u, r: R, eyeW: 0.24, eyeH: 0.46, round: 0, spread: 0.42, color: "#0f1116", state, t, square: true });
  } else if (agent.kind === "motchi") {
    ctx.fillStyle = agent.color;
    ctx.beginPath();
    ctx.moveTo(-R * 0.76, -R * 0.25); ctx.lineTo(-R * 0.86, -R * 1.12); ctx.lineTo(-R * 0.16, -R * 0.68);
    ctx.closePath(); ctx.fill();
    ctx.beginPath();
    ctx.moveTo(R * 0.76, -R * 0.25); ctx.lineTo(R * 0.86, -R * 1.12); ctx.lineTo(R * 0.16, -R * 0.68);
    ctx.closePath(); ctx.fill();
    roundRectPath(ctx, -R * 0.86, -R * 0.72, R * 1.72, R * 1.56, R * 0.74);
    ctx.fill();
    ctx.fillStyle = "#8595a9";
    ctx.beginPath();
    ctx.moveTo(-R * 0.74, -R * 0.3);
    ctx.quadraticCurveTo(-R * 0.35, -R * 0.78, 0, -R * 0.42);
    ctx.quadraticCurveTo(R * 0.35, -R * 0.78, R * 0.74, -R * 0.3);
    ctx.quadraticCurveTo(R * 0.35, -R * 0.56, 0, -R * 0.22);
    ctx.quadraticCurveTo(-R * 0.35, -R * 0.56, -R * 0.74, -R * 0.3);
    ctx.fill();
    drawSimpleEyes(ctx, { cx: 0, cy: R * 0.08, r: R, eyeW: 0.25, eyeH: 0.58, round: 1, spread: 0.34, color: "#0f1116", state, t });
    ctx.fillStyle = "#0f1116";
    ctx.beginPath();
    ctx.ellipse(0, R * 0.44, R * 0.13, R * 0.09, 0, 0, Math.PI * 2);
    ctx.fill();
  } else if (agent.kind === "opencode") {
    const s = R * 1.65;
    ctx.fillStyle = "#f1ecec";
    roundRectPath(ctx, -s / 2, -s / 2, s, s, s * 0.08);
    ctx.fill();
    ctx.fillStyle = "#4b4646";
    ctx.fillRect(-s / 2, -s / 2, s, s * 0.24);
    ctx.fillRect(-s / 2, -s * 0.26, s * 0.2, s * 0.12);
    ctx.fillRect(-s * 0.12, -s * 0.26, s * 0.22, s * 0.09);
    ctx.fillRect(s * 0.3, -s * 0.26, s * 0.2, s * 0.15);
    ctx.fillRect(-s * 0.3, s * 0.18, s * 0.6, s * 0.14);
    drawSimpleEyes(ctx, { cx: 0, cy: -s * 0.02, r: R, eyeW: 0.24, eyeH: 0.38, round: 0.2, spread: 0.34, color: "#0f1116", state, t });
  } else if (agent.kind === "deepseek") {
    ctx.fillStyle = "#3f5ae6";
    const finWiggle = state === "working" && !reducedMotion ? Math.sin(t * 8) * 0.12 : 0;
    ctx.save(); ctx.rotate(-0.4 + finWiggle);
    ctx.beginPath(); ctx.ellipse(-R * 0.85, R * 0.28, R * 0.42, R * 0.18, -0.4, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    ctx.save(); ctx.rotate(0.4 - finWiggle);
    ctx.beginPath(); ctx.ellipse(R * 0.85, R * 0.28, R * 0.42, R * 0.18, 0.4, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    ctx.beginPath(); ctx.ellipse(-R * 0.1, -R * 0.85, R * 0.22, R * 0.34, -0.3, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#4D6BFE";
    ctx.beginPath(); ctx.arc(0, 0, R * 0.88, 0, Math.PI * 2); ctx.fill();
    ctx.save();
    ctx.beginPath(); ctx.arc(0, 0, R * 0.88, 0, Math.PI * 2); ctx.clip();
    ctx.fillStyle = "#c9d4ff";
    ctx.beginPath(); ctx.ellipse(0, R * 0.82, R * 0.78, R * 0.56, 0, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    drawSimpleEyes(ctx, { cx: 0, cy: -R * 0.12, r: R, eyeW: 0.25, eyeH: 0.6, round: 1, spread: 0.34, color: "#0f1116", state, t });
  } else if (agent.kind === "cursor") {
    ctx.fillStyle = "#e2e8f0";
    ctx.beginPath();
    for (let i = 0; i < 6; i++) {
      const a = ((-90 + i * 60) * Math.PI) / 180;
      const px = Math.cos(a) * R * 0.96, py = Math.sin(a) * R * 0.96;
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    }
    ctx.closePath(); ctx.fill();
    ctx.fillStyle = "#0f1116";
    ctx.beginPath();
    ctx.moveTo(R * 0.28, -R * 0.92); ctx.lineTo(R * 0.82, -R * 0.62); ctx.lineTo(R * 0.24, -R * 0.34);
    ctx.closePath(); ctx.fill();
    drawSimpleEyes(ctx, { cx: -R * 0.1, cy: R * 0.14, r: R, eyeW: 0.25, eyeH: 0.58, round: 1, spread: 0.32, color: "#0f1116", state, t });
  } else {
    const artCanvas = agent.artKey ? getArtworkCanvas(agent.artKey, agent.tint) : null;
    if (artCanvas) {
      ctx.save();
      if (agent.spin && state === "working" && !reducedMotion) ctx.rotate(t * 0.9);
      const s = R * 2.05;
      ctx.drawImage(artCanvas, -s / 2, -s / 2, s, s);
      ctx.restore();
    } else {
      ctx.fillStyle = agent.color;
      ctx.beginPath(); ctx.arc(0, 0, R * 0.92, 0, Math.PI * 2); ctx.fill();
    }
    const fy = (agent.faceY ?? 0) * R;
    ctx.fillStyle = agent.color;
    ctx.beginPath(); ctx.arc(0, fy, R * 0.54, 0, Math.PI * 2); ctx.fill();
    drawSimpleEyes(ctx, { cx: 0, cy: fy, r: R, eyeW: 0.24, eyeH: 0.56, round: 1, spread: 0.31, color: "#0f1116", state, t });
  }

  if (state === "verifying") {
    const syLine = Math.sin(t * 3.4) * R * 0.85;
    ctx.strokeStyle = "rgba(255,255,255,0.85)";
    ctx.lineWidth = Math.max(1.2, W * 0.03);
    ctx.beginPath(); ctx.moveTo(-R * 0.9, syLine); ctx.lineTo(R * 0.9, syLine); ctx.stroke();
  }
  ctx.restore();

  const signMap: Partial<Record<AgentIconState, string>> = {
    thinking: "ellipsis",
    verifying: "lines",
    approve: "check",
    not_approve: "cross",
    waiting: "question",
    sleep: "z",
  };
  const signKey = signMap[state];
  if (signKey && W >= 36) {
    const cell = Math.max(1.2, Math.round(W / 32));
    const floatY = state === "sleep" && !reducedMotion ? -((t * 6) % 6) : 0;
    drawPixelSign(ctx, signKey, W - cell * 6.5, cell * 1.4 + floatY, cell, t);
  }
  ctx.restore();
}

// Shared battery-saving ticker: caps active animations at 30fps, calm/idle/sleep at 4fps,
// and stops completely (0fps) when hidden or when no icons are mounted.
const ACTIVE_FRAME_MS = 1000 / 30;
const CALM_FRAME_MS = 1000 / 4;

type TickerEntry = {
  draw: (tSec: number) => void;
  calm: boolean;
  lastMs: number;
};

const sharedTickerEntries = new Set<TickerEntry>();
let sharedRaf = 0;

function runSharedTicker(nowMs: number) {
  sharedRaf = 0;
  if (sharedTickerEntries.size === 0) return;
  if (document.visibilityState === "hidden") return;
  const tSec = nowMs / 1000;
  for (const entry of sharedTickerEntries) {
    const minInterval = entry.calm ? CALM_FRAME_MS : ACTIVE_FRAME_MS;
    if (nowMs - entry.lastMs >= minInterval) {
      entry.lastMs = nowMs;
      entry.draw(tSec);
    }
  }
  sharedRaf = requestAnimationFrame(runSharedTicker);
}

function startSharedTicker() {
  if (!sharedRaf && sharedTickerEntries.size > 0 && document.visibilityState !== "hidden") {
    sharedRaf = requestAnimationFrame(runSharedTicker);
  }
}

if (typeof document !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      if (sharedRaf) { cancelAnimationFrame(sharedRaf); sharedRaf = 0; }
    } else {
      startSharedTicker();
    }
  });
}

export function SimpleBotIcon({
  agentId,
  state = "idle",
  size = 32,
  showRing = true,
}: {
  agentId: string;
  state?: AgentIconState;
  size?: number;
  showRing?: boolean;
}) {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const spec = resolveSimpleAgent(agentId);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(size * dpr);
    canvas.height = Math.round(size * dpr);
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    paintSimpleBot(ctx, spec, state, size, performance.now() / 1000, showRing, reduced);
    if (reduced) return;

    const entry: TickerEntry = {
      calm: state === "idle" || state === "sleep",
      lastMs: performance.now(),
      draw: (tSec) => paintSimpleBot(ctx, spec, state, size, tSec, showRing, false),
    };
    sharedTickerEntries.add(entry);
    startSharedTicker();
    return () => {
      sharedTickerEntries.delete(entry);
      if (sharedTickerEntries.size === 0 && sharedRaf) {
        cancelAnimationFrame(sharedRaf);
        sharedRaf = 0;
      }
    };
  }, [spec.id, spec.color, state, size, showRing]);

  return (
    <canvas
      ref={ref}
      className="mrt-bot-canvas"
      style={{ width: size, height: size }}
      aria-label={`${spec.name} (${state})`}
    />
  );
}

/**
 * Simplified layered circular team node (zero dashed polygons):
 * - Lead Simple-mode agent sits centered in front with clean state ring
 *   (green = approve, red = disapprove, brand pulse = working/verifying, slate = idle/waiting).
 * - Up to 2 teammates peek out as faded half-circles behind the lead agent.
 * - 4+ agents add a compact `+N` badge.
 * - Optional subtle pill beneath (e.g. `Backend · 2m`).
 */
export function TeamShapeNode({
  team,
  primaryAgent,
  leaderAgent,
  leaderFallback = false,
  teamName,
  durationLabel,
  state,
  struck = false,
}: {
  team: string[];
  primaryAgent: string;
  leaderAgent?: string;
  leaderFallback?: boolean;
  teamName?: string;
  durationLabel?: string;
  state: AgentIconState;
  struck?: boolean;
}) {
  const ids = team.length > 0 ? team : [primaryAgent];
  const leadId = leaderFallback
    ? "motchi"
    : (leaderAgent && ids.includes(leaderAgent) ? leaderAgent : (ids[0] || primaryAgent));
  const orderedIds = [leadId, ...ids.filter((id) => id !== leadId)];
  const count = orderedIds.length;
  const effectiveState: AgentIconState = struck ? "not_approve" : state;
  const peekLeft = count >= 2 ? orderedIds[1] : null;
  const peekRight = count >= 3 ? orderedIds[2] : null;
  const extraCount = count > 3 ? count - 3 : 0;

  const pillParts: string[] = [];
  if (count >= 2 && teamName) pillParts.push(`${leaderFallback ? "↺ " : ""}${teamName}`);
  if (durationLabel) pillParts.push(durationLabel);
  const pillText = pillParts.join(" · ");

  const tooltip = count >= 2
    ? `${teamName ? `${teamName}: ` : ""}${orderedIds.map((id) => resolveSimpleAgent(id).name).join(", ")}${leaderFallback ? " (leader offline → Motchi)" : ""}`
    : resolveSimpleAgent(leadId).name;

  return (
    <div className="mrt-team-wrap" title={tooltip}>
      <div className={`mrt-team-stack ${struck ? "is-struck" : ""} ${count >= 2 ? "has-peers" : ""}`}>
        {peekLeft && (
          <span className="mrt-team-peek mrt-team-peek-left">
            <SimpleBotIcon agentId={peekLeft} state={effectiveState} size={28} showRing />
          </span>
        )}
        {peekRight && (
          <span className="mrt-team-peek mrt-team-peek-right">
            <SimpleBotIcon agentId={peekRight} state={effectiveState} size={28} showRing />
          </span>
        )}
        <span className="mrt-team-lead">
          <SimpleBotIcon agentId={leadId} state={effectiveState} size={36} showRing />
        </span>
        {extraCount > 0 && (
          <span className="mrt-team-extra">+{extraCount}</span>
        )}
      </div>
      {pillText && (
        <span className="mrt-team-caption">{pillText}</span>
      )}
    </div>
  );
}
