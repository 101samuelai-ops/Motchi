/**
 * Right-Rail Live MRT Agent Map for Motchi Hub Workbench.
 *
 * - Downward MRT transit map branching horizontally as other agents join
 * - Real Simple-mode animated agentic icons (`SimpleBotIcon` / `TeamShapeNode`)
 * - Strict agent brand colors only (zero unrelated decorative/status colors)
 * - Directional arrowheads on every track segment (downward, outward branch, inward merge)
 * - Struck-off / losing ideas shown as dimmed dashed dead-end spurs + `Hide struck-off` toggle
 * - Inline expandable station drawer: Worktree, Paper Plane receipt, Canonical <-> BabelTele toggle,
 *   first-resolution-wins Gate pills, explicit Uncertain Reconcile, and Jump to turn.
 */
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  lifecycleToIconState,
  resolveSimpleAgent,
  TeamShapeNode,
} from "./SimpleBotIcon";

export interface MrtGateInfo {
  gate_id: string;
  run_id: string;
  question: string;
  options: string[];
  status: string;
  resolved_answer?: string | null;
}

export interface MrtTeamPill {
  id: string;
  name: string;
  leaderAgent: string;
  leaderFallback?: boolean;
  actualTokens?: number;
  estimatedTokens?: number;
}

export interface MrtStation {
  id: string;
  lane: number;
  parent: string | null;
  mergeFrom?: string[];
  agent: string;
  team: string[];
  teamId?: string;
  teamName?: string;
  leaderAgent?: string;
  leaderFallback?: boolean;
  role: string;
  title: string;
  status: string;
  struck?: boolean;
  struckReason?: string;
  worktree?: string;
  receipt?: string;
  canonical?: string;
  babeltele?: string;
  turnId?: string;
  runId?: string;
  taskId?: string;
  dispatchId?: string;
  gate?: MrtGateInfo;
}

export interface OrchMapSnapshot {
  project_id: string;
  runs: Array<{ run_id: string; objective_summary: string; status: string; consumer_generation: number }>;
  tasks: Array<{ task_id: string; run_id: string; title: string; spec: string; status: string; active_dispatch_id?: string | null; worktree_mode: string }>;
  dispatches: Array<{ dispatch_id: string; task_id: string; run_id: string; agent_id: string; role: string; status: string; operation_id: string }>;
  gates: MrtGateInfo[];
  receipts: Array<{ receipt_id: string; operation_id: string; task_id?: string | null; dispatch_id?: string | null; status: string; paper_plane_id?: string | null }>;
  leases: Array<{ lease_id: string; task_id: string; dispatch_id: string; mode: string; worktree_path: string; base_revision: string; status: string }>;
  evidence: Array<{ evidence_id: string; task_id: string; dispatch_id: string; verifier_agent_id: string; worktree_revision: string; passed: boolean }>;
}

interface Props {
  projectId: string;
  projectName: string;
  snapshot: OrchMapSnapshot | null;
  teams?: MrtTeamPill[];
  addressedTeamName?: string | null;
  fallbackAssignments?: Array<{ id: string; agent: string; title: string; status: string; receiptId?: string | null }>;
  railWide: boolean;
  onJumpToTurn?: (turnId: string) => void;
  onResolveGate?: (gate: MrtGateInfo, answer: string) => Promise<void>;
  onReconcileDispatch?: (station: MrtStation) => Promise<void>;
}

function buildStationsFromSnapshot(
  snapshot: OrchMapSnapshot | null,
  fallbackAssignments: Props["fallbackAssignments"],
): MrtStation[] {
  if (snapshot && snapshot.tasks.length > 0) {
    const stations: MrtStation[] = [];
    const run = snapshot.runs[0];
    const rootId = run ? `run:${run.run_id}` : "run:root";
    if (run) {
      const uniqueAgents = Array.from(new Set(["motchi", ...snapshot.dispatches.map((d) => d.agent_id)]));
      stations.push({
        id: rootId,
        lane: 0,
        parent: null,
        agent: "motchi",
        team: uniqueAgents.slice(0, 5),
        role: "Run",
        title: run.objective_summary,
        status: run.status,
        runId: run.run_id,
        worktree: `gen ${run.consumer_generation}`,
        canonical: run.objective_summary,
      });
    }

    const leaseByDisp = new Map(snapshot.leases.map((l) => [l.dispatch_id, l]));
    const rcptByDisp = new Map(snapshot.receipts.filter((r) => r.dispatch_id).map((r) => [r.dispatch_id!, r]));
    const evByTask = new Map(snapshot.evidence.map((e) => [e.task_id, e]));

    snapshot.tasks.forEach((task) => {
      const dispatches = snapshot.dispatches.filter((d) => d.task_id === task.task_id);
      if (dispatches.length === 0) {
        stations.push({
          id: `task:${task.task_id}`,
          lane: 0,
          parent: run ? rootId : null,
          agent: "motchi",
          team: ["motchi"],
          role: "Task",
          title: task.title,
          status: task.status,
          struck: task.status === "cancelled" || task.status === "failed",
          struckReason: task.status === "cancelled" ? "Cancelled" : task.status === "failed" ? "Failed" : undefined,
          worktree: task.worktree_mode,
          canonical: task.spec,
          runId: task.run_id,
          taskId: task.task_id,
        });
        return;
      }

      const passingDispIds: string[] = [];
      dispatches.forEach((disp, idx) => {
        const lease = leaseByDisp.get(disp.dispatch_id);
        const rcpt = rcptByDisp.get(disp.dispatch_id);
        const struck = disp.status === "cancelled" || disp.status === "failed";
        if (!struck) passingDispIds.push(`disp:${disp.dispatch_id}`);
        stations.push({
          id: `disp:${disp.dispatch_id}`,
          lane: dispatches.length > 1 ? idx + 1 : 1,
          parent: run ? rootId : null,
          agent: disp.agent_id,
          team: [disp.agent_id],
          role: dispatches.length > 1 ? `Impl ${String.fromCharCode(65 + idx)}` : disp.role,
          title: task.title,
          status: disp.status,
          struck,
          struckReason: disp.status === "cancelled" ? "Cancelled loser" : disp.status === "failed" ? "Failed check" : undefined,
          worktree: lease ? `${lease.mode} (${lease.base_revision.slice(0, 7)})` : task.worktree_mode,
          receipt: rcpt ? `${rcpt.receipt_id}${rcpt.paper_plane_id ? ` · ${rcpt.paper_plane_id}` : ""}` : disp.operation_id,
          canonical: task.spec,
          babeltele: `@[G=Goal,WT=Worktree]\nG=${task.title}\nWT=${lease ? lease.worktree_path : task.worktree_mode}`,
          runId: disp.run_id,
          taskId: disp.task_id,
          dispatchId: disp.dispatch_id,
        });
      });

      const ev = evByTask.get(task.task_id);
      if (ev) {
        stations.push({
          id: `ev:${ev.evidence_id}`,
          lane: 0,
          parent: run ? rootId : null,
          mergeFrom: passingDispIds,
          agent: ev.verifier_agent_id,
          team: [ev.verifier_agent_id],
          role: "Verify",
          title: `Verified rev ${ev.worktree_revision.slice(0, 7)}`,
          status: ev.passed ? "completed" : "failed",
          struck: !ev.passed,
          struckReason: ev.passed ? undefined : "Verification failed",
          worktree: `pinned_checkpoint (${ev.worktree_revision.slice(0, 7)})`,
          receipt: ev.evidence_id,
          canonical: `Verifier ${ev.verifier_agent_id} bound checks to ${ev.worktree_revision}.`,
          runId: task.run_id,
          taskId: task.task_id,
        });
      }
    });

    snapshot.gates.forEach((gate) => {
      stations.push({
        id: `gate:${gate.gate_id}`,
        lane: 0,
        parent: stations.length > 0 ? stations[stations.length - 1].id : null,
        agent: "motchi",
        team: ["motchi"],
        role: "Gate",
        title: gate.question,
        status: gate.status === "resolved" ? "completed" : "blocked",
        runId: gate.run_id,
        gate,
        canonical: `Decision Gate (${gate.status}): ${gate.question}`,
      });
    });

    return stations;
  }

  // Graceful fallback to existing Workbench taskProgress assignments
  if (fallbackAssignments && fallbackAssignments.length > 0) {
    return fallbackAssignments.map((item, idx) => ({
      id: `assign:${item.id}`,
      lane: idx === 0 ? 0 : 1,
      parent: idx === 0 ? null : `assign:${fallbackAssignments[0].id}`,
      agent: item.agent,
      team: [item.agent],
      role: "Task",
      title: item.title,
      status: item.status,
      struck: item.status === "cancelled" || item.status === "failed",
      receipt: item.receiptId || undefined,
      canonical: item.title,
    }));
  }
  return [];
}

function stateBadgeLabel(status: string): string {
  switch ((status || "").toLowerCase()) {
    case "completed":
    case "done":
      return "✓ Verified";
    case "working":
    case "claimed":
    case "active":
      return "● Live working";
    case "verifying":
      return "◎ Verifying";
    case "blocked":
      return "⏸ Needs you";
    case "uncertain":
      return "? Uncertain";
    case "cancelled":
    case "failed":
    case "struck":
      return "× Struck off";
    default:
      return status || "Idle";
  }
}

function formatTok(n?: number): string {
  if (!n || n <= 0) return "0";
  return n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
}

export function MrtAgentMap({
  projectName,
  snapshot,
  teams = [],
  addressedTeamName = null,
  fallbackAssignments,
  railWide,
  onJumpToTurn,
  onResolveGate,
  onReconcileDispatch,
}: Props) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focusedTeamId, setFocusedTeamId] = useState<string | null>(null);
  const [hideStruck, setHideStruck] = useState(false);
  const [babelMode, setBabelMode] = useState<Record<string, boolean>>({});
  const [gateConflict, setGateConflict] = useState<Record<string, string>>({});
  const [svgMarkup, setSvgMarkup] = useState("");
  const containerRef = useRef<HTMLDivElement | null>(null);

  // Auto-focus matching team pill when user addresses `@team <Name>:` in Group Chat.
  useEffect(() => {
    if (!addressedTeamName || teams.length === 0) return;
    const match = teams.find((t) => t.name.toLowerCase() === addressedTeamName.trim().toLowerCase());
    if (match) setFocusedTeamId(match.id);
  }, [addressedTeamName, teams]);

  const stations = useMemo(
    () => buildStationsFromSnapshot(snapshot, fallbackAssignments),
    [snapshot, fallbackAssignments],
  );

  // Option C: Wide rail uses Focus Lens (dim non-focused teams to 25% so bridges stay visible);
  // Compact rail auto-isolates the selected team so labels never squish.
  const laneStep = railWide ? 42 : 32;
  const laneX = (lane: number) => 26 + lane * laneStep;
  const visibleStations = stations.filter((s) => {
    if (hideStruck && s.struck) return false;
    if (focusedTeamId && !railWide && s.teamId && s.teamId !== focusedTeamId) return false;
    return true;
  });
  const maxLane = Math.max(0, ...visibleStations.map((s) => s.lane));
  const padLeft = laneX(maxLane) + 32;

  const usedAgents = useMemo(() => {
    const ids = new Set<string>();
    stations.forEach((s) => (s.team.length ? s.team : [s.agent]).forEach((a) => ids.add(resolveSimpleAgent(a).id)));
    return Array.from(ids).map((id) => resolveSimpleAgent(id));
  }, [stations]);

  useLayoutEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const isProceeding = (status: string) =>
      ["working", "verifying", "dispatched", "claimed", "thinking", "active", "in_progress"].includes(
        (status || "").toLowerCase(),
      );

    // Smooth cubic Bezier S-curve (zero flat horizontal segments).
    const buildCurvePath = (x1: number, y1: number, x2: number, y2: number) => {
      if (Math.abs(x2 - x1) < 1) return `M ${x1} ${y1} L ${x2} ${y2}`;
      const dy = Math.max(24, y2 - y1);
      if (dy <= 92) {
        const c1y = y1 + dy * 0.55;
        const c2y = y2 - dy * 0.55;
        return `M ${x1} ${y1} C ${x1} ${c1y.toFixed(1)}, ${x2} ${c2y.toFixed(1)}, ${x2} ${y2}`;
      }
      const span = Math.min(72, dy * 0.42);
      const bendY = y1 + span;
      const c1y = y1 + span * 0.58;
      const c2y = bendY - span * 0.58;
      return `M ${x1} ${y1} C ${x1} ${c1y.toFixed(1)}, ${x2} ${c2y.toFixed(1)}, ${x2} ${bendY.toFixed(1)} L ${x2} ${y2}`;
    };

    const draw = () => {
      const coords: Record<string, { x: number; y: number; s: MrtStation }> = {};
      visibleStations.forEach((s) => {
        const row = container.querySelector<HTMLElement>(`[data-mrt-row="${s.id}"]`);
        if (!row) return;
        const btn = row.querySelector<HTMLElement>(".mrt-station-btn");
        const cy = btn ? btn.offsetHeight / 2 : 26;
        row.style.setProperty("--mrt-node-cy", `${cy}px`);
        coords[s.id] = { x: laneX(s.lane), y: row.offsetTop + cy, s };
      });

      const paths: string[] = [];
      const dots: string[] = [];
      const arrows: string[] = [];
      let trackIdx = 0;

      const addTrack = (
        d: string,
        color: string,
        opacity: number,
        sw: number,
        dash: string,
        moving: boolean,
        forkDot?: { x: number; y: number },
        mergeDot?: { x: number; y: number },
      ) => {
        const tid = `t-${trackIdx++}`;
        paths.push(`<path data-track-id="${tid}" d="${d}" fill="none" stroke="${color}" stroke-opacity="${opacity}" stroke-width="${sw}" stroke-linecap="round"${dash} />`);
        if (forkDot) {
          dots.push(`<circle cx="${forkDot.x.toFixed(1)}" cy="${forkDot.y.toFixed(1)}" r="4" fill="#0f1116" stroke="${color}" stroke-opacity="${opacity}" stroke-width="2" />`);
        }
        if (mergeDot) {
          dots.push(`<circle cx="${mergeDot.x.toFixed(1)}" cy="${mergeDot.y.toFixed(1)}" r="4.2" fill="${color}" fill-opacity="${opacity}" stroke="#0f1116" stroke-width="1.5" />`);
        }
        arrows.push(`<path data-arrow-for="${tid}" data-moving="${moving ? "1" : "0"}" d="M -5.5 -4.8 L 1.8 0 L -5.5 4.8" fill="none" stroke="${color}" stroke-opacity="${Math.min(1, opacity + 0.05)}" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" />`);
      };

      Object.values(coords).forEach(({ x, y, s }) => {
        const color = resolveSimpleAgent(s.agent).color;
        const opacity = s.struck ? 0.38 : 0.94;
        const dash = s.struck ? ' stroke-dasharray="5 4"' : s.status === "uncertain" ? ' stroke-dasharray="3 4"' : "";
        const sw = s.struck ? 2.2 : 3;
        const moving = !s.struck && isProceeding(s.status);

        if (s.parent && coords[s.parent]) {
          const par = coords[s.parent];
          const isBranch = Math.abs(x - par.x) >= 1;
          const startY = isBranch && y - par.y > 60 ? par.y + 34 : par.y;
          const d = buildCurvePath(par.x, startY, x, y);
          addTrack(d, color, opacity, sw, dash, moving, isBranch ? { x: par.x, y: startY } : undefined);
        }
        if (s.mergeFrom) {
          s.mergeFrom.forEach((srcId) => {
            const src = coords[srcId];
            if (!src) return;
            const mColor = resolveSimpleAgent(src.s.agent).color;
            const mergeY = y - src.y > 54 ? y - 26 : y;
            const d = buildCurvePath(src.x, src.y, x, mergeY);
            addTrack(d, mColor, 0.94, 2.8, "", moving, undefined, { x, y: mergeY });
          });
        }
      });
      setSvgMarkup(paths.join("") + dots.join("") + arrows.join(""));
    };

    draw();
    const ro = new ResizeObserver(draw);
    ro.observe(container);
    return () => ro.disconnect();
  }, [visibleStations, selectedId, railWide, babelMode]);

  // Position open-V arrows on each curve; glide along path at 30fps while proceeding, stationary when done.
  useEffect(() => {
    const svg = containerRef.current?.querySelector<SVGSVGElement>(".mrt-svg");
    if (!svg || !svgMarkup) return;
    const reduced = typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const items: Array<{ path: SVGPathElement; arrow: SVGPathElement; len: number; moving: boolean }> = [];
    svg.querySelectorAll<SVGPathElement>("[data-arrow-for]").forEach((arrow) => {
      const tid = arrow.getAttribute("data-arrow-for");
      const path = tid ? svg.querySelector<SVGPathElement>(`[data-track-id="${tid}"]`) : null;
      if (!path) return;
      const len = path.getTotalLength();
      const moving = !reduced && arrow.getAttribute("data-moving") === "1" && len > 28;
      items.push({ path, arrow, len, moving });
    });

    const placeAt = (item: { path: SVGPathElement; arrow: SVGPathElement; len: number }, dist: number) => {
      const d0 = Math.max(0, Math.min(item.len - 0.5, dist));
      const p1 = item.path.getPointAtLength(d0);
      const p2 = item.path.getPointAtLength(Math.min(item.len, d0 + 1.5));
      const deg = (Math.atan2(p2.y - p1.y, p2.x - p1.x) * 180) / Math.PI;
      item.arrow.setAttribute("transform", `translate(${p1.x.toFixed(1)},${p1.y.toFixed(1)}) rotate(${deg.toFixed(1)})`);
    };

    items.forEach((it) => placeAt(it, it.len * 0.52));
    if (!items.some((it) => it.moving)) return;

    let raf = 0;
    let lastMs = 0;
    const step = (now: number) => {
      if (document.visibilityState !== "hidden" && now - lastMs >= 33.3) {
        lastMs = now;
        const t = now / 1000;
        for (const it of items) {
          if (!it.moving) continue;
          const span = Math.max(24, it.len * 0.66);
          const travel = ((t * 52) % span) + it.len * 0.17;
          placeAt(it, travel);
        }
      }
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [svgMarkup]);

  useEffect(() => {
    setSelectedId(null);
  }, [projectName]);

  if (stations.length === 0) {
    return (
      <div className="mrt-empty">
        <TeamShapeNode team={["motchi"]} primaryAgent="motchi" state="idle" />
        <p className="motchi-muted">No orchestration run recorded for {projectName} yet.</p>
      </div>
    );
  }

  return (
    <div className="mrt-root">
      {teams.length > 0 && (
        <div className="mrt-team-pills" role="tablist" aria-label="Group chat teams">
          <button
            type="button"
            role="tab"
            aria-selected={focusedTeamId === null}
            className={`mrt-team-pill ${focusedTeamId === null ? "active" : ""}`}
            onClick={() => setFocusedTeamId(null)}
          >
            All ({teams.length})
          </button>
          {teams.map((t) => {
            const dotColor = resolveSimpleAgent(t.leaderFallback ? "motchi" : t.leaderAgent).color;
            const tok = t.estimatedTokens ? `${formatTok(t.actualTokens)}/${formatTok(t.estimatedTokens)}` : "";
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={focusedTeamId === t.id}
                className={`mrt-team-pill ${focusedTeamId === t.id ? "active" : ""}`}
                onClick={() => setFocusedTeamId(focusedTeamId === t.id ? null : t.id)}
                title={t.leaderFallback ? `${t.name} (leader offline → Motchi)` : t.name}
              >
                <span className="mrt-pill-dot" style={{ background: dotColor }} />
                <span>{t.name}</span>
                {tok && <span className="mrt-pill-tok">{tok}</span>}
              </button>
            );
          })}
        </div>
      )}

      <div className="mrt-toolbar">
        <div className="mrt-legend">
          {usedAgents.map((a) => (
            <span className="mrt-legend-item" key={a.id}>
              <span className="mrt-legend-swatch" style={{ background: a.color }} />
              {a.name}
            </span>
          ))}
        </div>
        <label className="mrt-toggle">
          <input type="checkbox" checked={hideStruck} onChange={(e) => setHideStruck(e.target.checked)} />
          Hide struck-off
        </label>
      </div>

      <div className="mrt-container" ref={containerRef}>
        <svg className="mrt-svg" aria-hidden="true" dangerouslySetInnerHTML={{ __html: svgMarkup }} />
        <div className="mrt-nodes">
          {visibleStations.map((s) => {
            const spec = resolveSimpleAgent(s.agent);
            const iconState = lifecycleToIconState(s.struck ? "failed" : s.status);
            const isSelected = selectedId === s.id;
            const isDimmed = Boolean(focusedTeamId && railWide && s.teamId && s.teamId !== focusedTeamId);
            const useBt = !!babelMode[s.id] && !!s.babeltele;
            const teamNames = (s.team.length ? s.team : [s.agent]).map((id) => resolveSimpleAgent(id).name).join(" + ");

            return (
              <div
                key={s.id}
                data-mrt-row={s.id}
                className={`mrt-row ${s.struck ? "is-struck" : ""} ${isDimmed ? "is-lens-dim" : ""}`}
                style={{ paddingLeft: padLeft, ["--mrt-lane-x" as string]: `${laneX(s.lane)}px` }}
              >
                <div className="mrt-track-node">
                  <TeamShapeNode
                    team={s.team}
                    primaryAgent={s.agent}
                    leaderAgent={s.leaderAgent}
                    leaderFallback={s.leaderFallback}
                    teamName={s.teamName}
                    state={iconState}
                    struck={s.struck}
                  />
                </div>

                <button
                  type="button"
                  className={`mrt-station-btn ${isSelected ? "selected" : ""} ${s.struck ? "struck" : ""}`}
                  style={{ ["--mrt-station-color" as string]: spec.color }}
                  onClick={() => setSelectedId(isSelected ? null : s.id)}
                >
                  <span className="mrt-station-top">
                    <span className={`mrt-station-title ${s.struck ? "struck-text" : ""}`}>{s.title}</span>
                    <span className="mrt-role-pill">{s.role}</span>
                  </span>
                  <span className="mrt-station-sub">
                    <span style={{ color: s.struck ? undefined : spec.color, fontWeight: 600 }}>{teamNames}</span>
                    <span>·</span>
                    <span className={`mrt-state-tag ${s.struck || s.status === "blocked" || s.status === "uncertain" ? "dashed" : ""}`}>
                      {stateBadgeLabel(s.struck ? "struck" : s.status)}
                    </span>
                    {s.struckReason && <span>· {s.struckReason}</span>}
                  </span>
                </button>

                {isSelected && (
                  <div className="mrt-station-drawer">
                    <div className="mrt-kv">
                      {s.worktree && <><span>Worktree</span><code>{s.worktree}</code></>}
                      {s.receipt && <><span>Receipt</span><code>{s.receipt}</code></>}
                    </div>
                    {(s.canonical || s.babeltele) && (
                      <pre className="mrt-payload">{useBt ? s.babeltele : s.canonical}</pre>
                    )}

                    {s.gate && (
                      <div className="mrt-drawer-actions">
                        {s.gate.options.map((opt) => (
                          <button
                            key={opt}
                            type="button"
                            className={`mrt-action-btn ${s.gate?.resolved_answer === opt ? "selected-opt" : ""}`}
                            onClick={async () => {
                              if (s.gate?.resolved_answer && s.gate.resolved_answer !== opt) {
                                setGateConflict((prev) => ({ ...prev, [s.id]: `answer_conflict: already locked to "${s.gate?.resolved_answer}".` }));
                                return;
                              }
                              await onResolveGate?.(s.gate!, opt);
                            }}
                          >
                            {s.gate?.resolved_answer === opt ? "✓ " : ""}{opt}
                          </button>
                        ))}
                        {gateConflict[s.id] && <div className="mrt-conflict-note">{gateConflict[s.id]}</div>}
                      </div>
                    )}

                    {s.status === "uncertain" && (
                      <div className="mrt-drawer-actions">
                        <button type="button" className="mrt-action-btn" onClick={() => onReconcileDispatch?.(s)}>
                          Reconcile from original receipt
                        </button>
                        <button type="button" className="mrt-action-btn" disabled title="Blind replay of uncertain sends is forbidden">
                          Blind retry (blocked)
                        </button>
                      </div>
                    )}

                    <div className="mrt-drawer-actions">
                      {s.babeltele && (
                        <button
                          type="button"
                          className="mrt-action-btn"
                          onClick={() => setBabelMode((prev) => ({ ...prev, [s.id]: !prev[s.id] }))}
                        >
                          View: {useBt ? "BabelTele → Canonical" : "Canonical → BabelTele"}
                        </button>
                      )}
                      {s.turnId && onJumpToTurn && (
                        <button type="button" className="mrt-action-btn" onClick={() => onJumpToTurn(s.turnId!)}>
                          Jump to turn ↗
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
