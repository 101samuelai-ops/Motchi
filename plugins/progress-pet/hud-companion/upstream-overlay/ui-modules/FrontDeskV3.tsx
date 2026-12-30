// LOCKED-UI: brand-shell, context-ring, chat-context-menu, folder-approvals, general-agent-pills, seamless-composer
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUp,
  ChevronRight,
  Folder,
  FolderOpen,
  FolderPlus,
  GitBranch,
  ListChecks,
  MessageSquare,
  Moon,
  MoreHorizontal,
  Network,
  PanelLeft,
  PanelRight,
  Pin,
  Plus,
  Settings,
  Sun,
  Waypoints,
  X,
} from "lucide-react";
import { useOpenSettingsPage } from "@agent-hud/app/extension";
import { MrtAgentMap, type OrchMapSnapshot } from "../MrtAgentMap";
import { SimpleBotIcon } from "../SimpleBotIcon";
import motchiIcon from "../motchi-hub-icon.png";
import { AgentChecklistPanel, type AgentChecklistTask } from "./AgentChecklistPanel";
import { CodeGraph3D, type AgentSynapseActivity } from "./CodeGraph3D";
import { ParallelRunCard, type ParallelBranch } from "./ParallelRunCard";
import "./hud-agent-artwork.js";
import "./front-desk-v3.css";
import "./mrt-map.css";
import "./ui-modules.css";

interface TurnRow {
  id: string;
  thread: string;
  question: string;
  answer: string;
  status: string;
  created: number;
  result?: { tokens?: number; engine?: string };
}

interface ChatViewRow {
  thread: string;
  title: string;
  pinned?: boolean;
  unread?: boolean;
  archived?: boolean;
  projectId?: string | null;
  updated?: number;
  tokenCount?: number;
  turns: TurnRow[];
}

interface ProjectRow {
  id: string;
  name: string;
  path: string;
  progress?: { percent?: number; completed?: number; total?: number };
}

interface WorktreeRow {
  path: string;
  branch: string;
  head?: string;
  isMain?: boolean;
}

interface OrchestraTeamRow {
  id: string;
  project: string;
  name: string;
  roles?: Record<string, string>;
}

interface SnapshotData {
  projects: ProjectRow[];
  chatViews: Record<string, ChatViewRow>;
  projectThreads?: Record<string, string>;
  orchestraTeams?: OrchestraTeamRow[];
  questions?: Array<{ id: string; project: string; source: string; question: string }>;
  taskProgress?: Array<{
    id: string;
    projectId: string;
    agent: string;
    status: string;
    percent?: number;
    summary?: string;
    fileHint?: string;
  }>;
}

const GENERAL_AGENTS = [
  { id: "motchi", label: "Motchi", color: "#34d399" },
  { id: "claude", label: "Claude", color: "#D97757" },
  { id: "codex", label: "Codex", color: "#10A37F" },
  { id: "hermes", label: "Hermes", color: "#F472B6" },
  { id: "antigravity", label: "Antigravity", color: "#4285F4" },
] as const;

const TEAM_ROLE_KEYS = [
  { key: "planning", label: "Planner" },
  { key: "coding", label: "Developer" },
  { key: "review", label: "Reviewer" },
  { key: "testing", label: "Verifier" },
] as const;

const TEAM_AGENT_CHOICES = ["claude", "codex", "hermes", "antigravity"] as const;

function threadForAgent(agentId: string): string {
  return agentId === "motchi" ? "motchi-general-chat" : `agent-chat:${agentId}`;
}

function agentFromThread(thread: string): string | null {
  if (thread === "motchi-general-chat") return "motchi";
  if (thread.startsWith("agent-chat:")) return thread.slice("agent-chat:".length);
  return null;
}

const SLASH_ACTIONS = [
  { id: "/compact", label: "/compact", desc: "Compress history via BabelTele" },
  { id: "/plan", label: "/plan", desc: "Draft step-by-step plan first" },
  { id: "/grill-me", label: "/grill-me", desc: "Interview to resolve design decisions" },
  { id: "/goal", label: "/goal", desc: "Autonomous end-to-end execution" },
  { id: "/teamwork", label: "/teamwork", desc: "Coordinate parallel specialist agents" },
];

const MENTION_AGENTS = [
  { id: "@codex", label: "@codex", desc: "Codex CLI / Desktop" },
  { id: "@claude", label: "@claude", desc: "Claude Code" },
  { id: "@hermes", label: "@hermes", desc: "Hermes Local" },
  { id: "@antigravity", label: "@antigravity", desc: "Antigravity" },
];

const THEME_STORAGE_KEY = "motchi.hub.theme";

function loadInitialTheme(): "dark" | "light" {
  try {
    const qp = new URLSearchParams(window.location.search).get("theme");
    if (qp === "light" || qp === "dark") return qp;
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // ignore
  }
  return "dark";
}

function SlidingSegmented<T extends string>({
  id,
  options,
  value,
  onChange,
}: {
  id?: string;
  options: ReadonlyArray<{ id: T; label: string; icon?: React.ReactNode; buttonId?: string }>;
  value: T;
  onChange: (next: T) => void;
}) {
  const trackRef = useRef<HTMLDivElement>(null);
  const [thumb, setThumb] = useState<{ x: number; w: number; ready: boolean }>({ x: 0, w: 0, ready: false });

  useLayoutEffect(() => {
    const track = trackRef.current;
    if (!track) return;
    const activeBtn = track.querySelector<HTMLButtonElement>(`[data-seg-id="${value}"]`);
    if (activeBtn) {
      setThumb({ x: activeBtn.offsetLeft, w: activeBtn.offsetWidth, ready: true });
    }
  }, [value, options.length]);

  return (
    <div id={id} ref={trackRef} className="lg-segmented" role="tablist">
      {thumb.ready && (
        <span
          className="lg-segmented-thumb"
          aria-hidden="true"
          style={{ width: thumb.w, transform: `translateX(${thumb.x}px)` }}
        />
      )}
      {options.map(opt => {
        const active = opt.id === value;
        return (
          <button
            key={opt.id}
            id={opt.buttonId}
            data-seg-id={opt.id}
            type="button"
            role="tab"
            aria-selected={active}
            className={`lg-seg-btn gen-pill${active ? " is-active" : ""}`}
            onClick={() => onChange(opt.id)}
          >
            {opt.icon}
            <span>{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}

function RingSvg({ pct, size }: { pct: number; size: number }) {
  const r = (size - 4) / 2;
  const circ = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  const offset = circ * (1 - clamped / 100);
  const stroke =
    clamped >= 80
      ? "var(--motchi-state-failed)"
      : clamped >= 55
        ? "var(--motchi-state-waiting)"
        : "var(--motchi-state-approved)";
  return (
    <span
      className="ctx-ring-wrap"
      style={{ position: "relative", display: "inline-flex", alignItems: "center", justifyContent: "center", width: size, height: size }}
    >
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
      <span
        className="ctx-ring-center"
        style={{ position: "absolute", fontSize: size >= 28 ? 8.5 : 7.5, fontWeight: 700, color: "var(--motchi-text-primary)" }}
      >
        {clamped}%
      </span>
    </span>
  );
}

function parseMentionBranches(turn: TurnRow): ParallelBranch[] {
  const matches = turn.question.match(/@(codex|claude|hermes|antigravity|deepseek|cursor|opencode)/gi) || [];
  const unique = Array.from(new Set(matches.map(m => m.slice(1).toLowerCase())));
  if (unique.length < 2) return [];
  return unique.map((agent, i) => ({
    id: `${turn.id}-br-${i}`,
    agent,
    title: `Parallel task for @${agent}`,
    state: turn.status === "thinking" ? "working" : "done",
    elapsedSec: 1.4 + i * 0.6,
    summary: `Executed in parallel via motchi-core tokio worker pool.`,
  }));
}

export function FrontDeskV3({
  request,
  compactBubble = false,
}: {
  request: (method: string, params?: unknown) => Promise<unknown>;
  compactBubble?: boolean;
}) {
  const openSettingsPage = useOpenSettingsPage();
  const requestRef = useRef(request);
  requestRef.current = request;

  const [theme, setTheme] = useState<"dark" | "light">(loadInitialTheme);
  const [snap, setSnap] = useState<SnapshotData>({ projects: [], chatViews: {} });
  const [activeThread, setActiveThread] = useState<string>("motchi-general-chat");
  const [splitThread, setSplitThread] = useState<string | null>(null);
  const [leftCollapsed, setLeftCollapsed] = useState(compactBubble);
  // Auto-collapse right sidebar on General Chat; auto-open when entering a Project Chat.
  const [rightCollapsed, setRightCollapsed] = useState(true);
  const [leftWidth, setLeftWidth] = useState<number>(268);
  const [rightWidth, setRightWidth] = useState<number>(400);
  const [rightMode, setRightMode] = useState<"map" | "graph" | "checklist">("map");
  const [railWide, setRailWide] = useState(false);
  const [orchSnap, setOrchSnap] = useState<OrchMapSnapshot | null>(null);
  const [worktrees, setWorktrees] = useState<WorktreeRow[]>([]);
  const [selectedWorktree, setSelectedWorktree] = useState<string>("");
  const [highlightFile, setHighlightFile] = useState<string | null>(null);
  const [openFolders, setOpenFolders] = useState<Record<string, boolean>>({});
  const [addingFolder, setAddingFolder] = useState(false);
  const [newFolderName, setNewFolderName] = useState("");
  const [ctxMenu, setCtxMenu] = useState<{ thread: string; x: number; y: number } | null>(null);
  const [renamingThread, setRenamingThread] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState("");
  const [ringPopoverOpen, setRingPopoverOpen] = useState(false);
  const [composerText, setComposerText] = useState("");
  const [sending, setSending] = useState(false);
  const [plusMenuOpen, setPlusMenuOpen] = useState(false);
  const [attachedSkills, setAttachedSkills] = useState<string[]>([]);
  const [paletteQuery, setPaletteQuery] = useState<{ kind: "@" | "/"; q: string } | null>(null);
  const [paletteIndex, setPaletteIndex] = useState(0);
  const [teamModalOpen, setTeamModalOpen] = useState(false);
  const [teamName, setTeamName] = useState("");
  const [teamPurpose, setTeamPurpose] = useState("");
  const [teamKeywords, setTeamKeywords] = useState("");
  const [teamRoles, setTeamRoles] = useState<Record<string, string>>({
    planning: "claude",
    coding: "codex",
    review: "hermes",
    testing: "antigravity",
  });
  const [teamError, setTeamError] = useState<string | null>(null);
  const composerRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore
    }
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const call = (action: string, args: Record<string, unknown> = {}) =>
    requestRef.current("motchi.workbench", { action, arguments: args });

  const refresh = async () => {
    try {
      const next = (await call("snapshot", {})) as SnapshotData;
      if (next && typeof next === "object") {
        setSnap({
          projects: Array.isArray(next.projects) ? next.projects : [],
          chatViews: next.chatViews && typeof next.chatViews === "object" ? next.chatViews : {},
          projectThreads: next.projectThreads || {},
          orchestraTeams: Array.isArray(next.orchestraTeams) ? next.orchestraTeams : [],
          questions: Array.isArray(next.questions) ? next.questions : [],
          taskProgress: Array.isArray(next.taskProgress) ? next.taskProgress : [],
        });
      }
    } catch {
      // Keep last known snapshot
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  const chats = useMemo(() => {
    const entries = Object.values(snap.chatViews || {});
    if (!entries.some(c => c.thread === "motchi-general-chat")) {
      entries.unshift({
        thread: "motchi-general-chat",
        title: "General chat",
        pinned: true,
        turns: [],
      });
    }
    return entries.sort(
      (a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)) || (b.updated || 0) - (a.updated || 0),
    );
  }, [snap.chatViews]);

  const recentChats = useMemo(
    () => chats.filter(c => !c.archived && c.thread !== "motchi-general-chat" && !c.thread.startsWith("agent-chat:")),
    [chats],
  );

  const activeAgentTab = agentFromThread(activeThread);
  const isAgentTopBarView = Boolean(activeAgentTab);

  const activeChat = useMemo<ChatViewRow>(() => {
    if (snap.chatViews[activeThread]) return snap.chatViews[activeThread];
    const ag = agentFromThread(activeThread);
    if (ag) {
      const label = GENERAL_AGENTS.find(a => a.id === ag)?.label || ag;
      return { thread: activeThread, title: ag === "motchi" ? "General chat" : label, turns: [] };
    }
    return { thread: activeThread, title: "New chat", turns: [] };
  }, [snap.chatViews, activeThread]);

  const activeProject = useMemo<ProjectRow | null>(() => {
    const pid = activeChat.projectId;
    if (pid) return snap.projects.find(p => p.id === pid) || null;
    if (activeThread.startsWith("group:")) {
      return snap.projects.find(p => activeThread.includes(p.id)) || null;
    }
    return null;
  }, [activeChat.projectId, activeThread, snap.projects]);

  const isProjectScoped = Boolean(activeProject?.id);
  const scopedRoomId = activeProject
    ? activeThread.startsWith("group:") && activeThread.includes(activeProject.id)
      ? activeThread
      : `group:${activeProject.id}`
    : null;

  // Auto-open right sidebar when entering a Project Chat, auto-collapse on General Chat.
  useEffect(() => {
    if (compactBubble) return;
    setRightCollapsed(!isProjectScoped);
  }, [isProjectScoped, compactBubble]);

  // Fetch strictly project-scoped MRT Map + Git Worktrees whenever activeProject changes.
  useEffect(() => {
    setHighlightFile(null);
    if (!activeProject?.id) {
      setOrchSnap(null);
      setWorktrees([]);
      setSelectedWorktree("");
      return;
    }
    let alive = true;
    void call("orch_map_snapshot", { project_id: activeProject.id, room_id: scopedRoomId || "" })
      .then(res => {
        if (alive) setOrchSnap(res as OrchMapSnapshot);
      })
      .catch(() => {
        if (alive) setOrchSnap(null);
      });

    void call("project_worktrees", { project_id: activeProject.id })
      .then(res => {
        if (!alive) return;
        const payload = res as { worktrees?: WorktreeRow[]; activePath?: string };
        const list = Array.isArray(payload?.worktrees) ? payload.worktrees : [];
        setWorktrees(list);
        setSelectedWorktree(list[0]?.path || payload?.activePath || activeProject.path || "");
      })
      .catch(() => {
        if (alive) {
          setWorktrees([{ path: activeProject.path, branch: "main", isMain: true }]);
          setSelectedWorktree(activeProject.path);
        }
      });

    return () => {
      alive = false;
    };
  }, [activeProject?.id, activeProject?.path, scopedRoomId]);

  const activeWorktreeObj = useMemo(
    () => worktrees.find(w => w.path === selectedWorktree) || worktrees[0] || null,
    [worktrees, selectedWorktree],
  );

  // Merge strictly per-project tasks from taskProgress + orchSnap into unified Agent Checklist & Neural Pulses.
  const projectChecklistTasks = useMemo<AgentChecklistTask[]>(() => {
    if (!activeProject?.id) return [];
    const list: AgentChecklistTask[] = [];
    for (const tp of snap.taskProgress || []) {
      if (tp.projectId !== activeProject.id) continue;
      list.push({
        id: tp.id,
        projectId: tp.projectId,
        agent: tp.agent,
        title: tp.summary || tp.status,
        status: tp.status,
        percent: tp.percent,
        fileHint: tp.fileHint,
      });
    }
    if (orchSnap && orchSnap.project_id === activeProject.id) {
      const dispByTask = new Map(orchSnap.dispatches.map(d => [d.task_id, d]));
      for (const task of orchSnap.tasks) {
        if (list.some(item => item.title === task.title)) continue;
        const d = dispByTask.get(task.task_id);
        list.push({
          id: task.task_id,
          projectId: activeProject.id,
          agent: d?.agent_id || "motchi",
          title: task.title,
          status: task.status,
          percent: task.status === "approved" ? 100 : task.status === "verifying" ? 85 : 40,
          fileHint: task.spec,
        });
      }
    }
    return list;
  }, [activeProject?.id, snap.taskProgress, orchSnap]);

  const neuralAgentActivity = useMemo<AgentSynapseActivity[]>(
    () =>
      projectChecklistTasks.map(t => ({
        agent: t.agent,
        fileHint: t.fileHint,
        status: t.status,
      })),
    [projectChecklistTasks],
  );

  const activeTokens = activeChat.tokenCount ?? Math.max(120, activeChat.turns.length * 240);
  const activeContextPct = Math.min(99, Math.max(2, Math.round((activeTokens / 8000) * 100)));

  const handleComposerChange = (val: string) => {
    setComposerText(val);
    const match = val.match(/(?:^|\s)([@/])([a-z0-9_-]*)$/i);
    if (match) {
      setPaletteQuery({ kind: match[1] as "@" | "/", q: match[2].toLowerCase() });
      setPaletteIndex(0);
    } else {
      setPaletteQuery(null);
      setPaletteIndex(0);
    }
  };

  const insertToken = (token: string) => {
    setComposerText(prev => prev.replace(/(?:^|\s)[@/][a-z0-9_-]*$/i, m => `${m.startsWith(" ") ? " " : ""}${token} `));
    setPaletteQuery(null);
    setPaletteIndex(0);
    requestAnimationFrame(() => composerRef.current?.focus());
  };

  const submitNewTeam = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject?.id) return;
    if (!teamName.trim()) {
      setTeamError("Enter a team name.");
      return;
    }
    if (teamRoles.coding && teamRoles.coding === teamRoles.review) {
      setTeamError("Choose a Reviewer different from the Developer.");
      return;
    }
    setTeamError(null);
    await call("save_orchestra_team", {
      project: activeProject.id,
      name: teamName.trim(),
      purpose: teamPurpose.trim() || `Deliver scoped tasks for ${activeProject.name}.`,
      keywords: teamKeywords.split(",").map(w => w.trim()).filter(Boolean),
      roles: teamRoles,
    });
    setTeamName("");
    setTeamPurpose("");
    setTeamKeywords("");
    setTeamModalOpen(false);
    await refresh();
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = composerText.trim();
    if (!text || sending) return;
    setSending(true);
    setComposerText("");
    setPaletteQuery(null);
    const fullQuestion = attachedSkills.length ? `${text}\n[skills: ${attachedSkills.join(", ")}]` : text;
    const directAgent = activeAgentTab && activeAgentTab !== "motchi" ? activeAgentTab : undefined;
    try {
      await call("enquire", {
        thread: activeThread,
        question: fullQuestion,
        agent: directAgent,
      });
      await refresh();
    } finally {
      setSending(false);
    }
  };

  const createNewChat = () => {
    const id = `chat-${Date.now().toString(36)}`;
    setSnap(prev => ({
      ...prev,
      chatViews: {
        ...prev.chatViews,
        [id]: { thread: id, title: "New chat", turns: [], updated: Date.now() / 1000, tokenCount: 0 },
      },
    }));
    setActiveThread(id);
  };

  const submitAddFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newFolderName.trim();
    if (!name) return;
    await call("register", { name });
    setNewFolderName("");
    setAddingFolder(false);
    await refresh();
  };

  const renderTranscript = (chat: ChatViewRow) => (
    <div className="lg-transcript">
      <div className="lg-transcript-inner">
        {chat.turns.length === 0 ? (
          <div className="lg-empty-state">
            <img src={motchiIcon} alt="Motchi Hub" width={44} height={44} style={{ borderRadius: 12, marginBottom: 12 }} />
            <div className="lg-empty-title">{chat.title || "Motchi Front Desk"}</div>
            <div style={{ fontSize: 13 }}>
              Ask Motchi directly, mention <code>@agent</code> in parallel, or type <code>/</code> for actions.
            </div>
          </div>
        ) : (
          chat.turns.map(turn => {
            const branches = parseMentionBranches(turn);
            const speaker = activeAgentTab && activeAgentTab !== "motchi" ? activeAgentTab : "motchi";
            return (
              <div key={turn.id} className="lg-turn">
                <div className="lg-user-bubble">
                  {turn.question.split(/(\s+)/).map((tok, idx) =>
                    /^\/[a-z-]+$/i.test(tok) ? (
                      <span key={idx} className="action-inline">{tok}</span>
                    ) : /^@[a-z-]+$/i.test(tok) ? (
                      <span key={idx} className="agent-inline">{tok}</span>
                    ) : (
                      <span key={idx}>{tok}</span>
                    ),
                  )}
                </div>
                <div className="lg-assistant-row">
                  <div className="avatar-ring" data-agent-state={turn.status === "thinking" ? "speaking" : "approved"}>
                    <SimpleBotIcon agentId={speaker} size={28} state={turn.status === "thinking" ? "working" : "idle"} />
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="lg-speaker-name">
                      {speaker === "motchi" ? "Motchi" : speaker[0].toUpperCase() + speaker.slice(1)}
                    </div>
                    {branches.length > 0 ? (
                      <ParallelRunCard
                        run={{
                          id: turn.id,
                          phase: turn.status === "thinking" ? "working" : "done",
                          branches,
                          answer: turn.answer,
                          tokens: turn.result?.tokens,
                          sources: branches.length,
                          elapsedSec: 1.8,
                        }}
                      />
                    ) : (
                      <div className="lg-assistant-body">
                        {turn.answer || (turn.status === "thinking" ? "Thinking..." : "")}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  const paletteItems = useMemo(() => {
    if (!paletteQuery) return [];
    const list = paletteQuery.kind === "@" ? MENTION_AGENTS : SLASH_ACTIONS;
    return list.filter(item => item.label.toLowerCase().includes(paletteQuery.q) || item.desc.toLowerCase().includes(paletteQuery.q));
  }, [paletteQuery]);

  const startDrag = (side: "left" | "right", startX: number) => {
    const startW = side === "left" ? leftWidth : rightWidth;
    const onMove = (ev: MouseEvent) => {
      const dx = ev.clientX - startX;
      if (side === "left") setLeftWidth(Math.max(210, Math.min(400, startW + dx)));
      else setRightWidth(Math.max(290, Math.min(620, startW - dx)));
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const generalChatRow = chats.find(c => c.thread === "motchi-general-chat");
  const generalPct = Math.min(99, Math.max(2, Math.round(((generalChatRow?.tokenCount || 412) / 8000) * 100)));

  return (
    <div
      className={`motchi-v3-shell motchi-workbench${compactBubble ? " is-bubble" : ""}`}
      data-theme={theme}
      onClick={() => {
        if (ctxMenu) setCtxMenu(null);
      }}
    >
      {/* LEFT FLOATING LIQUID GLASS SIDEBAR */}
      {!compactBubble && !leftCollapsed && (
        <aside id="leftSidebar" className="lg-island lg-left-sidebar" style={{ width: leftWidth }}>
          <div className="lg-brand-row">
            <div id="motchiDesktopMark" className="lg-brand-mark">
              <img className="motchi-desktop-icon" src={motchiIcon} alt="Motchi Hub" width={26} height={26} />
              <span className="lg-brand-title">Motchi Hub</span>
            </div>
            <button
              type="button"
              id="collapseLeftBtn"
              className="btn-ghost lg-icon-btn"
              title="Collapse sidebar"
              onClick={() => setLeftCollapsed(true)}
            >
              <PanelLeft size={15} />
            </button>
          </div>

          <div className="lg-primary-actions">
            <button id="newChatBtn" type="button" className="lg-new-chat-btn" onClick={createNewChat}>
              <span className="lg-new-chat-left">
                <Plus size={15} />
                <span>New chat</span>
              </span>
              <span className="kbd-chip">⌘N</span>
            </button>

            {/* PINNED GENERAL CHAT */}
            <div
              className={`nav-row-wrap${activeThread === "motchi-general-chat" ? " is-active" : ""}`}
              data-chat-id="general"
            >
              <button
                type="button"
                className="nav-main-btn"
                onClick={() => setActiveThread("motchi-general-chat")}
              >
                <MessageSquare size={15} className="lg-mono-icon" />
                <span className="nav-row-text">General chat</span>
              </button>
              <div
                className="v3-ring-slot"
                data-ring-slot="motchi-general-chat"
                onClick={e => {
                  e.stopPropagation();
                  const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
                  setCtxMenu({ thread: "motchi-general-chat", x: rect.right + 6, y: rect.top });
                }}
              >
                <button type="button" className="v3-ring-btn" title="Chat options" aria-label="General chat options">
                  <span className="v3-ring-graphic">
                    <RingSvg pct={generalPct} size={24} />
                  </span>
                  <span className="v3-ring-dots">
                    <MoreHorizontal size={14} />
                  </span>
                </button>
              </div>
            </div>
          </div>

          <div className="lg-rail-scroll">
            {/* PROJECTS / GROUP CHATS (MONOCHROME FOLDERS + WORKTREE) */}
            <div>
              <div className="lg-section-head">
                <span className="lg-section-label">Projects</span>
                <button
                  id="addFolderBtn"
                  type="button"
                  className="btn-ghost"
                  style={{ height: 24, padding: "0 7px", fontSize: 11.5 }}
                  onClick={() => setAddingFolder(v => !v)}
                >
                  <FolderPlus size={13} /> Add
                </button>
              </div>

              {addingFolder && (
                <form id="addFolderForm" onSubmit={e => void submitAddFolder(e)} style={{ display: "flex", gap: 6, marginBottom: 8 }}>
                  <input
                    id="addFolderInput"
                    value={newFolderName}
                    onChange={e => setNewFolderName(e.target.value)}
                    placeholder="Project name..."
                    style={{
                      flex: 1,
                      height: 30,
                      padding: "0 10px",
                      borderRadius: 9,
                      border: "1px solid var(--motchi-border-default)",
                      background: "var(--motchi-bg-elevated)",
                      fontSize: 12.5,
                      outline: "none",
                    }}
                  />
                  <button type="submit" className="btn-ghost" style={{ height: 30 }}>Add</button>
                </form>
              )}

              <div id="projectFoldersList" className="lg-list">
                {snap.projects.map(proj => {
                  const isOpen = Boolean(openFolders[proj.id]);
                  const projThread = snap.projectThreads?.[proj.id] || `group:${proj.id}:coding`;
                  const pendingApprovals = (snap.questions || []).filter(q => q.project === proj.id);
                  const isActiveProj = activeProject?.id === proj.id;
                  return (
                    <div key={proj.id}>
                      <div className={`nav-row-wrap${isActiveProj ? " is-active" : ""}`}>
                        <button
                          type="button"
                          className="nav-main-btn"
                          onClick={() => {
                            setOpenFolders(prev => ({ ...prev, [proj.id]: !prev[proj.id] }));
                            setActiveThread(projThread);
                          }}
                        >
                          <span id={`folderIcon-${proj.id}`} className={`lg-mono-icon${isOpen ? " is-open" : ""}`} style={{ display: "inline-flex" }}>
                            {isOpen ? <FolderOpen size={15} /> : <Folder size={15} />}
                          </span>
                          <span className="nav-row-text">{proj.name}</span>
                        </button>
                        {isActiveProj && activeWorktreeObj?.branch && (
                          <span className="lg-wt-pill" title={activeWorktreeObj.path}>
                            {activeWorktreeObj.branch}
                          </span>
                        )}
                        {pendingApprovals.length > 0 && (
                          <span className="lg-approval-badge">{pendingApprovals.length}</span>
                        )}
                      </div>

                      {isOpen && pendingApprovals.length > 0 && (
                        <div className="lg-folder-approvals">
                          {pendingApprovals.map(q => (
                            <div key={q.id} className="lg-approval-item">
                              <strong>{q.source}</strong>: {q.question}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* RECENT CHATS + HOVER CONTEXT RING -> 3-DOTS MENU */}
            <div>
              <div className="lg-section-head">
                <span className="lg-section-label">Recent chats</span>
              </div>
              <div id="recentChatsList" className="lg-list">
                {recentChats.map(chat => {
                  const pct = Math.min(99, Math.max(2, Math.round(((chat.tokenCount || 300) / 8000) * 100)));
                  const isActive = activeThread === chat.thread;
                  return (
                    <div
                      key={chat.thread}
                      className={`nav-row-wrap${isActive ? " is-active" : ""}`}
                      data-chat-id={chat.thread}
                    >
                      {renamingThread === chat.thread ? (
                        <input
                          id={`renameInput-${chat.thread}`}
                          autoFocus
                          value={renameDraft}
                          onChange={e => setRenameDraft(e.target.value)}
                          onKeyDown={e => {
                            if (e.key === "Enter") {
                              void call("chat_meta", { thread: chat.thread, title: renameDraft }).then(refresh);
                              setRenamingThread(null);
                            } else if (e.key === "Escape") {
                              setRenamingThread(null);
                            }
                          }}
                          onBlur={() => setRenamingThread(null)}
                          style={{
                            flex: 1,
                            height: 26,
                            fontSize: 12.5,
                            padding: "0 8px",
                            borderRadius: 7,
                            border: "1px solid var(--motchi-accent)",
                            background: "var(--motchi-bg-canvas)",
                            outline: "none",
                          }}
                        />
                      ) : (
                        <button
                          type="button"
                          className="nav-main-btn"
                          onClick={() => setActiveThread(chat.thread)}
                        >
                          {chat.pinned ? (
                            <Pin size={13} className="lg-mono-icon" />
                          ) : (
                            <MessageSquare size={14} className="lg-mono-icon" />
                          )}
                          <span className="nav-row-text">{chat.title || chat.thread}</span>
                        </button>
                      )}
                      <div
                        className="v3-ring-slot"
                        data-ring-slot={chat.thread}
                        onClick={e => {
                          e.stopPropagation();
                          const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
                          setCtxMenu({ thread: chat.thread, x: rect.right + 6, y: rect.top });
                        }}
                      >
                        <button type="button" className="v3-ring-btn" title="Chat options" aria-label={`Options for ${chat.title || chat.thread}`}>
                          <span className="v3-ring-graphic">
                            <RingSvg pct={pct} size={24} />
                          </span>
                          <span className="v3-ring-dots">
                            <MoreHorizontal size={14} />
                          </span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* BOTTOM-LEFT SETTINGS + THEME TOGGLE */}
          <div className="lg-sidebar-footer">
            <button
              id="settingsBtn"
              type="button"
              className="btn-ghost"
              style={{ flex: 1, justifyContent: "flex-start" }}
              onClick={() => openSettingsPage?.("general")}
            >
              <Settings size={15} />
              <span>Settings</span>
            </button>
            <button
              id="themeToggleBtn"
              type="button"
              className="btn-ghost lg-icon-btn"
              title={`Switch to ${theme === "dark" ? "Light" : "Dark"} Liquid Glass`}
              aria-label="Toggle light and dark theme"
              onClick={() => setTheme(t => (t === "dark" ? "light" : "dark"))}
            >
              {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
            </button>
          </div>

          <div
            className="lg-resize-handle"
            style={{ right: -3 }}
            onMouseDown={e => startDrag("left", e.clientX)}
          />
        </aside>
      )}

      {/* CENTER MAIN STAGE */}
      <main className="lg-stage">
        <header className="lg-topbar">
          <div className="lg-topbar-left">
            {!compactBubble && leftCollapsed && (
              <button
                id="expandLeftBtn"
                type="button"
                className="btn-ghost lg-icon-btn"
                title="Show sidebar"
                onClick={() => setLeftCollapsed(false)}
              >
                <PanelLeft size={15} />
              </button>
            )}
            <span id="activeProjectName" className="lg-topbar-title">
              {activeProject ? `${activeProject.name} — ${activeChat.title}` : activeChat.title}
            </span>
          </div>

          {/* GENERAL / PER-AGENT SEPARATE CHAT PILLS */}
          {isAgentTopBarView && (
            <div id="generalAgentStrip" className="lg-agent-pills-row" role="tablist" aria-label="Agent chats">
              {GENERAL_AGENTS.map(a => {
                const active = activeAgentTab === a.id;
                return (
                  <button
                    key={a.id}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    className={`lg-agent-pill gen-pill${active ? " is-active" : ""}`}
                    style={{ "--pill-brand": a.color } as React.CSSProperties}
                    onClick={() => setActiveThread(threadForAgent(a.id))}
                  >
                    {a.label}
                  </button>
                );
              })}
            </div>
          )}

          {/* PROJECT CHAT WORKTREE CHIP + NEW TEAM ACTION */}
          {isProjectScoped && (
            <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
              {activeWorktreeObj && (
                <div
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 6,
                    padding: "4px 10px",
                    borderRadius: 999,
                    background: "var(--motchi-bg-card)",
                    border: "1px solid var(--motchi-border-subtle)",
                    fontSize: 12,
                    color: "var(--motchi-text-secondary)",
                  }}
                >
                  <GitBranch size={13} />
                  <span style={{ fontFamily: "var(--motchi-font-mono)" }}>{activeWorktreeObj.branch}</span>
                </div>
              )}
              <button
                id="newTeamBtn"
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setTeamError(null);
                  setTeamModalOpen(true);
                }}
                style={{
                  height: 28,
                  padding: "0 10px",
                  borderRadius: 999,
                  border: "1px solid var(--motchi-border-default)",
                  background: "var(--motchi-bg-card)",
                  fontSize: 12,
                }}
              >
                <Plus size={13} />
                <span>New team</span>
              </button>
            </div>
          )}

          <div className="lg-topbar-right">
            <button
              id="ctxRingBtn"
              type="button"
              onClick={() => setRingPopoverOpen(v => !v)}
              style={{ background: "none", border: 0, padding: 0, display: "inline-flex" }}
              title="Context usage & BabelTele compression"
            >
              <RingSvg pct={activeContextPct} size={30} />
            </button>
            {ringPopoverOpen && (
              <div
                id="ctxPopover"
                className="lg-popover"
                style={{ position: "absolute", top: 40, right: 0, width: 248, padding: 12, zIndex: 40, fontSize: 12.5 }}
              >
                <div style={{ fontWeight: 600, marginBottom: 4 }}>Context Window</div>
                <div style={{ color: "var(--motchi-text-secondary)", marginBottom: 10 }}>
                  Used: <strong>{activeTokens}</strong> tokens ({activeContextPct}%) — Rust BabelTele active.
                </div>
                <button
                  type="button"
                  onClick={() => {
                    void call("chat_compact", { thread: activeThread }).then(refresh);
                    setRingPopoverOpen(false);
                  }}
                  style={{
                    width: "100%",
                    height: 32,
                    borderRadius: 9,
                    border: "1px solid var(--motchi-state-approved-border)",
                    background: "var(--motchi-state-approved-soft)",
                    color: "var(--motchi-state-approved)",
                    fontWeight: 600,
                  }}
                >
                  Run /compact now
                </button>
              </div>
            )}
            {!compactBubble && (
              <button
                id="toggleRightBtn"
                type="button"
                className="btn-ghost lg-icon-btn"
                title={rightCollapsed ? "Open inspector" : "Collapse inspector"}
                onClick={() => setRightCollapsed(v => !v)}
              >
                <PanelRight size={15} />
              </button>
            )}
          </div>
        </header>

        {/* TRANSCRIPT (SINGLE OR SPLIT PANE) */}
        {splitThread && snap.chatViews[splitThread] ? (
          <div className="motchi-v3-split-grid">
            <div className="motchi-v3-split-pane">
              <div className="motchi-v3-split-head">
                <strong>{activeChat.title}</strong>
                <span>Primary</span>
              </div>
              {renderTranscript(activeChat)}
            </div>
            <div className="motchi-v3-split-pane">
              <div className="motchi-v3-split-head">
                <strong>{snap.chatViews[splitThread].title}</strong>
                <button type="button" className="btn-ghost lg-icon-btn" onClick={() => setSplitThread(null)}>
                  <X size={13} />
                </button>
              </div>
              {renderTranscript(snap.chatViews[splitThread])}
            </div>
          </div>
        ) : (
          renderTranscript(activeChat)
        )}

        {/* FLOATING 2-ROW LIQUID GLASS COMPOSER */}
        <form id="composerForm" className="lg-composer-wrap" onSubmit={e => void handleSend(e)}>
          {paletteQuery && paletteItems.length > 0 && (
            <div
              className="lg-popover"
              style={{ position: "absolute", bottom: "calc(100% + 4px)", left: 24, width: 310, zIndex: 30 }}
            >
              {paletteItems.map((item, idx) => (
                <button
                  key={item.id}
                  type="button"
                  className={`lg-ctx-item${idx === paletteIndex ? " is-selected" : ""}`}
                  onMouseEnter={() => setPaletteIndex(idx)}
                  onMouseDown={e => {
                    e.preventDefault();
                    insertToken(item.label);
                  }}
                  style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}
                >
                  <strong style={{ color: paletteQuery.kind === "/" ? "var(--motchi-accent)" : "var(--accent-violet)" }}>
                    {item.label}
                  </strong>
                  <span style={{ fontSize: 11.5, color: "var(--motchi-text-muted)" }}>{item.desc}</span>
                </button>
              ))}
            </div>
          )}

          <div className="lg-composer-shell">
            {attachedSkills.length > 0 && (
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {attachedSkills.map(sk => (
                  <span
                    key={sk}
                    style={{
                      fontSize: 11.5,
                      padding: "2px 9px",
                      borderRadius: 999,
                      background: "var(--motchi-accent-soft)",
                      border: "1px solid var(--motchi-accent-border)",
                      color: "var(--motchi-accent)",
                    }}
                  >
                    {sk}{" "}
                    <button
                      type="button"
                      onClick={() => setAttachedSkills(prev => prev.filter(s => s !== sk))}
                      style={{ border: 0, background: "transparent", color: "inherit" }}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}

            <textarea
              ref={composerRef}
              id="composerInput"
              className="lg-composer-input"
              rows={2}
              value={composerText}
              onChange={e => handleComposerChange(e.target.value)}
              onKeyDown={e => {
                if (paletteQuery && paletteItems.length > 0) {
                  if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setPaletteIndex(i => (i + 1) % paletteItems.length);
                    return;
                  }
                  if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setPaletteIndex(i => (i - 1 + paletteItems.length) % paletteItems.length);
                    return;
                  }
                  if (e.key === "Enter" || e.key === "Tab") {
                    e.preventDefault();
                    const picked = paletteItems[paletteIndex] || paletteItems[0];
                    if (picked) insertToken(picked.label);
                    return;
                  }
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setPaletteQuery(null);
                    return;
                  }
                }
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void handleSend();
                }
              }}
              placeholder="Ask Motchi, @mention agents in parallel, or type / for actions..."
            />

            <div className="lg-composer-bar">
              <div className="lg-composer-tools" style={{ position: "relative" }}>
                <button
                  id="plusBtn"
                  type="button"
                  className="btn-ghost lg-icon-btn"
                  title="Attach file or skill"
                  onClick={() => setPlusMenuOpen(v => !v)}
                  style={{ border: "1px solid var(--motchi-border-subtle)", background: "var(--motchi-bg-card)" }}
                >
                  <Plus size={15} />
                </button>
                {plusMenuOpen && (
                  <div className="lg-popover" style={{ position: "absolute", bottom: 38, left: 0, width: 210, zIndex: 30 }}>
                    {["agent-workflow", "desktop-app-testing", "orchestra"].map(sk => (
                      <button
                        key={sk}
                        type="button"
                        className="lg-ctx-item"
                        onClick={() => {
                          setAttachedSkills(prev => (prev.includes(sk) ? prev : [...prev, sk]));
                          setPlusMenuOpen(false);
                        }}
                      >
                        Attach skill: {sk}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <button
                type="submit"
                disabled={sending || !composerText.trim()}
                aria-label="Send message"
                className={`lg-send-btn${composerText.trim() ? " is-ready" : ""}`}
              >
                <ArrowUp size={15} />
              </button>
            </div>
          </div>
        </form>
      </main>

      {/* RIGHT FLOATING LIQUID GLASS SIDEBAR (MRT MAP | NEURAL FIELD | CHECKLIST) */}
      {!compactBubble && !rightCollapsed && (
        <aside
          id="motchi-agents-rail"
          className="lg-island lg-right-sidebar"
          style={{ width: railWide && rightMode === "map" ? 540 : rightWidth }}
        >
          <div
            className="lg-resize-handle"
            style={{ left: -3 }}
            onMouseDown={e => startDrag("right", e.clientX)}
          />

          <div className="lg-right-head">
            <SlidingSegmented
              id="rightModeTabs"
              value={rightMode}
              onChange={next => setRightMode(next)}
              options={[
                { id: "map", label: "MRT Map", icon: <Waypoints size={13} /> },
                { id: "graph", label: "Neural Field", icon: <Network size={13} />, buttonId: "segGraph" },
                { id: "checklist", label: "Checklist", icon: <ListChecks size={13} />, buttonId: "segChecklist" },
              ]}
            />
            <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
              {rightMode === "map" && isProjectScoped && (
                <>
                  <button
                    type="button"
                    className="btn-ghost"
                    style={{ height: 26, fontSize: 11 }}
                    onClick={() => {
                      setTeamError(null);
                      setTeamModalOpen(true);
                    }}
                  >
                    + Team
                  </button>
                  <button
                    id="expandMrtBtn"
                    type="button"
                    className="btn-ghost"
                    style={{ height: 26, fontSize: 11 }}
                    onClick={() => setRailWide(v => !v)}
                  >
                    {railWide ? "Compact" : "Expand"}
                  </button>
                </>
              )}
              <button
                id="closeRightBtn"
                type="button"
                className="btn-ghost lg-icon-btn"
                title="Close inspector"
                onClick={() => setRightCollapsed(true)}
              >
                <ChevronRight size={15} />
              </button>
            </div>
          </div>

          {/* PROJECT + WORKTREE LINK BAR (SCOPES MRT MAP, NEURAL FIELD & CHECKLIST) */}
          {activeProject && (
            <div id="projectWorktreeBar" className="lg-worktree-bar">
              <div style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "var(--motchi-text-secondary)", flexShrink: 0 }}>
                <GitBranch size={13} />
                <span style={{ fontWeight: 600, color: "var(--motchi-text-primary)" }}>{activeProject.name}</span>
              </div>
              <select
                aria-label="Active project worktree"
                className="lg-worktree-select"
                value={selectedWorktree}
                onChange={e => setSelectedWorktree(e.target.value)}
              >
                {(worktrees.length ? worktrees : [{ path: activeProject.path, branch: "main", isMain: true }]).map(wt => (
                  <option key={wt.path} value={wt.path}>
                    {wt.branch} {wt.head ? `(${wt.head})` : ""}
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="lg-right-body">
            {!activeProject ? (
              <div className="neural-brief-card">
                Select a Project from the Left Sidebar to link its Worktree, MRT Map, Neural Network Code Field, and Agent Task Checklist.
              </div>
            ) : rightMode === "map" ? (
              <MrtAgentMap
                projectId={activeProject.id}
                projectName={activeProject.name}
                snapshot={orchSnap && orchSnap.project_id === activeProject.id ? orchSnap : null}
                teams={(snap.orchestraTeams || [])
                  .filter(t => t.project === activeProject.id)
                  .map(t => {
                    const members = Array.from(new Set(Object.values(t.roles || {}).filter(Boolean)));
                    return {
                      id: t.id,
                      name: t.name,
                      leaderAgent: t.roles?.planning || members[0] || "motchi",
                      members: members.length ? members : ["motchi"],
                    };
                  })}
                fallbackAssignments={[]}
                railWide={railWide}
                onResolveGate={async (gate, answer) => {
                  await call("orch_gate_resolve", { gate_id: gate.gate_id, answer });
                }}
                onReconcileDispatch={async station => {
                  if (station.dispatchId) await call("orch_dispatch_reconcile", { dispatch_id: station.dispatchId, outcome: "failed" });
                }}
              />
            ) : rightMode === "graph" ? (
              <CodeGraph3D
                projectId={activeProject.id}
                projectName={activeProject.name}
                worktreePath={selectedWorktree}
                theme={theme}
                agentActivity={neuralAgentActivity}
                highlightFile={highlightFile}
                request={requestRef.current}
              />
            ) : (
              <AgentChecklistPanel
                projectId={activeProject.id}
                projectName={activeProject.name}
                worktreeBranch={activeWorktreeObj?.branch}
                tasks={projectChecklistTasks}
                onSelectFile={filePath => {
                  setHighlightFile(filePath);
                  setRightMode("graph");
                }}
              />
            )}
          </div>
        </aside>
      )}

      {/* NEW ORCHESTRA TEAM MODAL (MATCHES PREVIOUS ORCHESTRA DESIGN) */}
      {teamModalOpen && activeProject && (
        <div className="lg-modal-backdrop" onClick={() => setTeamModalOpen(false)}>
          <form
            id="newTeamModal"
            className="lg-modal-card"
            onClick={e => e.stopPropagation()}
            onSubmit={e => void submitNewTeam(e)}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <strong style={{ fontSize: 15 }}>New Orchestra team — {activeProject.name}</strong>
              <button type="button" className="btn-ghost lg-icon-btn" onClick={() => setTeamModalOpen(false)}>
                <X size={15} />
              </button>
            </div>
            {teamError && (
              <div style={{ fontSize: 12, color: "var(--motchi-state-failed)", padding: "6px 10px", borderRadius: 8, background: "var(--motchi-state-failed-soft)" }}>
                {teamError}
              </div>
            )}
            <label className="lg-field-label">
              Team name
              <input
                id="teamNameInput"
                className="lg-field-input"
                required
                maxLength={100}
                placeholder="e.g. Desktop UI Team"
                value={teamName}
                onChange={e => setTeamName(e.target.value)}
              />
            </label>
            <label className="lg-field-label">
              Team purpose
              <textarea
                id="teamPurposeInput"
                className="lg-field-input"
                rows={2}
                maxLength={1000}
                placeholder="e.g. Implement Motchi desktop UI updates and verify tests."
                value={teamPurpose}
                onChange={e => setTeamPurpose(e.target.value)}
              />
            </label>
            <label className="lg-field-label">
              Task keywords (optional, comma-separated)
              <input
                className="lg-field-input"
                placeholder="ui, orchestra, layout"
                value={teamKeywords}
                onChange={e => setTeamKeywords(e.target.value)}
              />
            </label>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
              {TEAM_ROLE_KEYS.map(role => (
                <label key={role.key} className="lg-field-label">
                  {role.label}
                  <select
                    className="lg-field-input"
                    value={teamRoles[role.key] || ""}
                    onChange={e => setTeamRoles(prev => ({ ...prev, [role.key]: e.target.value }))}
                  >
                    {TEAM_AGENT_CHOICES.map(ag => (
                      <option key={ag} value={ag}>
                        {ag[0].toUpperCase() + ag.slice(1)}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 4 }}>
              <button
                type="button"
                className="btn-ghost"
                onClick={() =>
                  setTeamRoles({ planning: "claude", coding: "codex", review: "hermes", testing: "antigravity" })
                }
              >
                Auto-fill roles
              </button>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn-ghost" onClick={() => setTeamModalOpen(false)}>
                  Cancel
                </button>
                <button
                  type="submit"
                  style={{
                    height: 32,
                    padding: "0 14px",
                    borderRadius: 9,
                    border: 0,
                    background: "var(--motchi-accent)",
                    color: "var(--motchi-text-on-accent)",
                    fontSize: 12.5,
                    fontWeight: 600,
                  }}
                >
                  Save team
                </button>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* LIQUID GLASS CHAT CONTEXT MENU */}
      {ctxMenu && (
        <div
          id="chatCtxMenu"
          className="lg-popover"
          onClick={e => e.stopPropagation()}
          style={{
            position: "fixed",
            left: Math.min(window.innerWidth - 196, ctxMenu.x),
            top: Math.min(window.innerHeight - 280, ctxMenu.y),
            width: 186,
            zIndex: 60,
            display: "flex",
            flexDirection: "column",
            gap: 2,
          }}
        >
          {[
            { act: "rename", label: "Rename" },
            { act: "pin", label: "Pin / Unpin" },
            { act: "unread", label: "Mark Unread" },
            { act: "fork-full", label: "Fork — Full" },
            { act: "fork-compact", label: "Fork — Compact" },
            { act: "split-right", label: "Split — Right Pane" },
            { act: "archive", label: "Archive" },
            { act: "delete", label: "Clear / Delete" },
          ].map(item => (
            <button
              key={item.act}
              type="button"
              className={`lg-ctx-item ctx-item${item.act === "delete" ? " is-danger" : ""}`}
              data-act={item.act}
              onClick={() => {
                const target = ctxMenu.thread;
                setCtxMenu(null);
                if (item.act === "rename") {
                  setRenameDraft(snap.chatViews[target]?.title || "");
                  setRenamingThread(target);
                } else if (item.act === "pin") {
                  void call("chat_meta", { thread: target, pinned: !snap.chatViews[target]?.pinned }).then(refresh);
                } else if (item.act === "unread") {
                  void call("chat_meta", { thread: target, unread: !snap.chatViews[target]?.unread }).then(refresh);
                } else if (item.act === "fork-full" || item.act === "fork-compact") {
                  void call("chat_branch", {
                    thread: target,
                    mode: item.act === "fork-compact" ? "compact" : "full",
                    title: `${snap.chatViews[target]?.title || "Chat"} (Fork)`,
                  }).then(res => {
                    const nextId = (res as { thread?: string })?.thread;
                    void refresh();
                    if (nextId) setActiveThread(nextId);
                  });
                } else if (item.act === "split-right") {
                  setSplitThread(target);
                } else if (item.act === "archive") {
                  void call("chat_archive", { thread: target }).then(refresh);
                } else if (item.act === "delete") {
                  void call("chat_clear", { thread: target }).then(refresh);
                }
              }}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
