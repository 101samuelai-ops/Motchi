import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type RefObject } from "react";
import { Card, SmallButton } from "@agent-hud/app/extension";
import { ChevronLeft, ChevronRight, Pencil, Play, Plus, Save, Sparkles, Trash2 } from "lucide-react";
import type { TaskProgress } from "./TaskProgressCard";

const labels = { planning: "Planner", coding: "Developer", review: "Reviewer", testing: "Verifier" };
type Role = keyof typeof labels;
const roleOrder: Role[] = ["planning", "coding", "review", "testing"];
const fallbackAgents = ["codex", "antigravity", "claude", "claude-desktop", "deepseek", "copilot", "cursor", "opencode", "qwen", "hermes"];
const agentColors: Record<string, string> = {
  codex: "#60a5fa",
  antigravity: "#a78bfa",
  gemini: "#a78bfa",
  claude: "#34d399",
  "claude-desktop": "#34d399",
  deepseek: "#38bdf8",
  copilot: "#38bdf8",
  cursor: "#22d3ee",
  opencode: "#fbbf24",
  qwen: "#fb923c",
  hermes: "#f472b6",
};
const phaseToRole: Record<string, Role> = {
  planning: "planning",
  development: "coding",
  coding: "coding",
  fix: "coding",
  review: "review",
  verification: "testing",
  testing: "testing",
};

export type OrchestraTeam = {
  id: string; project: string; name: string; purpose: string;
  keywords: string[]; roles: Record<Role, string>; default: boolean;
};
export type OrchestraRun = {
  id: string; project?: string; text: string; phase: string; status: string;
  orchestra?: { id: string; name: string }; target: { agent: string }; issue?: string;
  receipt?: { id?: string; state?: string };
  history: { phase: string; summary: string }[];
};
export type OrchestraPlane = {
  id: string; from_agent: string; to_agent: string; body: string; status: string;
};
type Props = {
  teams: OrchestraTeam[];
  runs: OrchestraRun[];
  projects: { id: string; name: string }[];
  project?: string;
  agents: string[];
  planes?: OrchestraPlane[];
  tasks?: TaskProgress[];
  call: (action: string, args: unknown) => Promise<unknown>;
  refresh: () => Promise<void>;
  openOverview?: () => void;
};

function agentColor(agent: string) {
  return agentColors[agent.toLowerCase()] ?? "#a78bfa";
}
function agentMonogram(agent: string) {
  const key = agent.toLowerCase();
  const known: Record<string, string> = {
    codex: "CX",
    claude: "CL",
    "claude-desktop": "CL",
    deepseek: "DS",
    antigravity: "AG",
    gemini: "GM",
    copilot: "CP",
    cursor: "CR",
    opencode: "OC",
    qwen: "QW",
    hermes: "HM",
  };
  return known[key] ?? agent.slice(0, 2).toUpperCase();
}

function suggestedRoles(connected: string[], allOptions: string[]): Record<Role, string> {
  const pool = [...new Set([...connected, ...allOptions])].filter(a => a && a !== "motchi");
  const primary = pool[0] ?? "";
  const secondary = pool.find(a => a !== primary) ?? "";
  return {
    planning: secondary || primary,
    coding: primary,
    review: secondary,
    testing: secondary || primary,
  };
}

const newTeam = (project: string, isFirst: boolean, connected: string[], allOptions: string[]): OrchestraTeam => ({
  id: crypto.randomUUID(),
  project,
  name: "",
  purpose: "",
  keywords: [],
  roles: suggestedRoles(connected, allOptions),
  default: isFirst,
});

function TeamFlightArc({
  container,
  fromRole,
  toRole,
  color,
}: {
  container: RefObject<HTMLDivElement | null>;
  fromRole: Role;
  toRole: Role;
  color: string;
}) {
  const [geom, setGeom] = useState<{ x0: number; y0: number; cx: number; cy: number; x2: number; y2: number; w: number; h: number } | null>(null);
  const planeRef = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const host = container.current;
    if (!host || fromRole === toRole) {
      setGeom(null);
      return;
    }
    const measure = () => {
      const fromEl = host.querySelector(`[data-orch-role="${fromRole}"]`);
      const toEl = host.querySelector(`[data-orch-role="${toRole}"]`);
      if (!fromEl || !toEl) {
        setGeom(null);
        return;
      }
      const hr = host.getBoundingClientRect();
      const fr = fromEl.getBoundingClientRect();
      const tr = toEl.getBoundingClientRect();
      if (hr.width <= 0 || hr.height <= 0) return;
      const x0 = fr.left - hr.left + fr.width * 0.52;
      const y0 = fr.top - hr.top + 34;
      const x2 = tr.left - hr.left + tr.width * 0.48;
      const y2 = tr.top - hr.top + 34;
      const cx = (x0 + x2) / 2;
      const cy = Math.max(14, Math.min(y0, y2) - 72);
      setGeom({ x0, y0, cx, cy, x2, y2, w: hr.width, h: hr.height });
    };
    measure();
    window.addEventListener("resize", measure);
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(measure) : null;
    observer?.observe(host);
    return () => {
      window.removeEventListener("resize", measure);
      observer?.disconnect();
    };
  }, [container, fromRole, toRole]);

  useEffect(() => {
    if (!geom || !planeRef.current) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let raf = 0;
    const start = performance.now();
    const duration = 920;
    const pause = 1400;
    const { x0, y0, cx, cy, x2, y2 } = geom;

    const tick = (now: number) => {
      const elapsed = (now - start) % (duration + pause);
      const node = planeRef.current;
      if (!node) return;
      if (elapsed <= duration) {
        const raw = elapsed / duration;
        const t = 1 - Math.pow(1 - raw, 2.5);
        const mt = 1 - t;
        const x = mt * mt * x0 + 2 * mt * t * cx + t * t * x2;
        const y = mt * mt * y0 + 2 * mt * t * cy + t * t * y2;
        const dx = 2 * mt * (cx - x0) + 2 * t * (x2 - cx);
        const dy = 2 * mt * (cy - y0) + 2 * t * (y2 - cy);
        const angle = (Math.atan2(dy, dx) * 180) / Math.PI + 45;
        const opacity = raw < 0.08 ? raw / 0.08 : raw > 0.86 ? (1 - raw) / 0.14 : 1;
        node.style.opacity = String(Math.max(0, Math.min(1, opacity)));
        node.style.transform = `translate3d(${x}px, ${y}px, 0) rotate(${angle}deg)`;
      } else {
        node.style.opacity = "0";
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [geom]);

  if (!geom) return null;
  const gradId = `orch-arc-${fromRole}-${toRole}`;
  return (
    <div className="orch-flight-overlay" aria-hidden="true">
      <svg width={geom.w} height={geom.h} viewBox={`0 0 ${geom.w} ${geom.h}`}>
        <defs>
          <linearGradient id={gradId} x1={geom.x0} y1={geom.y0} x2={geom.x2} y2={geom.y2} gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor={color} stopOpacity="0.12" />
            <stop offset="52%" stopColor={color} stopOpacity="0.88" />
            <stop offset="100%" stopColor="#f2f3f6" stopOpacity="0.96" />
          </linearGradient>
        </defs>
        <path
          d={`M ${geom.x0} ${geom.y0} Q ${geom.cx} ${geom.cy} ${geom.x2} ${geom.y2}`}
          fill="none"
          stroke={`url(#${gradId})`}
          strokeWidth="1.9"
          strokeLinecap="round"
        />
      </svg>
      <div className="orch-flying-plane" ref={planeRef}>
        <svg viewBox="0 0 28 28" width="24" height="24" fill="none">
          <path d="M25.5 3.5L10.8 14.4L3 11.4L25.5 3.5Z" fill="#f2f3f6" />
          <path d="M25.5 3.5L15.4 24.5L10.8 14.4L25.5 3.5Z" fill={color} />
          <path d="M10.8 14.4L15.4 24.5L12.6 17.6L10.8 14.4Z" fill="#0e1015" opacity="0.45" />
        </svg>
      </div>
    </div>
  );
}

export function Orchestra({ teams, runs, projects, project, agents, planes = [], tasks = [], call, refresh, openOverview }: Props) {
  const [scope, setScope] = useState(project || projects[0]?.id || "");
  const [draft, setDraft] = useState<OrchestraTeam>();
  const [selectedTeamId, setSelectedTeamId] = useState<string>();
  const [keywords, setKeywords] = useState("");
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState("");
  const [notice, setNotice] = useState("");
  const [teamTaskText, setTeamTaskText] = useState("");
  const [relayIndex, setRelayIndex] = useState(0);
  const gridRef = useRef<HTMLDivElement>(null);

  const lastPropProjectRef = useRef<string | undefined>(project);
  useEffect(() => {
    if (project !== lastPropProjectRef.current) {
      lastPropProjectRef.current = project;
      if (project && projects.some(item => item.id === project)) {
        setScope(project);
        return;
      }
    }
    if ((!scope || !projects.some(item => item.id === scope)) && projects.length > 0) {
      setScope(project && projects.some(item => item.id === project) ? project : projects[0].id);
    }
  }, [project, projects, scope]);

  const connectedAgents = useMemo(
    () => [...new Set(agents.filter(a => a && a !== "motchi"))].sort(),
    [agents],
  );
  const otherAgents = useMemo(() => {
    const teamAgents = teams.flatMap(team => Object.values(team.roles));
    const connectedSet = new Set(connectedAgents);
    return [...new Set([...fallbackAgents, ...teamAgents])]
      .filter(a => a && a !== "motchi" && !connectedSet.has(a))
      .sort();
  }, [connectedAgents, teams]);

  const scopedTeams = teams.filter(team => team.project === scope);
  const scopedRuns = runs.filter(run => run.project === scope && run.orchestra);
  const selectedTeam = scopedTeams.find(team => team.id === selectedTeamId);

  useEffect(() => {
    if (!selectedTeam?.id) return;
    const timer = window.setInterval(() => setRelayIndex(prev => (prev + 1) % roleOrder.length), 2400);
    return () => window.clearInterval(timer);
  }, [selectedTeam?.id]);

  const edit = (team: OrchestraTeam) => {
    setDraft(team);
    setKeywords(team.keywords.join(", "));
    setIssue("");
    setNotice("");
  };

  const act = async (action: string, args: unknown) => {
    setBusy(true);
    setIssue("");
    setNotice("");
    try {
      await call(action, args);
      if (action === "save_orchestra_team") {
        setDraft(undefined);
        setNotice("Orchestra team saved.");
      } else if (action === "project_groups") {
        setSelectedTeamId(undefined);
        setNotice("Orchestra team removed.");
      } else if (action === "coordinate_task") {
        setTeamTaskText("");
        setNotice("Team workflow dispatched via Paper Plane.");
      }
      await refresh();
    } catch (error) {
      setIssue(String(error));
    } finally {
      setBusy(false);
    }
  };

  const sameDevReviewer = Boolean(draft && draft.roles.coding && draft.roles.review && draft.roles.coding === draft.roles.review);

  if (selectedTeam && !draft) {
    const teamRuns = scopedRuns.filter(run => run.orchestra?.id === selectedTeam.id);
    const activeRun = teamRuns.find(run => !["completed", "cancelled"].includes(run.status)) ?? teamRuns[0];
    const activeRole: Role = activeRun ? (phaseToRole[activeRun.phase.toLowerCase()] ?? "coding") : roleOrder[(relayIndex + 1) % roleOrder.length];
    const activeRolePos = roleOrder.indexOf(activeRole);
    const fromRole: Role = activeRun && activeRun.history.length > 0
      ? (phaseToRole[activeRun.history[activeRun.history.length - 1].phase.toLowerCase()] ?? roleOrder[(activeRolePos + roleOrder.length - 1) % roleOrder.length])
      : roleOrder[relayIndex % roleOrder.length];
    const toRole: Role = fromRole === activeRole ? roleOrder[(activeRolePos + 1) % roleOrder.length] : activeRole;
    const fromAgent = selectedTeam.roles[fromRole];
    const toAgent = selectedTeam.roles[toRole];
    const latestPlane = planes.find(p =>
      p.from_agent.toLowerCase() === fromAgent.toLowerCase() || p.to_agent.toLowerCase() === toAgent.toLowerCase(),
    );

    return (
      <section className="orch-view" aria-label={`Orchestra team ${selectedTeam.name}`}>
        <div className="orch-toolbar">
          <div className="orch-toolbar-left">
            <button type="button" className="orch-back-btn" onClick={() => setSelectedTeamId(undefined)}>
              <ChevronLeft size={14} aria-hidden="true" /> All Teams
            </button>
            <div>
              <div className="orch-team-heading">
                <strong>{selectedTeam.name}</strong>
                {selectedTeam.default && <span className="orch-badge is-default">Project default</span>}
              </div>
              <p className="orch-subtext">{selectedTeam.purpose}</p>
            </div>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            <SmallButton disabled={busy} onClick={() => edit(selectedTeam)}>
              <Pencil size={13} aria-hidden="true" /> Edit team
            </SmallButton>
            <SmallButton
              disabled={busy}
              onClick={() => void act("project_groups", { op: "delete_orchestra_team", projectId: selectedTeam.project, teamId: selectedTeam.id })}
            >
              <Trash2 size={13} aria-hidden="true" /> Delete
            </SmallButton>
          </div>
        </div>

        <form
          onSubmit={event => {
            event.preventDefault();
            const cleaned = teamTaskText.trim();
            if (!cleaned || busy) return;
            void act("coordinate_task", {
              id: crypto.randomUUID(),
              project: selectedTeam.project,
              text: `@team ${selectedTeam.name}: ${cleaned}`,
            });
          }}
          style={{ display: "flex", gap: 8, marginBottom: 10 }}
        >
          <input
            type="text"
            placeholder={`Start a task with ${selectedTeam.name} (Planner → Developer → Reviewer → Verifier)…`}
            value={teamTaskText}
            onChange={e => setTeamTaskText(e.target.value)}
            style={{ flex: 1, padding: "8px 11px", borderRadius: 9, border: "1px solid rgba(255,255,255,0.16)", background: "rgba(0,0,0,0.28)", color: "inherit", fontSize: 12 }}
          />
          <SmallButton disabled={busy || !teamTaskText.trim()}>
            <Play size={12} aria-hidden="true" /> Run Team
          </SmallButton>
        </form>

        {issue && <p role="alert" className="motchi-issue">{issue}</p>}
        {notice && <p role="status" className="orch-notice">{notice}</p>}

        <div className="orch-live-strip" role="status">
          <span className="orch-live-dot" aria-hidden="true" />
          <span className="orch-live-tag">{activeRun ? `${activeRun.phase} · ${activeRun.status.replaceAll("_", " ")}` : "AUTO HANDOFF"}</span>
          <strong>{fromAgent}</strong>
          <span aria-hidden="true">✈</span>
          <strong>{toAgent}</strong>
          <span className="orch-live-summary">
            {activeRun?.text || latestPlane?.body || "Motchi automatically hands off Planner → Developer → Reviewer → Verifier stages."}
          </span>
        </div>

        <div className="orch-boxes-stage" ref={gridRef}>
          <TeamFlightArc container={gridRef} fromRole={fromRole} toRole={toRole} color={agentColor(fromAgent)} />
          <div className="orch-agent-boxes">
            {roleOrder.map(role => {
              const agent = selectedTeam.roles[role];
              const color = agentColor(agent);
              const isReceiving = role === toRole;
              const isSending = role === fromRole;
              const agentTasks = tasks.filter(t => t.projectId === scope && t.agent.toLowerCase() === agent.toLowerCase());
              const primaryTask = agentTasks[0];
              const pct = primaryTask?.percent ?? (activeRun ? (roleOrder.indexOf(role) < activeRolePos ? 100 : role === activeRole ? 55 : 0) : null);
              const steps = primaryTask?.steps ?? [];

              return (
                <article
                  key={role}
                  data-orch-role={role}
                  className={`orch-agent-box ${isReceiving ? "is-receiving" : ""}`}
                  style={{ "--orch-accent": color } as CSSProperties}
                >
                  <div className="orch-box-head">
                    <div className="orch-box-id">
                      <span className="orch-box-mono">{agentMonogram(agent)}</span>
                      <div>
                        <strong className="orch-box-name">{agent}</strong>
                        <span className="orch-box-role">{labels[role]}</span>
                      </div>
                    </div>
                    <span className={`orch-role-pill ${isReceiving ? "is-active" : ""}`}>
                      {isReceiving ? "Receiving" : isSending ? "Handing off" : labels[role]}
                    </span>
                  </div>

                  <div className="orch-progress-row">
                    <div className="orch-progress-track">
                      <div className="orch-progress-fill" style={{ width: `${pct ?? 0}%`, background: color }} />
                    </div>
                    <span className="orch-progress-label">{pct === null ? "—" : `${pct}%`}</span>
                  </div>

                  <div className="orch-box-steps">
                    {steps.length > 0 ? (
                      steps.slice(0, 4).map(step => (
                        <div key={step.id} className={`orch-step-item is-${step.status}`}>
                          <span className="orch-step-dot" aria-hidden="true" />
                          <span>{step.title}</span>
                        </div>
                      ))
                    ) : (
                      <p className="orch-step-empty">
                        {primaryTask?.title || (role === activeRole && activeRun ? activeRun.text : `Ready for ${labels[role].toLowerCase()} handoffs`)}
                      </p>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </div>

        {teamRuns.length > 0 && (
          <div className="orch-runs-section">
            <h3>Active & recent runs</h3>
            {teamRuns.map(run => (
              <Card key={run.id}>
                <div className="motchi-project">
                  <strong>{run.text}</strong>
                  <p role="status">{run.orchestra?.name} · {run.phase} · {run.target.agent} · {run.status.replaceAll("_", " ")}</p>
                  {run.receipt?.id && <p>Receipt <code>{run.receipt.id}</code></p>}
                  {run.issue && <p>{run.issue}</p>}
                  {run.history.map((entry, index) => <p key={index}>{entry.phase} · {entry.summary}</p>)}
                  {!["completed", "cancelled"].includes(run.status) && (
                    <SmallButton disabled={busy} onClick={() => void act("cancel_workflow", { id: run.id })}>
                      Stop next handoffs
                    </SmallButton>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>
    );
  }

  return (
    <section className="orch-view" aria-label="Orchestra">
      <div className="orch-toolbar">
        <div className="orch-toolbar-left">
          <label className="orch-project-select">
            <span>Project</span>
            <select
              aria-label="Orchestra project"
              value={scope}
              disabled={busy || projects.length === 0}
              onChange={event => { setScope(event.target.value); setDraft(undefined); setSelectedTeamId(undefined); }}
            >
              <option value="">{projects.length ? "Choose a project" : "No projects registered"}</option>
              {projects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </label>
        </div>
        <div className="orch-toolbar-actions">
          {projects.length === 0 && openOverview && (
            <SmallButton onClick={openOverview}>Add project folder</SmallButton>
          )}
          <SmallButton
            disabled={!scope || busy}
            onClick={() => edit(newTeam(scope, scopedTeams.length === 0, connectedAgents, otherAgents))}
          >
            <Plus size={14} aria-hidden="true" /> New team
          </SmallButton>
        </div>
      </div>

      {issue && <p role="alert" className="motchi-issue">{issue}</p>}
      {notice && <p role="status" className="orch-notice">{notice}</p>}

      {!projects.length && (
        <Card>
          <div className="motchi-project">
            <strong>Register a project folder to create an Orchestra team</strong>
            <p className="motchi-muted">Each project stores its own named Orchestra teams with Planner, Developer, Reviewer, and Verifier roles.</p>
          </div>
        </Card>
      )}

      {draft && (
        <Card>
          <form
            className="motchi-task-composer orch-team-form"
            onSubmit={event => {
              event.preventDefault();
              if (sameDevReviewer) {
                setIssue("Choose a reviewer different from the developer.");
                return;
              }
              void act("save_orchestra_team", {
                ...draft,
                keywords: keywords.split(",").map(word => word.trim()).filter(Boolean),
              });
            }}
          >
            <div className="motchi-line">
              <h3>{scopedTeams.some(t => t.id === draft.id) ? "Edit Orchestra team" : "New Orchestra team"}</h3>
              <SmallButton
                disabled={busy}
                onClick={() => setDraft({ ...draft, roles: suggestedRoles(connectedAgents, otherAgents) })}
              >
                <Sparkles size={13} aria-hidden="true" /> Auto-fill roles
              </SmallButton>
            </div>
            <label>
              Team name
              <input
                required
                maxLength={100}
                placeholder="e.g. Desktop UI Team"
                value={draft.name}
                onChange={event => setDraft({ ...draft, name: event.target.value })}
              />
            </label>
            <label>
              Team purpose
              <textarea
                required
                maxLength={1000}
                placeholder="e.g. Implement Motchi desktop UI updates and verify tests."
                value={draft.purpose}
                onChange={event => setDraft({ ...draft, purpose: event.target.value })}
              />
            </label>
            <label>
              Task keywords (optional, comma-separated)
              <input
                value={keywords}
                onChange={event => setKeywords(event.target.value)}
                placeholder="ui, orchestra, layout"
              />
            </label>
            <div className="motchi-task-options">
              {roleOrder.map(role => {
                const currentVal = draft.roles[role];
                const extraVal = currentVal && !connectedAgents.includes(currentVal) && !otherAgents.includes(currentVal) ? [currentVal] : [];
                return (
                  <label key={role}>
                    {labels[role]}
                    <select
                      required
                      aria-label={labels[role]}
                      value={currentVal}
                      onChange={event => setDraft({ ...draft, roles: { ...draft.roles, [role]: event.target.value } })}
                    >
                      <option value="">Choose an agent</option>
                      {connectedAgents.length > 0 && (
                        <optgroup label="Connected now">
                          {connectedAgents.map(agent => <option key={agent} value={agent}>{agent}</option>)}
                        </optgroup>
                      )}
                      <optgroup label={connectedAgents.length > 0 ? "Other desktop agents" : "Desktop agents"}>
                        {[...extraVal, ...otherAgents].map(agent => <option key={agent} value={agent}>{agent}</option>)}
                      </optgroup>
                    </select>
                  </label>
                );
              })}
            </div>
            {sameDevReviewer && (
              <p role="alert" className="motchi-issue">Choose a Reviewer different from the Developer so changes receive independent review.</p>
            )}
            <label className="orch-checkbox-row">
              <input
                type="checkbox"
                checked={draft.default}
                onChange={event => setDraft({ ...draft, default: event.target.checked })}
              />
              <span>Set as project default team</span>
            </label>
            <div className="motchi-actions">
              <button type="submit" className="motchi-choice orch-save-btn" disabled={busy || sameDevReviewer}>
                <Save size={14} aria-hidden="true" /> Save team
              </button>
              <SmallButton disabled={busy} onClick={() => setDraft(undefined)}>Cancel</SmallButton>
            </div>
          </form>
        </Card>
      )}

      <h3>Teams</h3>
      {scope && !scopedTeams.length && !draft && (
        <Card>
          <div className="motchi-project">
            <p className="motchi-muted">No Orchestra teams configured for this project yet. Click <strong>New team</strong> to assign Planner, Developer, Reviewer, and Verifier roles.</p>
          </div>
        </Card>
      )}
      <div className="orch-teams-grid">
        {scopedTeams.map(team => {
          const teamRuns = scopedRuns.filter(run => run.orchestra?.id === team.id);
          const activeRun = teamRuns.find(run => !["completed", "cancelled"].includes(run.status));
          const stageIndex = activeRun ? Math.max(0, roleOrder.indexOf(phaseToRole[activeRun.phase.toLowerCase()] ?? "planning")) : -1;
          const pct = activeRun ? Math.round(((stageIndex + 1) / roleOrder.length) * 100) : 0;

          return (
            <Card key={team.id}>
              <div className="orch-team-card">
                <div className="orch-team-card-head">
                  <div className="orch-team-heading">
                    <strong>{team.name}</strong>
                    {team.default && <span className="orch-badge is-default">Default</span>}
                  </div>
                  <span className={`orch-status-pill ${activeRun ? "is-running" : ""}`}>
                    {activeRun ? activeRun.phase.toUpperCase() : "READY"}
                  </span>
                </div>

                <div className="orch-progress-row">
                  <div className="orch-progress-track">
                    <div className="orch-progress-fill" style={{ width: `${pct}%`, background: agentColor(team.roles.coding) }} />
                  </div>
                  <span className="orch-progress-label">{activeRun ? `${pct}%` : "Idle"}</span>
                </div>

                <div className="orch-roles-summary">
                  <div><span className="orch-role-k">Main (Developer):</span> <strong style={{ color: agentColor(team.roles.coding) }}>{team.roles.coding}</strong></div>
                  <div>
                    <span className="orch-role-k">Team:</span>{" "}
                    Planner <strong>{team.roles.planning}</strong> · Reviewer <strong>{team.roles.review}</strong> · Verifier <strong>{team.roles.testing}</strong>
                  </div>
                </div>

                <p className="orch-card-purpose">{team.purpose}</p>

                {team.keywords.length > 0 && (
                  <div className="orch-keywords">
                    {team.keywords.map(word => <span key={word} className="orch-keyword-pill">{word}</span>)}
                  </div>
                )}

                <div className="orch-card-footer">
                  <SmallButton disabled={busy} onClick={() => edit(team)}>
                    <Pencil size={13} aria-hidden="true" /> Edit team
                  </SmallButton>
                  <SmallButton
                    disabled={busy}
                    onClick={() => void act("project_groups", { op: "delete_orchestra_team", projectId: team.project, teamId: team.id })}
                  >
                    <Trash2 size={13} aria-hidden="true" /> Delete
                  </SmallButton>
                  <SmallButton disabled={busy} onClick={() => setSelectedTeamId(team.id)}>
                    Inspect team <ChevronRight size={13} aria-hidden="true" />
                  </SmallButton>
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      <h3>Runs</h3>
      {!scopedRuns.length && <p className="motchi-muted">No Orchestra runs yet for this project.</p>}
      {scopedRuns.map(run => (
        <Card key={run.id}>
          <div className="motchi-project">
            <strong>{run.text}</strong>
            <p role="status">{run.orchestra?.name} · {run.phase} · {run.target.agent} · {run.status.replaceAll("_", " ")}</p>
            {run.receipt?.id && <p>Receipt <code>{run.receipt.id}</code></p>}
            {run.issue && <p>{run.issue}</p>}
            {run.history.map((entry, index) => <p key={index}>{entry.phase} · {entry.summary}</p>)}
            {!["completed", "cancelled"].includes(run.status) && (
              <SmallButton disabled={busy} onClick={() => void act("cancel_workflow", { id: run.id })}>
                Stop next handoffs
              </SmallButton>
            )}
          </div>
        </Card>
      ))}
    </section>
  );
}
