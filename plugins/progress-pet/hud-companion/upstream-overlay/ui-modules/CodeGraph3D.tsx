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

const LANG_COLORS: Record<string, string> = {
  rust: "#fb923c",
  typescript: "#38bdf8",
  javascript: "#facc15",
  css: "#a78bfa",
  python: "#34d399",
  swift: "#f472b6",
  java: "#f87171",
  docs: "#94a3b8",
  dir: "#6ee7b7",
};

const AGENT_COLORS: Record<string, string> = {
  claude: "#d97757",
  codex: "#10a37f",
  antigravity: "#4285f4",
  hermes: "#f472b6",
  motchi: "#38bdf8",
};

function createGlowSprite(color: string, isLight: boolean): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = 64;
  c.height = 64;
  const g = c.getContext("2d");
  if (!g) return c;
  const grad = g.createRadialGradient(32, 32, 1, 32, 32, 30);
  grad.addColorStop(0, isLight ? color : "#ffffff");
  grad.addColorStop(0.22, color);
  grad.addColorStop(0.52, `${color}55`);
  grad.addColorStop(1, `${color}00`);
  g.fillStyle = grad;
  g.fillRect(0, 0, 64, 64);
  return c;
}

/**
 * Luminous 3D Synaptic Neural Field strictly isolated to `projectId` + `worktreePath`.
 * Renders volumetric radial-glow module clusters, curved Bezier dendritic filaments,
 * depth-of-field fog, and live colored synaptic pulses from active project agents.
 */
export function CodeGraph3D({
  projectId,
  projectName,
  worktreePath,
  theme = "dark",
  agentActivity = [],
  highlightFile,
  request,
}: {
  projectId?: string | null;
  projectName?: string;
  worktreePath?: string | null;
  theme?: "dark" | "light";
  agentActivity?: AgentSynapseActivity[];
  highlightFile?: string | null;
  request: (method: string, params?: unknown) => Promise<unknown>;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [graph, setGraph] = useState<CodeGraphSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const orbitRef = useRef({ yaw: 0.45, pitch: 0.24, zoom: 1.0, dragging: false, lastX: 0, lastY: 0, moved: false });
  const projectedRef = useRef<Array<{ id: string; sx: number; sy: number; r: number }>>([]);
  const requestRef = useRef(request);
  requestRef.current = request;

  useEffect(() => {
    setFocusedId(null);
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

  // Cluster neurons organically by directory/module so related files form cortical lobes.
  const positioned = useMemo<PositionedNode[]>(() => {
    if (!graph?.nodes.length) return [];
    const dirs = graph.nodes.filter(n => n.kind === "dir");
    const clusterCenters = new Map<string, { x: number; y: number; z: number }>();
    const golden = Math.PI * (3 - Math.sqrt(5));
    const totalClusters = Math.max(1, dirs.length);
    dirs.forEach((d, idx) => {
      const y = totalClusters === 1 ? 0 : 1 - (idx / (totalClusters - 1)) * 2;
      const rad = Math.sqrt(Math.max(0.08, 1 - y * y));
      const theta = golden * idx;
      clusterCenters.set(d.label, {
        x: Math.cos(theta) * rad * 0.62,
        y: y * 0.56,
        z: Math.sin(theta) * rad * 0.62,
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
      const a = localIdx * 2.39996;
      const spread = 0.24 + (localIdx % 4) * 0.08;
      const elev = Math.sin(localIdx * 1.37) * 0.26;
      return {
        ...node,
        x: center.x + Math.cos(a) * spread,
        y: center.y + elev,
        z: center.z + Math.sin(a) * spread,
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

  // Map live agent activity to matching file neurons for colored synaptic firing.
  const activeAgentByNode = useMemo(() => {
    const map = new Map<string, { agent: string; color: string }>();
    if (!positioned.length || !agentActivity.length) return map;
    for (const act of agentActivity) {
      const key = act.agent.toLowerCase();
      const color = AGENT_COLORS[key] || "#38bdf8";
      const target = act.fileHint
        ? positioned.find(n => n.path?.includes(act.fileHint!) || n.label.includes(act.fileHint!))
        : positioned.find(n => n.kind === "file");
      if (target) map.set(target.id, { agent: act.agent, color });
    }
    return map;
  }, [positioned, agentActivity]);

  const neighbors = useMemo(() => {
    if (!focusedId || !graph) return null;
    const set = new Set<string>([focusedId]);
    for (const e of graph.edges) {
      if (e.from === focusedId) set.add(e.to);
      if (e.to === focusedId) set.add(e.from);
    }
    return set;
  }, [focusedId, graph]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !positioned.length) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const isLight = theme === "light";
    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const spriteCache = new Map<string, HTMLCanvasElement>();
    const getSprite = (color: string) => {
      let sp = spriteCache.get(color);
      if (!sp) {
        sp = createGlowSprite(color, isLight);
        spriteCache.set(color, sp);
      }
      return sp;
    };

    // Subtle ambient cortical field particles (non-distracting depth cues)
    const dust = Array.from({ length: 28 }, (_, i) => ({
      x: Math.sin(i * 12.9898) * 1.15,
      y: Math.cos(i * 78.233) * 0.95,
      z: Math.sin(i * 39.425) * 1.15,
      r: 0.9 + (i % 3) * 0.55,
    }));

    let raf = 0;
    let t = 0;

    const draw = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth || 340;
      const h = canvas.clientHeight || 360;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      if (!orbitRef.current.dragging && !reducedMotion) {
        orbitRef.current.yaw += 0.0018;
      }
      if (!reducedMotion) t += 0.016;

      const cy = Math.cos(orbitRef.current.yaw);
      const sy = Math.sin(orbitRef.current.yaw);
      const cp = Math.cos(orbitRef.current.pitch);
      const sp = Math.sin(orbitRef.current.pitch);
      const scale = Math.min(w, h) * 0.37 * orbitRef.current.zoom;

      const project = (x: number, y: number, z: number) => {
        const rx = x * cy - z * sy;
        const rz = x * sy + z * cy;
        const ry = y * cp - rz * sp;
        const rz2 = y * sp + rz * cp;
        const persp = 2.6 / (2.6 - rz2 * 0.72);
        return {
          sx: w / 2 + rx * scale * persp,
          sy: h / 2 + ry * scale * persp,
          depth: rz2,
          persp,
        };
      };

      // 1. Ambient cortical field dust
      ctx.save();
      for (const p of dust) {
        const pr = project(p.x, p.y, p.z);
        const fog = Math.max(0.06, Math.min(0.36, (1.15 - pr.depth) * 0.16));
        ctx.fillStyle = isLight ? `rgba(15, 23, 42, ${fog * 0.45})` : `rgba(148, 197, 255, ${fog})`;
        ctx.beginPath();
        ctx.arc(pr.sx, pr.sy, p.r * pr.persp, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      const proj = new Map<string, { sx: number; sy: number; depth: number; r: number; persp: number; node: PositionedNode }>();
      for (const node of positioned) {
        const breathe = reducedMotion ? 0 : Math.sin(t * 1.4 + node.phase) * 0.018;
        const pr = project(node.x, node.y + breathe, node.z);
        const baseR = node.kind === "dir" ? 7.5 : Math.max(3.6, Math.min(7.2, node.size * 0.56));
        proj.set(node.id, { sx: pr.sx, sy: pr.sy, depth: pr.depth, r: baseR * pr.persp, persp: pr.persp, node });
      }

      // 2. Volumetric cluster nebulae behind directory hubs
      ctx.save();
      ctx.globalCompositeOperation = isLight ? "source-over" : "lighter";
      for (const item of proj.values()) {
        if (item.node.kind !== "dir") continue;
        const haloR = 46 * item.persp;
        const grad = ctx.createRadialGradient(item.sx, item.sy, 2, item.sx, item.sy, haloR);
        grad.addColorStop(0, isLight ? "rgba(0, 122, 255, 0.10)" : "rgba(56, 189, 248, 0.11)");
        grad.addColorStop(1, "rgba(56, 189, 248, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(item.sx, item.sy, haloR, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // 3. Curved quadratic Bezier dendritic filaments + traveling synaptic impulses
      const edges = graph?.edges || [];
      for (let idx = 0; idx < edges.length; idx++) {
        const edge = edges[idx];
        const a = proj.get(edge.from);
        const b = proj.get(edge.to);
        if (!a || !b) continue;
        const isImport = edge.kind === "import";
        const highlighted = !neighbors || (neighbors.has(edge.from) && neighbors.has(edge.to));
        const depthAlpha = Math.max(0.18, Math.min(1, (1.15 - (a.depth + b.depth) * 0.5) / 2.0));
        const mx = (a.sx + b.sx) * 0.5 + (a.sy - b.sy) * (isImport ? 0.16 : 0.08);
        const my = (a.sy + b.sy) * 0.5 + (b.sx - a.sx) * (isImport ? 0.16 : 0.08);

        const agentHit = activeAgentByNode.get(edge.from) || activeAgentByNode.get(edge.to);
        ctx.strokeStyle = !highlighted
          ? isLight ? "rgba(15, 23, 42, 0.05)" : "rgba(148, 163, 184, 0.06)"
          : agentHit
            ? `${agentHit.color}88`
            : isImport
              ? isLight ? `rgba(0, 122, 255, ${0.42 * depthAlpha})` : `rgba(56, 189, 248, ${0.45 * depthAlpha})`
              : isLight ? `rgba(71, 85, 105, ${0.22 * depthAlpha})` : `rgba(148, 163, 184, ${0.22 * depthAlpha})`;
        ctx.lineWidth = highlighted ? (isImport || agentHit ? 1.5 : 0.95) : 0.5;
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.quadraticCurveTo(mx, my, b.sx, b.sy);
        ctx.stroke();

        // Flowing synaptic pulse along Bezier filament
        if (highlighted && !reducedMotion && (isImport || agentHit || idx % 2 === 0)) {
          const u = ((t * (agentHit ? 0.85 : 0.42) + idx * 0.17) % 1 + 1) % 1;
          const inv = 1 - u;
          const px = inv * inv * a.sx + 2 * inv * u * mx + u * u * b.sx;
          const py = inv * inv * a.sy + 2 * inv * u * my + u * u * b.sy;
          const pulseColor = agentHit ? agentHit.color : isImport ? "#38bdf8" : "#6ee7b7";
          const spImg = getSprite(pulseColor);
          const sz = agentHit ? 16 : 11;
          ctx.save();
          ctx.globalCompositeOperation = isLight ? "source-over" : "lighter";
          ctx.globalAlpha = 0.88 * depthAlpha;
          ctx.drawImage(spImg, px - sz / 2, py - sz / 2, sz, sz);
          ctx.restore();
        }
      }

      // 4. Volumetric luminous neurons back-to-front
      const sorted = [...proj.values()].sort((a, b) => a.depth - b.depth);
      projectedRef.current = sorted.map(s => ({ id: s.node.id, sx: s.sx, sy: s.sy, r: Math.max(8, s.r + 3) }));

      for (const item of sorted) {
        const activeNode = !neighbors || neighbors.has(item.node.id);
        const isFocus = focusedId === item.node.id;
        const agentHit = activeAgentByNode.get(item.node.id);
        const depthAlpha = Math.max(0.24, Math.min(1, (1.15 - item.depth) / 2.0));
        const baseColor = agentHit ? agentHit.color : LANG_COLORS[item.node.lang] || "#94a3b8";
        const sprite = getSprite(baseColor);
        const glowSize = (isFocus ? item.r * 5.2 : agentHit ? item.r * 4.6 : item.r * 3.4);

        ctx.save();
        ctx.globalCompositeOperation = isLight ? "source-over" : "lighter";
        ctx.globalAlpha = activeNode ? depthAlpha : 0.16;
        ctx.drawImage(sprite, item.sx - glowSize / 2, item.sy - glowSize / 2, glowSize, glowSize);
        ctx.restore();

        // Crisp neuron soma core
        ctx.save();
        ctx.globalAlpha = activeNode ? Math.min(1, depthAlpha + 0.08) : 0.18;
        ctx.fillStyle = isFocus ? "#ffffff" : baseColor;
        ctx.beginPath();
        ctx.arc(item.sx, item.sy, isFocus ? item.r * 0.72 : item.r * 0.48, 0, Math.PI * 2);
        ctx.fill();

        if (isFocus || item.node.kind === "dir" || agentHit) {
          ctx.globalAlpha = activeNode ? Math.max(0.35, Math.min(1, depthAlpha + 0.12)) : 0.2;
          ctx.fillStyle = isLight ? "rgba(17, 24, 39, 0.88)" : "rgba(241, 245, 249, 0.90)";
          ctx.font = `${isFocus ? "600 11px" : "500 10px"} -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif`;
          const tag = agentHit ? `${item.node.label} (${agentHit.agent})` : item.node.label;
          ctx.fillText(tag, item.sx + item.r + 5, item.sy + 3.5);
        }
        ctx.restore();
      }

      if (!reducedMotion && !document.hidden) {
        raf = requestAnimationFrame(draw);
      }
    };

    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [positioned, graph, neighbors, focusedId, theme, activeAgentByNode]);

  const focusedNode = useMemo(
    () => positioned.find(n => n.id === focusedId) || null,
    [positioned, focusedId],
  );

  const focusedEdgesCount = useMemo(() => {
    if (!focusedId || !graph) return 0;
    return graph.edges.filter(e => e.from === focusedId || e.to === focusedId).length;
  }, [focusedId, graph]);

  if (!projectId) {
    return (
      <div className="neural-brief-card">
        Open a Project Group Chat to inspect its isolated Neural Network Code Field.
      </div>
    );
  }

  return (
    <div className="neural-field-shell">
      <div className="neural-hud-bar">
        <span>
          <strong>{graph?.projectName || projectName || "Project"}</strong> — {graph?.nodes.length || 0} neurons, {graph?.edges.length || 0} synapses
        </span>
        {focusedId && (
          <button type="button" className="btn-ghost" onClick={() => setFocusedId(null)} style={{ height: 24, fontSize: 11.5 }}>
            Reset focus
          </button>
        )}
      </div>

      <div className="neural-field-canvas-wrap">
        <canvas
          id="neuralGraphCanvas"
          ref={canvasRef}
          onWheel={e => {
            e.preventDefault();
            const next = orbitRef.current.zoom * (e.deltaY > 0 ? 0.92 : 1.08);
            orbitRef.current.zoom = Math.max(0.65, Math.min(2.1, next));
          }}
          onPointerDown={e => {
            orbitRef.current.dragging = true;
            orbitRef.current.moved = false;
            orbitRef.current.lastX = e.clientX;
            orbitRef.current.lastY = e.clientY;
          }}
          onPointerMove={e => {
            if (!orbitRef.current.dragging) return;
            const dx = e.clientX - orbitRef.current.lastX;
            const dy = e.clientY - orbitRef.current.lastY;
            if (Math.abs(dx) > 2 || Math.abs(dy) > 2) orbitRef.current.moved = true;
            orbitRef.current.yaw += dx * 0.008;
            orbitRef.current.pitch = Math.max(-1.1, Math.min(1.1, orbitRef.current.pitch + dy * 0.008));
            orbitRef.current.lastX = e.clientX;
            orbitRef.current.lastY = e.clientY;
          }}
          onPointerUp={() => {
            orbitRef.current.dragging = false;
          }}
          onPointerLeave={() => {
            orbitRef.current.dragging = false;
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
        <div className="neural-field-overlay">
          <span>{loading ? "Indexing neural field..." : "Drag to orbit · Scroll to zoom · Click neuron"}</span>
          {activeAgentByNode.size > 0 && <span>{activeAgentByNode.size} live agent pulse</span>}
        </div>
      </div>

      {focusedNode && (
        <div className="neural-brief-card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
            <strong>{focusedNode.label}</strong>
            <span style={{ fontSize: 11, color: "var(--motchi-text-muted)" }}>{focusedNode.lang}</span>
          </div>
          {focusedNode.path && (
            <div style={{ fontFamily: "var(--motchi-font-mono)", fontSize: 11, color: "var(--motchi-accent)", marginBottom: 4 }}>
              {focusedNode.path}
            </div>
          )}
          <div style={{ fontSize: 12, color: "var(--motchi-text-secondary)" }}>
            {focusedEdgesCount} synaptic connections in this project worktree.
            {activeAgentByNode.get(focusedNode.id)
              ? ` Active pulse from ${activeAgentByNode.get(focusedNode.id)?.agent}.`
              : ""}
          </div>
        </div>
      )}
    </div>
  );
}
