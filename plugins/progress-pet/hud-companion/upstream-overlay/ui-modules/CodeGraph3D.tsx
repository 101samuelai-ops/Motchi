// LOCKED-UI: code-graph-3d
import { useEffect, useMemo, useRef, useState } from "react";
import "./ui-modules.css";

export interface CodeGraphNode {
  id: string;
  projectId: string;
  label: string;
  path?: string;
  kind: "dir" | "file";
  lang: string;
  cluster?: string;
  size: number;
  bytes?: number;
}

export interface CodeGraphEdge {
  from: string;
  to: string;
  projectId: string;
  kind: string;
}

export interface CodeGraphSnapshot {
  projectId: string | null;
  projectName?: string | null;
  worktreePath?: string | null;
  nodes: CodeGraphNode[];
  edges: CodeGraphEdge[];
  isolated?: boolean;
}

export interface AgentSynapseActivity {
  agent: string;
  fileHint?: string;
  status: string;
}

interface PositionedNode extends CodeGraphNode {
  x: number;
  y: number;
  z: number;
  phase: number;
}

interface HoveredStar {
  id: string;
  sx: number;
  sy: number;
  node: PositionedNode;
  agent?: string;
  color: string;
}

const LANG_COLORS: Record<string, string> = {
  rust: "#d99262",
  typescript: "#67a9d6",
  javascript: "#ccb362",
  css: "#9b8bc9",
  python: "#5db594",
  swift: "#c985a7",
  java: "#c97a7a",
  docs: "#8b98a8",
  dir: "#9fb5c9",
};

const AGENT_COLORS: Record<string, string> = {
  claude: "#d97757",
  codex: "#10a37f",
  antigravity: "#4285f4",
  hermes: "#e07aa8",
  gemini: "#7c9cf5",
  motchi: "#38bdf8",
};

function formatBytes(bytes?: number, kind?: "dir" | "file"): string {
  if (kind === "dir") return "Folder";
  if (typeof bytes !== "number" || !Number.isFinite(bytes) || bytes < 0) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function readEffectiveTheme(fallback: "dark" | "light"): "dark" | "light" {
  if (typeof document === "undefined") return fallback;
  const attr = document.documentElement.getAttribute("data-theme");
  if (attr === "light" || attr === "dark") return attr;
  return fallback;
}

/**
 * Calm 3D Space Galaxy Code Graph strictly isolated to `projectId` + `worktreePath`.
 * Tilted logarithmic spiral arms of dimmed language-tinted pinpoint stars, whisper-thin
 * constellation links, zero text at rest, hover-only label pill (pauses orbit), and a
 * rich clickable details card below the galaxy.
 */
export function CodeGraph3D({
  projectId,
  projectName,
  worktreePath,
  theme = "dark",
  agentActivity = [],
  highlightFile,
  onMentionFile,
  request,
}: {
  projectId?: string | null;
  projectName?: string;
  worktreePath?: string | null;
  theme?: "dark" | "light";
  agentActivity?: AgentSynapseActivity[];
  highlightFile?: string | null;
  onMentionFile?: (path: string) => void;
  request: (method: string, params?: unknown) => Promise<unknown>;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const [graph, setGraph] = useState<CodeGraphSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [hovered, setHovered] = useState<HoveredStar | null>(null);
  const [effectiveTheme, setEffectiveTheme] = useState<"dark" | "light">(() => readEffectiveTheme(theme));
  const hoveredIdRef = useRef<string | null>(null);
  const orbitRef = useRef({ yaw: 0.35, pitch: 0.56, zoom: 1.0, dragging: false, lastX: 0, lastY: 0, moved: false });
  const projectedRef = useRef<Array<{ id: string; sx: number; sy: number; r: number }>>([]);
  const requestRef = useRef(request);
  requestRef.current = request;

  useEffect(() => {
    setEffectiveTheme(readEffectiveTheme(theme));
    if (typeof document === "undefined" || typeof MutationObserver === "undefined") return;
    const obs = new MutationObserver(() => setEffectiveTheme(readEffectiveTheme(theme)));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, [theme]);

  useEffect(() => {
    setFocusedId(null);
    setHovered(null);
    hoveredIdRef.current = null;
    if (!projectId) {
      setGraph(null);
      return;
    }
    let active = true;
    setLoading(true);
    void (requestRef.current("motchi.workbench", {
      action: "code_graph_snapshot",
      arguments: { project_id: projectId, worktree_path: worktreePath || undefined },
    }) as Promise<CodeGraphSnapshot>)
      .then(res => {
        if (!active) return;
        const safeNodes = (res?.nodes || []).filter(n => n.projectId === projectId);
        const validIds = new Set(safeNodes.map(n => n.id));
        const safeEdges = (res?.edges || []).filter(
          e => e.projectId === projectId && validIds.has(e.from) && validIds.has(e.to),
        );
        setGraph({ ...res, projectId, nodes: safeNodes, edges: safeEdges, isolated: true });
      })
      .catch(() => {
        if (active) setGraph({ projectId, projectName, worktreePath, nodes: [], edges: [], isolated: true });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, projectName, worktreePath]);

  // Arrange directory hubs along 3-4 logarithmic spiral arms with files in calm orbital scatter.
  const positioned = useMemo<PositionedNode[]>(() => {
    if (!graph?.nodes.length) return [];
    const dirs = graph.nodes.filter(n => n.kind === "dir");
    const armCount = Math.max(3, Math.min(4, Math.ceil(dirs.length / 2) || 3));
    const clusterCenters = new Map<string, { x: number; y: number; z: number }>();

    dirs.forEach((d, idx) => {
      const arm = idx % armCount;
      const tier = Math.floor(idx / armCount);
      const maxTier = Math.max(1, Math.ceil(dirs.length / armCount));
      const r = 0.24 + ((tier + 0.35) / (maxTier + 0.35)) * 0.72;
      const armOffset = (arm / armCount) * Math.PI * 2;
      const theta = armOffset + r * 2.55;
      const zTilt = Math.sin(idx * 2.13) * 0.08;
      clusterCenters.set(d.label, {
        x: Math.cos(theta) * r,
        y: zTilt,
        z: Math.sin(theta) * r,
      });
    });

    const clusterCounts = new Map<string, number>();
    return graph.nodes.map((node, i) => {
      const clusterKey = node.cluster || (node.kind === "dir" ? node.label : "root");
      const center = clusterCenters.get(clusterKey) || { x: 0, y: 0, z: 0 };
      if (node.kind === "dir") {
        return { ...node, ...center, phase: i * 0.7 };
      }
      const localIdx = clusterCounts.get(clusterKey) || 0;
      clusterCounts.set(clusterKey, localIdx + 1);
      const baseAngle = Math.atan2(center.z, center.x);
      const angle = baseAngle + localIdx * 2.39996;
      const spread = 0.08 + ((localIdx % 5) * 0.042);
      const elev = Math.sin(localIdx * 1.73 + i * 0.31) * 0.065;
      return {
        ...node,
        x: center.x + Math.cos(angle) * spread,
        y: center.y + elev,
        z: center.z + Math.sin(angle) * spread,
        phase: (i * 0.53) % (Math.PI * 2),
      };
    });
  }, [graph]);

  // Auto-focus when user clicks a file inside the Agent Checklist.
  useEffect(() => {
    if (!highlightFile || !positioned.length) return;
    const match = positioned.find(
      n => n.path === highlightFile || n.label === highlightFile || (n.path && n.path.endsWith(highlightFile)),
    );
    if (match) setFocusedId(match.id);
  }, [highlightFile, positioned]);

  // Map live agent activity to matching file stars.
  const activeAgentByNode = useMemo(() => {
    const map = new Map<string, { agent: string; color: string }>();
    if (!positioned.length || !agentActivity.length) return map;
    for (const act of agentActivity) {
      const key = act.agent.toLowerCase();
      const color = AGENT_COLORS[key] || "#38bdf8";
      const target = act.fileHint
        ? positioned.find(n => n.path?.includes(act.fileHint!) || n.label.includes(act.fileHint!))
        : undefined;
      if (target) map.set(target.id, { agent: act.agent, color });
    }
    return map;
  }, [positioned, agentActivity]);

  const activeStarId = hovered?.id || focusedId;

  const activeNeighbors = useMemo(() => {
    if (!activeStarId || !graph) return null;
    const set = new Set<string>([activeStarId]);
    for (const e of graph.edges) {
      if (e.from === activeStarId) set.add(e.to);
      if (e.to === activeStarId) set.add(e.from);
    }
    return set;
  }, [activeStarId, graph]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !positioned.length) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const isLight = effectiveTheme === "light";
    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

    // Subtle deep-space background micro-stars (calm depth cues)
    const dust = Array.from({ length: 40 }, (_, i) => ({
      x: Math.sin(i * 12.9898) * 1.25,
      y: Math.cos(i * 41.173) * 0.48,
      z: Math.sin(i * 39.425) * 1.25,
      r: 0.55 + (i % 3) * 0.35,
      a: 0.06 + ((i * 7) % 10) * 0.012,
    }));

    let raf = 0;
    let t = 0;

    const draw = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth || 340;
      const h = canvas.clientHeight || 380;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      // Pause auto-orbit smoothly while dragging or hovering a star
      if (!orbitRef.current.dragging && !hoveredIdRef.current && !reducedMotion) {
        orbitRef.current.yaw += 0.0012;
      }
      if (!reducedMotion) t += 0.012;

      const cy = Math.cos(orbitRef.current.yaw);
      const sy = Math.sin(orbitRef.current.yaw);
      const cp = Math.cos(orbitRef.current.pitch);
      const sp = Math.sin(orbitRef.current.pitch);
      const scale = Math.min(w, h) * 0.42 * orbitRef.current.zoom;

      const project = (x: number, y: number, z: number) => {
        const rx = x * cy - z * sy;
        const rz = x * sy + z * cy;
        const ry = y * cp - rz * sp;
        const rz2 = y * sp + rz * cp;
        const persp = 2.8 / (2.8 - rz2 * 0.65);
        return {
          sx: w / 2 + rx * scale * persp,
          sy: h / 2 + ry * scale * persp,
          depth: rz2,
          persp,
        };
      };

      // 1. Faint translucent galactic core + arm dust glow (source-over, never blown out)
      ctx.save();
      ctx.globalCompositeOperation = "source-over";
      const coreR = Math.min(w, h) * 0.34 * orbitRef.current.zoom;
      const coreGrad = ctx.createRadialGradient(w / 2, h / 2, 1, w / 2, h / 2, coreR);
      if (isLight) {
        coreGrad.addColorStop(0, "rgba(71, 85, 105, 0.07)");
        coreGrad.addColorStop(0.55, "rgba(100, 116, 139, 0.03)");
        coreGrad.addColorStop(1, "rgba(100, 116, 139, 0)");
      } else {
        coreGrad.addColorStop(0, "rgba(148, 163, 224, 0.08)");
        coreGrad.addColorStop(0.45, "rgba(99, 132, 184, 0.04)");
        coreGrad.addColorStop(1, "rgba(15, 23, 42, 0)");
      }
      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.arc(w / 2, h / 2, coreR, 0, Math.PI * 2);
      ctx.fill();

      // Subtle background micro-stars
      for (const p of dust) {
        const pr = project(p.x, p.y, p.z);
        ctx.fillStyle = isLight ? `rgba(51, 65, 85, ${p.a * 0.7})` : `rgba(203, 213, 225, ${p.a})`;
        ctx.beginPath();
        ctx.arc(pr.sx, pr.sy, p.r * pr.persp, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      const proj = new Map<string, { sx: number; sy: number; depth: number; r: number; persp: number; node: PositionedNode }>();
      for (const node of positioned) {
        const twinkle = reducedMotion ? 0 : Math.sin(t * 1.1 + node.phase) * 0.004;
        const pr = project(node.x, node.y + twinkle, node.z);
        const baseR = node.kind === "dir" ? 3.8 : Math.max(1.8, Math.min(3.4, node.size * 0.3));
        proj.set(node.id, { sx: pr.sx, sy: pr.sy, depth: pr.depth, r: baseR * pr.persp, persp: pr.persp, node });
      }

      // 2. Whisper-thin constellation lines (brighten cleanly ONLY for hovered/focused star)
      const edges = graph?.edges || [];
      const activeId = hoveredIdRef.current || focusedId;
      ctx.save();
      ctx.globalCompositeOperation = "source-over";
      for (let idx = 0; idx < edges.length; idx++) {
        const edge = edges[idx];
        const a = proj.get(edge.from);
        const b = proj.get(edge.to);
        if (!a || !b) continue;
        const isImport = edge.kind === "import";
        const isConnected = activeId ? edge.from === activeId || edge.to === activeId : false;
        const agentHit = activeAgentByNode.get(edge.from) || activeAgentByNode.get(edge.to);
        const depthFactor = Math.max(0.45, Math.min(1, (1.3 - (a.depth + b.depth) * 0.5) / 1.9));

        if (activeId) {
          if (isConnected) {
            ctx.strokeStyle = agentHit
              ? `${agentHit.color}99`
              : isImport
                ? isLight ? "rgba(37, 99, 235, 0.58)" : "rgba(125, 211, 252, 0.56)"
                : isLight ? "rgba(51, 65, 85, 0.45)" : "rgba(203, 213, 225, 0.44)";
            ctx.lineWidth = isImport ? 1.15 : 0.85;
          } else {
            ctx.strokeStyle = isLight ? "rgba(51, 65, 85, 0.035)" : "rgba(148, 163, 184, 0.035)";
            ctx.lineWidth = 0.45;
          }
        } else {
          ctx.strokeStyle = agentHit
            ? `${agentHit.color}55`
            : isImport
              ? isLight ? `rgba(51, 65, 85, ${0.14 * depthFactor})` : `rgba(148, 197, 255, ${0.14 * depthFactor})`
              : isLight ? `rgba(71, 85, 105, ${0.08 * depthFactor})` : `rgba(148, 163, 184, ${0.08 * depthFactor})`;
          ctx.lineWidth = isImport ? 0.65 : 0.45;
        }
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();
      }
      ctx.restore();

      // 3. Calm pinpoint stars back-to-front (ZERO canvas text labels at rest)
      const sorted = [...proj.values()].sort((a, b) => a.depth - b.depth);
      projectedRef.current = sorted.map(s => ({ id: s.node.id, sx: s.sx, sy: s.sy, r: Math.max(7, s.r + 4) }));

      ctx.save();
      ctx.globalCompositeOperation = "source-over";
      for (const item of sorted) {
        const isHover = hoveredIdRef.current === item.node.id;
        const isFocus = focusedId === item.node.id;
        const isNeighbor = !activeNeighbors || activeNeighbors.has(item.node.id);
        const agentHit = activeAgentByNode.get(item.node.id);
        const baseColor = agentHit ? agentHit.color : LANG_COLORS[item.node.lang] || "#8b98a8";
        const depthAlpha = Math.max(0.32, Math.min(0.85, (1.35 - item.depth) / 1.9));
        const starAlpha = isHover || isFocus
          ? 0.96
          : agentHit
            ? 0.88
            : activeId
              ? isNeighbor ? Math.min(0.82, depthAlpha + 0.14) : 0.14
              : depthAlpha * 0.78;

        // Soft muted halo (tiny, never glaring)
        const haloR = isHover || isFocus ? item.r * 3.1 : agentHit ? item.r * 2.6 : item.r * 2.1;
        const haloGrad = ctx.createRadialGradient(item.sx, item.sy, 0.5, item.sx, item.sy, haloR);
        haloGrad.addColorStop(0, baseColor);
        haloGrad.addColorStop(1, "rgba(0, 0, 0, 0)");
        ctx.globalAlpha = isHover || isFocus ? 0.52 : agentHit ? 0.36 : starAlpha * 0.28;
        ctx.fillStyle = haloGrad;
        ctx.beginPath();
        ctx.arc(item.sx, item.sy, haloR, 0, Math.PI * 2);
        ctx.fill();

        // Crisp pinpoint star core
        ctx.globalAlpha = starAlpha;
        ctx.fillStyle = isHover || isFocus ? (isLight ? "#0f172a" : "#f8fafc") : baseColor;
        ctx.beginPath();
        ctx.arc(item.sx, item.sy, isHover || isFocus ? item.r * 1.15 : item.r, 0, Math.PI * 2);
        ctx.fill();

        // Subtle focus ring on clicked star
        if (isFocus) {
          ctx.globalAlpha = isLight ? 0.55 : 0.65;
          ctx.strokeStyle = baseColor;
          ctx.lineWidth = 1;
          ctx.beginPath();
          ctx.arc(item.sx, item.sy, item.r * 2.25, 0, Math.PI * 2);
          ctx.stroke();
        }
      }
      ctx.restore();

      if (!reducedMotion && !document.hidden) {
        raf = requestAnimationFrame(draw);
      }
    };

    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [positioned, graph, activeNeighbors, focusedId, effectiveTheme, activeAgentByNode]);

  const focusedNode = useMemo(
    () => positioned.find(n => n.id === focusedId) || null,
    [positioned, focusedId],
  );

  const focusedConnections = useMemo(() => {
    if (!focusedId || !graph) return [];
    const seen = new Set<string>();
    const out: Array<{ node: PositionedNode; kind: string }> = [];
    for (const e of graph.edges) {
      const otherId = e.from === focusedId ? e.to : e.to === focusedId ? e.from : null;
      if (!otherId || seen.has(otherId)) continue;
      const other = positioned.find(n => n.id === otherId);
      if (!other) continue;
      seen.add(otherId);
      out.push({ node: other, kind: e.kind });
    }
    out.sort((a, b) => (a.kind === "import" ? -1 : 1) - (b.kind === "import" ? -1 : 1));
    return out;
  }, [focusedId, graph, positioned]);

  if (!projectId) {
    return (
      <div className="neural-brief-card">
        Open a Project Group Chat to inspect its Space Galaxy code graph.
      </div>
    );
  }

  const wrapW = wrapRef.current?.clientWidth || 340;
  const wrapH = wrapRef.current?.clientHeight || 380;
  const hoverLeft = hovered ? Math.max(8, Math.min(wrapW - 190, hovered.sx + 12)) : 0;
  const hoverTop = hovered ? Math.max(8, Math.min(wrapH - 36, hovered.sy - 14)) : 0;
  const focusedAgent = focusedNode ? activeAgentByNode.get(focusedNode.id) : undefined;
  const focusedSizeLabel = focusedNode ? formatBytes(focusedNode.bytes, focusedNode.kind) : "";

  return (
    <div className="neural-field-shell">
      <div className="neural-hud-bar">
        <span>
          <strong>{graph?.projectName || projectName || "Project"}</strong> — {graph?.nodes.length || 0} stars · {graph?.edges.length || 0} links
        </span>
        {focusedId && (
          <button type="button" className="btn-ghost" onClick={() => setFocusedId(null)} style={{ height: 24, fontSize: 11.5 }}>
            Clear
          </button>
        )}
      </div>

      <div ref={wrapRef} className="neural-field-canvas-wrap">
        <canvas
          id="neuralGraphCanvas"
          ref={canvasRef}
          style={{ cursor: orbitRef.current.dragging ? "grabbing" : hovered ? "pointer" : "grab" }}
          onWheel={e => {
            e.preventDefault();
            const next = orbitRef.current.zoom * (e.deltaY > 0 ? 0.92 : 1.08);
            orbitRef.current.zoom = Math.max(0.65, Math.min(2.2, next));
          }}
          onPointerDown={e => {
            orbitRef.current.dragging = true;
            orbitRef.current.moved = false;
            orbitRef.current.lastX = e.clientX;
            orbitRef.current.lastY = e.clientY;
          }}
          onPointerMove={e => {
            if (orbitRef.current.dragging) {
              const dx = e.clientX - orbitRef.current.lastX;
              const dy = e.clientY - orbitRef.current.lastY;
              if (Math.abs(dx) > 2 || Math.abs(dy) > 2) orbitRef.current.moved = true;
              orbitRef.current.yaw += dx * 0.008;
              orbitRef.current.pitch = Math.max(-1.2, Math.min(1.2, orbitRef.current.pitch + dy * 0.008));
              orbitRef.current.lastX = e.clientX;
              orbitRef.current.lastY = e.clientY;
              if (hoveredIdRef.current) {
                hoveredIdRef.current = null;
                setHovered(null);
              }
              return;
            }
            const rect = e.currentTarget.getBoundingClientRect();
            const mx = e.clientX - rect.left;
            const my = e.clientY - rect.top;
            let best: { id: string; sx: number; sy: number; dist: number } | null = null;
            for (const p of projectedRef.current) {
              const d = Math.hypot(p.sx - mx, p.sy - my);
              if (d <= p.r + 5 && (!best || d < best.dist)) best = { id: p.id, sx: p.sx, sy: p.sy, dist: d };
            }
            if (!best) {
              if (hoveredIdRef.current !== null) {
                hoveredIdRef.current = null;
                setHovered(null);
              }
              return;
            }
            const node = positioned.find(n => n.id === best.id);
            if (!node) return;
            const agentHit = activeAgentByNode.get(node.id);
            hoveredIdRef.current = node.id;
            setHovered({
              id: node.id,
              sx: best.sx,
              sy: best.sy,
              node,
              agent: agentHit?.agent,
              color: agentHit ? agentHit.color : LANG_COLORS[node.lang] || "#8b98a8",
            });
          }}
          onPointerUp={() => {
            orbitRef.current.dragging = false;
          }}
          onPointerLeave={() => {
            orbitRef.current.dragging = false;
            hoveredIdRef.current = null;
            setHovered(null);
          }}
          onClick={e => {
            if (orbitRef.current.moved) return;
            const rect = e.currentTarget.getBoundingClientRect();
            const mx = e.clientX - rect.left;
            const my = e.clientY - rect.top;
            let best: { id: string; dist: number } | null = null;
            for (const p of projectedRef.current) {
              const d = Math.hypot(p.sx - mx, p.sy - my);
              if (d <= p.r + 6 && (!best || d < best.dist)) best = { id: p.id, dist: d };
            }
            setFocusedId(best ? best.id : null);
          }}
        />
        {hovered && (
          <div className="galaxy-hover-pill" style={{ left: hoverLeft, top: hoverTop }}>
            <span className="galaxy-hover-dot" style={{ background: hovered.color }} />
            <span>{hovered.agent ? `${hovered.node.label} (${hovered.agent})` : hovered.node.label}</span>
          </div>
        )}
        <div className="neural-field-overlay">
          <span>{loading ? "Mapping galaxy…" : "Hover to reveal · Drag to orbit · Click star"}</span>
          {activeAgentByNode.size > 0 && <span>{activeAgentByNode.size} active</span>}
        </div>
      </div>

      {focusedNode && (
        <div className="galaxy-detail-card">
          <div className="galaxy-detail-head">
            <strong style={{ wordBreak: "break-word" }}>{focusedNode.label}</strong>
            <span className="galaxy-detail-meta">
              <span className="galaxy-lang-pill">
                <span className="galaxy-hover-dot" style={{ background: LANG_COLORS[focusedNode.lang] || "#8b98a8" }} />
                {focusedNode.lang}
              </span>
              {focusedSizeLabel && <span>{focusedSizeLabel}</span>}
            </span>
          </div>

          {focusedNode.path && <div className="galaxy-detail-path">{focusedNode.path}</div>}

          {focusedAgent && (
            <div className="galaxy-agent-badge" style={{ color: focusedAgent.color, borderColor: `${focusedAgent.color}55` }}>
              <span className="galaxy-hover-dot" style={{ background: focusedAgent.color }} />
              Active agent: {focusedAgent.agent}
            </div>
          )}

          <div>
            <div className="galaxy-neighbors-label" style={{ marginBottom: 4 }}>
              Connected stars ({focusedConnections.length})
            </div>
            {focusedConnections.length === 0 ? (
              <div style={{ fontSize: 11, color: "var(--motchi-text-muted)" }}>No linked files detected in this project.</div>
            ) : (
              <div className="galaxy-neighbor-chips">
                {focusedConnections.slice(0, 12).map(({ node, kind }) => (
                  <button
                    key={node.id}
                    type="button"
                    className="galaxy-neighbor-chip"
                    onClick={() => setFocusedId(node.id)}
                    title={node.path || node.label}
                  >
                    <span className="galaxy-hover-dot" style={{ background: LANG_COLORS[node.lang] || "#8b98a8" }} />
                    <span>{node.label}</span>
                    {kind === "import" && <span style={{ opacity: 0.55 }}>→</span>}
                  </button>
                ))}
                {focusedConnections.length > 12 && (
                  <span style={{ fontSize: 10.5, color: "var(--motchi-text-muted)", alignSelf: "center" }}>
                    +{focusedConnections.length - 12} more
                  </span>
                )}
              </div>
            )}
          </div>

          {onMentionFile && (
            <button
              type="button"
              className="galaxy-mention-btn"
              onClick={() => onMentionFile(focusedNode.path || focusedNode.label)}
            >
              Mention in chat
            </button>
          )}
        </div>
      )}
    </div>
  );
}
