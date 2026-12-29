/**
 * ParallelRunCard: Borderless per-agent timeline inspired by Akash's Parallel Run UI.
 * - Sits directly on Motchi Hub's #0f1115 chat canvas with zero window boxes or shadows.
 * - Progressive disclosure: 0-tool/0-branch runs render as clean SpeakingText bubbles.
 * - Structured/parallel runs render in a 2-column chat-turn layout:
 *   left gutter SimpleBotIcon + right inline header/pill, curved rounded-L branch tree
 *   with scramble-reveal titles, per-branch live timers, inline retry recovery,
 *   auto-collapse 1-line emerald takeaways, seamless speaking answer, and quiet inline telemetry.
 */
import { useEffect, useRef, useState } from "react";
import { SimpleBotIcon, type AgentMotionState } from "./SimpleBotIcon";
import { SpeakingText } from "./SpeakingText";
import type { AgentRunState, RunBranchState, ToolKind } from "./runEventReducer";
import "./parallel-run.css";

const SCRAMBLE_CHARS = "abcdefghijklmnopqrstuvwxyz0123456789";

function agentLabel(agent: string): string {
  const k = (agent || "motchi").trim().toLowerCase();
  const names: Record<string, string> = {
    claude: "Claude",
    codex: "Codex",
    hermes: "Hermes",
    antigravity: "Antigravity",
    motchi: "Motchi",
    deepseek: "DeepSeek",
  };
  return names[k] || k.charAt(0).toUpperCase() + k.slice(1);
}

function useScrambleText(target: string, active: boolean): string {
  const [display, setDisplay] = useState(active ? "" : target);
  const doneRef = useRef(!active);

  useEffect(() => {
    if (!active || doneRef.current) {
      setDisplay(target);
      return;
    }
    const reduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      doneRef.current = true;
      setDisplay(target);
      return;
    }
    let frame = 0;
    const totalFrames = 14;
    const id = window.setInterval(() => {
      frame++;
      const settled = Math.floor((frame / totalFrames) * target.length);
      let out = "";
      for (let i = 0; i < target.length; i++) {
        const ch = target[i];
        if (i < settled || ch === " " || ch === ":" || ch === "-") {
          out += ch;
        } else {
          out += SCRAMBLE_CHARS[(frame * 7 + i * 13) % SCRAMBLE_CHARS.length];
        }
      }
      setDisplay(out);
      if (frame >= totalFrames) {
        window.clearInterval(id);
        doneRef.current = true;
        setDisplay(target);
      }
    }, 32);
    return () => window.clearInterval(id);
  }, [target, active]);

  return display || target;
}

function formatSec(sec: number): string {
  if (!Number.isFinite(sec) || sec <= 0) return "0.0s";
  if (sec < 60) return `${sec.toFixed(1)}s`;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m}m ${s}s`;
}

function formatTokens(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return "0";
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(Math.round(n));
}

function CheckIcon({ size = 10 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <path d="M2.2 6.3 4.8 8.8 9.8 3.2" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function AlertIcon({ size = 10 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <path d="M6 2.5v4.2" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <circle cx="6" cy="9.1" r="0.9" fill="currentColor" />
    </svg>
  );
}

function ForkIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="4" cy="3.5" r="1.6" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="12" cy="3.5" r="1.6" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="8" cy="12.5" r="1.6" stroke="currentColor" strokeWidth="1.4" />
      <path d="M4 5.2v2c0 1.4 1.1 2.2 4 2.2s4-.8 4-2.2v-2M8 9.4v1.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function StepIcon({ kind }: { kind: ToolKind }) {
  const props = { width: 12, height: 12, viewBox: "0 0 16 16", fill: "none", "aria-hidden": true as const };
  switch (kind) {
    case "search":
      return (
        <svg {...props}>
          <circle cx="7" cy="7" r="4.3" stroke="currentColor" strokeWidth="1.5" />
          <path d="m10.2 10.2 3.1 3.1" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      );
    case "table":
      return (
        <svg {...props}>
          <rect x="2.5" y="3" width="11" height="10" rx="1.6" stroke="currentColor" strokeWidth="1.4" />
          <path d="M2.5 6.5h11M6.5 6.5V13" stroke="currentColor" strokeWidth="1.3" />
        </svg>
      );
    case "calc":
      return (
        <svg {...props}>
          <rect x="3" y="2" width="10" height="12" rx="1.6" stroke="currentColor" strokeWidth="1.4" />
          <path d="M5.5 5h5M5.5 8.5h1M8 8.5h1M10.5 8.5h0M5.5 11h1M8 11h2.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
        </svg>
      );
    case "terminal":
      return (
        <svg {...props}>
          <path d="m3 4.5 3.5 3.5L3 11.5M8.2 11.5H13" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "retry":
      return (
        <svg {...props}>
          <path d="M13 8a5 5 0 1 1-1.5-3.6L13 6M13 2.8V6H9.8" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    default:
      return (
        <svg {...props}>
          <path d="M4 2.5h5.5L12.5 5.5v8a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-10a1 1 0 0 1 1-1Z" stroke="currentColor" strokeWidth="1.4" />
          <path d="M5.5 8h5M5.5 10.5h3.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
        </svg>
      );
  }
}

function BranchRow({
  branch,
  isLiveRun,
  nowMs,
  userExpanded,
  onToggle,
}: {
  branch: RunBranchState;
  isLiveRun: boolean;
  nowMs: number;
  userExpanded: boolean | undefined;
  onToggle: () => void;
}) {
  const titleText = useScrambleText(branch.title, isLiveRun);
  const autoCollapsed =
    branch.state === "done" &&
    (!isLiveRun || !branch.completedAt || nowMs - branch.completedAt >= 550);
  const isOpen = userExpanded ?? !autoCollapsed;
  const liveElapsed =
    branch.state === "working" && branch.startedAt
      ? Math.max(branch.elapsedSec, (nowMs - branch.startedAt) / 1000)
      : branch.elapsedSec;

  return (
    <div className={`prun-branch is-${branch.state}`}>
      <span className="prun-branch-elbow" aria-hidden="true" />
      <button type="button" className="prun-branch-head" aria-expanded={isOpen} onClick={onToggle}>
        <span className="prun-branch-left">
          {branch.state === "done" ? (
            <span className="prun-node-check"><CheckIcon /></span>
          ) : branch.state === "error" ? (
            <span className="prun-node-err"><AlertIcon /></span>
          ) : (
            <span className="prun-spinner" aria-hidden="true" />
          )}
          <span className="prun-branch-title">{titleText}</span>
        </span>
        <span className="prun-branch-meta">
          <span>{formatSec(liveElapsed)}</span>
          <svg
            width="12"
            height="12"
            viewBox="0 0 12 12"
            fill="none"
            className={`prun-chev${isOpen ? " is-open" : ""}`}
            aria-hidden="true"
          >
            <path d="M4.3 2.7 7.8 6l-3.5 3.3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      </button>

      {!isOpen && branch.state === "done" && branch.summary && (
        <div className="prun-takeaway">
          <CheckIcon size={10} />
          <span>{branch.summary}</span>
        </div>
      )}

      <div className={`prun-collapse${isOpen ? " is-open" : ""}`}>
        <div className="prun-collapse-inner">
          <div className="prun-substeps">
            {branch.steps.length === 0 ? (
              <>
                <div className="prun-skeleton" style={{ width: "62%" }} />
                <div className="prun-skeleton" style={{ width: "40%" }} />
              </>
            ) : (
              branch.steps.map((step) => (
                <div key={step.id} className={`prun-substep is-${step.state}`}>
                  {step.state === "error" ? <AlertIcon size={11} /> : <StepIcon kind={step.toolKind} />}
                  <span>{step.label}</span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function extractReferencedAgent(label: string): string | null {
  const low = String(label || "").toLowerCase();
  for (const agent of ["hermes", "claude", "codex", "antigravity", "deepseek", "gemini", "motchi"]) {
    if (low.includes(agent)) return agent;
  }
  return null;
}

function ThinkingSweepBar({ label, elapsedSec }: { label: string; elapsedSec: number }) {
  const refAgent = extractReferencedAgent(label);
  const low = String(label || "").toLowerCase();
  let leadingIcon = <span className="prun-spinner" aria-hidden="true" />;
  if (refAgent) {
    leadingIcon = <SimpleBotIcon agent={refAgent} size={14} state="speaking" />;
  } else if (low.includes("context") || low.includes("search") || low.includes("scan")) {
    leadingIcon = <StepIcon kind="search" />;
  } else if (low.includes("read") || low.includes("vault") || low.includes("file") || low.includes("memory")) {
    leadingIcon = <StepIcon kind="doc" />;
  }
  return (
    <div className="prun-thinking-bar" role="status" aria-live="polite">
      {leadingIcon}
      <span className="prun-thinking-text">{label || "Thinking"}</span>
      <span className="prun-thinking-time">{formatSec(elapsedSec)}</span>
    </div>
  );
}

export function ParallelRunCard({
  run,
  showPrompt = false,
  onStop,
  onReplay,
}: {
  run: AgentRunState;
  showPrompt?: boolean;
  onStop?: () => void;
  onReplay?: () => void;
}) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [treeExpandedOverride, setTreeExpandedOverride] = useState<boolean | undefined>(undefined);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [copied, setCopied] = useState(false);

  const isRunning = run.isLive && (run.phase === "planning" || run.phase === "working" || run.phase === "writing");

  useEffect(() => {
    if (!isRunning) return;
    let timer: number | null = null;
    const sync = () => {
      if (timer !== null) window.clearInterval(timer);
      if (document.hidden) return;
      setNowMs(Date.now());
      timer = window.setInterval(() => setNowMs(Date.now()), 200);
    };
    document.addEventListener("visibilitychange", sync);
    sync();
    return () => {
      if (timer !== null) window.clearInterval(timer);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [isRunning]);

  const displaySec = isRunning
    ? Math.max(run.elapsedSec, (nowMs - run.startedAt) / 1000)
    : run.elapsedSec;

  const onCopy = () => {
    if (!run.answer) return;
    void navigator.clipboard?.writeText(run.answer).then(() => {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1400);
    }).catch(() => {});
  };

  // Progressive disclosure: simple 0-tool / 0-branch replies share the EXACT SAME borderless
  // header (SimpleBotIcon + name + dynamic status pill), ThinkingSweepBar with contextual icon,
  // direct SpeakingText write-out, and quiet inline footer (just without the parallel branch tree).
  if (!run.hasStructuredWork && (run.phase !== "planning" || Boolean(run.statusText))) {
    const showThinkingSweep = isRunning && !run.answer;
    const simplePillPhase =
      run.phase === "failed"
        ? "failed"
        : run.phase === "stopped"
          ? "stopped"
          : showThinkingSweep
            ? "planning"
            : isRunning
              ? "writing"
              : "done";
    const simplePillLabel =
      simplePillPhase === "failed"
        ? "Failed"
        : simplePillPhase === "stopped"
          ? "Stopped"
          : simplePillPhase === "planning"
            ? "Thinking"
            : simplePillPhase === "writing"
              ? "Writing"
              : "Done";
    const botState: AgentMotionState =
      simplePillPhase === "failed"
        ? "failed"
        : simplePillPhase === "done"
          ? "approved"
          : simplePillPhase === "planning"
            ? "waiting"
            : "speaking";

    return (
      <article
        className={`prun-card is-${simplePillPhase}${run.isLive ? " is-live" : ""}`}
        data-run-id={run.runId}
        data-agent={run.agent}
        data-phase={simplePillPhase}
      >
        <div className="prun-gutter">
          <SimpleBotIcon agent={run.agent} size={18} framed state={botState} />
        </div>
        <div className="prun-main">
          <header className="prun-head">
            <strong className="prun-title">{agentLabel(run.agent)}</strong>
            <span className={`prun-pill is-${simplePillPhase}`} role="status" aria-live="polite">
              {simplePillPhase === "done" ? (
                <CheckIcon size={10} />
              ) : simplePillPhase === "failed" ? (
                <AlertIcon size={10} />
              ) : (
                <span className="prun-pill-dot" aria-hidden="true" />
              )}
              <span>{simplePillLabel}</span>
            </span>
          </header>

          {showThinkingSweep ? (
            <div className="prun-timeline">
              <ThinkingSweepBar label={run.statusText || "Thinking"} elapsedSec={displaySec} />
            </div>
          ) : (
            <div className="prun-answer-section">
              <div className="prun-answer-body">
                <SpeakingText text={run.answer} animate={run.isLive} isStreaming={isRunning} />
              </div>
            </div>
          )}

          <footer className="prun-footer">
            <div className="prun-metrics">
              <span>{formatSec(displaySec)}</span>
              {run.tokens > 0 && (
                <>
                  <span className="prun-metric-dot" aria-hidden="true">·</span>
                  <span>{formatTokens(run.tokens)} tokens</span>
                </>
              )}
            </div>
            <div className="prun-actions">
              {isRunning && onStop ? (
                <button type="button" className="prun-btn is-stop" onClick={onStop}>
                  Stop
                </button>
              ) : (
                <>
                  {run.answer && (
                    <button type="button" className="prun-btn" onClick={onCopy}>
                      {copied ? "Copied" : "Copy"}
                    </button>
                  )}
                  {onReplay && (
                    <button type="button" className="prun-btn" onClick={onReplay}>
                      Reset
                    </button>
                  )}
                </>
              )}
            </div>
          </footer>
        </div>
      </article>
    );
  }

  const workingCount = run.branches.filter((b) => b.state === "working").length;
  const doneCount = run.branches.filter((b) => b.state === "done").length;
  const pillLabel =
    run.phase === "planning"
      ? "Planning"
      : run.phase === "working"
        ? `${workingCount || run.branches.length} working`
        : run.phase === "writing"
          ? "Writing"
          : run.phase === "stopped"
            ? "Stopped"
            : run.phase === "failed"
              ? "Failed"
              : "Done";

  const botState: AgentMotionState =
    run.phase === "failed"
      ? "failed"
      : run.phase === "done"
        ? "approved"
        : run.phase === "planning"
          ? "waiting"
          : "speaking";

  // Auto-compact parallel tree once Done (or immediately for historical turns); user clicks override.
  const autoCompact =
    run.phase === "done" &&
    (!run.isLive || !run.finishedAt || nowMs - run.finishedAt >= 700);
  const isTreeOpen = treeExpandedOverride ?? !autoCompact;

  return (
    <article
      className={`prun-card is-${run.phase}${run.isLive ? " is-live" : ""}`}
      data-run-id={run.runId}
      data-agent={run.agent}
      data-phase={run.phase}
    >
      <div className="prun-gutter">
        <SimpleBotIcon agent={run.agent} size={18} framed state={botState} />
      </div>

      <div className="prun-main">
        <header className="prun-head">
          <strong className="prun-title">{agentLabel(run.agent)}</strong>
          {(run.subtitle || run.branches.length > 0) && (
            <span className="prun-sub">
              {run.subtitle || `${run.branches.length} ${run.branches.length === 1 ? "task" : "tasks"} in parallel`}
            </span>
          )}
          <span className={`prun-pill is-${run.phase}`} role="status" aria-live="polite">
            {run.phase === "done" ? (
              <CheckIcon size={10} />
            ) : run.phase === "failed" ? (
              <AlertIcon size={10} />
            ) : (
              <span className="prun-pill-dot" aria-hidden="true" />
            )}
            <span>{pillLabel}</span>
          </span>
        </header>

        {showPrompt && run.prompt && (
          <div className="prun-root-row">
            <span className="prun-root-dot" aria-hidden="true" />
            <p className="prun-root-q">{run.prompt}</p>
          </div>
        )}

        <div className="prun-timeline">
          {run.phase === "planning" ? (
            <ThinkingSweepBar label={run.statusText || "Planning tasks"} elapsedSec={displaySec} />
          ) : (
            <>
              <button
                type="button"
                className={`prun-split-btn${isTreeOpen ? "" : " is-compact"}`}
                aria-expanded={isTreeOpen}
                onClick={() => setTreeExpandedOverride((cur) => !(cur ?? !autoCompact))}
              >
                {!isTreeOpen && run.phase === "done" ? (
                  <span className="prun-node-check"><CheckIcon size={9} /></span>
                ) : (
                  <ForkIcon />
                )}
                <span>
                  {isTreeOpen
                    ? `Split into ${run.branches.length} parallel ${run.branches.length === 1 ? "task" : "tasks"}`
                    : `${run.branches.length} parallel ${run.branches.length === 1 ? "task" : "tasks"} · ${doneCount}/${run.branches.length} done`}
                </span>
                <span className="prun-split-meta">
                  {!isTreeOpen
                    ? `${run.sources} ${run.sources === 1 ? "source" : "sources"} · ${formatSec(displaySec)}`
                    : "Compact"}
                </span>
                <svg
                  width="12"
                  height="12"
                  viewBox="0 0 12 12"
                  fill="none"
                  className={`prun-chev${isTreeOpen ? " is-open" : ""}`}
                  aria-hidden="true"
                >
                  <path d="M4.3 2.7 7.8 6l-3.5 3.3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>

              {run.branches.length > 0 && (
                <div className={`prun-tree-collapse${isTreeOpen ? " is-open" : ""}`}>
                  <div className="prun-tree-collapse-inner">
                    <div className="prun-branches">
                      {run.branches.map((branch) => (
                        <BranchRow
                          key={branch.id}
                          branch={branch}
                          isLiveRun={run.isLive}
                          nowMs={nowMs}
                          userExpanded={expanded[branch.id]}
                          onToggle={() =>
                            setExpanded((prev) => {
                              const autoCollapsed =
                                branch.state === "done" &&
                                (!run.isLive || !branch.completedAt || nowMs - branch.completedAt >= 550);
                              const cur = prev[branch.id] ?? !autoCollapsed;
                              return { ...prev, [branch.id]: !cur };
                            })
                          }
                        />
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {(run.phase === "writing" || run.answer) && (
          <div className="prun-answer-section">
            {run.phase === "writing" && isRunning && (
              <div className="prun-answer-head">
                <span className="prun-spinner" aria-hidden="true" />
                <span>Writing answer</span>
              </div>
            )}
            <div className="prun-answer-body">
              <SpeakingText text={run.answer} animate={run.isLive} isStreaming={isRunning} />
            </div>
          </div>
        )}

        <footer className="prun-footer">
          <div className="prun-metrics">
            <span>{formatSec(displaySec)}</span>
            <span className="prun-metric-dot" aria-hidden="true">·</span>
            <span>{run.sources} {run.sources === 1 ? "source" : "sources"}</span>
            <span className="prun-metric-dot" aria-hidden="true">·</span>
            <span>{formatTokens(run.tokens)} tokens</span>
          </div>

          <div className="prun-actions">
            {isRunning && onStop ? (
              <button type="button" className="prun-btn is-stop" onClick={onStop}>
                Stop
              </button>
            ) : (
              <>
                {run.answer && (
                  <button type="button" className="prun-btn" onClick={onCopy}>
                    {copied ? "Copied" : "Copy"}
                  </button>
                )}
                {onReplay && (
                  <button type="button" className="prun-btn" onClick={onReplay}>
                    Reset
                  </button>
                )}
              </>
            )}
          </div>
        </footer>
      </div>
    </article>
  );
}
