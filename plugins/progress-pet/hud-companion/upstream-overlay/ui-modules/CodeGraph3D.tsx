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
  nodes: CodeGraphNode[];
  edges: CodeGraphEdge[];
  isolated?: boolean;
}

interface PositionedNode extends CodeGraphNode {
  x: number;
  y: number;
  z: number;
}

const LANG_COLORS: Record<string, string> = {
  rust: "#fb923c",
  typescript: "#38bdf8",
  javascript: "#facc15",
  css: "#c084fc",
  python: "#34d399",
  swift: "#f472b6",
  java: "#f87171",
  docs: "#94a3b8",
  dir: "#6ee7b7",
};

/**
 * Transparent background-synced 3D Neural Code Graph strictly isolated to `projectId`.
 * Never renders or links nodes belonging to any other project.
 */
export function CodeGraph3D({
  projectId,
  projectName,
  request,
}: {
  projectId?: string | null;
  projectName?: string;
  request: (method: string, params?: unknown) => Promise<unknown>;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [graph, setGraph] = useState<CodeGraphSnapshot | null>(null);
  const [loading, setLoading] = useState(false);
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const orbitRef = useRef({ yaw: 0.45, pitch: 0.28, dragging: false, lastX: 0, lastY: 0 });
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
      arguments: { project_id: projectId },
    }) as Promise<CodeGraphSnapshot>)
      .then(res => {
        if (!active) return;
        // Enforce strict per-project isolation on the client side as well.
        const safeNodes = (res?.nodes || []).filter(n => n.projectId === projectId);
        const validIds = new Set(safeNodes.map(n => n.id));
        const safeEdges = (res?.edges || []).filter(
          e => e.projectId === projectId && validIds.has(e.from) && validIds.has(e.to),
        );
        setGraph({ ...res, projectId, nodes: safeNodes, edges: safeEdges, isolated: true });
      })
      .catch(() => {
        if (active) setGraph({ projectId, projectName, nodes: [], edges: [], isolated: true });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [projectId, projectName]);

  const positioned = useMemo<PositionedNode[]>(() => {
    if (!graph?.nodes.length) return [];
    const n = graph.nodes.length;
    const golden = Math.PI * (3 - Math.sqrt(5));
    return graph.nodes.map((node, i) => {
      const y = 1 - (i / Math.max(1, n - 1)) * 2;
      const radius = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = golden * i;
      const scale = node.kind === "dir" ? 0.58 : 1.0;
      return {
        ...node,
        x: Math.cos(theta) * radius * scale,
        y: y * scale,
        z: Math.sin(theta) * radius * scale,
      };
    });
  }, [graph]);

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
    let raf = 0;
    let pulse = 0;
    const byId = new Map(positioned.map(p => [p.id, p]));

    const draw = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.clientWidth || 320;
      const h = canvas.clientHeight || 360;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);

      if (!orbitRef.current.dragging) {
        orbitRef.current.yaw += 0.0022;
      }
      pulse = (pulse + 0.014) % 1;

      const cy = Math.cos(orbitRef.current.yaw);
      const sy = Math.sin(orbitRef.current.yaw);
      const cp = Math.cos(orbitRef.current.pitch);
      const sp = Math.sin(orbitRef.current.pitch);
      const scale = Math.min(w, h) * 0.36;

      const proj = new Map<string, { sx: number; sy: number; depth: number; r: number; node: PositionedNode }>();
      for (const node of positioned) {
        const rx = node.x * cy - node.z * sy;
        const rz = node.x * sy + node.z * cy;
        const ry = node.y * cp - rz * sp;
        const rz2 = node.y * sp + rz * cp;
        const persp = 2.4 / (2.4 - rz2 * 0.65);
        const sx = w / 2 + rx * scale * persp;
        const sy2 = h / 2 + ry * scale * persp;
        const r = Math.max(3, Math.min(9, (node.size * 0.55) * persp));
        proj.set(node.id, { sx, sy: sy2, depth: rz2, r, node });
      }

      // Draw edges + synaptic pulse
      for (const edge of graph?.edges || []) {
        const a = proj.get(edge.from);
        const b = proj.get(edge.to);
        if (!a || !b) continue;
        const highlighted = !neighbors || (neighbors.has(edge.from) && neighbors.has(edge.to));
        ctx.strokeStyle = highlighted ? "rgba(56, 189, 248, 0.32)" : "rgba(148, 163, 184, 0.07)";
        ctx.lineWidth = highlighted ? 1.15 : 0.6;
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.stroke();

        if (highlighted) {
          const px = a.sx + (b.sx - a.sx) * pulse;
          const py = a.sy + (b.sy - a.sy) * pulse;
          ctx.fillStyle = "rgba(110, 231, 183, 0.78)";
          ctx.beginPath();
          ctx.arc(px, py, 1.8, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Draw nodes back-to-front
      const sorted = [...proj.values()].sort((a, b) => a.depth - b.depth);
      projectedRef.current = sorted.map(s => ({ id: s.node.id, sx: s.sx, sy: s.sy, r: s.r }));
      for (const item of sorted) {
        const activeNode = !neighbors || neighbors.has(item.node.id);
        const isFocus = focusedId === item.node.id;
        ctx.globalAlpha = activeNode ? 0.95 : 0.2;
        ctx.fillStyle = LANG_COLORS[item.node.lang] || "#94a3b8";
        ctx.beginPath();
        ctx.arc(item.sx, item.sy, isFocus ? item.r + 2.5 : item.r, 0, Math.PI * 2);
        ctx.fill();
        if (isFocus || item.node.kind === "dir") {
          ctx.fillStyle = "rgba(226, 232, 240, 0.88)";
          ctx.font = "10px -apple-system, BlinkMacSystemFont, sans-serif";
          ctx.fillText(item.node.label, item.sx + item.r + 4, item.sy + 3);
        }
      }
      ctx.globalAlpha = 1;
      if (byId.size > 0 && !document.hidden) {
        raf = requestAnimationFrame(draw);
      }
    };

    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [positioned, graph, neighbors, focusedId]);

  const focusedNode = useMemo(
    () => positioned.find(n => n.id === focusedId) || null,
    [positioned, focusedId],
  );

  if (!projectId) {
    return (
      <div className="neural-brief-card">
        Select a Project Group Chat or Orchestra run to inspect its isolated 3D Code Graph.
      </div>
    );
  }

  return (
    <div>
      <div className="neural-hud-bar">
        <span>
          <strong>{graph?.projectName || projectName || "Project"}</strong> · {graph?.nodes.length || 0} nodes (isolated)
        </span>
        {focusedId && (
          <button
            type="button"
            className="wb-turn-action-btn"
            onClick={() => setFocusedId(null)}
          >
            Reset focus
          </button>
        )}
      </div>
      <div className="neural-canvas-wrap">
        <canvas
          id="neuralGraphCanvas"
          ref={canvasRef}
          onPointerDown={e => {
            orbitRef.current.dragging = true;
            orbitRef.current.lastX = e.clientX;
            orbitRef.current.lastY = e.clientY;
          }}
          onPointerMove={e => {
            if (!orbitRef.current.dragging) return;
            orbitRef.current.yaw += (e.clientX - orbitRef.current.lastX) * 0.008;
            orbitRef.current.pitch = Math.max(
              -1.2,
              Math.min(1.2, orbitRef.current.pitch + (e.clientY - orbitRef.current.lastY) * 0.008),
            );
            orbitRef.current.lastX = e.clientX;
            orbitRef.current.lastY = e.clientY;
          }}
          onPointerUp={e => {
            const moved = Math.hypot(e.clientX - orbitRef.current.lastX, e.clientY - orbitRef.current.lastY);
            orbitRef.current.dragging = false;
            if (moved < 5 && canvasRef.current) {
              const rect = canvasRef.current.getBoundingClientRect();
              const x = e.clientX - rect.left;
              const y = e.clientY - rect.top;
              const hit = [...projectedRef.current]
                .reverse()
                .find(p => Math.hypot(p.sx - x, p.sy - y) <= p.r + 6);
              setFocusedId(hit ? hit.id : null);
            }
          }}
          onPointerLeave={() => {
            orbitRef.current.dragging = false;
          }}
        />
      </div>
      {loading && <div className="neural-brief-card">Indexing project code graph…</div>}
      {focusedNode && (
        <div className="neural-brief-card">
          <strong>{focusedNode.label}</strong> ({focusedNode.lang})
          {focusedNode.path && <div style={{ opacity: 0.72, fontSize: 11 }}>{focusedNode.path}</div>}
          <div style={{ marginTop: 4, opacity: 0.85 }}>
            1-hop neighborhood: {Math.max(0, (neighbors?.size || 1) - 1)} linked nodes inside this project only.
          </div>
        </div>
      )}
    </div>
  );
}
