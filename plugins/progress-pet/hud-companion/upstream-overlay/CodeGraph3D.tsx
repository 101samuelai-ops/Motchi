// LOCKED-UI: code-graph-3d
// 3D Neural Network Code Graph synced seamlessly to app --bg (zero rectangular card box).
import { useEffect, useMemo, useRef, useState } from "react";

type RequestFn = (method: string, params?: unknown) => Promise<unknown>;

type GraphNodeRaw = {
  id: string;
  label?: string;
  path?: string;
  kind?: string;
  symbols?: number;
  degree?: number;
  team?: string;
};

type GraphEdgeRaw = {
  source: string;
  target: string;
  kind?: string;
};

type CodeGraphSnapshot = {
  project_id?: string;
  project_path?: string;
  nodes?: GraphNodeRaw[];
  edges?: GraphEdgeRaw[];
  stats?: { files?: number; symbols?: number; edges?: number };
};

type Node3D = {
  id: string;
  label: string;
  path: string;
  kind: string;
  x: number;
  y: number;
  z: number;
  color: string;
  degree: number;
};

const FALLBACK_NODES: GraphNodeRaw[] = [
  { id: "Workbench.tsx", label: "Workbench.tsx", path: "upstream-overlay/Workbench.tsx", kind: "ts", degree: 5 },
  { id: "SimpleBotIcon.tsx", label: "SimpleBotIcon.tsx", path: "upstream-overlay/SimpleBotIcon.tsx", kind: "ts", degree: 3 },
  { id: "MrtAgentMap.tsx", label: "MrtAgentMap.tsx", path: "upstream-overlay/MrtAgentMap.tsx", kind: "ts", degree: 4 },
  { id: "CodeGraph3D.tsx", label: "CodeGraph3D.tsx", path: "upstream-overlay/CodeGraph3D.tsx", kind: "ts", degree: 3 },
  { id: "workbench.py", label: "workbench.py", path: "scripts/workbench.py", kind: "py", degree: 6 },
  { id: "chat_runtime.py", label: "chat_runtime.py", path: "scripts/chat_runtime.py", kind: "py", degree: 4 },
  { id: "group_room.py", label: "group_room.py", path: "scripts/motchi_orchestration/group_room.py", kind: "py", degree: 4 },
  { id: "code_graph.py", label: "code_graph.py", path: "scripts/motchi_orchestration/code_graph.py", kind: "py", degree: 3 },
];

const FALLBACK_EDGES: GraphEdgeRaw[] = [
  { source: "Workbench.tsx", target: "SimpleBotIcon.tsx" },
  { source: "Workbench.tsx", target: "MrtAgentMap.tsx" },
  { source: "Workbench.tsx", target: "CodeGraph3D.tsx" },
  { source: "Workbench.tsx", target: "workbench.py" },
  { source: "workbench.py", target: "chat_runtime.py" },
  { source: "workbench.py", target: "group_room.py" },
  { source: "workbench.py", target: "code_graph.py" },
  { source: "MrtAgentMap.tsx", target: "group_room.py" },
  { source: "CodeGraph3D.tsx", target: "code_graph.py" },
];

function nodeColor(kind?: string): string {
  const k = (kind || "").toLowerCase();
  if (k.includes("py")) return "#d97757";
  if (k.includes("rs")) return "#f59e0b";
  if (k.includes("ts") || k.includes("js")) return "#38bdf8";
  if (k.includes("css")) return "#ec4899";
  return "#a78bfa";
}

export function CodeGraph3D({
  request,
  projectId,
}: {
  request: RequestFn;
  projectId?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [snap, setSnap] = useState<CodeGraphSnapshot | null>(null);
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const rotRef = useRef({ rx: 0.25, ry: 0.4, dragging: false, lx: 0, ly: 0 });
  const projectedRef = useRef<{ id: string; sx: number; sy: number; r: number }[]>([]);

  const loadGraph = async (q = "") => {
    setLoading(true);
    try {
      const action = q.trim() ? "code_graph_query" : "code_graph_snapshot";
      const args: Record<string, unknown> = {};
      if (projectId) args.projectId = projectId;
      if (q.trim()) args.query = q.trim();
      const res = (await request("motchi.workbench", { action, arguments: args })) as CodeGraphSnapshot | null;
      if (res && Array.isArray(res.nodes) && res.nodes.length > 0) {
        setSnap(res);
      } else {
        setSnap({ nodes: FALLBACK_NODES, edges: FALLBACK_EDGES, stats: { files: FALLBACK_NODES.length, edges: FALLBACK_EDGES.length } });
      }
    } catch {
      setSnap({ nodes: FALLBACK_NODES, edges: FALLBACK_EDGES, stats: { files: FALLBACK_NODES.length, edges: FALLBACK_EDGES.length } });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadGraph("");
  }, [projectId]);

  const { nodes, edges } = useMemo(() => {
    const rawNodes = (snap?.nodes?.length ? snap.nodes : FALLBACK_NODES).slice(0, 48);
    const rawEdges = snap?.edges?.length ? snap.edges : FALLBACK_EDGES;
    const n = rawNodes.length;
    const golden = Math.PI * (3 - Math.sqrt(5));
    const built: Node3D[] = rawNodes.map((item, idx) => {
      const y = 1 - (idx / Math.max(1, n - 1)) * 2;
      const radius = Math.sqrt(Math.max(0, 1 - y * y));
      const theta = golden * idx;
      const spread = 105;
      return {
        id: item.id,
        label: item.label || item.path?.split("/").pop() || item.id,
        path: item.path || item.id,
        kind: item.kind || item.id.split(".").pop() || "file",
        x: Math.cos(theta) * radius * spread,
        y: y * spread * 0.78,
        z: Math.sin(theta) * radius * spread,
        color: nodeColor(item.kind || item.id),
        degree: item.degree || 2,
      };
    });
    const ids = new Set(built.map((b) => b.id));
    const filteredEdges = rawEdges.filter((e) => ids.has(e.source) && ids.has(e.target)).slice(0, 120);
    return { nodes: built, edges: filteredEdges };
  }, [snap]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let raf = 0;
    let t = 0;

    const draw = () => {
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth || 300;
      const h = canvas.clientHeight || 300;
      if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
        canvas.width = Math.round(w * dpr);
        canvas.height = Math.round(h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h); // Transparent — synced 100% to app --bg!

      if (!rotRef.current.dragging) {
        rotRef.current.ry += 0.0022;
      }
      t += 0.015;

      const { rx, ry } = rotRef.current;
      const cosY = Math.cos(ry), sinY = Math.sin(ry);
      const cosX = Math.cos(rx), sinX = Math.sin(rx);
      const fov = 340;
      const cx = w / 2;
      const cy = h / 2;

      const proj = new Map<string, { sx: number; sy: number; z: number; scale: number; node: Node3D }>();
      for (const node of nodes) {
        const x1 = node.x * cosY - node.z * sinY;
        const z1 = node.x * sinY + node.z * cosY;
        const y2 = node.y * cosX - z1 * sinX;
        const z2 = node.y * sinX + z1 * cosX;
        const scale = fov / (fov + z2 + 150);
        proj.set(node.id, { sx: cx + x1 * scale, sy: cy + y2 * scale, z: z2, scale, node });
      }

      // Synapses
      for (let i = 0; i < edges.length; i++) {
        const e = edges[i];
        const a = proj.get(e.source);
        const b = proj.get(e.target);
        if (!a || !b) continue;
        const hi = selectedId && (e.source === selectedId || e.target === selectedId);
        ctx.beginPath();
        ctx.moveTo(a.sx, a.sy);
        ctx.lineTo(b.sx, b.sy);
        ctx.strokeStyle = hi ? "rgba(167, 139, 250, 0.85)" : "rgba(148, 163, 184, 0.22)";
        ctx.lineWidth = hi ? 1.8 : 1;
        ctx.stroke();

        // Neural pulse dot traveling along highlighted or periodic edges
        if (hi || i % 3 === 0) {
          const p = (t * 0.55 + i * 0.23) % 1;
          const px = a.sx + (b.sx - a.sx) * p;
          const py = a.sy + (b.sy - a.sy) * p;
          ctx.beginPath();
          ctx.arc(px, py, hi ? 2.4 : 1.5, 0, Math.PI * 2);
          ctx.fillStyle = hi ? "#c4b5fd" : "rgba(167, 139, 250, 0.55)";
          ctx.fill();
        }
      }

      // Neurons sorted back-to-front
      const sorted = Array.from(proj.values()).sort((a, b) => b.z - a.z);
      projectedRef.current = [];
      for (const item of sorted) {
        const isSel = item.node.id === selectedId;
        const r = Math.max(3.5, (isSel ? 8.5 : 5 + Math.min(3, item.node.degree * 0.5)) * item.scale);
        projectedRef.current.push({ id: item.node.id, sx: item.sx, sy: item.sy, r: r + 6 });

        const glow = ctx.createRadialGradient(item.sx, item.sy, 0, item.sx, item.sy, r * 3.2);
        glow.addColorStop(0, item.node.color + "88");
        glow.addColorStop(1, item.node.color + "00");
        ctx.beginPath();
        ctx.arc(item.sx, item.sy, r * 3.2, 0, Math.PI * 2);
        ctx.fillStyle = glow;
        ctx.fill();

        ctx.beginPath();
        ctx.arc(item.sx, item.sy, r, 0, Math.PI * 2);
        ctx.fillStyle = item.node.color;
        ctx.fill();
        if (isSel) {
          ctx.lineWidth = 2;
          ctx.strokeStyle = "#ffffff";
          ctx.stroke();
        }

        if (isSel || item.scale > 0.72) {
          ctx.font = `${isSel ? "600 11.5px" : "10.5px"} -apple-system, BlinkMacSystemFont, sans-serif`;
          ctx.fillStyle = isSel ? "#ffffff" : "rgba(226, 232, 240, 0.78)";
          ctx.fillText(item.node.label, item.sx + r + 5, item.sy + 3.5);
        }
      }

      raf = requestAnimationFrame(draw);
    };

    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, [nodes, edges, selectedId]);

  const selectedNode = nodes.find((n) => n.id === selectedId) || null;
  const neighbors = useMemo(() => {
    if (!selectedId) return [];
    const set = new Set<string>();
    for (const e of edges) {
      if (e.source === selectedId) set.add(e.target);
      if (e.target === selectedId) set.add(e.source);
    }
    return Array.from(set);
  }, [edges, selectedId]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: 12, gap: 10 }}>
      <div style={{ display: "flex", gap: 6 }}>
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void loadGraph(query);
          }}
          placeholder="Filter files or symbols…"
          style={{
            flex: 1,
            background: "var(--surface)",
            border: "1px solid var(--border)",
            borderRadius: 8,
            padding: "6px 10px",
            fontSize: 12,
            outline: "none",
          }}
        />
        <button
          type="button"
          className="mh3-pill-btn"
          onClick={() => void loadGraph(query)}
          disabled={loading}
        >
          {loading ? "…" : "Sync"}
        </button>
      </div>

      <div style={{ position: "relative", flex: 1, minHeight: 240 }}>
        <canvas
          ref={canvasRef}
          style={{ width: "100%", height: "100%", display: "block", cursor: "grab" }}
          onMouseDown={(e) => {
            rotRef.current.dragging = true;
            rotRef.current.lx = e.clientX;
            rotRef.current.ly = e.clientY;
          }}
          onMouseMove={(e) => {
            if (!rotRef.current.dragging) return;
            const dx = e.clientX - rotRef.current.lx;
            const dy = e.clientY - rotRef.current.ly;
            rotRef.current.ry += dx * 0.008;
            rotRef.current.rx += dy * 0.008;
            rotRef.current.lx = e.clientX;
            rotRef.current.ly = e.clientY;
          }}
          onMouseUp={() => {
            rotRef.current.dragging = false;
          }}
          onMouseLeave={() => {
            rotRef.current.dragging = false;
          }}
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const x = e.clientX - rect.left;
            const y = e.clientY - rect.top;
            const hit = [...projectedRef.current]
              .reverse()
              .find((p) => Math.hypot(p.sx - x, p.sy - y) <= p.r);
            setSelectedId(hit ? hit.id : null);
          }}
        />
        <div
          style={{
            position: "absolute",
            left: 4,
            bottom: 4,
            fontSize: 11,
            color: "var(--text-3)",
            pointerEvents: "none",
          }}
        >
          Drag to orbit · Click any neuron to inspect
        </div>
      </div>

      {selectedNode ? (
        <div
          style={{
            padding: 10,
            borderRadius: 10,
            background: "var(--surface)",
            border: "1px solid var(--border)",
            fontSize: 12,
            display: "flex",
            flexDirection: "column",
            gap: 4,
          }}
        >
          <div style={{ fontWeight: 600 }}>{selectedNode.label}</div>
          <div style={{ color: "var(--text-3)", fontSize: 11 }}>{selectedNode.path}</div>
          <div style={{ color: "var(--text-2)", fontSize: 11.5 }}>
            Connected ({neighbors.length}): {neighbors.slice(0, 6).join(", ") || "none"}
          </div>
        </div>
      ) : (
        <div style={{ fontSize: 11.5, color: "var(--text-3)", display: "flex", justifyContent: "space-between" }}>
          <span>{nodes.length} indexed files</span>
          <span>{edges.length} shared links</span>
        </div>
      )}
    </div>
  );
}
