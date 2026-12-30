import { useMemo, useState } from "react";
import { CheckCircle2, Circle, FileCode2 } from "lucide-react";
import { SimpleBotIcon } from "../SimpleBotIcon";

export interface AgentChecklistTask {
  id: string;
  projectId: string;
  agent: string;
  title: string;
  status: string;
  percent?: number;
  fileHint?: string;
}

function MiniProgressRing({ pct }: { pct: number }) {
  const size = 24;
  const r = (size - 4) / 2;
  const circ = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  const offset = circ * (1 - clamped / 100);
  const stroke = clamped >= 100 ? "var(--motchi-state-approved)" : "var(--motchi-accent)";
  return (
    <span style={{ position: "relative", display: "inline-flex", alignItems: "center", justifyContent: "center", width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--motchi-border-default)" strokeWidth={2.2} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={stroke}
          strokeWidth={2.2}
          strokeDasharray={circ}
          strokeDashoffset={offset}
          strokeLinecap="round"
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
        />
      </svg>
      <span style={{ position: "absolute", fontSize: 7.5, fontWeight: 700, color: "var(--motchi-text-primary)" }}>{clamped}</span>
    </span>
  );
}

/**
 * Strictly per-project Agent Task Checklist.
 * Groups tasks by agent, lets the user toggle completion locally, and clicks any linked file
 * directly into the Neural Network Code Field.
 */
export function AgentChecklistPanel({
  projectId,
  projectName,
  worktreeBranch,
  tasks,
  onSelectFile,
}: {
  projectId?: string | null;
  projectName?: string;
  worktreeBranch?: string;
  tasks: AgentChecklistTask[];
  onSelectFile?: (filePath: string) => void;
}) {
  const [checkedOverrides, setCheckedOverrides] = useState<Record<string, boolean>>({});

  // Strict per-project isolation
  const scopedTasks = useMemo(
    () => (projectId ? tasks.filter(t => t.projectId === projectId) : []),
    [projectId, tasks],
  );

  const grouped = useMemo(() => {
    const map = new Map<string, AgentChecklistTask[]>();
    for (const task of scopedTasks) {
      const key = task.agent || "motchi";
      const list = map.get(key) || [];
      list.push(task);
      map.set(key, list);
    }
    return Array.from(map.entries());
  }, [scopedTasks]);

  if (!projectId) {
    return (
      <div className="neural-brief-card">
        Open a Project Group Chat to inspect its per-agent task checklist.
      </div>
    );
  }

  if (grouped.length === 0) {
    return (
      <div className="neural-brief-card">
        No active agent tasks yet for <strong>{projectName || "this project"}</strong>
        {worktreeBranch ? ` (${worktreeBranch})` : ""}. Mention an agent in chat to assign work.
      </div>
    );
  }

  return (
    <div id="agentChecklistPanel">
      {grouped.map(([agent, items]) => {
        const doneCount = items.filter(item => {
          const override = checkedOverrides[item.id];
          if (typeof override === "boolean") return override;
          return item.status === "done" || item.status === "approved" || (item.percent ?? 0) >= 100;
        }).length;
        const avgPct =
          items.length > 0
            ? Math.round(
                items.reduce((sum, item) => {
                  const override = checkedOverrides[item.id];
                  if (override === true) return sum + 100;
                  if (override === false) return sum;
                  return sum + (item.percent ?? (item.status === "done" || item.status === "approved" ? 100 : 45));
                }, 0) / items.length,
              )
            : 0;

        return (
          <section key={agent} className="lg-agent-group">
            <div className="lg-agent-group-head">
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <SimpleBotIcon agent={agent} size={20} state={avgPct >= 100 ? "approved" : "verifying"} />
                <div>
                  <div style={{ fontSize: 13, fontWeight: 600, color: "var(--motchi-text-primary)", textTransform: "capitalize" }}>
                    {agent}
                  </div>
                  <div style={{ fontSize: 11, color: "var(--motchi-text-muted)" }}>
                    {doneCount}/{items.length} completed
                  </div>
                </div>
              </div>
              <MiniProgressRing pct={avgPct} />
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
              {items.map(item => {
                const isDone =
                  typeof checkedOverrides[item.id] === "boolean"
                    ? checkedOverrides[item.id]
                    : item.status === "done" || item.status === "approved" || (item.percent ?? 0) >= 100;
                return (
                  <div key={item.id} className={`lg-check-item${isDone ? " is-done" : ""}`}>
                    <button
                      type="button"
                      aria-label={`Toggle ${item.title}`}
                      onClick={() => setCheckedOverrides(prev => ({ ...prev, [item.id]: !isDone }))}
                      style={{
                        border: 0,
                        background: "transparent",
                        padding: 0,
                        marginTop: 2,
                        color: isDone ? "var(--motchi-state-approved)" : "var(--motchi-text-muted)",
                        display: "inline-flex",
                        flexShrink: 0,
                      }}
                    >
                      {isDone ? <CheckCircle2 size={15} /> : <Circle size={15} />}
                    </button>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div
                        style={{
                          fontSize: 12.5,
                          lineHeight: 1.4,
                          color: "var(--motchi-text-primary)",
                          textDecoration: isDone ? "line-through" : "none",
                        }}
                      >
                        {item.title}
                      </div>
                      {item.fileHint && (
                        <button
                          type="button"
                          className="lg-check-file"
                          onClick={() => onSelectFile?.(item.fileHint!)}
                          style={{
                            border: 0,
                            background: "transparent",
                            padding: 0,
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 4,
                          }}
                          title="Focus this file in the Neural Network Code Field"
                        >
                          <FileCode2 size={11} />
                          <span>{item.fileHint}</span>
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
}
