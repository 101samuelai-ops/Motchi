/**
 * Pure state reducer for Motchi Hub's per-agent Parallel Run UI.
 * Matches the Phase 1 backend `run_event` NDJSON contract in `agent_run_stream.py`.
 * Zero browser-only globals so `node --test` can import it directly.
 */

export type ToolKind =
  | "search"
  | "doc"
  | "table"
  | "calc"
  | "terminal"
  | "mcp"
  | "subagent"
  | "retry";

export type StepStatus = "working" | "done" | "error" | "retried";
export type BranchStatus = "working" | "done" | "error";
export type RunPhase = "planning" | "working" | "writing" | "done" | "stopped" | "failed";

export interface RunStepState {
  id: string;
  toolKind: ToolKind;
  label: string;
  state: StepStatus;
}

export interface RunBranchState {
  id: string;
  title: string;
  agent?: string;
  state: BranchStatus;
  elapsedSec: number;
  summary: string;
  steps: RunStepState[];
  startedAt?: number;
  completedAt?: number;
}

export interface AgentRunState {
  runId: string;
  agent: string;
  title: string;
  subtitle: string;
  prompt: string;
  phase: RunPhase;
  statusText?: string;
  statusHistory?: string[];
  hasStructuredWork: boolean;
  elapsedSec: number;
  sources: number;
  tokens: number;
  branches: RunBranchState[];
  answer: string;
  isLive: boolean;
  startedAt: number;
  finishedAt?: number;
}

export interface PersistedAgentRun {
  runId: string;
  agent: string;
  title?: string;
  subtitle?: string;
  prompt?: string;
  phase?: RunPhase;
  statusText?: string;
  statusHistory?: string[];
  hasStructuredWork?: boolean;
  elapsedSec?: number;
  sources?: number;
  tokens?: number;
  branches?: {
    id: string;
    title: string;
    agent?: string;
    state: BranchStatus;
    elapsedSec?: number;
    summary?: string;
    steps?: RunStepState[];
  }[];
  answer?: string;
}

export type RunEventBase = {
  runId: string;
  agent: string;
  ts: number;
};

export type RunEvent =
  | (RunEventBase & { kind: "run_start"; title?: string; subtitle?: string; prompt?: string })
  | (RunEventBase & { kind: "thinking_phase"; label: string })
  | (RunEventBase & { kind: "run_plan"; branches: { id: string; title: string; agent?: string }[] })
  | (RunEventBase & { kind: "branch_start"; branchId: string; title?: string })
  | (RunEventBase & {
      kind: "branch_step";
      branchId: string;
      stepId: string;
      toolKind: ToolKind;
      label: string;
      state: StepStatus;
    })
  | (RunEventBase & {
      kind: "branch_retry";
      branchId: string;
      stepId: string;
      reason: string;
      recovered: boolean;
    })
  | (RunEventBase & {
      kind: "branch_done";
      branchId: string;
      state: BranchStatus;
      summary: string;
      elapsedSec?: number;
      sourcesDelta?: number;
      tokensDelta?: number;
    })
  | (RunEventBase & { kind: "answer_start" })
  | (RunEventBase & { kind: "answer_delta"; text: string })
  | (RunEventBase & { kind: "run_metrics"; elapsedSec?: number; sources?: number; tokens?: number })
  | (RunEventBase & {
      kind: "run_done";
      status: "done" | "stopped" | "failed";
      elapsedSec?: number;
      sources?: number;
      tokens?: number;
      hasStructuredWork?: boolean;
    });

function agentDisplayName(agent: string): string {
  const key = (agent || "motchi").trim().toLowerCase();
  const map: Record<string, string> = {
    claude: "Claude",
    codex: "Codex",
    hermes: "Hermes",
    antigravity: "Antigravity",
    motchi: "Motchi",
    deepseek: "DeepSeek",
  };
  return map[key] || key.charAt(0).toUpperCase() + key.slice(1);
}

/**
 * Convert backend `status` phases into concise evolving thinking copy.
 */
export function formatThinkingPhase(phase: string, agent?: string): string {
  const key = String(phase || "").trim().toLowerCase();
  const name = agentDisplayName(agent || "motchi");
  const map: Record<string, string> = {
    checking_context: "Checking context",
    preparing_memory: "Reviewing conversation memory",
    routing: `Routing to ${name}`,
    planning: "Planning tasks",
    thinking: "Reasoning through details",
    reading_files: "Reading workspace files",
    synthesizing: "Drafting reply",
    writing: "Writing answer",
  };
  if (map[key]) return map[key];
  return phase && phase.trim() ? phase.trim() : "Thinking";
}

function emptyRun(ev: RunEventBase): AgentRunState {
  return {
    runId: ev.runId,
    agent: ev.agent || "motchi",
    title: `${agentDisplayName(ev.agent)} run`,
    subtitle: "",
    prompt: "",
    phase: "planning",
    statusText: "",
    statusHistory: [],
    hasStructuredWork: false,
    elapsedSec: 0,
    sources: 0,
    tokens: 0,
    branches: [],
    answer: "",
    isLive: true,
    startedAt: ev.ts * 1000,
  };
}

function upsertBranch(
  branches: RunBranchState[],
  branchId: string,
  updater: (existing: RunBranchState | undefined) => RunBranchState,
): RunBranchState[] {
  const idx = branches.findIndex((b) => b.id === branchId);
  if (idx === -1) {
    return [...branches, updater(undefined)];
  }
  const next = branches.slice();
  next[idx] = updater(branches[idx]);
  return next;
}

function upsertStep(steps: RunStepState[], step: RunStepState): RunStepState[] {
  const idx = steps.findIndex((s) => s.id === step.id);
  if (idx === -1) return [...steps, step];
  const next = steps.slice();
  next[idx] = step;
  return next;
}

/**
 * Apply one normalized `run_event` into a map keyed by `runId` (never merges different agents).
 */
export function reduceRunEvent(
  runs: Record<string, AgentRunState>,
  ev: RunEvent,
): Record<string, AgentRunState> {
  if (!ev || !ev.runId || !ev.kind) return runs;
  const current = runs[ev.runId] ?? emptyRun(ev);
  const tsMs = (ev.ts || Date.now() / 1000) * 1000;
  let next: AgentRunState = current;

  switch (ev.kind) {
    case "run_start": {
      next = {
        ...current,
        agent: ev.agent || current.agent,
        title: ev.title || current.title,
        subtitle: ev.subtitle ?? current.subtitle,
        prompt: ev.prompt ?? current.prompt,
        phase: "planning",
        isLive: true,
        startedAt: current.startedAt || tsMs,
      };
      break;
    }
    case "thinking_phase": {
      const label = formatThinkingPhase(ev.label, ev.agent || current.agent);
      const history = current.statusHistory ?? [];
      const nextHistory = history[history.length - 1] === label ? history : [...history, label];
      next = {
        ...current,
        statusText: label,
        statusHistory: nextHistory,
      };
      break;
    }
    case "run_plan": {
      const incoming = Array.isArray(ev.branches) ? ev.branches : [];
      let branches = current.branches;
      for (const b of incoming) {
        if (!b?.id) continue;
        branches = upsertBranch(branches, b.id, (prev) =>
          prev
            ? { ...prev, title: b.title || prev.title, agent: b.agent || prev.agent }
            : {
                id: b.id,
                title: b.title || b.id,
                agent: b.agent || ev.agent,
                state: "working",
                elapsedSec: 0,
                summary: "",
                steps: [],
                startedAt: tsMs,
              },
        );
      }
      next = {
        ...current,
        branches,
        hasStructuredWork: current.hasStructuredWork || incoming.length > 0,
        phase: incoming.length > 0 ? "working" : current.phase,
        subtitle:
          current.subtitle && current.subtitle !== "Planning parallel tasks"
            ? current.subtitle
            : incoming.length > 0
              ? `${incoming.length} ${incoming.length === 1 ? "task" : "tasks"} in parallel`
              : current.subtitle,
      };
      break;
    }
    case "branch_start": {
      const branches = upsertBranch(current.branches, ev.branchId, (prev) => {
        if (!prev) {
          return {
            id: ev.branchId,
            title: ev.title || ev.branchId,
            agent: ev.agent,
            state: "working",
            elapsedSec: 0,
            summary: "",
            steps: [],
            startedAt: tsMs,
          };
        }
        const betterTitle =
          ev.title && (prev.title === prev.id || (ev.title.includes(":") && !prev.title.includes(":")))
            ? ev.title
            : prev.title;
        return { ...prev, title: betterTitle, state: "working", startedAt: prev.startedAt ?? tsMs };
      });
      next = { ...current, branches, hasStructuredWork: true, phase: current.phase === "writing" ? "writing" : "working" };
      break;
    }
    case "branch_step": {
      const branches = upsertBranch(current.branches, ev.branchId, (prev) => {
        const base: RunBranchState = prev ?? {
          id: ev.branchId,
          title: ev.label || ev.branchId,
          agent: ev.agent,
          state: "working",
          elapsedSec: 0,
          summary: "",
          steps: [],
          startedAt: tsMs,
        };
        return {
          ...base,
          steps: upsertStep(base.steps, {
            id: ev.stepId,
            toolKind: ev.toolKind,
            label: ev.label,
            state: ev.state,
          }),
        };
      });
      next = { ...current, branches, hasStructuredWork: true, phase: current.phase === "writing" ? "writing" : "working" };
      break;
    }
    case "branch_retry": {
      const branches = upsertBranch(current.branches, ev.branchId, (prev) => {
        const base: RunBranchState = prev ?? {
          id: ev.branchId,
          title: ev.branchId,
          agent: ev.agent,
          state: "working",
          elapsedSec: 0,
          summary: "",
          steps: [],
          startedAt: tsMs,
        };
        return {
          ...base,
          steps: upsertStep(base.steps, {
            id: ev.stepId,
            toolKind: "retry",
            label: ev.reason,
            state: ev.recovered ? "retried" : "error",
          }),
        };
      });
      next = { ...current, branches, hasStructuredWork: true };
      break;
    }
    case "branch_done": {
      const branches = upsertBranch(current.branches, ev.branchId, (prev) => {
        const base: RunBranchState = prev ?? {
          id: ev.branchId,
          title: ev.branchId,
          agent: ev.agent,
          state: ev.state,
          elapsedSec: 0,
          summary: "",
          steps: [],
          startedAt: tsMs,
        };
        const elapsed =
          typeof ev.elapsedSec === "number"
            ? ev.elapsedSec
            : base.startedAt
              ? Math.max(0.1, Math.round(((tsMs - base.startedAt) / 1000) * 10) / 10)
              : base.elapsedSec;
        return {
          ...base,
          state: ev.state,
          summary: ev.summary || base.summary,
          elapsedSec: elapsed,
          completedAt: tsMs,
          steps: base.steps.map((s) =>
            s.state === "working" ? { ...s, state: ev.state === "error" ? "error" : "done" } : s,
          ),
        };
      });
      next = {
        ...current,
        branches,
        hasStructuredWork: true,
        sources: current.sources + Math.max(0, ev.sourcesDelta || 0),
        tokens: current.tokens + Math.max(0, ev.tokensDelta || 0),
      };
      break;
    }
    case "answer_start": {
      next = { ...current, phase: "writing", statusText: "" };
      break;
    }
    case "answer_delta": {
      if (!ev.text) return runs;
      next = { ...current, phase: "writing", statusText: "", answer: current.answer + ev.text };
      break;
    }
    case "run_metrics": {
      next = {
        ...current,
        elapsedSec: typeof ev.elapsedSec === "number" ? ev.elapsedSec : current.elapsedSec,
        sources: typeof ev.sources === "number" ? Math.max(0, ev.sources) : current.sources,
        tokens: typeof ev.tokens === "number" && ev.tokens > 0 ? ev.tokens : current.tokens,
      };
      break;
    }
    case "run_done": {
      next = {
        ...current,
        phase: ev.status || "done",
        elapsedSec: typeof ev.elapsedSec === "number" ? ev.elapsedSec : current.elapsedSec,
        sources: typeof ev.sources === "number" ? Math.max(0, ev.sources) : current.sources,
        tokens: typeof ev.tokens === "number" && ev.tokens > 0 ? ev.tokens : current.tokens,
        hasStructuredWork:
          typeof ev.hasStructuredWork === "boolean" ? ev.hasStructuredWork : current.hasStructuredWork,
        isLive: false,
        finishedAt: tsMs,
      };
      break;
    }
    default:
      return runs;
  }

  return { ...runs, [ev.runId]: next };
}

/**
 * Hydrate persisted `row.agentRuns` from SQLite snapshots.
 * Always sets `isLive: false` so old history never replays scramble or typing animations.
 */
export function runsFromSnapshot(agentRuns?: PersistedAgentRun[] | null): AgentRunState[] {
  if (!Array.isArray(agentRuns)) return [];
  return agentRuns
    .filter((r): r is PersistedAgentRun => Boolean(r && typeof r.runId === "string"))
    .map((r) => ({
      runId: r.runId,
      agent: r.agent || "motchi",
      title: r.title || `${agentDisplayName(r.agent || "motchi")} run`,
      subtitle: r.subtitle || "",
      prompt: r.prompt || "",
      phase: r.phase || "done",
      statusText: r.statusText || "",
      statusHistory: Array.isArray(r.statusHistory) ? r.statusHistory : [],
      hasStructuredWork: Boolean(r.hasStructuredWork || (r.branches && r.branches.length > 0)),
      elapsedSec: typeof r.elapsedSec === "number" ? r.elapsedSec : 0,
      sources: typeof r.sources === "number" ? r.sources : 0,
      tokens: typeof r.tokens === "number" ? r.tokens : 0,
      branches: Array.isArray(r.branches)
        ? r.branches.map((b) => ({
            id: b.id,
            title: b.title,
            agent: b.agent,
            state: b.state || "done",
            elapsedSec: typeof b.elapsedSec === "number" ? b.elapsedSec : 0,
            summary: b.summary || "",
            steps: Array.isArray(b.steps) ? b.steps : [],
          }))
        : [],
      answer: r.answer || "",
      isLive: false,
      startedAt: 0,
    }));
}

export interface DemoScriptFrame {
  delayMs: number;
  event: RunEvent;
}

/**
 * Deterministic replay script driving the exact same `reduceRunEvent` used in production.
 */
export function createDemoRunScript(mode: "single" | "group" | "simple"): DemoScriptFrame[] {
  const baseTs = 1798530700;
  const at = (ms: number, ev: Omit<RunEventBase, "ts"> & Record<string, unknown>): DemoScriptFrame => ({
    delayMs: ms,
    event: { ...ev, ts: baseTs + ms / 1000 } as RunEvent,
  });

  if (mode === "simple") {
    const rs = "demo-simple-motchi";
    return [
      at(0, { runId: rs, agent: "motchi", kind: "run_start", title: "Motchi", subtitle: "", prompt: "What School 42 project am I on right now?" }),
      at(100, { runId: rs, agent: "motchi", kind: "thinking_phase", label: "Checking context" }),
      at(950, { runId: rs, agent: "motchi", kind: "thinking_phase", label: "Asking Hermes" }),
      at(1950, { runId: rs, agent: "motchi", kind: "thinking_phase", label: "Reading School 42 vault" }),
      at(2900, { runId: rs, agent: "motchi", kind: "thinking_phase", label: "Drafting reply" }),
      at(3500, { runId: rs, agent: "motchi", kind: "answer_start" }),
      at(3560, { runId: rs, agent: "motchi", kind: "answer_delta", text: "You're on **cycle 4 (C++ modules)** — here's your next focus:\n\n- **cpp0** (`ex00`–`ex02`): Megaphone, PhoneBook, and Job Of Your Dreams\n- **NetPractice** & **cub3d**: documented once you start them\n\n```bash\ncd ~/42/cpp0/ex00 && make && ./megaphone \"motchi ready\"\n```\n\nLet me know if you want to check @claude or run /research on any module." }),
      at(5800, { runId: rs, agent: "motchi", kind: "run_done", status: "done", elapsedSec: 5.8, sources: 0, tokens: 420, hasStructuredWork: false }),
    ];
  }

  if (mode === "group") {
    const rC = "demo-group-claude";
    const rH = "demo-group-hermes";
    return [
      at(0, { runId: rC, agent: "claude", kind: "run_start", title: "Claude research run", subtitle: "Group · coding team", prompt: "Should we keep SQLite WAL or add Redis for Motchi Hub caching?" }),
      at(150, { runId: rH, agent: "hermes", kind: "run_start", title: "Hermes research run", subtitle: "Group · design & ops", prompt: "Should we keep SQLite WAL or add Redis for Motchi Hub caching?" }),
      at(700, { runId: rC, agent: "claude", kind: "run_plan", branches: [
        { id: "c1", title: "Benchmark local SQLite WAL reads" },
        { id: "c2", title: "Check multi-process lock contention" },
      ] }),
      at(950, { runId: rH, agent: "hermes", kind: "run_plan", branches: [
        { id: "h1", title: "Audit desktop packaging footprint" },
        { id: "h2", title: "Review idle battery & memory cost" },
      ] }),
      at(1200, { runId: rC, agent: "claude", kind: "branch_step", branchId: "c1", stepId: "c1s1", toolKind: "terminal", label: "Running sqlite read benchmark", state: "working" }),
      at(1350, { runId: rH, agent: "hermes", kind: "branch_step", branchId: "h1", stepId: "h1s1", toolKind: "doc", label: "Reading macOS bundle manifest", state: "working" }),
      at(1600, { runId: rC, agent: "claude", kind: "branch_step", branchId: "c2", stepId: "c2s1", toolKind: "search", label: "Scanning concurrent writer paths", state: "working" }),
      at(1950, { runId: rH, agent: "hermes", kind: "branch_retry", branchId: "h2", stepId: "h2r", reason: "Rate limited, retrying", recovered: false }),
      at(2600, { runId: rC, agent: "claude", kind: "branch_step", branchId: "c1", stepId: "c1s1", toolKind: "terminal", label: "Ran sqlite read benchmark (0.4ms p95)", state: "done" }),
      at(2700, { runId: rC, agent: "claude", kind: "branch_done", branchId: "c1", state: "done", summary: "0.4ms p95 reads in WAL mode", elapsedSec: 2.0, sourcesDelta: 2, tokensDelta: 1400 }),
      at(2900, { runId: rH, agent: "hermes", kind: "branch_retry", branchId: "h2", stepId: "h2r", reason: "Retried after rate limit", recovered: true }),
      at(3100, { runId: rH, agent: "hermes", kind: "branch_step", branchId: "h2", stepId: "h2s1", toolKind: "calc", label: "Estimating daemon RAM overhead", state: "done" }),
      at(3400, { runId: rC, agent: "claude", kind: "branch_done", branchId: "c2", state: "done", summary: "Single writer + WAL handles 4 workers", elapsedSec: 2.7, sourcesDelta: 3, tokensDelta: 1900 }),
      at(3600, { runId: rH, agent: "hermes", kind: "branch_done", branchId: "h1", state: "done", summary: "Redis adds ~42 MB binary + launchd plist", elapsedSec: 2.6, sourcesDelta: 2, tokensDelta: 1100 }),
      at(3900, { runId: rC, agent: "claude", kind: "answer_start" }),
      at(4100, { runId: rH, agent: "hermes", kind: "branch_done", branchId: "h2", state: "done", summary: "Zero extra idle wakes without Redis", elapsedSec: 3.1, sourcesDelta: 2, tokensDelta: 980 }),
      at(4200, { runId: rC, agent: "claude", kind: "answer_delta", text: "Keep **SQLite WAL** — zero new daemon needed:\n\n1. Local reads hit **0.4ms p95** with zero IPC hop\n2. Existing `BEGIN DEFERRED` readers never block the single writer\n" }),
      at(4450, { runId: rH, agent: "hermes", kind: "answer_start" }),
      at(4650, { runId: rH, agent: "hermes", kind: "answer_delta", text: "Agree on skipping Redis for the desktop Hub:\n\n1. Avoids **+42 MB** bundle bloat and a second background daemon\n2. Preserves the idle battery budget on macOS\n" }),
      at(5300, { runId: rC, agent: "claude", kind: "run_done", status: "done", elapsedSec: 5.3, sources: 5, tokens: 6200, hasStructuredWork: true }),
      at(5700, { runId: rH, agent: "hermes", kind: "run_done", status: "done", elapsedSec: 5.5, sources: 4, tokens: 4900, hasStructuredWork: true }),
    ];
  }

  const r = "demo-single-claude";
  return [
    at(0, { runId: r, agent: "claude", kind: "run_start", title: "Research run", subtitle: "3 tasks in parallel", prompt: "Which e-bike under $2,000 suits a 15 km hilly commute?" }),
    at(1100, { runId: r, agent: "claude", kind: "run_plan", branches: [
      { id: "b1", title: "Compare motor torque on climbs" },
      { id: "b2", title: "Check real-world battery range" },
      { id: "b3", title: "Find prices and warranty terms" },
    ] }),
    at(1650, { runId: r, agent: "claude", kind: "branch_step", branchId: "b1", stepId: "b1s1", toolKind: "search", label: "Searching mid-drive torque tests", state: "working" }),
    at(1800, { runId: r, agent: "claude", kind: "branch_step", branchId: "b2", stepId: "b2s1", toolKind: "search", label: "Searching owner range reports", state: "working" }),
    at(1950, { runId: r, agent: "claude", kind: "branch_step", branchId: "b3", stepId: "b3s1", toolKind: "search", label: "Searching 5 retailers", state: "working" }),
    at(2600, { runId: r, agent: "claude", kind: "branch_step", branchId: "b1", stepId: "b1s1", toolKind: "search", label: "Searching mid-drive torque tests", state: "done" }),
    at(2650, { runId: r, agent: "claude", kind: "branch_step", branchId: "b1", stepId: "b1s2", toolKind: "doc", label: "Reading 6 reviews", state: "working" }),
    at(2850, { runId: r, agent: "claude", kind: "branch_step", branchId: "b2", stepId: "b2s1", toolKind: "search", label: "Searching owner range reports", state: "done" }),
    at(2950, { runId: r, agent: "claude", kind: "branch_retry", branchId: "b2", stepId: "b2r", reason: "Rate limited, retrying", recovered: false }),
    at(3100, { runId: r, agent: "claude", kind: "branch_step", branchId: "b3", stepId: "b3s1", toolKind: "search", label: "Searching 5 retailers", state: "done" }),
    at(3150, { runId: r, agent: "claude", kind: "branch_step", branchId: "b3", stepId: "b3s2", toolKind: "table", label: "Comparing prices", state: "working" }),
    at(3950, { runId: r, agent: "claude", kind: "branch_step", branchId: "b1", stepId: "b1s2", toolKind: "doc", label: "Reading 6 reviews", state: "done" }),
    at(4000, { runId: r, agent: "claude", kind: "branch_step", branchId: "b1", stepId: "b1s3", toolKind: "table", label: "Extracting torque figures", state: "working" }),
    at(4250, { runId: r, agent: "claude", kind: "branch_retry", branchId: "b2", stepId: "b2r", reason: "Retried after rate limit", recovered: true }),
    at(4350, { runId: r, agent: "claude", kind: "branch_step", branchId: "b2", stepId: "b2s2", toolKind: "doc", label: "Reading 4 long-term tests", state: "working" }),
    at(4550, { runId: r, agent: "claude", kind: "branch_step", branchId: "b3", stepId: "b3s2", toolKind: "table", label: "Comparing prices", state: "done" }),
    at(4600, { runId: r, agent: "claude", kind: "branch_step", branchId: "b3", stepId: "b3s3", toolKind: "doc", label: "Reading warranty terms", state: "working" }),
    at(5200, { runId: r, agent: "claude", kind: "branch_done", branchId: "b3", state: "done", summary: "Best price $1,849", elapsedSec: 4.3, sourcesDelta: 5, tokensDelta: 4200 }),
    at(5600, { runId: r, agent: "claude", kind: "branch_done", branchId: "b1", state: "done", summary: "3 bikes over 80 Nm", elapsedSec: 4.7, sourcesDelta: 6, tokensDelta: 5800 }),
    at(6050, { runId: r, agent: "claude", kind: "branch_step", branchId: "b2", stepId: "b2s2", toolKind: "doc", label: "Reading 4 long-term tests", state: "done" }),
    at(6100, { runId: r, agent: "claude", kind: "branch_step", branchId: "b2", stepId: "b2s3", toolKind: "calc", label: "Estimating range for 30 km a day", state: "working" }),
    at(7000, { runId: r, agent: "claude", kind: "branch_done", branchId: "b2", state: "done", summary: "All 3 cover 30 km on one charge", elapsedSec: 6.0, sourcesDelta: 4, tokensDelta: 5100 }),
    at(7600, { runId: r, agent: "claude", kind: "answer_start" }),
    at(7750, { runId: r, agent: "claude", kind: "answer_delta", text: "The **Vela Trail** fits best:\n\n" }),
    at(8100, { runId: r, agent: "claude", kind: "answer_delta", text: "1. Its **85 Nm** mid-drive handles the climbs\n" }),
    at(8550, { runId: r, agent: "claude", kind: "answer_delta", text: "2. The battery covers the **30 km** round trip with charge to spare\n" }),
    at(9050, { runId: r, agent: "claude", kind: "answer_delta", text: "3. It costs **$1,849** with a 2-year warranty\n" }),
    at(9900, { runId: r, agent: "claude", kind: "run_metrics", elapsedSec: 11.9, sources: 15, tokens: 17600 }),
    at(10100, { runId: r, agent: "claude", kind: "run_done", status: "done", elapsedSec: 11.9, sources: 15, tokens: 17600, hasStructuredWork: true }),
  ];
}
