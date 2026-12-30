// Dec 29 borderless flicker-free ParallelRunCard (matched to parallel-run-preview.html).
import { useState } from "react";
import { Check, ChevronDown, ChevronRight, Copy, RotateCcw } from "lucide-react";

export interface ParallelBranch {
  id: string;
  agent: string;
  title: string;
  state: "working" | "done" | "failed" | "stopped";
  elapsedSec?: number;
  summary?: string;
}

export interface ParallelRunData {
  id: string;
  phase: "planning" | "working" | "writing" | "done" | "stopped" | "failed";
  branches: ParallelBranch[];
  answer: string;
  tokens?: number;
  sources?: number;
  elapsedSec?: number;
}

export function ParallelRunCard({
  run,
  onRegenerate,
}: {
  run: ParallelRunData;
  onRegenerate?: () => void;
}) {
  const [expanded, setExpanded] = useState(true);
  const [openBranches, setOpenBranches] = useState<Record<string, boolean>>({});
  const [copied, setCopied] = useState(false);

  const workingCount = run.branches.filter(b => b.state === "working").length;
  const doneCount = run.branches.filter(b => b.state === "done").length;
  const pillLabel =
    run.phase === "planning"
      ? "Planning"
      : run.phase === "working"
        ? `${workingCount || run.branches.length} working`
        : run.phase === "writing"
          ? "Writing"
          : run.phase === "done"
            ? "Done"
            : run.phase === "stopped"
              ? "Stopped"
              : "Failed";

  return (
    <div className="prun-card" style={{ marginTop: 8 }}>
      <div className="prun-head" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 8 }}>
        <span
          className={`prun-pill is-${run.phase}`}
          style={{
            fontSize: 11,
            fontWeight: 600,
            padding: "2px 9px",
            borderRadius: 999,
            background: run.phase === "done" ? "var(--motchi-state-approved-soft)" : "var(--motchi-accent-soft)",
            color: run.phase === "done" ? "var(--motchi-state-approved)" : "var(--motchi-accent)",
          }}
        >
          {pillLabel}
        </span>
        {run.branches.length > 0 && (
          <button
            type="button"
            className="wb-turn-action-btn"
            style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 11.5 }}
            onClick={() => setExpanded(v => !v)}
          >
            {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
            <span>
              {expanded
                ? `Split into ${run.branches.length} parallel ${run.branches.length === 1 ? "task" : "tasks"}`
                : `${run.branches.length} parallel ${run.branches.length === 1 ? "task" : "tasks"} · ${doneCount}/${run.branches.length} done`}
            </span>
          </button>
        )}
      </div>

      {expanded && run.branches.length > 0 && (
        <div className="prun-branches">
          {run.branches.map(branch => {
            const isOpen = Boolean(openBranches[branch.id]);
            return (
              <div key={branch.id} className={`prun-branch is-${branch.state}`}>
                <span className="prun-branch-elbow" />
                <button
                  type="button"
                  className="prun-branch-head"
                  style={{ width: "100%", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, padding: "6px 10px", borderRadius: 8, background: "var(--motchi-bg-card)", border: "1px solid var(--motchi-border-subtle)", textAlign: "left" }}
                  onClick={() => setOpenBranches(prev => ({ ...prev, [branch.id]: !prev[branch.id] }))}
                >
                  <span className="prun-branch-left" style={{ display: "inline-flex", alignItems: "center", gap: 8, minWidth: 0 }}>
                    <strong style={{ color: "var(--motchi-text-primary)", fontSize: 12 }}>@{branch.agent}</strong>
                    <span className="prun-branch-title" style={{ color: "var(--motchi-text-secondary)", fontSize: 12.5 }}>{branch.title}</span>
                  </span>
                  <span className="prun-branch-meta" style={{ fontSize: 11.5, color: "var(--motchi-text-muted)", flexShrink: 0 }}>
                    {branch.state === "done" ? "Done" : branch.state === "working" ? "Working..." : branch.state}
                    {typeof branch.elapsedSec === "number" ? ` · ${branch.elapsedSec.toFixed(1)}s` : ""}
                  </span>
                </button>
                {isOpen && branch.summary && (
                  <div style={{ padding: "6px 12px 8px 22px", fontSize: 12, color: "var(--ink-secondary)", lineHeight: 1.45 }}>
                    {branch.summary}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {run.answer && (
        <div style={{ marginTop: 10, fontSize: 13.5, lineHeight: 1.55, color: "var(--ink-primary)", whiteSpace: "pre-wrap" }}>
          {run.answer}
        </div>
      )}

      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, marginTop: 10, paddingTop: 8, borderTop: "1px solid var(--border-hairline)", fontSize: 11, color: "var(--ink-muted)" }}>
        <div style={{ display: "flex", gap: 12 }}>
          {typeof run.elapsedSec === "number" && <span>Time {run.elapsedSec.toFixed(1)}s</span>}
          {typeof run.sources === "number" && <span>Sources {run.sources}</span>}
          {typeof run.tokens === "number" && <span>Tokens {run.tokens}</span>}
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <button
            type="button"
            className="wb-turn-action-btn"
            style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
            onClick={() => {
              navigator.clipboard?.writeText(run.answer).catch(() => {});
              setCopied(true);
              setTimeout(() => setCopied(false), 1400);
            }}
          >
            {copied ? <Check size={11} /> : <Copy size={11} />}
            <span>{copied ? "Copied" : "Copy"}</span>
          </button>
          {onRegenerate && (
            <button
              type="button"
              className="wb-turn-action-btn"
              style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
              onClick={onRegenerate}
            >
              <RotateCcw size={11} />
              <span>Regenerate</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
