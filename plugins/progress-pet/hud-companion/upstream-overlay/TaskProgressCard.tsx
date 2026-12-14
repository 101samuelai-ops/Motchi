import { Card } from "@agent-hud/app/extension";

export type TaskProgress = {
  id: string; title: string; agent: string; projectId: string; status: string;
  completed: number | null; total: number | null; percent: number | null; stale: boolean;
  steps: {id: string; title: string; status: string}[];
  estimate: {minSeconds: number; maxSeconds: number; basis: string; reportedAt: number; source?: string} | null;
  etaStatus?: string;
};

export const taskState: Record<string, string> = {
  active: "Agent updating plan", finished: "Run finished", failed: "Run failed", interrupted: "Run interrupted",
  queued: "Queued", received: "Received", replied: "Replied", started: "Started", "turn-ended": "Turn ended",
  pending: "To do", in_progress: "In progress", blocked: "Blocked", completed: "Done",
};
const taskEtaSources: Record<string, string> = {
  agent: "Agent estimate", history: "Measured step history", baseline: "Low confidence",
};
const taskEtaStates: Record<string, string> = {
  "not-started": "Queued for the agent", "waiting-input": "Waiting for your answer",
  blocked: "Waiting on a blocker", confirming: "Waiting for completion confirmation",
  complete: "0 min · run finished", finished: "0 min · run finished", ended: "Run ended",
  interrupted: "Run interrupted", failed: "Run failed", "awaiting-update": "Waiting for an agent update",
};
function duration(seconds: number) {
  if (seconds < 60) return `${seconds} sec`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60), rest = minutes % 60;
  return rest ? `${hours} hr ${rest} min` : `${hours} hr`;
}
export function TaskProgressCard({task, project}: {task: TaskProgress; project?: string}) {
  const remaining = task.steps.filter(step => step.status !== "completed");
  const hiddenRemaining = (task.total ?? 0) - (task.completed ?? 0) - remaining.length;
  const estimate = task.estimate;
  const range = estimate && [duration(estimate.minSeconds), duration(estimate.maxSeconds)];
  const etaState = taskEtaStates[task.etaStatus ?? task.status] ?? taskEtaStates["awaiting-update"];
  const safePercent = typeof task.percent === "number" && Number.isFinite(task.percent)
    ? Math.max(0, Math.min(100, Math.round(task.percent)))
    : null;
  const value = safePercent === null ? "—" : `${safePercent}%`;
  return <Card><article className="motchi-task-progress">
    <header>
      <div className="motchi-task-ring" role={safePercent === null ? undefined : "progressbar"}
        aria-label={`${task.title} step progress`} aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={safePercent ?? undefined}>
        <svg viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="18"/><circle cx="22" cy="22" r="18" pathLength="100"
            strokeDasharray={`${safePercent ?? 0} 100`} transform="rotate(-90 22 22)"/>
        </svg>
        <span>{value}</span>
      </div>
      <div><strong>{task.title}</strong><p>{[task.agent, project, taskState[task.status] || task.status].filter(Boolean).join(" · ")}</p></div>
    </header>
    <p>{task.stale ? "Plan update is stale." : task.total === null ? "No checklist reported." : `${task.completed} of ${task.total} steps done`}</p>
    {remaining.length > 0 && <details>
      <summary>Remaining work</summary>
      <ol>{remaining.map(step => <li key={step.id}>{step.title} <small>· {taskState[step.status] || step.status}</small></li>)}</ol>
      {hiddenRemaining > 0 && <p>{hiddenRemaining} more unfinished steps</p>}
    </details>}
    <p>ETA · {range && estimate ? <>{range[0] === range[1] ? range[0] : range.join(" – ")}
      <small title={estimate.basis}> · {taskEtaSources[estimate.source ?? "agent"] ?? taskEtaSources.agent}{task.stale ? " · last plan" : ""}</small>
    </> : etaState}</p>
  </article></Card>;
}
