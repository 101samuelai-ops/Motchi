// LOCKED-UI: brand-shell, folder-approvals, seamless-composer
// Live Motchi Hub v3 Chat & Orchestra Workbench linked 100% to real backend RPCs.
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { listen } from "@tauri-apps/api/event";
import { Footnote, useOpenSettingsPage } from "@agent-hud/app/extension";
import { MOTCHI_HUB_ICON } from "./agentArtwork";
import { SimpleBotIcon } from "./SimpleBotIcon";
import { ChatContextMenu, type ChatMenuTarget } from "./ChatContextMenu";
import { MrtAgentMap } from "./MrtAgentMap";
import { CodeGraph3D } from "./ui-modules/CodeGraph3D";
import { AgentChecklistPanel, type AgentChecklistTask } from "./ui-modules/AgentChecklistPanel";
import { ParallelRunCard } from "./ParallelRunCard";
import { SpeakingText } from "./SpeakingText";
import {
  formatThinkingPhase,
  reduceRunEvent,
  runsFromSnapshot,
  type AgentRunState,
  type PersistedAgentRun,
  type RunEvent,
} from "./runEventReducer";
import {
  createSendGuard,
  isComposingEvent,
  shouldRenderPendingTurn,
  type PendingTurn,
} from "./sendDedupe";
import "./workbench-v3.css";

type RequestFn = (method: string, params?: unknown) => Promise<unknown>;

type ChatTurn = {
  id: string;
  requestId?: string;
  generationId?: string;
  thread?: string;
  question?: string;
  answer?: string;
  created?: string | number;
  status?: string;
  agent?: string;
  agentRuns?: PersistedAgentRun[];
};

type ChatView = {
  thread: string;
  title?: string;
  pinned?: boolean;
  unread?: boolean;
  archived?: boolean;
  projectId?: string;
  contextPercent?: number;
  turns?: ChatTurn[];
  meta?: {
    title?: string;
    pinned?: boolean;
    unread?: boolean;
    archived?: boolean;
    projectId?: string;
  };
};

type ProjectItem = {
  id: string;
  name: string;
  path?: string;
};

type TeamRoleRow = {
  role: string;
  agent: string;
};

type TeamGroup = {
  id: string;
  name: string;
  leader?: string;
  roles?: TeamRoleRow[];
  agents?: string[];
  role?: string;
};

const TEAM_ROLE_PRESETS = [
  "Planner",
  "Developer",
  "Reviewer",
  "Designer",
  "Tester",
  "Researcher",
  "Writing",
  "Personal Assistant",
] as const;

function baseAgentKey(spec?: string): string {
  const first = (spec || "motchi").split(":")[0].trim().toLowerCase();
  return first || "motchi";
}

function defaultMainLeader(snap?: BackendSnapshot | null): string {
  const brain = (snap?.routing?.brainAgent || snap?.routing?.coordinator || "motchi").trim();
  const profile = (snap?.routing?.brainProfile || "").trim();
  if (brain.toLowerCase() === "hermes" && profile && profile.toLowerCase() !== "default") {
    return `hermes:${profile}`;
  }
  return brain || "motchi";
}

function resolveTeamLeader(team: TeamGroup | null | undefined, snap?: BackendSnapshot | null): string {
  return (
    team?.leader?.trim() ||
    team?.roles?.[0]?.agent?.trim() ||
    team?.agents?.[0]?.trim() ||
    defaultMainLeader(snap)
  );
}

function formatTeamRolesForModal(team: TeamGroup): { role: string; customRole?: string; agent: string }[] {
  if (Array.isArray(team.roles) && team.roles.length > 0) {
    return team.roles.map((r) => {
      const preset = TEAM_ROLE_PRESETS.find((p) => p.toLowerCase() === (r.role || "").toLowerCase());
      return preset
        ? { role: preset, agent: r.agent }
        : { role: "Custom", customRole: r.role, agent: r.agent };
    });
  }
  return (team.agents || []).map((ag, i) => ({
    role: TEAM_ROLE_PRESETS[i % TEAM_ROLE_PRESETS.length],
    agent: ag,
  }));
}

type PendingQuestion = {
  id: string;
  source?: string;
  title?: string;
  question?: string;
  project_id?: string;
  project?: string;
  options?: string[];
};

type BackendSnapshot = {
  chatViews?: Record<string, ChatView>;
  projects?: ProjectItem[];
  projectGroups?: Record<string, TeamGroup[]>;
  projectThreads?: Record<string, string>;
  questions?: PendingQuestion[];
  nativeQuestions?: { id?: string; source?: string; title?: string; prompt?: string }[];
  agentRoutes?: Record<string, { status?: string; available?: boolean; reachable?: boolean; detail?: string; transport?: string }>;
  routing?: {
    brainAgent?: string;
    brainProfile?: string;
    coordinator?: string;
    connectedAgents?: string[];
    harnessAgents?: Record<string, string[]>;
    hermesProfiles?: string[];
  };
  orchestraTeams?: { id: string; name: string; project?: string; roles?: Record<string, string> }[];
  taskProgress?: {
    id: string;
    projectId: string;
    agent: string;
    status: string;
    percent?: number;
    summary?: string;
    fileHint?: string;
  }[];
};

type NavTarget = {
  projectId: string | null;
  teamId: string;
  thread: string;
  generalFilter: GeneralFilter;
};

type GeneralFilter = "all" | "claude" | "codex" | "hermes" | "antigravity" | "gemini";

const GENERAL_AGENTS: { id: GeneralFilter; label: string; agentKey?: string; color: string }[] = [
  { id: "all", label: "Motchi", agentKey: "motchi", color: "#34d399" },
  { id: "claude", label: "Claude", agentKey: "claude", color: "#D97757" },
  { id: "codex", label: "Codex", agentKey: "codex", color: "#10A37F" },
  { id: "hermes", label: "Hermes", agentKey: "hermes", color: "#F472B6" },
  { id: "antigravity", label: "Antigravity", agentKey: "antigravity", color: "#4285F4" },
  { id: "gemini", label: "Gemini", agentKey: "gemini", color: "#4285F4" },
];

const SLASH_COMMANDS = [
  { cmd: "/compact", desc: "Compress older turns into a concise memo" },
  { cmd: "/research", desc: "Run parallel multi-branch research and synthesize" },
  { cmd: "/parallel", desc: "Split task across parallel branches" },
  { cmd: "/goal", desc: "Run until verified completion" },
  { cmd: "/plan", desc: "Draft 3 options before editing" },
  { cmd: "/code-graph", desc: "Inspect shared 3D neural code graph" },
  { cmd: "/mrt", desc: "Open Multi-Team MRT Map" },
];

const MENTION_AGENTS = [
  { id: "@motchi", agent: "motchi", desc: "Motchi Hub coordinator" },
  { id: "@claude", agent: "claude", desc: "Claude Code" },
  { id: "@codex", agent: "codex", desc: "Codex builder & verifier" },
  { id: "@hermes", agent: "hermes", desc: "Hermes design & assistant" },
  { id: "@antigravity", agent: "antigravity", desc: "Antigravity workspace agent" },
  { id: "@gemini", agent: "gemini", desc: "Gemini app & CLI" },
];

function ContextRing({ pct, size = 24 }: { pct: number; size?: number }) {
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  const r = (size - 4) / 2;
  const c = 2 * Math.PI * r;
  const offset = c * (1 - clamped / 100);
  const stroke = clamped >= 80 ? "#f87171" : clamped >= 60 ? "#fbbf24" : "#a78bfa";
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ display: "block" }}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={2.2} />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        fill="none"
        stroke={stroke}
        strokeWidth={2.2}
        strokeDasharray={c}
        strokeDashoffset={offset}
        strokeLinecap="round"
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
      <text
        x="50%"
        y="53%"
        textAnchor="middle"
        dominantBaseline="middle"
        fill="currentColor"
        fontSize={size <= 24 ? "7.5" : "9.5"}
        fontWeight="600"
      >
        {clamped}%
      </text>
    </svg>
  );
}

function AnimatedFolderIcon({ open }: { open: boolean }) {
  return (
    <svg className={`mh3-folder-icon${open ? " is-open" : ""}`} viewBox="0 0 20 20" fill="none">
      <path
        d="M2.5 5.5a1.5 1.5 0 0 1 1.5-1.5h3.6l1.7 1.8H16a1.5 1.5 0 0 1 1.5 1.5v7.2A1.5 1.5 0 0 1 16 16H4a1.5 1.5 0 0 1-1.5-1.5V5.5Z"
        stroke="currentColor"
        strokeWidth="1.4"
        fill="rgba(255,255,255,0.03)"
      />
      <path
        className="mh3-folder-flap"
        d="M2.5 7.6h15v6.9A1.5 1.5 0 0 1 16 16H4a1.5 1.5 0 0 1-1.5-1.5V7.6Z"
        stroke="currentColor"
        strokeWidth="1.35"
        fill="rgba(255,255,255,0.06)"
      />
    </svg>
  );
}

function renderRichText(text: string): ReactNode[] {
  const tokens = text.split(/(\/[a-zA-Z0-9_-]+|@[a-zA-Z0-9_-]+)/g);
  return tokens.map((tok, i) => {
    if (/^\/[a-zA-Z0-9_-]+$/.test(tok)) {
      return (
        <span key={i} className="mh3-action-inline">
          {tok}
        </span>
      );
    }
    if (/^@[a-zA-Z0-9_-]+$/.test(tok)) {
      const key = tok.slice(1).toLowerCase();
      return (
        <span key={i} className="mh3-agent-inline">
          <SimpleBotIcon agent={key} size={12} />
          <span>{tok}</span>
        </span>
      );
    }
    return <span key={i}>{tok}</span>;
  });
}

function estimateContextPct(turns: ChatTurn[] = []): number {
  if (!turns || turns.length === 0) return 0;
  const chars = turns.reduce((acc, t) => acc + (t.question?.length || 0) + (t.answer?.length || 0), 0);
  if (chars === 0) return 0;
  return Math.min(98, Math.max(1, Math.round((chars / 28000) * 100)));
}

function inferMentionAgents(
  text: string,
  activeThread: string,
  generalFilter: GeneralFilter,
  activeProjectId: string | null,
  projectLeaderIcon = "motchi",
): string[] {
  const re = /@(claude|codex|hermes|antigravity|gemini|openclaw|clawcode|motchi)\b/gi;
  const found: string[] = [];
  let m: RegExpExecArray | null;
  while ((m = re.exec(text)) !== null) {
    const id = m[1].toLowerCase();
    if (!found.includes(id)) found.push(id);
  }
  if (found.length > 0) return found;
  if ((activeThread === "general" || activeThread.startsWith("agent-chat:")) && generalFilter !== "all") {
    return [generalFilter];
  }
  if (activeProjectId) return [projectLeaderIcon];
  return ["motchi"];
}

function collectTurnIds(snapshot: BackendSnapshot | null | undefined): Set<string> {
  const ids = new Set<string>();
  const views = snapshot?.chatViews || {};
  for (const view of Object.values(views)) {
    for (const t of view?.turns || []) {
      if (t?.id) ids.add(t.id);
    }
  }
  return ids;
}

function makeSimpleRunState(
  runId: string,
  agent: string,
  phase: AgentRunState["phase"],
  opts: { statusText?: string; answer?: string; isLive: boolean; startedAt?: number },
): AgentRunState {
  const now = opts.startedAt ?? Date.now();
  return {
    runId,
    agent,
    title: "",
    subtitle: "",
    prompt: "",
    phase,
    statusText: opts.statusText,
    hasStructuredWork: false,
    elapsedSec: 0,
    sources: 0,
    tokens: 0,
    branches: [],
    answer: opts.answer || "",
    isLive: opts.isLive,
    startedAt: now,
  };
}

export function Workbench({
  request,
  compactBubble = false,
}: {
  request: RequestFn;
  compactBubble?: boolean;
}) {
  const openSettingsPage = useOpenSettingsPage();
  const [snap, setSnap] = useState<BackendSnapshot | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  // Layout state
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [sidebarW, setSidebarW] = useState(264);
  const [railOpen, setRailOpen] = useState(false);
  const [railW, setRailW] = useState(324);
  const [railTab, setRailTab] = useState<"map" | "graph" | "agents">("map");

  // Active view state + Back/Forward navigation history
  const [activeThread, setActiveThread] = useState<string>("general");
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);
  const [activeTeamId, setActiveTeamId] = useState<string>("main");
  const [generalFilter, setGeneralFilter] = useState<GeneralFilter>("all");
  const [navHistory, setNavHistory] = useState<NavTarget[]>([
    { projectId: null, teamId: "main", thread: "general", generalFilter: "all" },
  ]);
  const [navIdx, setNavIdx] = useState(0);
  const [openFolders, setOpenFolders] = useState<Record<string, boolean>>({});
  const [splitThread, setSplitThread] = useState<{ threadId: string; side: "left" | "right" } | null>(null);

  // Per-thread isolated composer & live run state (zero cross-thread bleed!)
  const [draft, setDraft] = useState("");
  const [sendingByThread, setSendingByThread] = useState<Record<string, boolean>>({});
  const [streamingByThread, setStreamingByThread] = useState<Record<string, string>>({});
  const [pendingByThread, setPendingByThread] = useState<Record<string, PendingTurn>>({});
  const [liveRunsByThread, setLiveRunsByThread] = useState<Record<string, Record<string, AgentRunState>>>({});
  const [sendError, setSendError] = useState("");
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [paletteIdx, setPaletteIdx] = useState(0);
  const [skillsList, setSkillsList] = useState<string[]>([]);
  const [scrollToTopSeq, setScrollToTopSeq] = useState(0);
  const [pinnedSentThread, setPinnedSentThread] = useState<string | null>(null);

  // Context menu, inline rename, quick jump, add/delete project, team modal, decisions drawer, toast
  const [menuTarget, setMenuTarget] = useState<ChatMenuTarget | null>(null);
  const [projectMenu, setProjectMenu] = useState<{ proj: ProjectItem; x: number; y: number } | null>(null);
  const [deleteProjectTarget, setDeleteProjectTarget] = useState<ProjectItem | null>(null);
  const [teamModal, setTeamModal] = useState<{
    mode: "create" | "edit";
    projectId: string;
    id?: string;
    name: string;
    leader: string;
    roles: { role: string; customRole?: string; agent: string }[];
    note: string;
  } | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameVal, setRenameVal] = useState("");
  const [quickJumpOpen, setQuickJumpOpen] = useState(false);
  const [quickQuery, setQuickQuery] = useState("");
  const [addFolderOpen, setAddFolderOpen] = useState(false);
  const [newFolderPath, setNewFolderPath] = useState("");
  const [newFolderName, setNewFolderName] = useState("");
  const [decisionsOpen, setDecisionsOpen] = useState(false);
  const [compactPopoverOpen, setCompactPopoverOpen] = useState(false);
  const [toast, setToast] = useState("");

  const toastTimer = useRef<number | null>(null);
  const feedRef = useRef<HTMLDivElement | null>(null);
  const feedEndRef = useRef<HTMLDivElement | null>(null);
  const latestUserMsgRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const generationByThreadRef = useRef<Record<string, string>>({});
  const placeholderByThreadRef = useRef<Record<string, string[]>>({});
  const receivedDeltaByThreadRef = useRef<Record<string, boolean>>({});
  const activeThreadRef = useRef<string>("general");
  const activeProjectIdRef = useRef<string | null>(null);
  const sendGuardRef = useRef(createSendGuard());
  const seenTurnIdsRef = useRef<Set<string> | null>(null);
  const freshTurnIdsRef = useRef<Set<string>>(new Set());

  const applyNav = useCallback((target: NavTarget) => {
    setActiveProjectId(target.projectId);
    setActiveTeamId(target.teamId);
    setActiveThread(target.thread);
    setGeneralFilter(target.generalFilter);
  }, []);

  const navigateTo = useCallback(
    (target: NavTarget) => {
      applyNav(target);
      setNavHistory((prev) => {
        const sliced = prev.slice(0, navIdx + 1);
        const last = sliced[sliced.length - 1];
        if (
          last &&
          last.projectId === target.projectId &&
          last.teamId === target.teamId &&
          last.thread === target.thread &&
          last.generalFilter === target.generalFilter
        ) {
          return sliced;
        }
        const next = [...sliced, target].slice(-40);
        setNavIdx(next.length - 1);
        return next;
      });
    },
    [applyNav, navIdx],
  );

  const goBack = useCallback(() => {
    if (navIdx <= 0) return;
    const nextIdx = navIdx - 1;
    const target = navHistory[nextIdx];
    if (!target) return;
    setNavIdx(nextIdx);
    applyNav(target);
  }, [navIdx, navHistory, applyNav]);

  const goForward = useCallback(() => {
    if (navIdx >= navHistory.length - 1) return;
    const nextIdx = navIdx + 1;
    const target = navHistory[nextIdx];
    if (!target) return;
    setNavIdx(nextIdx);
    applyNav(target);
  }, [navIdx, navHistory, applyNav]);

  // Consume deep-link agent & draft handoff from MotchiPillBubble Enlarge button
  useEffect(() => {
    const consumeHandoff = () => {
      try {
        const raw = window.localStorage.getItem("motchi-open-agent-handoff");
        if (!raw) return;
        const parsed = JSON.parse(raw) as { agent?: string; draft?: string; at?: number };
        if (!parsed || typeof parsed.at !== "number" || Date.now() - parsed.at > 15_000) {
          window.localStorage.removeItem("motchi-open-agent-handoff");
          return;
        }
        window.localStorage.removeItem("motchi-open-agent-handoff");
        const matched = GENERAL_AGENTS.find((a) => a.id === parsed.agent);
        if (matched) {
          navigateTo({
            projectId: null,
            teamId: "main",
            thread: matched.id === "all" ? "general" : `agent-chat:${matched.id}`,
            generalFilter: matched.id,
          });
        }
        if (typeof parsed.draft === "string" && parsed.draft.trim()) {
          const text = parsed.draft.trim();
          setDraft((prev) => (prev.trim() ? prev : text));
        }
      } catch {
        // ignore invalid handoff payload
      }
    };
    consumeHandoff();
    const onStorage = (ev: StorageEvent) => {
      if (ev.key === "motchi-open-agent-handoff" && ev.newValue) consumeHandoff();
    };
    window.addEventListener("focus", consumeHandoff);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("focus", consumeHandoff);
      window.removeEventListener("storage", onStorage);
    };
  }, [navigateTo]);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(""), 2600);
  }, []);

  const wb = useCallback(
    async (action: string, args: Record<string, unknown> = {}) => {
      return request("motchi.workbench", { action, arguments: args });
    },
    [request],
  );

  const applySnapshot = useCallback((result: BackendSnapshot | null | undefined) => {
    const nextSnap = result ?? {};
    const ids = collectTurnIds(nextSnap);
    if (seenTurnIdsRef.current === null) {
      seenTurnIdsRef.current = ids;
    } else {
      for (const id of ids) {
        if (!seenTurnIdsRef.current.has(id)) {
          seenTurnIdsRef.current.add(id);
          freshTurnIdsRef.current.add(id);
        }
      }
    }
    setSnap(nextSnap);
    setError("");
  }, []);

  const loadSnapshot = useCallback(async () => {
    try {
      const result = (await wb("snapshot")) as BackendSnapshot;
      applySnapshot(result);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setLoading(false);
    }
  }, [wb, applySnapshot]);

  useEffect(() => {
    void loadSnapshot();
  }, [loadSnapshot]);

  const handleStopRun = useCallback(() => {
    const tid = activeThreadRef.current;
    const gid = generationByThreadRef.current[tid];
    if (!gid) return;
    void wb("cancel_enquiry", { id: gid, thread: tid }).catch(() => {});
  }, [wb]);

  // Listen to live enquiry streaming events from Tauri (strictly bucketed per thread)
  useEffect(() => {
    if (typeof window === "undefined" || !("__TAURI_INTERNALS__" in window)) return;
    let unlisten: (() => void) | undefined;
    try {
      void listen<{
        event?: string;
        text?: string;
        phase?: string;
        thread?: string;
        generationId?: string;
        runEvent?: RunEvent;
      }>("motchi:enquiry", (ev) => {
        const p = ev.payload;
        if (!p) return;
        const evThread = p.thread || activeThreadRef.current;
        const fallbackAgent = evThread.startsWith("project:")
          ? activeProjectLeaderIconRef.current
          : evThread.startsWith("agent-chat:")
            ? evThread.slice("agent-chat:".length)
            : "motchi";

        if (p.event === "start") {
          if (p.generationId) {
            generationByThreadRef.current[evThread] = p.generationId;
          }
          return;
        }

        if (p.event === "status" && typeof p.phase === "string") {
          const label = formatThinkingPhase(p.phase, fallbackAgent);
          setLiveRunsByThread((all) => {
            const prev = all[evThread] || {};
            const keys = Object.keys(prev);
            const placeholderIds = placeholderByThreadRef.current[evThread] || [];
            const targetId = p.generationId || keys[0] || placeholderIds[0] || "live-main";
            const targetAgent = prev[targetId]?.agent || fallbackAgent;
            return {
              ...all,
              [evThread]: reduceRunEvent(prev, {
                kind: "thinking_phase",
                runId: targetId,
                agent: targetAgent,
                label,
                ts: Date.now() / 1000,
              }),
            };
          });
          return;
        }

        if (p.event === "run_event" && p.runEvent) {
          const runEv = p.runEvent;
          if (runEv.kind === "answer_delta") {
            receivedDeltaByThreadRef.current[evThread] = true;
          }
          setLiveRunsByThread((all) => {
            const prev = all[evThread] || {};
            const placeholders = placeholderByThreadRef.current[evThread] || [];
            const isRealRun = !placeholders.includes(runEv.runId);
            const base =
              placeholders.length > 0 && isRealRun
                ? Object.fromEntries(
                    Object.entries(prev).filter(([k]) => !placeholders.includes(k)),
                  )
                : prev;
            if (isRealRun && placeholders.length > 0) {
              placeholderByThreadRef.current[evThread] = [];
            }
            return {
              ...all,
              [evThread]: reduceRunEvent(base, runEv),
            };
          });
          return;
        }

        if (p.event === "delta" && typeof p.text === "string") {
          const chunk = p.text;
          setStreamingByThread((all) => ({ ...all, [evThread]: (all[evThread] || "") + chunk }));
          if (!receivedDeltaByThreadRef.current[evThread]) {
            setLiveRunsByThread((all) => {
              const prev = all[evThread] || {};
              if (Object.values(prev).some((r) => r.hasStructuredWork)) return all;
              const keys = Object.keys(prev);
              const placeholderIds = placeholderByThreadRef.current[evThread] || [];
              const targetId = p.generationId || keys[0] || placeholderIds[0] || "live-main";
              const targetAgent = prev[targetId]?.agent || fallbackAgent;
              return {
                ...all,
                [evThread]: reduceRunEvent(prev, {
                  kind: "answer_delta",
                  runId: targetId,
                  agent: targetAgent,
                  text: chunk,
                  ts: Date.now() / 1000,
                }),
              };
            });
          }
          return;
        }

        if (p.event === "done" || p.event === "error" || p.event === "cancelled") {
          void wb("snapshot")
            .then((result) => {
              applySnapshot(result as BackendSnapshot);
            })
            .catch(() => {})
            .finally(() => {
              setStreamingByThread((all) => {
                const { [evThread]: _, ...rest } = all;
                return rest;
              });
              setLiveRunsByThread((all) => {
                const { [evThread]: _, ...rest } = all;
                return rest;
              });
              setPendingByThread((all) => {
                const { [evThread]: _, ...rest } = all;
                return rest;
              });
              delete generationByThreadRef.current[evThread];
              delete placeholderByThreadRef.current[evThread];
              delete receivedDeltaByThreadRef.current[evThread];
            });
        }
      }).then((fn) => {
        unlisten = fn;
      });
    } catch {
      // Non-Tauri environment
    }
    return () => {
      unlisten?.();
    };
  }, [wb, applySnapshot]);

  // Global Cmd+K Quick Jump
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setQuickJumpOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Derived threads list
  const chatList = useMemo(() => {
    const views = snap?.chatViews || {};
    const list = Object.entries(views).map(([thread, v]) => {
      const title = v.meta?.title || v.title || (thread === "general" ? "General chat" : thread);
      const pinned = Boolean(v.meta?.pinned ?? v.pinned);
      const unread = Boolean(v.meta?.unread ?? v.unread);
      const archived = Boolean(v.meta?.archived ?? v.archived);
      const projectId = v.meta?.projectId || v.projectId || "";
      const turns = v.turns || [];
      const pct = typeof v.contextPercent === "number" ? v.contextPercent : estimateContextPct(turns);
      return { thread, title, pinned, unread, archived, projectId, turns, pct };
    });
    return list
      .filter(
        (c) =>
          !c.archived &&
          c.thread !== "general" &&
          c.thread !== "motchi-general-chat" &&
          !c.thread.startsWith("group:") &&
          !c.thread.startsWith("project:") &&
          !c.thread.startsWith("general:") &&
          !c.thread.startsWith("agent-chat:"),
      )
      .sort((a, b) => Number(b.pinned) - Number(a.pinned));
  }, [snap]);

  const projects = snap?.projects || [];
  const activeProject = projects.find((p) => p.id === activeProjectId) || null;
  const rawProjectGroups = useMemo<TeamGroup[]>(() => {
    if (!activeProjectId) return [];
    return (
      snap?.projectGroups?.[activeProjectId] || [
        {
          id: "coding",
          name: "Coding",
          leader: "claude",
          roles: [
            { role: "Planner", agent: "claude" },
            { role: "Developer", agent: "codex" },
          ],
          agents: ["claude", "codex"],
        },
        {
          id: "design",
          name: "Design",
          leader: "hermes",
          roles: [{ role: "Designer", agent: "hermes" }],
          agents: ["hermes"],
        },
        {
          id: "reviewer",
          name: "Reviewer",
          leader: "codex",
          roles: [{ role: "Reviewer", agent: "codex" }],
          agents: ["codex"],
        },
      ]
    );
  }, [snap, activeProjectId]);

  const mainGroupRecord = useMemo<TeamGroup>(() => {
    const saved = rawProjectGroups.find((t) => t.id === "main");
    return (
      saved || {
        id: "main",
        name: "Main Group",
        leader: defaultMainLeader(snap),
        roles: [],
        agents: [],
      }
    );
  }, [rawProjectGroups, snap]);

  const projectTeams = useMemo(
    () => rawProjectGroups.filter((t) => t.id !== "general" && t.id !== "main"),
    [rawProjectGroups],
  );

  const activeProjectTeam = activeProjectId
    ? activeTeamId === "main"
      ? mainGroupRecord
      : projectTeams.find((t) => t.id === activeTeamId) || null
    : null;
  const activeProjectLeaderSpec = activeProjectTeam
    ? resolveTeamLeader(activeProjectTeam, snap)
    : defaultMainLeader(snap);
  const activeProjectLeaderIcon = baseAgentKey(activeProjectLeaderSpec);
  const activeProjectLeaderIconRef = useRef<string>("motchi");
  activeProjectLeaderIconRef.current = activeProjectLeaderIcon;

  // Compute effective thread key
  const effectiveThread = useMemo(() => {
    if (activeProjectId) {
      return activeTeamId === "main"
        ? `project:${activeProjectId}:main`
        : `project:${activeProjectId}:${activeTeamId}`;
    }
    if (activeThread === "general" && generalFilter !== "all") {
      return `agent-chat:${generalFilter}`;
    }
    return activeThread;
  }, [activeProjectId, activeTeamId, activeThread, generalFilter]);

  // Strict view lookup — zero fallback to another thread!
  const activeView = snap?.chatViews?.[effectiveThread];
  const activeTurns: ChatTurn[] = activeView?.turns || [];
  const activePct = activeView?.contextPercent ?? estimateContextPct(activeTurns);
  const sending = Boolean(sendingByThread[effectiveThread]);
  const streamingText = streamingByThread[effectiveThread] || "";
  const pendingTurn = pendingByThread[effectiveThread] || null;
  const liveRuns = liveRunsByThread[effectiveThread] || {};

  const isThreadRunning = useCallback(
    (tid: string) =>
      Boolean(sendingByThread[tid] || Object.keys(liveRunsByThread[tid] || {}).length > 0),
    [sendingByThread, liveRunsByThread],
  );
  const isGeneralRunning = useMemo(
    () =>
      isThreadRunning("general") ||
      Object.keys(sendingByThread).some((k) => k.startsWith("agent-chat:") && sendingByThread[k]) ||
      Object.keys(liveRunsByThread).some(
        (k) => k.startsWith("agent-chat:") && Object.keys(liveRunsByThread[k] || {}).length > 0,
      ),
    [isThreadRunning, sendingByThread, liveRunsByThread],
  );
  const isProjectRunning = useCallback(
    (pid: string) => {
      const prefix = `project:${pid}:`;
      return (
        Object.keys(sendingByThread).some((k) => k.startsWith(prefix) && sendingByThread[k]) ||
        Object.keys(liveRunsByThread).some(
          (k) => k.startsWith(prefix) && Object.keys(liveRunsByThread[k] || {}).length > 0,
        )
      );
    },
    [sendingByThread, liveRunsByThread],
  );

  // Available agent/profile choices for the Project + Team modal
  const availableTeamAgents = useMemo(() => {
    const set = new Set<string>(["claude", "codex", "hermes", "antigravity", "gemini", "openclaw", "clawcode"]);
    const ha = snap?.routing?.harnessAgents || {};
    for (const [harness, profiles] of Object.entries(ha)) {
      set.add(harness);
      for (const p of profiles) {
        if (p && p !== "default") set.add(`${harness}:${p}`);
      }
    }
    return Array.from(set);
  }, [snap?.routing?.harnessAgents]);

  useEffect(() => {
    activeThreadRef.current = effectiveThread;
    activeProjectIdRef.current = activeProjectId;
  }, [effectiveThread, activeProjectId]);

  // Track live viewport height of the chat feed for CSS-only pin-to-top turn spacer (zero re-renders).
  useEffect(() => {
    const el = feedRef.current;
    if (!el) return;
    const sync = () => {
      el.style.setProperty("--mh3-feed-h", `${el.clientHeight}px`);
    };
    sync();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(sync);
    ro.observe(el);
    return () => ro.disconnect();
  }, [effectiveThread]);

  // Snap newly sent message to top of viewport
  useEffect(() => {
    if (scrollToTopSeq === 0) return;
    const timer = window.setTimeout(() => {
      latestUserMsgRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 30);
    return () => window.clearTimeout(timer);
  }, [scrollToTopSeq]);

  // Collapse pinned spacer and scroll flush to bottom when switching or reopening threads
  useEffect(() => {
    setPinnedSentThread(null);
    const raf = window.requestAnimationFrame(() => {
      feedEndRef.current?.scrollIntoView({ behavior: "auto" });
    });
    return () => window.cancelAnimationFrame(raf);
  }, [effectiveThread]);

  // Auto-grow composer textarea up to ~8 lines (200px) so typed text is never covered
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [draft, effectiveThread]);

  useEffect(() => {
    setSendError("");
  }, [effectiveThread, activeProjectId]);

  // Detect seamless @ or / palette trigger at end of composer
  const paletteState = useMemo(() => {
    const m = draft.match(/(?:^|\s)([@/][a-zA-Z0-9_-]*)$/);
    if (!m) return null;
    const token = m[1];
    if (token.startsWith("/")) {
      const q = token.toLowerCase();
      const items = SLASH_COMMANDS.filter((c) => c.cmd.includes(q));
      return { kind: "slash" as const, token, items };
    }
    const q = token.toLowerCase();
    const items = MENTION_AGENTS.filter((a) => a.id.includes(q) || a.desc.toLowerCase().includes(q.slice(1)));
    return { kind: "mention" as const, token, items };
  }, [draft]);

  const insertPaletteToken = (value: string) => {
    setDraft((prev) => prev.replace(/([@/][a-zA-Z0-9_-]*)$/, `${value} `));
    setPaletteIdx(0);
    inputRef.current?.focus();
  };

  useEffect(() => {
    setPaletteIdx(0);
  }, [paletteState?.token, paletteState?.kind]);

  const checklistTasks = useMemo<AgentChecklistTask[]>(
    () =>
      (snap?.taskProgress || []).map((t) => ({
        id: t.id,
        projectId: t.projectId,
        agent: t.agent,
        title: t.summary || t.id,
        status: t.status,
        percent: t.percent,
        fileHint: t.fileHint,
      })),
    [snap?.taskProgress],
  );

  const isGeneralOrAgent =
    !activeProjectId && (activeThread === "general" || activeThread.startsWith("agent-chat:"));

  // Send message -> real `enquire` RPC (strictly scoped to sendThread; exclusive @mention routing)
  const handleSend = async () => {
    const trimmed = draft.trim();
    const sendThread = effectiveThread;
    const sendProjectId = activeProjectId;
    if (!trimmed || sendingByThread[sendThread]) return;

    if (trimmed === "/compact") {
      setDraft("");
      setSendingByThread((prev) => ({ ...prev, [sendThread]: true }));
      try {
        await wb("chat_compact", { thread: sendThread });
        showToast("Conversation compacted into memo");
        await loadSnapshot();
      } catch (err) {
        showToast(err instanceof Error ? err.message : "Compaction failed");
      } finally {
        setSendingByThread((prev) => ({ ...prev, [sendThread]: false }));
      }
      return;
    }
    if (trimmed === "/code-graph") {
      setDraft("");
      setRailTab("graph");
      setRailOpen(true);
      return;
    }
    if (trimmed === "/mrt") {
      setDraft("");
      setRailTab("map");
      setRailOpen(true);
      return;
    }

    const acq = sendGuardRef.current.tryAcquire(sendThread, trimmed);
    if (!acq.ok) return;
    const requestId = acq.requestId;
    const inferredAgents = inferMentionAgents(
      trimmed,
      activeThread,
      generalFilter,
      sendProjectId,
      activeProjectLeaderIcon,
    );
    const placeholders: Record<string, AgentRunState> = {};
    const placeholderIds: string[] = [];
    for (const ag of inferredAgents) {
      const pid = inferredAgents.length === 1 ? requestId : `${requestId}:${ag}`;
      placeholderIds.push(pid);
      placeholders[pid] = makeSimpleRunState(pid, ag, "planning", {
        statusText: "Checking context",
        isLive: true,
      });
    }

    receivedDeltaByThreadRef.current[sendThread] = false;
    generationByThreadRef.current[sendThread] = requestId;
    placeholderByThreadRef.current[sendThread] = placeholderIds;
    setSendingByThread((prev) => ({ ...prev, [sendThread]: true }));
    setSendError("");
    setPendingByThread((prev) => ({
      ...prev,
      [sendThread]: { thread: sendThread, question: trimmed, requestId },
    }));
    setLiveRunsByThread((prev) => ({ ...prev, [sendThread]: placeholders }));
    setStreamingByThread((prev) => ({ ...prev, [sendThread]: "" }));
    setDraft("");
    setPinnedSentThread(sendThread);
    setScrollToTopSeq((s) => s + 1);
    try {
      const hasMention = /@[a-zA-Z0-9_-]+/.test(trimmed);
      let question = trimmed;
      if ((activeThread === "general" || activeThread.startsWith("agent-chat:")) && generalFilter !== "all" && !hasMention) {
        question = `@${generalFilter} ${trimmed}`;
      }
      await wb("enquire", {
        thread: sendThread,
        text: question,
        id: requestId,
        ...(sendProjectId ? { project: sendProjectId } : {}),
      });
      await loadSnapshot();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to send message";
      setDraft((prev) => (prev.trim() ? prev : trimmed));
      setSendError(msg);
      showToast(msg);
    } finally {
      setSendingByThread((prev) => ({ ...prev, [sendThread]: false }));
      setStreamingByThread((all) => {
        const { [sendThread]: _, ...rest } = all;
        return rest;
      });
      setLiveRunsByThread((all) => {
        const { [sendThread]: _, ...rest } = all;
        return rest;
      });
      setPendingByThread((all) => {
        const { [sendThread]: _, ...rest } = all;
        return rest;
      });
      delete generationByThreadRef.current[sendThread];
      delete placeholderByThreadRef.current[sendThread];
      delete receivedDeltaByThreadRef.current[sendThread];
      sendGuardRef.current.release(requestId);
    }
  };

  // Sidebar chat context menu handlers -> real backend RPCs
  const commitRename = async (threadId: string) => {
    const clean = renameVal.trim();
    setRenamingId(null);
    if (!clean) return;
    try {
      await wb("chat_meta", { thread: threadId, title: clean });
      showToast(`Renamed to "${clean}"`);
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Rename failed");
    }
  };

  const handleTogglePin = async (threadId: string, pinned: boolean) => {
    try {
      await wb("chat_meta", { thread: threadId, pinned });
      showToast(pinned ? "Chat pinned" : "Chat unpinned");
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Pin failed");
    }
  };

  const handleToggleUnread = async (threadId: string, unread: boolean) => {
    try {
      await wb("chat_meta", { thread: threadId, unread });
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Update failed");
    }
  };

  const handleCopy = async (threadId: string, format: "markdown" | "compact" | "id") => {
    try {
      const res = (await wb("chat_export", { thread: threadId, format })) as { text?: string; content?: string } | null;
      const text = res?.text || res?.content || threadId;
      await navigator.clipboard?.writeText(text);
      showToast(`Copied (${format}) to clipboard`);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Copy failed");
    }
  };

  const handleFork = async (threadId: string, mode: "full" | "compact") => {
    try {
      const res = (await wb("chat_branch", { thread: threadId, mode })) as { thread?: string } | null;
      if (res?.thread) {
        setActiveProjectId(null);
        setActiveThread(res.thread);
      }
      showToast(`Forked chat (${mode})`);
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Fork failed");
    }
  };

  const handleArchive = async (threadId: string, archived: boolean) => {
    try {
      await wb("chat_meta", { thread: threadId, archived });
      showToast(archived ? "Chat archived" : "Chat restored");
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Archive failed");
    }
  };

  const handleDelete = async (threadId: string) => {
    try {
      await wb("chat_clear", { thread: threadId });
      if (activeThread === threadId) setActiveThread("general");
      if (splitThread?.threadId === threadId) setSplitThread(null);
      showToast("Chat deleted");
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Delete failed");
    }
  };

  const handleAddProject = async () => {
    const path = newFolderPath.trim();
    if (!path) return;
    try {
      await wb("register", { path, ...(newFolderName.trim() ? { name: newFolderName.trim() } : {}) });
      setAddFolderOpen(false);
      setNewFolderPath("");
      setNewFolderName("");
      showToast("Project folder registered");
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to register project");
    }
  };

  const handleRemoveProject = (proj: ProjectItem) => {
    setProjectMenu(null);
    setDeleteProjectTarget(proj);
  };

  const confirmRemoveProject = async (proj: ProjectItem) => {
    setDeleteProjectTarget(null);
    try {
      await wb("unregister", { id: proj.id });
      if (activeProjectId === proj.id) {
        setActiveProjectId(null);
        setActiveTeamId("main");
        setActiveThread("general");
        setGeneralFilter("all");
      }
      setOpenFolders((prev) => {
        if (!(proj.id in prev)) return prev;
        const next = { ...prev };
        delete next[proj.id];
        return next;
      });
      showToast(`Removed ${proj.name} from Motchi Hub`);
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to remove project");
    }
  };

  const handleNewChat = async () => {
    const id = `chat-${Date.now().toString(36)}`;
    navigateTo({ projectId: null, teamId: "main", thread: id, generalFilter: "all" });
    try {
      await wb("chat_meta", { thread: id, title: "New chat" });
      await loadSnapshot();
    } catch {
      // Local optimistic thread ready
    }
    showToast("New chat started with Motchi");
    inputRef.current?.focus();
  };

  const handleSaveTeam = async () => {
    if (!teamModal) return;
    const name = teamModal.id === "main" ? "Main Group" : teamModal.name.trim();
    if (!name) return;
    try {
      const op = teamModal.mode === "edit" ? "update" : "create";
      const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || `team-${Date.now().toString(36)}`;
      const teamId = teamModal.id || slug;
      const cleanedRoles = teamModal.roles
        .map((r) => ({
          role: (r.role === "Custom" ? r.customRole || "" : r.role).trim(),
          agent: r.agent.trim(),
        }))
        .filter((r) => r.role && r.agent);
      await wb("project_groups", {
        op,
        project: teamModal.projectId,
        id: teamId,
        name,
        leader: teamModal.leader.trim(),
        roles: cleanedRoles,
        role: teamModal.note.trim(),
      });
      setTeamModal(null);
      navigateTo({ projectId: teamModal.projectId, teamId, thread: `project:${teamModal.projectId}:${teamId}`, generalFilter: "all" });
      showToast(op === "update" ? `Updated team "${name}"` : `Added team "${name}"`);
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to save team");
    }
  };

  const handleDeleteTeam = async (projectId: string, teamId: string, teamName: string) => {
    try {
      await wb("project_groups", { op: "delete", project: projectId, id: teamId });
      setTeamModal(null);
      if (activeProjectId === projectId && activeTeamId === teamId) {
        navigateTo({ projectId, teamId: "main", thread: `project:${projectId}:main`, generalFilter: "all" });
      }
      showToast(`Removed team "${teamName}"`);
      await loadSnapshot();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Failed to remove team");
    }
  };

  const startDrag = (which: "left" | "right", startX: number) => {
    const initW = which === "left" ? sidebarW : railW;
    const onMove = (e: MouseEvent) => {
      const dx = e.clientX - startX;
      if (which === "left") {
        setSidebarW(Math.max(210, Math.min(380, initW + dx)));
      } else {
        setRailW(Math.max(260, Math.min(540, initW - dx)));
      }
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const openPlusMenu = async () => {
    const next = !plusMenuOpen;
    setPlusMenuOpen(next);
    if (next && skillsList.length === 0) {
      try {
        const res = (await wb("list_downloaded_skills")) as { skills?: { name?: string }[] } | null;
        setSkillsList((res?.skills || []).map((s) => s.name || "").filter(Boolean).slice(0, 8));
      } catch {
        // Optional skill list
      }
    }
  };

  // Compact Mac menu-bar bubble view
  if (compactBubble) {
    return (
      <div className="mh3-root" style={{ flexDirection: "column", padding: 14, gap: 10 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <img src={MOTCHI_HUB_ICON} alt="Motchi Hub" className="mh3-brand-logo" />
          <strong>Motchi Hub</strong>
          <span style={{ marginLeft: "auto", fontSize: 11.5, color: "var(--text-3)" }}>
            {loading ? "Syncing…" : `${projects.length} projects`}
          </span>
        </div>
        {error && <Footnote>{error}</Footnote>}
        <div style={{ flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: 8 }}>
          {activeTurns.slice(-4).map((t) => (
            <div key={t.id} style={{ fontSize: 12.5, padding: 8, borderRadius: 8, background: "var(--surface)" }}>
              <div style={{ color: "var(--text-2)", marginBottom: 4 }}>{t.question}</div>
              <SpeakingText text={t.answer || "…"} animate={false} />
            </div>
          ))}
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (isComposingEvent(e)) return;
              if (e.key === "Enter") void handleSend();
            }}
            placeholder="Ask Motchi…"
            style={{
              flex: 1,
              background: "var(--surface)",
              border: "1px solid var(--border-strong)",
              borderRadius: 8,
              padding: "6px 10px",
              outline: "none",
            }}
          />
          <button type="button" className="mh3-send-btn" onClick={() => void handleSend()} disabled={sending}>
            ↑
          </button>
        </div>
      </div>
    );
  }

  const pendingQuestions = snap?.questions || [];
  const connectedAgents = Object.entries(snap?.agentRoutes || {});

  const renderFeed = (turns: ChatTurn[], threadLabel: string, isPrimary: boolean) => {
    const showPending = isPrimary && shouldRenderPendingTurn(turns, pendingTurn, effectiveThread);
    const liveRunList = isPrimary ? Object.values(liveRuns) : [];
    const showLiveRuns = isPrimary && liveRunList.length > 0 && (showPending || sending || !pendingTurn);

    return (
    <div ref={isPrimary ? feedRef : undefined} className="mh3-feed">
      <div className="mh3-feed-inner">
        {turns.length === 0 && !showPending && !showLiveRuns && !streamingText && (
          <div
            style={{
              margin: "64px auto 0",
              textAlign: "center",
              maxWidth: 420,
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: 10,
            }}
          >
            <SimpleBotIcon
              agent={activeProjectId ? activeProjectLeaderIcon : generalFilter !== "all" ? generalFilter : "motchi"}
              size={34}
              framed
              state="idle"
            />
            <div style={{ fontSize: 16, fontWeight: 600 }}>{threadLabel}</div>
            <div style={{ fontSize: 12.5, color: "var(--text-2)", lineHeight: 1.5 }}>
              {activeProjectId ? (
                <>
                  <div>
                    Leader: <strong style={{ color: "var(--text)" }}>{activeProjectLeaderSpec}</strong>
                    {activeProjectTeam?.roles && activeProjectTeam.roles.length > 0 && (
                      <>
                        {" · "}
                        {activeProjectTeam.roles.map((r) => `${r.role}: ${r.agent}`).join(" · ")}
                      </>
                    )}
                  </div>
                  <div style={{ marginTop: 4, opacity: 0.78 }}>
                    Messages go to the Team Leader, or @mention a role or agent in parallel.
                  </div>
                </>
              ) : generalFilter !== "all" ? (
                `Dedicated chat with ${GENERAL_AGENTS.find((a) => a.id === generalFilter)?.label || generalFilter}. Messages go directly to ${GENERAL_AGENTS.find((a) => a.id === generalFilter)?.label || generalFilter}.`
              ) : (
                "New chats go directly to Motchi unless you @mention another agent."
              )}
            </div>
          </div>
        )}

        {turns.map((turn, turnIdx) => {
          const isLatestUserTurn = isPrimary && !showPending && turnIdx === turns.length - 1;
          const threadAgent = effectiveThread.startsWith("agent-chat:")
            ? effectiveThread.slice("agent-chat:".length)
            : null;
          const agentKey = turn.agent || threadAgent || (activeProjectId ? activeProjectLeaderIcon : "motchi");
          const persistedRuns =
            Array.isArray(turn.agentRuns) && turn.agentRuns.length > 0
              ? runsFromSnapshot(turn.agentRuns)
              : [];
          const isFresh = freshTurnIdsRef.current.has(turn.id);
          const fallbackRun =
            persistedRuns.length === 0 && (turn.answer || turn.status === "thinking")
              ? makeSimpleRunState(
                  turn.id,
                  agentKey,
                  turn.status === "thinking"
                    ? "planning"
                    : turn.status === "cancelled"
                      ? "stopped"
                      : "done",
                  {
                    statusText: turn.status === "thinking" ? "Thinking" : undefined,
                    answer: turn.answer || "",
                    isLive: isFresh || turn.status === "thinking",
                  },
                )
              : null;

          return (
            <div
              key={turn.id}
              ref={isLatestUserTurn ? latestUserMsgRef : undefined}
              className={isPrimary && pinnedSentThread === effectiveThread && !showPending && isLatestUserTurn ? "mh3-turn-pinned" : undefined}
              style={{ display: "flex", flexDirection: "column", gap: 12, scrollMarginTop: 18 }}
            >
              {turn.question && (
                <div className="mh3-msg-user">
                  <div className="mh3-msg-meta">
                    <span>You</span>
                  </div>
                  <div className="mh3-msg-user-bubble">{renderRichText(turn.question)}</div>
                </div>
              )}
              {persistedRuns.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {persistedRuns.map((run, idx) => (
                    <div key={run.runId} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                      {idx > 0 && <div className="prun-group-divider" />}
                      <ParallelRunCard run={run} />
                    </div>
                  ))}
                </div>
              )}
              {fallbackRun && <ParallelRunCard run={fallbackRun} />}
            </div>
          );
        })}

        {(showPending || showLiveRuns) && (
          <div
            ref={showPending ? latestUserMsgRef : undefined}
            className={isPrimary && pinnedSentThread === effectiveThread && showPending ? "mh3-turn-pinned" : undefined}
            style={{ display: "flex", flexDirection: "column", gap: 12, scrollMarginTop: 18 }}
          >
            {showPending && pendingTurn && (
              <div className="mh3-msg-user">
                <div className="mh3-msg-meta">
                  <span>You</span>
                  <span>sending…</span>
                </div>
                <div className="mh3-msg-user-bubble">{renderRichText(pendingTurn.question)}</div>
              </div>
            )}
            {showLiveRuns ? (
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {liveRunList.map((run, idx) => (
                  <div key={run.runId} style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    {idx > 0 && <div className="prun-group-divider" />}
                    <ParallelRunCard run={run} onStop={handleStopRun} />
                  </div>
                ))}
              </div>
            ) : (
              showPending && (
                <ParallelRunCard
                  run={makeSimpleRunState(
                    pendingTurn?.requestId || "live-pending",
                    activeProjectId ? activeProjectLeaderIcon : "motchi",
                    "planning",
                    { statusText: "Checking context", isLive: true },
                  )}
                  onStop={handleStopRun}
                />
              )
            )}
          </div>
        )}

        {isPrimary &&
          pendingQuestions.map((q) => (
            <div key={q.id} className="mh3-gate-card">
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <SimpleBotIcon agent={q.source || "codex"} size={18} framed state="waiting" />
                <strong>{q.source || "Agent"} needs approval</strong>
              </div>
              <div style={{ fontSize: 13 }}>{q.question || q.title}</div>
              <div className="mh3-gate-actions">
                {(q.options?.length ? q.options : ["Approve", "Reject"]).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    className={opt.toLowerCase().includes("approve") ? "mh3-btn-primary" : "mh3-btn-secondary"}
                    onClick={async () => {
                      try {
                        await wb("reply", { id: q.id, text: opt });
                        showToast(`Sent "${opt}" to ${q.source || "agent"}`);
                        await loadSnapshot();
                      } catch (err) {
                        const msg = err instanceof Error ? err.message : "Failed to answer";
                        setSendError(msg);
                        showToast(msg);
                      }
                    }}
                  >
                    {opt}
                  </button>
                ))}
              </div>
            </div>
          ))}

        {isPrimary && <div ref={feedEndRef} />}
      </div>
    </div>
    );
  };

  const splitView = splitThread ? snap?.chatViews?.[splitThread.threadId] : null;
  const splitPaneEl = splitThread ? (
    <div className="mh3-pane">
      <div className="mh3-split-header">
        <span>Split · {splitView?.meta?.title || splitView?.title || splitThread.threadId}</span>
        <button type="button" onClick={() => setSplitThread(null)} style={{ color: "var(--text-2)" }}>
          ✕ Close split
        </button>
      </div>
      {renderFeed(splitView?.turns || [], splitView?.meta?.title || splitThread.threadId, false)}
    </div>
  ) : null;

  const titleParent = activeProject
    ? activeProject.name
    : "Motchi";
  const titleCurrent = activeProject
    ? activeTeamId === "main"
      ? "Main Group"
      : projectTeams.find((t) => t.id === activeTeamId)?.name || activeTeamId
    : isGeneralOrAgent
      ? generalFilter === "all"
        ? "General chat"
        : `${GENERAL_AGENTS.find((a) => a.id === generalFilter)?.label || generalFilter} chat`
      : activeView?.meta?.title || "New chat";

  return (
    <div className="mh3-root">
      {/* Antigravity-style unified full-width macOS titlebar */}
      <header className="mh3-winbar" data-tauri-drag-region>
        <div className="mh3-winbar-left">
          <button
            type="button"
            className="mh3-icon-btn"
            title={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
            onClick={() => setSidebarOpen((v) => !v)}
          >
            ◧
          </button>
          <button
            type="button"
            className="mh3-icon-btn"
            title="Back"
            disabled={navIdx <= 0}
            onClick={goBack}
          >
            ←
          </button>
          <button
            type="button"
            className="mh3-icon-btn"
            title="Forward"
            disabled={navIdx >= navHistory.length - 1}
            onClick={goForward}
          >
            →
          </button>
          <button
            type="button"
            className="mh3-icon-btn"
            title="Quick Jump (⌘K)"
            onClick={() => setQuickJumpOpen(true)}
          >
            ⌕
          </button>
        </div>

        <div className="mh3-winbar-title" data-tauri-drag-region>
          <span className="mh3-winbar-parent">{titleParent}</span>
          <span className="mh3-winbar-sep">/</span>
          <span className="mh3-winbar-active">{titleCurrent}</span>
        </div>

        <div className="mh3-winbar-right">
          <div style={{ position: "relative" }}>
            <button
              type="button"
              className="mh3-pill-btn"
              onClick={() => setCompactPopoverOpen((v) => !v)}
              title="Context window usage"
            >
              <ContextRing pct={activePct} size={20} />
            </button>
            {compactPopoverOpen && (
              <div
                role="dialog"
                style={{
                  position: "absolute",
                  right: 0,
                  top: "calc(100% + 6px)",
                  width: 240,
                  padding: 12,
                  borderRadius: 11,
                  background: "var(--menu-bg)",
                  backdropFilter: "blur(20px)",
                  border: "1px solid var(--border-strong)",
                  boxShadow: "0 16px 40px rgba(0,0,0,0.55)",
                  zIndex: 70,
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                  fontSize: 12,
                }}
              >
                <strong>Context window · {activePct}%</strong>
                <div style={{ color: "var(--text-2)" }}>
                  Bottleneck estimate across active turns in this thread.
                </div>
                <button
                  type="button"
                  className="mh3-btn-primary"
                  onClick={async () => {
                    setCompactPopoverOpen(false);
                    try {
                      await wb("chat_compact", { thread: effectiveThread });
                      showToast("Compacted thread history");
                      await loadSnapshot();
                    } catch (err) {
                      showToast(err instanceof Error ? err.message : "Compaction failed");
                    }
                  }}
                >
                  Run /compact now
                </button>
              </div>
            )}
          </div>

          <button
            type="button"
            className="mh3-pill-btn"
            onClick={() => setDecisionsOpen((v) => !v)}
          >
            <span>Decisions</span>
          </button>

          <button
            type="button"
            className="mh3-icon-btn"
            title={railOpen ? "Close right rail" : "Open Map / Graph / Agents"}
            onClick={() => setRailOpen((v) => !v)}
          >
            ◨
          </button>
        </div>
      </header>

      <div className="mh3-workspace">
      {/* Left Collapsible & Resizable Sidebar */}
      <aside className={`mh3-sidebar${sidebarOpen ? "" : " is-collapsed"}`} style={{ width: sidebarOpen ? sidebarW : 0 }}>
        <div className="mh3-sidebar-actions">
          <button type="button" className="mh3-new-chat-btn" onClick={() => void handleNewChat()}>
            <span>+</span>
            <span>New chat</span>
          </button>
          <button type="button" className="mh3-kbd-btn" title="Quick Jump (⌘K)" onClick={() => setQuickJumpOpen(true)}>
            <span>⌘K</span>
          </button>
        </div>

        <div className="mh3-sidebar-scroll">
          {/* General Chat */}
          <div>
            <div
              className={`mh3-row${isGeneralOrAgent ? " is-active" : ""}`}
              onClick={() =>
                navigateTo({ projectId: null, teamId: "main", thread: "general", generalFilter: "all" })
              }
            >
              <SimpleBotIcon agent="motchi" size={16} />
              <span className="mh3-row-title">General chat</span>
              {isGeneralRunning && <span className="mh3-running-dot" title="Running in background" />}
              <span className="mh3-ring-slot">
                <span className="mh3-ring-wrap">
                  <ContextRing pct={estimateContextPct(snap?.chatViews?.general?.turns)} />
                </span>
              </span>
            </div>
          </div>

          {/* Project Folders (animated open/closed SVG + pending approvals dropdown) */}
          <div>
            <div className="mh3-section-head">
              <span>Project folders</span>
              <button type="button" className="mh3-add-btn" onClick={() => setAddFolderOpen(true)}>
                + Add
              </button>
            </div>
            {projects.length === 0 && (
              <div style={{ padding: "4px 8px", fontSize: 12, color: "var(--text-3)" }}>No projects yet</div>
            )}
            {projects.map((proj) => {
              const isOpen = Boolean(openFolders[proj.id]);
              const isActive = activeProjectId === proj.id;
              const projPending = pendingQuestions.filter(
                (q) => q.project_id === proj.id || q.project === proj.id || q.title === proj.name,
              );
              return (
                <div key={proj.id}>
                  <div
                    className={`mh3-row${isActive ? " is-active" : ""}`}
                    onClick={() => {
                      navigateTo({ projectId: proj.id, teamId: "main", thread: `project:${proj.id}:main`, generalFilter: "all" });
                      setOpenFolders((prev) => ({ ...prev, [proj.id]: !prev[proj.id] }));
                    }}
                    onContextMenu={(e) => {
                      e.preventDefault();
                      setProjectMenu({ proj, x: e.clientX, y: e.clientY });
                    }}
                  >
                    <svg className={`mh3-folder-chev${isOpen ? " is-open" : ""}`} viewBox="0 0 12 12" fill="none">
                      <path d="M4 2.5 8 6 4 9.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                    </svg>
                    <AnimatedFolderIcon open={isOpen} />
                    <span className="mh3-row-title">{proj.name}</span>
                    {isProjectRunning(proj.id) && <span className="mh3-running-dot" title="Running in background" />}
                    {projPending.length > 0 && <span className="mh3-approval-badge">{projPending.length}</span>}
                    <button
                      type="button"
                      className="mh3-more-btn"
                      title="Folder options"
                      aria-label={`Folder options for ${proj.name}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        const r = e.currentTarget.getBoundingClientRect();
                        setProjectMenu({ proj, x: r.left, y: r.bottom + 4 });
                      }}
                    >
                      ⋯
                    </button>
                  </div>
                  {isOpen && (
                    <div className="mh3-folder-body">
                      {projPending.length === 0 ? (
                        <div style={{ fontSize: 11.5, color: "var(--text-3)", padding: "3px 6px" }}>
                          No pending approvals
                        </div>
                      ) : (
                        projPending.map((q) => (
                          <button
                            key={q.id}
                            type="button"
                            className="mh3-approval-item"
                            onClick={() => {
                              setActiveProjectId(proj.id);
                              setActiveTeamId("main");
                            }}
                          >
                            <SimpleBotIcon agent={q.source || "codex"} size={14} state="waiting" />
                            <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                              {q.source || "Agent"}: {q.question || "Pending approval"}
                            </span>
                          </button>
                        ))
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Recent Chats (% ring morphs to ⋯ on hover + right click menu) */}
          <div>
            <div className="mh3-section-head">
              <span>Recent chats</span>
              <span style={{ fontSize: 10, fontWeight: 400 }}>Right-click</span>
            </div>
            {chatList.length === 0 && (
              <div style={{ padding: "4px 8px", fontSize: 12, color: "var(--text-3)" }}>
                Start a chat to see history
              </div>
            )}
            {chatList.map((chat) => {
              const isActive = !activeProjectId && activeThread === chat.thread;
              const isMenuOpen = menuTarget?.threadId === chat.thread;
              return (
                <div
                  key={chat.thread}
                  className={`mh3-row${isActive ? " is-active" : ""}${isMenuOpen ? " menu-open" : ""}`}
                  onClick={() => {
                    if (renamingId === chat.thread) return;
                    navigateTo({ projectId: null, teamId: "main", thread: chat.thread, generalFilter: "all" });
                    if (chat.unread) void handleToggleUnread(chat.thread, false);
                  }}
                  onContextMenu={(e) => {
                    e.preventDefault();
                    setMenuTarget({
                      threadId: chat.thread,
                      title: chat.title,
                      pinned: chat.pinned,
                      unread: chat.unread,
                      archived: chat.archived,
                      x: e.clientX,
                      y: e.clientY,
                    });
                  }}
                >
                  {chat.pinned && <span className="mh3-pin-mark">★</span>}
                  {renamingId === chat.thread ? (
                    <input
                      autoFocus
                      className="mh3-row-rename"
                      value={renameVal}
                      onChange={(e) => setRenameVal(e.target.value)}
                      onBlur={() => void commitRename(chat.thread)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") void commitRename(chat.thread);
                        if (e.key === "Escape") setRenamingId(null);
                      }}
                      onClick={(e) => e.stopPropagation()}
                    />
                  ) : (
                    <span className="mh3-row-title">{chat.title}</span>
                  )}
                  {isThreadRunning(chat.thread) && <span className="mh3-running-dot" title="Running in background" />}
                  {chat.unread && <span className="mh3-unread-dot" />}
                  <span className="mh3-ring-slot has-menu">
                    <span className="mh3-ring-wrap">
                      <ContextRing pct={chat.pct} />
                    </span>
                    <button
                      type="button"
                      className="mh3-dots-btn"
                      title="Chat actions"
                      onClick={(e) => {
                        e.stopPropagation();
                        const rect = e.currentTarget.getBoundingClientRect();
                        setMenuTarget({
                          threadId: chat.thread,
                          title: chat.title,
                          pinned: chat.pinned,
                          unread: chat.unread,
                          archived: chat.archived,
                          x: rect.right,
                          y: rect.bottom,
                        });
                      }}
                    >
                      ⋯
                    </button>
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        <div className="mh3-sidebar-foot">
          <button
            type="button"
            className="mh3-settings-btn"
            onClick={() => openSettingsPage?.("general")}
          >
            <span>⚙</span>
            <span>Settings</span>
          </button>
          <button
            type="button"
            className="mh3-icon-btn"
            title="Refresh snapshot"
            onClick={() => void loadSnapshot()}
          >
            ↻
          </button>
        </div>
      </aside>

      {sidebarOpen && (
        <div
          className="mh3-resizer"
          onMouseDown={(e) => startDrag("left", e.clientX)}
          title="Drag to resize sidebar"
        />
      )}

      {/* Main Column */}
      <main className="mh3-main">
        {/* General Chat / Dedicated Agent Thread Pills (top of chat pane) */}
        {isGeneralOrAgent && (
          <div className="mh3-general-pills">
            {GENERAL_AGENTS.map((ag) => {
              const isSelected = generalFilter === ag.id;
              return (
                <button
                  key={ag.id}
                  type="button"
                  className={`mh3-agent-pill${isSelected ? " is-active" : ""}`}
                  style={
                    isSelected
                      ? {
                          borderColor: `${ag.color}88`,
                          background: `${ag.color}22`,
                          color: ag.color,
                        }
                      : undefined
                  }
                  onClick={() =>
                    navigateTo({
                      projectId: null,
                      teamId: "main",
                      thread: ag.id === "all" ? "general" : `agent-chat:${ag.id}`,
                      generalFilter: ag.id,
                    })
                  }
                >
                  {ag.agentKey && <SimpleBotIcon agent={ag.agentKey} size={14} />}
                  <span>{ag.label}</span>
                </button>
              );
            })}
          </div>
        )}

        {/* Project Team Tabs (Main Group + editable/deletable teams + "+ Team") */}
        {activeProject && (
          <div className="mh3-team-strip">
            <div
              className={`mh3-team-pill-wrap${activeTeamId === "main" ? " is-active" : ""}`}
              onContextMenu={(e) => {
                e.preventDefault();
                setTeamModal({
                  mode: "edit",
                  projectId: activeProject.id,
                  id: "main",
                  name: "Main Group",
                  leader: resolveTeamLeader(mainGroupRecord, snap),
                  roles: formatTeamRolesForModal(mainGroupRecord),
                  note: mainGroupRecord.role || "",
                });
              }}
            >
              <button
                type="button"
                className="mh3-team-pill"
                onClick={() =>
                  navigateTo({
                    projectId: activeProject.id,
                    teamId: "main",
                    thread: `project:${activeProject.id}:main`,
                    generalFilter: "all",
                  })
                }
              >
                <SimpleBotIcon agent={baseAgentKey(resolveTeamLeader(mainGroupRecord, snap))} size={14} />
                <span>Main Group</span>
              </button>
              <button
                type="button"
                className="mh3-team-edit-btn"
                title="Edit Main Group leader & roles"
                aria-label="Edit Main Group"
                onClick={() =>
                  setTeamModal({
                    mode: "edit",
                    projectId: activeProject.id,
                    id: "main",
                    name: "Main Group",
                    leader: resolveTeamLeader(mainGroupRecord, snap),
                    roles: formatTeamRolesForModal(mainGroupRecord),
                    note: mainGroupRecord.role || "",
                  })
                }
              >
                ⋯
              </button>
            </div>
            {projectTeams.map((team) => (
              <div
                key={team.id}
                className={`mh3-team-pill-wrap${activeTeamId === team.id ? " is-active" : ""}`}
                onContextMenu={(e) => {
                  e.preventDefault();
                  setTeamModal({
                    mode: "edit",
                    projectId: activeProject.id,
                    id: team.id,
                    name: team.name,
                    leader: resolveTeamLeader(team, snap),
                    roles: formatTeamRolesForModal(team),
                    note: team.role || "",
                  });
                }}
              >
                <button
                  type="button"
                  className="mh3-team-pill"
                  onClick={() =>
                    navigateTo({
                      projectId: activeProject.id,
                      teamId: team.id,
                      thread: `project:${activeProject.id}:${team.id}`,
                      generalFilter: "all",
                    })
                  }
                >
                  <SimpleBotIcon agent={baseAgentKey(resolveTeamLeader(team, snap))} size={14} />
                  <span>{team.name}</span>
                </button>
                <button
                  type="button"
                  className="mh3-team-edit-btn"
                  title={`Edit ${team.name}`}
                  aria-label={`Edit team ${team.name}`}
                  onClick={() =>
                    setTeamModal({
                      mode: "edit",
                      projectId: activeProject.id,
                      id: team.id,
                      name: team.name,
                      leader: resolveTeamLeader(team, snap),
                      roles: formatTeamRolesForModal(team),
                      note: team.role || "",
                    })
                  }
                >
                  ⋯
                </button>
              </div>
            ))}
            <button
              type="button"
              className="mh3-team-add-btn"
              onClick={() =>
                setTeamModal({
                  mode: "create",
                  projectId: activeProject.id,
                  name: "",
                  leader: defaultMainLeader(snap),
                  roles: [{ role: "Developer", agent: "codex" }],
                  note: "",
                })
              }
            >
              <span>+</span>
              <span>Team</span>
            </button>
          </div>
        )}

        {decisionsOpen && (
          <div
            style={{
              padding: "10px 20px",
              borderBottom: "1px solid var(--border)",
              background: "rgba(52,211,153,0.06)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              fontSize: 12.5,
            }}
          >
            <span>Final decisions promoted from team rooms appear automatically in Main Group.</span>
            <button type="button" onClick={() => setDecisionsOpen(false)} style={{ color: "var(--text-2)" }}>
              ✕
            </button>
          </div>
        )}

        {error && (
          <div style={{ padding: "8px 18px", background: "rgba(248,113,113,0.12)", color: "#fca5a5", fontSize: 12 }}>
            Backend notice: {error}
          </div>
        )}

        {sendError && (
          <div
            role="alert"
            style={{
              padding: "8px 18px",
              background: "rgba(248,113,113,0.16)",
              borderBottom: "1px solid rgba(248,113,113,0.3)",
              color: "#fecaca",
              fontSize: 12,
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
            }}
          >
            <span>Send failed: {sendError}</span>
            <button
              type="button"
              onClick={() => setSendError("")}
              aria-label="Dismiss send error"
              style={{ color: "#fecaca", flexShrink: 0 }}
            >
              ✕
            </button>
          </div>
        )}

        {/* Chat Panes (with optional Split Left / Right) */}
        <div className="mh3-panes">
          {splitThread?.side === "left" && splitPaneEl}
          <div className="mh3-pane">
            {renderFeed(
              activeTurns,
              activeProject
                ? `${activeProject.name} · ${activeTeamId === "main" ? "Main Group" : activeTeamId}`
                : isGeneralOrAgent
                  ? `General chat${generalFilter === "all" ? " · Motchi" : ` · ${generalFilter}`}`
                  : activeView?.meta?.title || "New chat",
              true,
            )}

            {/* Seamless Composer (NO agent pills above, NO @ / text buttons) */}
            <div className="mh3-composer-wrap">
              <div className="mh3-composer-box">
                {/* Unified @ and / Vibrancy Palette */}
                {paletteState && paletteState.items.length > 0 && (
                  <div className="mh3-palette">
                    {paletteState.kind === "slash"
                      ? paletteState.items.map((item, idx) => (
                          <button
                            key={item.cmd}
                            type="button"
                            className={`mh3-palette-item${idx === paletteIdx ? " is-selected" : ""}`}
                            onMouseEnter={() => setPaletteIdx(idx)}
                            onClick={() => insertPaletteToken(item.cmd)}
                          >
                            <span className="mh3-action-inline">{item.cmd}</span>
                            <span style={{ fontSize: 11.5, color: "var(--text-2)" }}>{item.desc}</span>
                          </button>
                        ))
                      : paletteState.items.map((item, idx) => (
                          <button
                            key={item.id}
                            type="button"
                            className={`mh3-palette-item${idx === paletteIdx ? " is-selected" : ""}`}
                            onMouseEnter={() => setPaletteIdx(idx)}
                            onClick={() => insertPaletteToken(item.id)}
                          >
                            <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                              <SimpleBotIcon agent={item.agent} size={15} />
                              <span>{item.id}</span>
                            </span>
                            <span style={{ fontSize: 11.5, color: "var(--text-2)" }}>{item.desc}</span>
                          </button>
                        ))}
                  </div>
                )}

                {/* Compact + Menu (Skills & Actions) */}
                {plusMenuOpen && (
                  <div className="mh3-palette" style={{ width: 240 }}>
                    <button
                      type="button"
                      className="mh3-palette-item"
                      onClick={() => {
                        setPlusMenuOpen(false);
                        setRailTab("graph");
                        setRailOpen(true);
                      }}
                    >
                      <span>3D Neural Code Graph</span>
                    </button>
                    <button
                      type="button"
                      className="mh3-palette-item"
                      onClick={() => {
                        setPlusMenuOpen(false);
                        setRailTab("map");
                        setRailOpen(true);
                      }}
                    >
                      <span>Multi-Team MRT Map</span>
                    </button>
                    <div className="mh3-ctx-sep" />
                    {skillsList.length > 0 ? (
                      skillsList.map((sk) => (
                        <button
                          key={sk}
                          type="button"
                          className="mh3-palette-item"
                          onClick={() => {
                            setPlusMenuOpen(false);
                            setDraft((prev) => `${prev}${prev ? " " : ""}/${sk} `);
                            inputRef.current?.focus();
                          }}
                        >
                          <span>/{sk}</span>
                        </button>
                      ))
                    ) : (
                      <div style={{ padding: "5px 9px", fontSize: 11.5, color: "var(--text-3)" }}>
                        Type / for commands or @ for agents
                      </div>
                    )}
                  </div>
                )}

                <button
                  type="button"
                  className="mh3-plus-btn"
                  title="Skills & tools"
                  onClick={() => void openPlusMenu()}
                >
                  +
                </button>
                <textarea
                  ref={inputRef}
                  rows={1}
                  className="mh3-input"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (isComposingEvent(e)) return;
                    if (paletteState && paletteState.items.length > 0) {
                      if (e.key === "ArrowDown") {
                        e.preventDefault();
                        setPaletteIdx((i) => (i + 1) % paletteState.items.length);
                        return;
                      }
                      if (e.key === "ArrowUp") {
                        e.preventDefault();
                        setPaletteIdx((i) => (i - 1 + paletteState.items.length) % paletteState.items.length);
                        return;
                      }
                      if (e.key === "Enter" || e.key === "Tab") {
                        e.preventDefault();
                        const chosen = paletteState.items[Math.min(paletteIdx, paletteState.items.length - 1)];
                        const tokenVal = paletteState.kind === "slash"
                          ? (chosen as (typeof SLASH_COMMANDS)[number]).cmd
                          : (chosen as (typeof MENTION_AGENTS)[number]).id;
                        insertPaletteToken(tokenVal);
                        return;
                      }
                      if (e.key === "Escape") {
                        e.preventDefault();
                        setDraft((prev) => prev.replace(/([@/][a-zA-Z0-9_-]*)$/, ""));
                        return;
                      }
                    }
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      void handleSend();
                    }
                  }}
                  placeholder={
                    activeProject
                      ? `Message ${activeProject.name}, type @ to mention or / for actions…`
                      : "Message Motchi, type @ to mention an agent or / for actions…"
                  }
                />
                <button
                  type="button"
                  className="mh3-send-btn"
                  disabled={sending || !draft.trim()}
                  onClick={() => void handleSend()}
                  title="Send"
                >
                  {sending ? "…" : "↑"}
                </button>
              </div>
            </div>
          </div>
          {splitThread?.side === "right" && splitPaneEl}
        </div>

        {/* Floating right-edge handle when rail is collapsed */}
        {!railOpen ? (
          <button
            type="button"
            className="mh3-rail-handle"
            onClick={() => setRailOpen(true)}
            title="Open MRT Map & 3D Code Graph"
          >
            <span>⫶</span>
            <span style={{ fontSize: 10.5 }}>Map</span>
          </button>
        ) : (
          <button
            type="button"
            className="mh3-rail-close-handle"
            onClick={() => setRailOpen(false)}
            title="Close right panel"
            aria-label="Close right panel"
          >
            ›
          </button>
        )}
      </main>

      {/* Right Rail Resizer */}
      {railOpen && (
        <div
          className="mh3-resizer"
          onMouseDown={(e) => startDrag("right", e.clientX)}
          title="Drag to resize right panel"
        />
      )}

      {/* Collapsible Right Rail (Map | Graph | Agents) */}
      <aside
        className={`mh3-rail${railOpen ? "" : " is-collapsed"}`}
        style={{ width: railOpen ? railW : 0 }}
      >
        <div className="mh3-rail-head">
          <div className="mh3-rail-tabs">
            <button
              type="button"
              className={`mh3-rail-tab${railTab === "map" ? " is-active" : ""}`}
              onClick={() => setRailTab("map")}
            >
              Map
            </button>
            <button
              type="button"
              className={`mh3-rail-tab${railTab === "graph" ? " is-active" : ""}`}
              onClick={() => setRailTab("graph")}
            >
              Graph
            </button>
            <button
              type="button"
              className={`mh3-rail-tab${railTab === "agents" ? " is-active" : ""}`}
              onClick={() => setRailTab("agents")}
            >
              Agents ({connectedAgents.length})
            </button>
          </div>
        </div>

        <div className="mh3-rail-body">
          {railTab === "map" && (
            <MrtAgentMap
              request={request}
              projectId={activeProjectId || undefined}
              roomId={effectiveThread}
              onToast={showToast}
            />
          )}
          {railTab === "graph" && (
            <CodeGraph3D
              request={request}
              projectId={activeProjectId || undefined}
              projectName={activeProject?.name}
              agentActivity={Object.values(liveRuns)
                .filter((r) => r.phase !== "done" && r.phase !== "stopped")
                .map((r) => ({ agent: r.agent, status: r.phase }))}
              onMentionFile={(filePath) => {
                const token = `\`${filePath}\``;
                setDraft((prev) => (prev.trim() ? `${prev.trimEnd()} ${token} ` : `${token} `));
                window.setTimeout(() => inputRef.current?.focus(), 0);
              }}
            />
          )}
          {railTab === "agents" && (
            <div style={{ padding: 12, display: "flex", flexDirection: "column", gap: 10 }}>
              {activeProjectId && (
                <AgentChecklistPanel
                  projectId={activeProjectId}
                  projectName={activeProject?.name}
                  tasks={checklistTasks}
                  onSelectFile={() => {
                    setRailTab("graph");
                    setRailOpen(true);
                  }}
                />
              )}
              {connectedAgents.map(([agentId, info]) => {
                const avail = Boolean(info?.available || info?.reachable || info?.status === "reachable" || info?.status === "ready");
                return (
                  <div
                    key={agentId}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      padding: "8px 10px",
                      borderRadius: 10,
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <SimpleBotIcon agent={agentId} size={18} framed state={avail ? "approved" : "idle"} available={avail} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: 13, textTransform: "capitalize" }}>{agentId}</div>
                      <div style={{ fontSize: 11.5, color: "var(--text-3)" }}>
                        {info?.status || (avail ? "Reachable" : "Discovered")}
                        {info?.transport ? ` · ${info.transport}` : ""}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </aside>

      {/* Picture 1 Native Vibrancy Right-Click / ⋯ Menu */}
      <ChatContextMenu
        target={menuTarget}
        onClose={() => setMenuTarget(null)}
        onRename={(id) => {
          const found = chatList.find((c) => c.thread === id);
          setRenamingId(id);
          setRenameVal(found?.title || id);
        }}
        onTogglePin={(id, pinned) => void handleTogglePin(id, pinned)}
        onToggleUnread={(id, unread) => void handleToggleUnread(id, unread)}
        onCopy={(id, fmt) => void handleCopy(id, fmt)}
        onFork={(id, mode) => void handleFork(id, mode)}
        onSplit={(id, side) => {
          setSplitThread({ threadId: id, side });
          showToast(`Opened split pane (${side})`);
        }}
        onArchive={(id, archived) => void handleArchive(id, archived)}
        onDelete={(id) => void handleDelete(id)}
      />

      {projectMenu && (
        <>
          <div
            style={{ position: "fixed", inset: 0, zIndex: 199 }}
            onClick={() => setProjectMenu(null)}
          />
          <div
            className="mh3-ctx-menu"
            style={{ left: Math.min(projectMenu.x, window.innerWidth - 220), top: Math.min(projectMenu.y, window.innerHeight - 90) }}
          >
            <button
              type="button"
              className="mh3-ctx-item"
              style={{ color: "#f87171" }}
              onClick={() => handleRemoveProject(projectMenu.proj)}
            >
              Remove folder from Motchi Hub
            </button>
          </div>
        </>
      )}

      {/* In-app Project Folder Delete Confirmation (WKWebView blocks native confirm dialogs) */}
      {deleteProjectTarget && (
        <div className="mh3-modal-backdrop" onClick={() => setDeleteProjectTarget(null)}>
          <div className="mh3-modal" style={{ width: 400 }} onClick={(e) => e.stopPropagation()}>
            <strong>Remove “{deleteProjectTarget.name}”?</strong>
            <div style={{ fontSize: 12.5, lineHeight: 1.5, color: "var(--text-2)" }}>
              Removes this folder, its teams, and its Hub chat history and decisions from Motchi Hub.
              All files on disk remain completely untouched.
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 4 }}>
              <button
                type="button"
                className="mh3-btn-secondary"
                onClick={() => setDeleteProjectTarget(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="mh3-btn-primary"
                style={{ background: "#dc2626", borderColor: "#dc2626", color: "#fff" }}
                onClick={() => void confirmRemoveProject(deleteProjectTarget)}
              >
                Remove folder
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add Project Folder Modal -> real `register` RPC */}
      {addFolderOpen && (
        <div className="mh3-modal-backdrop" onClick={() => setAddFolderOpen(false)}>
          <div className="mh3-modal" onClick={(e) => e.stopPropagation()}>
            <strong>Add project folder</strong>
            <input
              autoFocus
              value={newFolderPath}
              onChange={(e) => setNewFolderPath(e.target.value)}
              placeholder="/absolute/path/to/project"
            />
            <input
              value={newFolderName}
              onChange={(e) => setNewFolderName(e.target.value)}
              placeholder="Display name (optional)"
              onKeyDown={(e) => {
                if (e.key === "Enter") void handleAddProject();
              }}
            />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
              <button type="button" className="mh3-btn-secondary" onClick={() => setAddFolderOpen(false)}>
                Cancel
              </button>
              <button type="button" className="mh3-btn-primary" onClick={() => void handleAddProject()}>
                Add folder
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ⌘K Quick Jump Modal */}
      {quickJumpOpen && (
        <div className="mh3-modal-backdrop" onClick={() => setQuickJumpOpen(false)}>
          <div className="mh3-modal" onClick={(e) => e.stopPropagation()}>
            <input
              autoFocus
              value={quickQuery}
              onChange={(e) => setQuickQuery(e.target.value)}
              placeholder="Jump to chat, project folder, or action…"
              onKeyDown={(e) => {
                if (e.key === "Escape") setQuickJumpOpen(false);
              }}
            />
            <div style={{ maxHeight: 240, overflowY: "auto", display: "flex", flexDirection: "column", gap: 4 }}>
              {projects
                .filter((p) => p.name.toLowerCase().includes(quickQuery.toLowerCase()))
                .map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className="mh3-palette-item"
                    onClick={() => {
                      setActiveProjectId(p.id);
                      setActiveTeamId("main");
                      setQuickJumpOpen(false);
                      setQuickQuery("");
                    }}
                  >
                    <span>Folder · {p.name}</span>
                  </button>
                ))}
              {chatList
                .filter((c) => c.title.toLowerCase().includes(quickQuery.toLowerCase()))
                .map((c) => (
                  <button
                    key={c.thread}
                    type="button"
                    className="mh3-palette-item"
                    onClick={() => {
                      setActiveProjectId(null);
                      setActiveThread(c.thread);
                      setQuickJumpOpen(false);
                      setQuickQuery("");
                    }}
                  >
                    <span>Chat · {c.title}</span>
                  </button>
                ))}
            </div>
          </div>
        </div>
      )}

      {toast && <div className="mh3-toast">{toast}</div>}
      </div>

      {/* Add / Edit / Delete Project Team Modal (Team Leader + Role -> Agent/Profile rows) */}
      {teamModal && (
        <div className="mh3-modal-backdrop" onClick={() => setTeamModal(null)}>
          <div className="mh3-modal" style={{ width: 480 }} onClick={(e) => e.stopPropagation()}>
            <strong>{teamModal.mode === "edit" ? `Edit team · ${teamModal.name}` : "Add team to project"}</strong>
            <div>
              <label className="mh3-modal-label">Team name</label>
              <input
                autoFocus={teamModal.id !== "main"}
                disabled={teamModal.id === "main"}
                value={teamModal.name}
                onChange={(e) => setTeamModal((m) => (m ? { ...m, name: e.target.value } : null))}
                placeholder="e.g. QA Squad, Frontend, Research"
              />
            </div>
            <div>
              <label className="mh3-modal-label">Team Leader (icon &amp; default responder)</label>
              <div className="mh3-leader-row">
                <SimpleBotIcon agent={baseAgentKey(teamModal.leader)} size={18} framed />
                <select
                  className="mh3-modal-select"
                  value={teamModal.leader}
                  onChange={(e) => setTeamModal((m) => (m ? { ...m, leader: e.target.value } : null))}
                >
                  {Array.from(new Set([teamModal.leader, "motchi", ...availableTeamAgents].filter(Boolean))).map((ag) => (
                    <option key={ag} value={ag}>{ag}</option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
                <label className="mh3-modal-label" style={{ marginBottom: 0 }}>
                  Team roles ({teamModal.roles.length})
                </label>
                <button
                  type="button"
                  className="mh3-add-btn"
                  onClick={() =>
                    setTeamModal((m) =>
                      m
                        ? {
                            ...m,
                            roles: [
                              ...m.roles,
                              { role: TEAM_ROLE_PRESETS[m.roles.length % TEAM_ROLE_PRESETS.length], agent: availableTeamAgents[0] || "codex" },
                            ],
                          }
                        : null,
                    )
                  }
                >
                  + Add role
                </button>
              </div>
              <div className="mh3-role-rows">
                {teamModal.roles.length === 0 && (
                  <div style={{ fontSize: 12, color: "var(--text-3)", padding: "4px 2px" }}>
                    Optional: assign specialist roles so you can tag @reviewer, @developer, etc.
                  </div>
                )}
                {teamModal.roles.map((row, idx) => (
                  <div key={idx} className="mh3-role-row">
                    <select
                      className="mh3-modal-select"
                      value={row.role}
                      onChange={(e) =>
                        setTeamModal((m) =>
                          m
                            ? {
                                ...m,
                                roles: m.roles.map((r, i) => (i === idx ? { ...r, role: e.target.value } : r)),
                              }
                            : null,
                        )
                      }
                    >
                      {TEAM_ROLE_PRESETS.map((preset) => (
                        <option key={preset} value={preset}>{preset}</option>
                      ))}
                      <option value="Custom">Custom…</option>
                    </select>
                    {row.role === "Custom" && (
                      <input
                        style={{ flex: 1, minWidth: 90 }}
                        value={row.customRole || ""}
                        placeholder="Role name"
                        onChange={(e) =>
                          setTeamModal((m) =>
                            m
                              ? {
                                  ...m,
                                  roles: m.roles.map((r, i) => (i === idx ? { ...r, customRole: e.target.value } : r)),
                                }
                              : null,
                          )
                        }
                      />
                    )}
                    <select
                      className="mh3-modal-select"
                      value={row.agent}
                      onChange={(e) =>
                        setTeamModal((m) =>
                          m
                            ? {
                                ...m,
                                roles: m.roles.map((r, i) => (i === idx ? { ...r, agent: e.target.value } : r)),
                              }
                            : null,
                        )
                      }
                    >
                      {Array.from(new Set([row.agent, ...availableTeamAgents].filter(Boolean))).map((ag) => (
                        <option key={ag} value={ag}>{ag}</option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className="mh3-icon-btn"
                      title="Remove role"
                      onClick={() =>
                        setTeamModal((m) =>
                          m ? { ...m, roles: m.roles.filter((_, i) => i !== idx) } : null,
                        )
                      }
                    >
                      ×
                    </button>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <label className="mh3-modal-label">Team note (optional)</label>
              <input
                value={teamModal.note}
                onChange={(e) => setTeamModal((m) => (m ? { ...m, note: e.target.value } : null))}
                placeholder="e.g. Review diffs and run tests before merge"
                onKeyDown={(e) => {
                  if (e.key === "Enter") void handleSaveTeam();
                }}
              />
            </div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <div>
                {teamModal.mode === "edit" && teamModal.id && teamModal.id !== "main" && (
                  <button
                    type="button"
                    className="mh3-btn-secondary"
                    style={{ color: "#f87171", borderColor: "rgba(248,113,113,0.35)" }}
                    onClick={() => void handleDeleteTeam(teamModal.projectId, teamModal.id!, teamModal.name)}
                  >
                    Delete team
                  </button>
                )}
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="mh3-btn-secondary" onClick={() => setTeamModal(null)}>
                  Cancel
                </button>
                <button type="button" className="mh3-btn-primary" onClick={() => void handleSaveTeam()}>
                  {teamModal.mode === "edit" ? "Save changes" : "Create team"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
