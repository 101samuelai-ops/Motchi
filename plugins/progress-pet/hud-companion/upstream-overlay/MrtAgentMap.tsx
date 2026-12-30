// LOCKED-UI: mrt-agent-map
// Option C Multi-Team MRT Map: Team Pill Bar (lens dimming + token budgets), dead-straight vertical spine,
// smooth curved horizontal branch-out elbows, hover team fan-out, Simple Mode 6-state outlines,
// Hide struck-off, Expand toggle, and live backend orch_map_snapshot / orch_gate_resolve / group_room_gate_resolve.
import { useEffect, useMemo, useState } from "react";
import { SimpleBotIcon, type AgentMotionState } from "./SimpleBotIcon";

type RequestFn = (method: string, params?: unknown) => Promise<unknown>;

type MrtTeam = {
  id: string;
  name: string;
  color: string;
  leader: string;
  members: { agent: string; role: string; state: AgentMotionState }[];
  budgetTokens: number;
};

type MrtStation = {
  id: string;
  title: string;
  teamId: string;
  agent: string;
  state: AgentMotionState;
  status: string;
  branch?: "main" | "branch";
  struck?: boolean;
  gateId?: string;
  gateKind?: "orch" | "group";
  gateOptions?: string[];
  detail?: string;
  durationSec?: number;
};

type OrchMapPayload = {
  tasks?: { task_id: string; title: string; status: string; active_dispatch_id?: string; duration_sec?: number; elapsed_sec?: number }[];
  dispatches?: { dispatch_id: string; task_id: string; agent_id: string; role: string; status: string; duration_sec?: number; elapsed_sec?: number }[];
  gates?: { gate_id: string; question: string; options?: string[]; status: string; resolved_answer?: string }[];
  groupRoom?: {
    stations?: { id?: string; event_id?: string; title?: string; speaker?: string; status?: string; team_id?: string; kind?: string }[];
    gates?: { gate_id: string; question: string; status: string; options?: string[] }[];
  };
};

const DEFAULT_TEAMS: MrtTeam[] = [
  {
    id: "coding",
    name: "Coding",
    color: "#d97757",
    leader: "claude",
    members: [
      { agent: "claude", role: "Leader", state: "speaking" },
      { agent: "codex", role: "Builder", state: "verifying" },
    ],
    budgetTokens: 4200,
  },
  {
    id: "design",
    name: "Design",
    color: "#ec4899",
    leader: "hermes",
    members: [
      { agent: "hermes", role: "Leader", state: "approved" },
      { agent: "antigravity", role: "UI", state: "idle" },
    ],
    budgetTokens: 2100,
  },
  {
    id: "reviewer",
    name: "Reviewer",
    color: "#22c55e",
    leader: "codex",
    members: [
      { agent: "codex", role: "Verifier", state: "waiting" },
      { agent: "claude", role: "Audit", state: "idle" },
    ],
    budgetTokens: 1650,
  },
];

function mapStatusToState(status: string): AgentMotionState {
  const s = (status || "").toLowerCase();
  if (["done", "approved", "verified", "passed", "resolved", "completed"].includes(s)) return "approved";
  if (["failed", "rejected", "error", "blocked", "struck"].includes(s)) return "failed";
  if (["verifying", "checking", "reviewing"].includes(s)) return "verifying";
  if (["waiting", "open", "pending", "queued"].includes(s)) return "waiting";
  if (["running", "active", "working", "talking", "speaking"].includes(s)) return "speaking";
  return "idle";
}

export function MrtAgentMap({
  request,
  projectId,
  roomId,
  onToast,
}: {
  request: RequestFn;
  projectId?: string;
  roomId?: string;
  onToast: (msg: string) => void;
}) {
  const [payload, setPayload] = useState<OrchMapPayload | null>(null);
  const [selectedTeam, setSelectedTeam] = useState<string>("all");
  const [hoveredTeam, setHoveredTeam] = useState<string | null>(null);
  const [hideStruck, setHideStruck] = useState(false);
  const [selectedStation, setSelectedStation] = useState<MrtStation | null>(null);
  const [busyGate, setBusyGate] = useState<string | null>(null);

  const loadMap = async () => {
    try {
      const res = (await request("motchi.workbench", {
        action: "orch_map_snapshot",
        arguments: { project_id: projectId || null, room_id: roomId || null },
      })) as OrchMapPayload | null;
      setPayload(res || {});
    } catch {
      setPayload({});
    }
  };

  useEffect(() => {
    void loadMap();
  }, [projectId, roomId]);

  const stations: MrtStation[] = useMemo(() => {
    const list: MrtStation[] = [];
    const dispatchByTask = new Map<string, { agent_id: string; role: string; status: string; duration_sec?: number; elapsed_sec?: number }>();
    for (const d of payload?.dispatches || []) {
      dispatchByTask.set(d.task_id, d);
    }
    for (const t of payload?.tasks || []) {
      const d = dispatchByTask.get(t.task_id);
      const agent = d?.agent_id || "claude";
      const struck = ["cancelled", "superseded", "struck"].includes((t.status || "").toLowerCase());
      const teamId =
        d?.role === "design" || agent.includes("hermes")
          ? "design"
          : d?.role === "review" || agent.includes("codex")
            ? "reviewer"
            : "coding";
      list.push({
        id: t.task_id,
        title: t.title,
        teamId,
        agent,
        state: mapStatusToState(t.status),
        status: t.status,
        branch: struck ? "branch" : list.length === 0 || teamId === "coding" ? "main" : "branch",
        struck,
        detail: d ? `${d.role} (${d.agent_id}) · ${d.status}` : t.status,
        durationSec: t.duration_sec ?? t.elapsed_sec ?? d?.duration_sec ?? d?.elapsed_sec,
      });
    }
    for (const g of payload?.gates || []) {
      list.push({
        id: `gate-${g.gate_id}`,
        title: g.question,
        teamId: "reviewer",
        agent: "codex",
        state: g.status === "open" ? "waiting" : "approved",
        status: g.status,
        branch: "branch",
        gateId: g.gate_id,
        gateKind: "orch",
        gateOptions: g.options || ["Approve", "Reject"],
        detail: g.resolved_answer ? `Resolved: ${g.resolved_answer}` : "Waiting for user decision",
      });
    }
    for (const gs of payload?.groupRoom?.stations || []) {
      list.push({
        id: gs.id || gs.event_id || `st-${list.length}`,
        title: gs.title || "Group checkpoint",
        teamId: gs.team_id || "coding",
        agent: gs.speaker || "claude",
        state: mapStatusToState(gs.status || "done"),
        status: gs.status || "recorded",
        branch: "main",
        struck: (gs.status || "").toLowerCase() === "struck",
      });
    }
    if (list.length === 0) {
      return [
        { id: "s1", title: "Room initialized", teamId: "coding", agent: "claude", state: "approved", status: "done", branch: "main", detail: "SQLite append-only group log ready" },
        { id: "s2", title: "UI & token sync", teamId: "design", agent: "hermes", state: "speaking", status: "active", branch: "branch", detail: "Simple Mode outlines & brand marks synced" },
        { id: "s3", title: "Verify backend RPCs", teamId: "reviewer", agent: "codex", state: "verifying", status: "verifying", branch: "branch", detail: "Checking chat_meta, chat_export, code_graph" },
        { id: "s4", title: "Superseded draft", teamId: "design", agent: "antigravity", state: "failed", status: "struck", branch: "branch", struck: true, detail: "Replaced by locked v3 layout" },
      ];
    }
    return list;
  }, [payload]);

  const visibleStations = useMemo(
    () => stations.filter((s) => (!hideStruck || !s.struck)),
    [stations, hideStruck],
  );

  const resolveGate = async (st: MrtStation, answer: string) => {
    if (!st.gateId) return;
    setBusyGate(st.gateId);
    try {
      const action = st.gateKind === "group" ? "group_room_gate_resolve" : "orch_gate_resolve";
      await request("motchi.workbench", {
        action,
        arguments: { gate_id: st.gateId, answer },
      });
      onToast(`Gate resolved: ${answer}`);
      await loadMap();
    } catch (err) {
      onToast(err instanceof Error ? err.message : "Failed to resolve gate");
    } finally {
      setBusyGate(null);
    }
  };

  const rowH = 122;
  const spineX = 32;
  const branchX = 88;
  const lastStation = visibleStations[visibleStations.length - 1];
  const endsOnBranch =
    Boolean(lastStation && lastStation.branch === "branch" && !lastStation.struck);
  const spineEndY =
    visibleStations.length === 0
      ? 28
      : 28 + (visibleStations.length - 1) * rowH + (endsOnBranch ? 88 : 0);
  const svgH = Math.max(220, spineEndY + 42);

  const renderDownArrow = (x: number, y: number, color: string, opacity: number, key: string) => (
    <path
      key={key}
      d={`M ${x - 4} ${y - 4.5} L ${x} ${y} L ${x + 4} ${y - 4.5}`}
      fill="none"
      stroke={color}
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      opacity={opacity}
    />
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: 12, gap: 10 }}>
      {/* Option C Multi-Team Pill Bar with hover fan-out */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
        <button
          type="button"
          className={`mh3-agent-pill${selectedTeam === "all" ? " is-active" : ""}`}
          onClick={() => setSelectedTeam("all")}
        >
          <span>All teams</span>
        </button>
        {DEFAULT_TEAMS.map((team) => {
          const isSel = selectedTeam === team.id;
          return (
            <div
              key={team.id}
              style={{ position: "relative" }}
              onMouseEnter={() => setHoveredTeam(team.id)}
              onMouseLeave={() => setHoveredTeam((cur) => (cur === team.id ? null : cur))}
            >
              <button
                type="button"
                className={`mh3-agent-pill${isSel ? " is-active" : ""}`}
                style={{ borderColor: isSel ? team.color : undefined }}
                onClick={() => setSelectedTeam((cur) => (cur === team.id ? "all" : team.id))}
              >
                <SimpleBotIcon agent={team.leader} size={14} state={team.members[0]?.state || "idle"} />
                <span>{team.name}</span>
                <span style={{ color: "var(--text-3)", fontSize: 10.5 }}>
                  {(team.budgetTokens / 1000).toFixed(1)}k
                </span>
              </button>
              {hoveredTeam === team.id && (
                <div
                  style={{
                    position: "absolute",
                    top: "calc(100% + 6px)",
                    left: 0,
                    zIndex: 50,
                    minWidth: 186,
                    padding: 8,
                    borderRadius: 10,
                    background: "var(--menu-bg)",
                    backdropFilter: "blur(18px)",
                    border: "1px solid var(--border-strong)",
                    boxShadow: "0 12px 30px rgba(0,0,0,0.55)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 6,
                  }}
                >
                  <div style={{ fontSize: 11, color: "var(--text-3)", fontWeight: 600 }}>
                    {team.name} Team · {team.budgetTokens} tok
                  </div>
                  {team.members.map((m) => (
                    <div key={`${team.id}-${m.agent}`} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12 }}>
                      <SimpleBotIcon agent={m.agent} size={16} framed state={m.state} />
                      <span style={{ textTransform: "capitalize", fontWeight: 500 }}>{m.agent}</span>
                      <span style={{ color: "var(--text-3)", marginLeft: "auto", fontSize: 11 }}>{m.role}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Controls: Hide struck-off + Refresh */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "var(--text-2)", cursor: "pointer" }}>
          <input type="checkbox" checked={hideStruck} onChange={(e) => setHideStruck(e.target.checked)} />
          <span>Hide struck-off</span>
        </label>
        <button type="button" className="mh3-pill-btn" onClick={() => void loadMap()}>
          Refresh
        </button>
      </div>

      {/* MRT Vertical Spine (dead-straight vertical, smooth curved horizontal elbows only on branch-out) */}
      <div style={{ flex: 1, overflowY: "auto", position: "relative" }}>
        <svg width="100%" height={svgH} style={{ display: "block" }}>
          {/* Dead-straight vertical main spine (extends through final merge-back if needed) */}
          <line
            x1={spineX}
            y1={28}
            x2={spineX}
            y2={spineEndY}
            stroke="rgba(167, 139, 250, 0.45)"
            strokeWidth={2}
            strokeLinecap="round"
          />
          {visibleStations.map((st, idx) => {
            const y = 28 + idx * rowH;
            const prevY = idx > 0 ? 28 + (idx - 1) * rowH : y;
            const isBranch = st.branch === "branch";
            const team = DEFAULT_TEAMS.find((t) => t.id === st.teamId);
            const col = team?.color || "#a78bfa";
            const dimmed = selectedTeam !== "all" && st.teamId !== selectedTeam;
            if (!isBranch) {
              return idx > 0
                ? renderDownArrow(spineX, y - 21, "rgba(167, 139, 250, 0.75)", dimmed ? 0.25 : 0.9, `spine-arr-${st.id}`)
                : null;
            }
            if (st.struck) {
              // Abandoned / competing struck-off template: muted dashed gray dead-end (no merge-back)
              const struckCol = "rgba(148, 163, 184, 0.42)";
              const prevWasActiveBranch =
                idx > 0 && visibleStations[idx - 1].branch === "branch" && !visibleStations[idx - 1].struck;
              const forkStartY = prevWasActiveBranch ? prevY + 90 : prevY + 54;
              const forkEndY = prevWasActiveBranch ? y - 20 : y - 24;
              const forkDy = forkEndY - forkStartY;
              const struckInPath = `M ${spineX} ${prevY} L ${spineX} ${forkStartY} C ${spineX} ${forkStartY + forkDy * 0.52}, ${branchX} ${forkEndY - forkDy * 0.52}, ${branchX} ${forkEndY} L ${branchX} ${y}`;
              return (
                <g key={`edge-${st.id}`}>
                  <path
                    d={struckInPath}
                    fill="none"
                    stroke={struckCol}
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    opacity={dimmed ? 0.14 : 0.6}
                  />
                  <line
                    x1={branchX}
                    y1={y + 18}
                    x2={branchX}
                    y2={y + 34}
                    stroke={struckCol}
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    opacity={dimmed ? 0.12 : 0.45}
                  />
                  {renderDownArrow(branchX, y - 21, struckCol, dimmed ? 0.15 : 0.7, `br-arr-${st.id}`)}
                  <circle
                    cx={spineX}
                    cy={forkStartY}
                    r={4.5}
                    fill="#0f1115"
                    stroke={struckCol}
                    strokeWidth={2}
                    opacity={dimmed ? 0.18 : 0.75}
                  />
                </g>
              );
            }
            const prevIsActiveBranch =
              idx > 0 && visibleStations[idx - 1].branch === "branch" && !visibleStations[idx - 1].struck;
            const nextIsActiveBranch =
              idx < visibleStations.length - 1 &&
              visibleStations[idx + 1].branch === "branch" &&
              !visibleStations[idx + 1].struck;
            // Leaving stems clear any >1m duration pill below the agent icon while preserving silky ~1:1 S-curves
            const forkStartY = prevY + 54;
            const forkEndY = y - 24;
            const forkDy = forkEndY - forkStartY;
            const inPath = prevIsActiveBranch
              ? `M ${branchX} ${prevY} L ${branchX} ${y}`
              : `M ${spineX} ${prevY} L ${spineX} ${forkStartY} C ${spineX} ${forkStartY + forkDy * 0.52}, ${branchX} ${forkEndY - forkDy * 0.52}, ${branchX} ${forkEndY} L ${branchX} ${y}`;
            // Merge back cleanly above any struck-off row so active curve never crosses a struck-off card
            const nextIsStruck =
              idx < visibleStations.length - 1 && Boolean(visibleStations[idx + 1].struck);
            let nextMainIdx = -1;
            for (let j = idx + 1; j < visibleStations.length; j++) {
              if (visibleStations[j].branch !== "branch" && !visibleStations[j].struck) {
                nextMainIdx = j;
                break;
              }
            }
            const mergeStartY = nextIsStruck ? y + 32 : y + 52;
            const mergeEndY = nextIsStruck
              ? y + 74
              : nextMainIdx >= 0
                ? 28 + nextMainIdx * rowH - 26
                : y + 78;
            const mergeY = nextIsStruck
              ? mergeEndY
              : nextMainIdx >= 0
                ? 28 + nextMainIdx * rowH
                : y + 88;
            const mergeDy = mergeEndY - mergeStartY;
            const mergePath = `M ${branchX} ${y} L ${branchX} ${mergeStartY} C ${branchX} ${mergeStartY + mergeDy * 0.52}, ${spineX} ${mergeEndY - mergeDy * 0.52}, ${spineX} ${mergeEndY} L ${spineX} ${mergeY}`;
            return (
              <g key={`edge-${st.id}`}>
                <path
                  d={inPath}
                  fill="none"
                  stroke={col}
                  strokeWidth={2}
                  opacity={dimmed ? 0.2 : 0.85}
                />
                {!nextIsActiveBranch && (
                  <path
                    d={mergePath}
                    fill="none"
                    stroke={col}
                    strokeWidth={2}
                    opacity={dimmed ? 0.2 : 0.85}
                  />
                )}
                {renderDownArrow(branchX, y - 21, col, dimmed ? 0.25 : 0.95, `br-arr-${st.id}`)}
                {prevIsActiveBranch &&
                  renderDownArrow(branchX, (prevY + y) / 2 + 12, col, dimmed ? 0.25 : 0.95, `mid-arr-${st.id}`)}
                {!prevIsActiveBranch && (
                  <circle
                    cx={spineX}
                    cy={forkStartY}
                    r={4.5}
                    fill="#0f1115"
                    stroke={col}
                    strokeWidth={2}
                    opacity={dimmed ? 0.25 : 1}
                  />
                )}
                {!nextIsActiveBranch && (
                  <circle
                    cx={spineX}
                    cy={mergeEndY}
                    r={4.5}
                    fill={col}
                    stroke="#0f1115"
                    strokeWidth={1.5}
                    opacity={dimmed ? 0.25 : 1}
                  />
                )}
              </g>
            );
          })}
        </svg>

        {/* Station HTML overlays with live SimpleBotIcon animations */}
        <div style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
          {visibleStations.map((st, idx) => {
            const y = 28 + idx * rowH;
            const x = st.branch === "branch" ? branchX : spineX;
            const dimmed = selectedTeam !== "all" && st.teamId !== selectedTeam;
            const isSel = selectedStation?.id === st.id;
            const team = DEFAULT_TEAMS.find((t) => t.id === st.teamId);
            const pillCol = team?.color || "#a78bfa";
            const showDuration = typeof st.durationSec === "number" && st.durationSec >= 60;
            return (
              <div
                key={st.id}
                onClick={() => setSelectedStation(st)}
                style={{
                  position: "absolute",
                  top: y - 16,
                  left: x - 16,
                  right: 4,
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  opacity: st.struck ? (dimmed ? 0.18 : 0.52) : dimmed ? 0.28 : 1,
                  filter: st.struck ? "grayscale(1) brightness(0.62)" : undefined,
                  pointerEvents: "auto",
                  cursor: "pointer",
                  transition: "opacity 0.16s ease, filter 0.16s ease",
                }}
              >
                <SimpleBotIcon agent={st.agent} size={18} framed state={st.state} />
                {showDuration && (
                  <span
                    style={{
                      position: "absolute",
                      top: 37,
                      left: 16,
                      transform: "translateX(-50%)",
                      padding: "1px 7px",
                      borderRadius: 999,
                      background: "#0f1115",
                      border: `1.5px solid ${st.struck ? "rgba(148, 163, 184, 0.45)" : pillCol}`,
                      color: st.struck ? "rgba(148, 163, 184, 0.75)" : pillCol,
                      fontSize: 10,
                      fontWeight: 600,
                      lineHeight: "15px",
                      whiteSpace: "nowrap",
                      pointerEvents: "none",
                      zIndex: 2,
                    }}
                  >
                    {Math.round(st.durationSec! / 60)} min
                  </span>
                )}
                <div
                  style={{
                    flex: 1,
                    minWidth: 0,
                    padding: "5px 9px",
                    borderRadius: 9,
                    background: isSel ? "var(--surface-2)" : "rgba(21, 24, 32, 0.85)",
                    border: `1px solid ${isSel ? "var(--accent)" : "var(--border)"}`,
                  }}
                >
                  <div
                    style={{
                      fontSize: 12,
                      fontWeight: 500,
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      textDecoration: st.struck ? "line-through" : undefined,
                      color: st.struck ? "var(--text-3)" : "var(--text)",
                    }}
                  >
                    {st.title}
                  </div>
                  <div style={{ fontSize: 10.5, color: "var(--text-3)" }}>
                    {st.agent} · {st.status}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Inline station inspector / gate resolver drawer */}
      {selectedStation && (
        <div
          style={{
            padding: 10,
            borderRadius: 10,
            background: "var(--surface)",
            border: "1px solid var(--border-strong)",
            display: "flex",
            flexDirection: "column",
            gap: 6,
            fontSize: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <strong>{selectedStation.title}</strong>
            <button type="button" onClick={() => setSelectedStation(null)} style={{ color: "var(--text-3)" }}>
              ✕
            </button>
          </div>
          {selectedStation.detail && <div style={{ color: "var(--text-2)" }}>{selectedStation.detail}</div>}
          {selectedStation.gateId && selectedStation.status === "open" && (
            <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
              {(selectedStation.gateOptions || ["Approve", "Reject"]).map((opt) => (
                <button
                  key={opt}
                  type="button"
                  className={opt.toLowerCase().includes("approve") ? "mh3-btn-primary" : "mh3-btn-secondary"}
                  disabled={busyGate === selectedStation.gateId}
                  onClick={() => void resolveGate(selectedStation, opt)}
                >
                  {opt}
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
