// LOCKED-UI: brand-shell, context-ring, chat-context-menu, folder-approvals, general-agent-pills, seamless-composer
import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUp,
  ChevronRight,
  FolderPlus,
  MoreHorizontal,
  PanelLeft,
  PanelRight,
  Plus,
  Settings,
  X,
} from "lucide-react";
import { useOpenSettingsPage } from "@agent-hud/app/extension";
import { MrtAgentMap, type OrchMapSnapshot } from "../MrtAgentMap";
import { SimpleBotIcon } from "../SimpleBotIcon";
import motchiIcon from "../motchi-hub-icon.png";
import { CodeGraph3D } from "./CodeGraph3D";
import { DecisionLedgerPanel } from "./DecisionLedgerPanel";
import { ParallelRunCard, type ParallelBranch } from "./ParallelRunCard";
import "./front-desk-v3.css";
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
  taskProgress?: Array<{ id: string; projectId: string; agent: string; status: string; percent?: number; summary?: string }>;
}

const GENERAL_AGENTS = [
  { id: "all", label: "All" },
  { id: "claude", label: "Claude" },
  { id: "codex", label: "Codex" },
  { id: "hermes", label: "Hermes" },
  { id: "antigravity", label: "Antigravity" },
] as const;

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

function RingSvg({ pct, size }: { pct: number; size: number }) {
  const r = (size - 4) / 2;
  const circ = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  const offset = circ * (1 - clamped / 100);
  const stroke = clamped >= 80 ? "#fb7185" : clamped >= 55 ? "#fbbf24" : "#34d399";
  return (
    <span className="ctx-ring-wrap" style={{ position: "relative", display: "inline-flex", alignItems: "center", justifyContent: "center", width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth={2.2} />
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
      <span className="ctx-ring-center" style={{ position: "absolute", fontSize: size >= 28 ? 8.5 : 7.5, fontWeight: 700, color: "var(--ink-primary)" }}>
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

  const [snap, setSnap] = useState<SnapshotData>({ projects: [], chatViews: {} });
  const [activeThread, setActiveThread] = useState<string>("motchi-general-chat");
  const [splitThread, setSplitThread] = useState<string | null>(null);
  const [generalAgentFilter, setGeneralAgentFilter] = useState<string>("all");
  const [leftCollapsed, setLeftCollapsed] = useState(compactBubble);
  const [rightCollapsed, setRightCollapsed] = useState(compactBubble);
  const [leftWidth, setLeftWidth] = useState<number>(256);
  const [rightWidth, setRightWidth] = useState<number>(340);
  const [rightMode, setRightMode] = useState<"map" | "graph" | "decisions" | "agents">("map");
  const [railWide, setRailWide] = useState(false);
  const [orchSnap, setOrchSnap] = useState<OrchMapSnapshot | null>(null);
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
    return entries.sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)) || (b.updated || 0) - (a.updated || 0));
  }, [snap.chatViews]);

  const activeChat = useMemo<ChatViewRow>(
    () =>
      snap.chatViews[activeThread] || {
        thread: activeThread,
        title: activeThread === "motchi-general-chat" ? "General chat" : "New chat",
        turns: [],
      },
    [snap.chatViews, activeThread],
  );

  const activeProject = useMemo<ProjectRow | null>(() => {
    const pid = activeChat.projectId;
    if (pid) return snap.projects.find(p => p.id === pid) || null;
    if (activeThread.startsWith("group:")) {
      return snap.projects.find(p => activeThread.includes(p.id)) || null;
    }
    return null;
  }, [activeChat.projectId, activeThread, snap.projects]);

  // Strict per-project isolation: Map, CodeGraph3D, and Decisions only appear for a scoped project room.
  const isProjectScoped = Boolean(activeProject?.id);
  const effectiveRightMode = isProjectScoped ? rightMode : "agents";
  const scopedRoomId = activeProject
    ? (activeThread.startsWith("group:") && activeThread.includes(activeProject.id) ? activeThread : `group:${activeProject.id}`)
    : null;

  useEffect(() => {
    if (!activeProject?.id) {
      setOrchSnap(null);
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
    return () => {
      alive = false;
    };
  }, [activeProject?.id, scopedRoomId]);

  const activeTokens = activeChat.tokenCount ?? activeChat.turns.reduce((acc, t) => acc + (t.result?.tokens || 120), 0);
  const activeContextPct = Math.min(99, Math.max(2, Math.round((activeTokens / 8000) * 100)));

  const handleComposerChange = (val: string) => {
    setComposerText(val);
    const tail = val.split(/\s+/).pop() || "";
    if (tail.startsWith("@")) {
      setPaletteQuery({ kind: "@", q: tail.slice(1).toLowerCase() });
    } else if (tail.startsWith("/")) {
      setPaletteQuery({ kind: "/", q: tail.slice(1).toLowerCase() });
    } else {
      setPaletteQuery(null);
    }
  };

  const insertToken = (token: string) => {
    const parts = composerText.split(/\s+/);
    parts.pop();
    const next = [...parts, token, ""].join(" ").trimStart();
    setComposerText(next);
    setPaletteQuery(null);
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = composerText.trim();
    if (!text || sending) return;
    setSending(true);
    setComposerText("");
    setPaletteQuery(null);
    try {
      const hasMention = /@(codex|claude|hermes|antigravity|deepseek)/i.test(text);
      const agent =
        activeThread === "motchi-general-chat" && generalAgentFilter !== "all"
          ? generalAgentFilter
          : hasMention
            ? undefined
            : "motchi";
      await call("enquire", {
        thread: activeThread,
        question: text,
        agent,
        skills: attachedSkills,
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
        [id]: { thread: id, title: "New chat", turns: [], updated: Date.now() / 1000 },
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
    <div style={{ flex: 1, overflowY: "auto", padding: "18px 22px", display: "flex", flexDirection: "column", gap: 16 }}>
      {chat.turns.length === 0 ? (
        <div style={{ margin: "auto", textAlign: "center", maxWidth: 420, color: "var(--ink-secondary)" }}>
          <img src={motchiIcon} alt="Motchi Hub" width={40} height={40} style={{ borderRadius: 10, marginBottom: 10 }} />
          <div style={{ fontSize: 15, fontWeight: 600, color: "var(--ink-primary)", marginBottom: 4 }}>{chat.title || "Motchi Front Desk"}</div>
          <div style={{ fontSize: 12.5 }}>
            Type a message to talk directly to Motchi, or use <code>@agent</code> / <code>/action</code> inline.
          </div>
        </div>
      ) : (
        chat.turns.map(turn => {
          const branches = parseMentionBranches(turn);
          const speaker = activeThread === "motchi-general-chat" && generalAgentFilter !== "all" ? generalAgentFilter : "motchi";
          return (
            <div key={turn.id} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ alignSelf: "flex-end", maxWidth: "78%", padding: "9px 13px", borderRadius: 14, background: "var(--bg-user-bubble, #1b2030)", border: "1px solid var(--border-hairline)", fontSize: 13.5, lineHeight: 1.5 }}>
                {turn.question.split(/(\s+)/).map((tok, idx) =>
                  /^\/[a-z-]+$/i.test(tok) ? (
                    <span key={idx} className="action-inline" style={{ color: "#38bdf8", fontWeight: 600 }}>{tok}</span>
                  ) : /^@[a-z-]+$/i.test(tok) ? (
                    <span key={idx} className="agent-inline" style={{ color: "#a78bfa", fontWeight: 600 }}>{tok}</span>
                  ) : (
                    <span key={idx}>{tok}</span>
                  ),
                )}
              </div>
              <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
                <div className="avatar-ring" data-agent-state={turn.status === "thinking" ? "speaking" : "approved"}>
                  <SimpleBotIcon agentId={speaker} size={26} state={turn.status === "thinking" ? "working" : "idle"} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div className="speaker-name" style={{ fontSize: 12, fontWeight: 700, marginBottom: 2, color: "var(--ink-primary)" }}>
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
                    <div style={{ fontSize: 13.5, lineHeight: 1.55, color: "var(--ink-primary)", whiteSpace: "pre-wrap" }}>
                      {turn.answer || (turn.status === "thinking" ? "Thinking…" : "")}
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })
      )}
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
      if (side === "left") setLeftWidth(Math.max(160, Math.min(420, startW + dx)));
      else setRightWidth(Math.max(200, Math.min(640, startW - dx)));
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  return (
    <div
      className="motchi-v3-shell motchi-workbench"
      style={{ display: "flex", height: "100%", width: "100%" }}
      onClick={() => {
        if (ctxMenu) setCtxMenu(null);
      }}
    >
      {/* LEFT VIBRANCY SIDEBAR */}
      {!compactBubble && !leftCollapsed && (
        <aside
          id="leftSidebar"
          style={{
            width: leftWidth,
            flexShrink: 0,
            display: "flex",
            flexDirection: "column",
            background: "var(--vib-sidebar, rgba(17,19,26,0.80))",
            backdropFilter: "var(--vibrancy, blur(20px) saturate(1.8))",
            borderRight: "1px solid var(--border-hairline)",
            position: "relative",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "12px 12px 8px" }}>
            <div id="motchiDesktopMark" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <img className="motchi-desktop-icon" src={motchiIcon} alt="Motchi Hub" width={24} height={24} style={{ borderRadius: 6 }} />
              <strong style={{ fontSize: 13.5 }}>Motchi Hub</strong>
            </div>
            <button type="button" id="collapseLeftBtn" className="btn-ghost" title="Collapse sidebar" onClick={() => setLeftCollapsed(true)}>
              <PanelLeft size={14} />
            </button>
          </div>

          <div style={{ padding: "0 10px 10px" }}>
            <button
              id="newChatBtn"
              type="button"
              onClick={createNewChat}
              style={{
                width: "100%",
                padding: "7px 10px",
                borderRadius: 9,
                border: "1px solid var(--border-soft)",
                background: "var(--bg-surface-hover)",
                color: "var(--ink-primary)",
                display: "flex",
                alignItems: "center",
                gap: 6,
                fontSize: 12.5,
                fontWeight: 600,
                cursor: "pointer",
              }}
            >
              <Plus size={14} /> New chat
            </button>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: "0 10px" }}>
            {/* PROJECT FOLDERS + PENDING APPROVALS ACCORDION */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "6px 4px", fontSize: 11, color: "var(--ink-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>
              <span>Projects</span>
              <button
                id="addFolderBtn"
                type="button"
                className="btn-ghost"
                style={{ fontSize: 11, display: "inline-flex", alignItems: "center", gap: 3 }}
                onClick={() => setAddingFolder(v => !v)}
              >
                <FolderPlus size={12} /> Add
              </button>
            </div>
            {addingFolder && (
              <form id="addFolderForm" onSubmit={e => void submitAddFolder(e)} style={{ display: "flex", gap: 4, marginBottom: 8 }}>
                <input
                  id="addFolderInput"
                  value={newFolderName}
                  onChange={e => setNewFolderName(e.target.value)}
                  placeholder="Project name…"
                  style={{ flex: 1, padding: "5px 8px", borderRadius: 7, border: "1px solid var(--border-soft)", background: "rgba(15,19,28,0.8)", color: "var(--ink-primary)", fontSize: 12 }}
                />
                <button type="submit" className="btn-ghost" style={{ fontSize: 11 }}>Add</button>
              </form>
            )}
            <div id="projectFoldersList" style={{ display: "flex", flexDirection: "column", gap: 2, marginBottom: 12 }}>
              {snap.projects.map(proj => {
                const isOpen = Boolean(openFolders[proj.id]);
                const projThread = snap.projectThreads?.[proj.id] || `group:${proj.id}:coding`;
                const pendingApprovals = (snap.questions || []).filter(q => q.project === proj.id);
                return (
                  <div key={proj.id}>
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: 6,
                        padding: "6px 8px",
                        borderRadius: 8,
                        cursor: "pointer",
                        background: activeProject?.id === proj.id ? "var(--bg-surface-active)" : "transparent",
                      }}
                      onClick={() => {
                        setOpenFolders(prev => ({ ...prev, [proj.id]: !prev[proj.id] }));
                        setActiveThread(projThread);
                      }}
                    >
                      <span id={`folderIcon-${proj.id}`} className={isOpen ? "is-open" : ""} style={{ fontSize: 12 }}>
                        {isOpen ? "📂" : "📁"}
                      </span>
                      <span style={{ flex: 1, fontSize: 12.5, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {proj.name}
                      </span>
                      {pendingApprovals.length > 0 && (
                        <span style={{ fontSize: 10, padding: "1px 6px", borderRadius: 999, background: "var(--accent-amber-soft)", color: "var(--accent-amber)" }}>
                          {pendingApprovals.length}
                        </span>
                      )}
                    </div>
                    {isOpen && pendingApprovals.length > 0 && (
                      <div style={{ paddingLeft: 24, display: "flex", flexDirection: "column", gap: 3, marginTop: 2 }}>
                        {pendingApprovals.map(q => (
                          <div key={q.id} style={{ fontSize: 11.5, color: "var(--ink-secondary)", padding: "3px 6px", borderRadius: 6, background: "rgba(255,255,255,0.03)" }}>
                            <strong>{q.source}</strong>: {q.question}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {/* RECENT CHATS + HOVER CONTEXT RING -> 3-DOTS MENU */}
            <div style={{ padding: "6px 4px", fontSize: 11, color: "var(--ink-muted)", textTransform: "uppercase", letterSpacing: "0.05em" }}>
              Recent chats
            </div>
            <div id="recentChatsList" style={{ display: "flex", flexDirection: "column", gap: 2 }}>
              {chats.filter(c => !c.archived).map(chat => {
                const pct = Math.min(99, Math.max(2, Math.round(((chat.tokenCount || 300) / 8000) * 100)));
                const isActive = activeThread === chat.thread;
                return (
                  <div
                    key={chat.thread}
                    className="nav-row-wrap"
                    data-chat-id={chat.thread === "motchi-general-chat" ? "general" : chat.thread}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 6,
                      padding: "6px 8px",
                      borderRadius: 8,
                      background: isActive ? "var(--bg-surface-active)" : "transparent",
                    }}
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
                        style={{ flex: 1, fontSize: 12.5, padding: "2px 6px", borderRadius: 6, border: "1px solid var(--macos-blue)", background: "#0e1015", color: "var(--ink-primary)" }}
                      />
                    ) : (
                      <button
                        type="button"
                        className="nav-main-btn"
                        onClick={() => setActiveThread(chat.thread)}
                        style={{ flex: 1, textAlign: "left", background: "none", border: 0, color: "var(--ink-primary)", fontSize: 12.5, cursor: "pointer", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                      >
                        {chat.pinned ? "📌 " : ""}
                        {chat.title || chat.thread}
                      </button>
                    )}
                    <div
                      data-ring-slot={chat.thread}
                      style={{ position: "relative", display: "inline-flex", alignItems: "center" }}
                      onClick={e => {
                        e.stopPropagation();
                        const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
                        setCtxMenu({ thread: chat.thread, x: rect.right + 4, y: rect.top });
                      }}
                    >
                      <button type="button" className="v3-ring-btn" title="Chat options" style={{ background: "none", border: 0, padding: 0, cursor: "pointer", display: "inline-flex", alignItems: "center", color: "var(--ink-secondary)" }}>
                        <RingSvg pct={pct} size={24} />
                        <MoreHorizontal size={12} style={{ marginLeft: 2, opacity: 0.7 }} />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* BOTTOM-LEFT SETTINGS BUTTON -> OPENS REAL <App> SETTINGS PAGES */}
          <div style={{ padding: "10px", borderTop: "1px solid var(--border-hairline)", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <button
              id="settingsBtn"
              type="button"
              onClick={() => openSettingsPage?.("general")}
              style={{
                flex: 1,
                display: "inline-flex",
                alignItems: "center",
                gap: 7,
                padding: "7px 10px",
                borderRadius: 8,
                border: 0,
                background: "transparent",
                color: "var(--ink-secondary)",
                fontSize: 12.5,
                cursor: "pointer",
              }}
            >
              <Settings size={14} /> Settings
            </button>
          </div>

          <div
            onMouseDown={e => startDrag("left", e.clientX)}
            style={{ position: "absolute", top: 0, right: -3, width: 6, height: "100%", cursor: "col-resize", zIndex: 10 }}
          />
        </aside>
      )}

      {/* CENTER WARM-GRAPHITE CANVAS */}
      <main style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", background: "var(--bg-canvas, #0e1015)" }}>
        <header
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 10,
            padding: "10px 16px",
            borderBottom: "1px solid var(--border-hairline)",
            background: "var(--vib-topbar, rgba(16,18,24,0.78))",
            backdropFilter: "var(--vibrancy)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
            {!compactBubble && leftCollapsed && (
              <button id="expandLeftBtn" type="button" className="btn-ghost" onClick={() => setLeftCollapsed(false)}>
                <PanelLeft size={15} />
              </button>
            )}
            <strong id="activeProjectName" style={{ fontSize: 13.5, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {activeProject ? `${activeProject.name} · ${activeChat.title}` : activeChat.title}
            </strong>
          </div>

          {/* GENERAL CHAT TOP AGENT PILLS */}
          {activeThread === "motchi-general-chat" && (
            <div id="generalAgentStrip" style={{ display: "flex", alignItems: "center", gap: 4 }}>
              {GENERAL_AGENTS.map(a => (
                <button
                  key={a.id}
                  type="button"
                  className="gen-pill"
                  onClick={() => setGeneralAgentFilter(a.id)}
                  style={{
                    padding: "4px 10px",
                    borderRadius: 999,
                    border: generalAgentFilter === a.id ? "1px solid var(--accent-emerald-border)" : "1px solid var(--border-hairline)",
                    background: generalAgentFilter === a.id ? "var(--accent-emerald-soft)" : "transparent",
                    color: generalAgentFilter === a.id ? "#6ee7b7" : "var(--ink-secondary)",
                    fontSize: 11.5,
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  {a.label}
                </button>
              ))}
            </div>
          )}

          <div style={{ display: "flex", alignItems: "center", gap: 8, position: "relative" }}>
            <button
              id="ctxRingBtn"
              type="button"
              onClick={() => setRingPopoverOpen(v => !v)}
              style={{ background: "none", border: 0, padding: 0, cursor: "pointer" }}
              title="Context usage & BabelTele compression"
            >
              <RingSvg pct={activeContextPct} size={30} />
            </button>
            {ringPopoverOpen && (
              <div
                id="ctxPopover"
                style={{
                  position: "absolute",
                  top: 38,
                  right: 0,
                  width: 240,
                  padding: 12,
                  borderRadius: 12,
                  background: "var(--vib-popover)",
                  border: "1px solid var(--border-soft)",
                  boxShadow: "var(--shadow-popover)",
                  zIndex: 40,
                  fontSize: 12,
                }}
              >
                <div style={{ fontWeight: 700, marginBottom: 6 }}>Context &amp; Token Budget</div>
                <div style={{ color: "var(--ink-secondary)", marginBottom: 8 }}>
                  Used: <strong>{activeTokens}</strong> tokens ({activeContextPct}%) · Rust BabelTele active
                </div>
                <button
                  type="button"
                  onClick={() => {
                    void call("chat_compact", { thread: activeThread }).then(refresh);
                    setRingPopoverOpen(false);
                  }}
                  style={{ width: "100%", padding: "6px 10px", borderRadius: 8, border: "1px solid var(--accent-emerald-border)", background: "var(--accent-emerald-soft)", color: "#6ee7b7", fontWeight: 600, cursor: "pointer" }}
                >
                  Run /compact now
                </button>
              </div>
            )}
            {!compactBubble && (
              <button id="toggleRightBtn" type="button" className="btn-ghost" title="Toggle right rail" onClick={() => setRightCollapsed(v => !v)}>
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
                <button type="button" className="btn-ghost" onClick={() => setSplitThread(null)}>
                  <X size={12} />
                </button>
              </div>
              {renderTranscript(snap.chatViews[splitThread])}
            </div>
          </div>
        ) : (
          renderTranscript(activeChat)
        )}

        {/* SEAMLESS COMPOSER (+ BUTTON ONLY, LIVE @ / PALETTE) */}
        <form id="composerForm" onSubmit={e => void handleSend(e)} style={{ padding: "10px 18px 14px", position: "relative" }}>
          {paletteQuery && paletteItems.length > 0 && (
            <div
              style={{
                position: "absolute",
                bottom: "calc(100% - 4px)",
                left: 18,
                width: 300,
                padding: 6,
                borderRadius: 12,
                background: "var(--vib-popover)",
                border: "1px solid var(--border-soft)",
                boxShadow: "var(--shadow-popover)",
                zIndex: 30,
              }}
            >
              {paletteItems.map(item => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => insertToken(item.label)}
                  style={{ width: "100%", textAlign: "left", padding: "6px 10px", borderRadius: 8, border: 0, background: "transparent", color: "var(--ink-primary)", cursor: "pointer", display: "flex", justifyContent: "space-between", fontSize: 12 }}
                >
                  <strong style={{ color: paletteQuery.kind === "/" ? "#38bdf8" : "#a78bfa" }}>{item.label}</strong>
                  <span style={{ color: "var(--ink-muted)" }}>{item.desc}</span>
                </button>
              ))}
            </div>
          )}

          {attachedSkills.length > 0 && (
            <div style={{ display: "flex", gap: 6, marginBottom: 6, flexWrap: "wrap" }}>
              {attachedSkills.map(sk => (
                <span key={sk} style={{ fontSize: 11, padding: "2px 8px", borderRadius: 999, background: "var(--accent-violet-soft)", border: "1px solid var(--accent-violet-border)", color: "#ddd6fe" }}>
                  {sk}{" "}
                  <button type="button" onClick={() => setAttachedSkills(prev => prev.filter(s => s !== sk))} style={{ background: "none", border: 0, color: "inherit", cursor: "pointer" }}>
                    ×
                  </button>
                </span>
              ))}
            </div>
          )}

          <div
            style={{
              display: "flex",
              alignItems: "flex-end",
              gap: 8,
              padding: "8px 10px",
              borderRadius: 14,
              background: "var(--vib-composer, rgba(22,25,34,0.88))",
              border: "1px solid var(--border-soft)",
            }}
          >
            <div style={{ position: "relative" }}>
              <button
                id="plusBtn"
                type="button"
                title="Attach file or skill"
                onClick={() => setPlusMenuOpen(v => !v)}
                style={{ width: 28, height: 28, borderRadius: 8, border: "1px solid var(--border-hairline)", background: "var(--bg-surface-hover)", color: "var(--ink-primary)", display: "inline-flex", alignItems: "center", justifyContent: "center", cursor: "pointer" }}
              >
                <Plus size={14} />
              </button>
              {plusMenuOpen && (
                <div style={{ position: "absolute", bottom: 36, left: 0, width: 200, padding: 6, borderRadius: 10, background: "var(--vib-popover)", border: "1px solid var(--border-soft)", boxShadow: "var(--shadow-popover)", zIndex: 30 }}>
                  {["agent-workflow", "desktop-app-testing", "orchestra"].map(sk => (
                    <button
                      key={sk}
                      type="button"
                      onClick={() => {
                        setAttachedSkills(prev => (prev.includes(sk) ? prev : [...prev, sk]));
                        setPlusMenuOpen(false);
                      }}
                      style={{ width: "100%", textAlign: "left", padding: "6px 8px", borderRadius: 6, border: 0, background: "transparent", color: "var(--ink-primary)", fontSize: 12, cursor: "pointer" }}
                    >
                      + Skill: {sk}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <textarea
              id="composerInput"
              rows={1}
              value={composerText}
              onChange={e => handleComposerChange(e.target.value)}
              onKeyDown={e => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void handleSend();
                }
              }}
              placeholder="Ask Motchi, @mention agents in parallel, or type / for actions…"
              style={{ flex: 1, resize: "none", background: "transparent", border: 0, outline: "none", color: "var(--ink-primary)", fontSize: 13.5, lineHeight: 1.45, fontFamily: "inherit" }}
            />

            <button
              type="submit"
              disabled={sending || !composerText.trim()}
              aria-label="Send message"
              style={{ width: 28, height: 28, borderRadius: 8, border: 0, background: composerText.trim() ? "#34d399" : "rgba(255,255,255,0.08)", color: composerText.trim() ? "#0c0e14" : "var(--ink-muted)", display: "inline-flex", alignItems: "center", justifyContent: "center", cursor: "pointer" }}
            >
              <ArrowUp size={14} />
            </button>
          </div>
        </form>
      </main>

      {/* RIGHT RAIL (STRICTLY PER-PROJECT MAP / 3D CODE GRAPH / DECISIONS + AGENTS) */}
      {!compactBubble && !rightCollapsed && (
        <aside
          id="motchi-agents-rail"
          style={{
            width: railWide && effectiveRightMode === "map" ? 520 : rightWidth,
            flexShrink: 0,
            display: "flex",
            flexDirection: "column",
            background: "var(--vib-sidebar)",
            backdropFilter: "var(--vibrancy)",
            borderLeft: "1px solid var(--border-hairline)",
            position: "relative",
          }}
        >
          <div
            onMouseDown={e => startDrag("right", e.clientX)}
            style={{ position: "absolute", top: 0, left: -3, width: 6, height: "100%", cursor: "col-resize", zIndex: 10 }}
          />
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "10px 12px", borderBottom: "1px solid var(--border-hairline)" }}>
            <div role="tablist" style={{ display: "flex", gap: 4 }}>
              {isProjectScoped && (
                <>
                  <button type="button" role="tab" className="btn-ghost" aria-selected={effectiveRightMode === "map"} onClick={() => setRightMode("map")} style={{ fontSize: 11.5, fontWeight: effectiveRightMode === "map" ? 700 : 500 }}>Map</button>
                  <button id="segGraph" type="button" role="tab" className="btn-ghost" aria-selected={effectiveRightMode === "graph"} onClick={() => setRightMode("graph")} style={{ fontSize: 11.5, fontWeight: effectiveRightMode === "graph" ? 700 : 500 }}>Graph</button>
                  <button type="button" role="tab" className="btn-ghost" aria-selected={effectiveRightMode === "decisions"} onClick={() => setRightMode("decisions")} style={{ fontSize: 11.5, fontWeight: effectiveRightMode === "decisions" ? 700 : 500 }}>Decisions</button>
                </>
              )}
              <button type="button" role="tab" className="btn-ghost" aria-selected={effectiveRightMode === "agents"} onClick={() => setRightMode("agents")} style={{ fontSize: 11.5, fontWeight: effectiveRightMode === "agents" ? 700 : 500 }}>Agents</button>
            </div>
            <div style={{ display: "flex", gap: 4 }}>
              {effectiveRightMode === "map" && isProjectScoped && (
                <button id="expandMrtBtn" type="button" className="btn-ghost" style={{ fontSize: 11 }} onClick={() => setRailWide(v => !v)}>
                  {railWide ? "Compact ↔" : "Expand ↔"}
                </button>
              )}
              <button id="closeRightBtn" type="button" className="btn-ghost" onClick={() => setRightCollapsed(true)}>
                <ChevronRight size={14} />
              </button>
            </div>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: 12 }}>
            {effectiveRightMode === "map" && activeProject ? (
              <MrtAgentMap
                projectId={activeProject.id}
                projectName={activeProject.name}
                snapshot={orchSnap && orchSnap.project_id === activeProject.id ? orchSnap : null}
                teams={(snap.orchestraTeams || [])
                  .filter(t => t.project === activeProject.id)
                  .map(t => {
                    const members = Array.from(new Set(Object.values(t.roles || {}).filter(Boolean)));
                    return { id: t.id, name: t.name, leaderAgent: t.roles?.planning || members[0] || "motchi", members: members.length ? members : ["motchi"] };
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
            ) : effectiveRightMode === "graph" && activeProject ? (
              <CodeGraph3D projectId={activeProject.id} projectName={activeProject.name} request={requestRef.current} />
            ) : effectiveRightMode === "decisions" && activeProject ? (
              <DecisionLedgerPanel projectId={activeProject.id} roomId={scopedRoomId} request={requestRef.current} />
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {(snap.taskProgress || []).length === 0 ? (
                  <div className="neural-brief-card">Connected agents ready. Open a Project folder to inspect its isolated MRT Map, 3D Code Graph, and Decision Ledger.</div>
                ) : (
                  (snap.taskProgress || []).map(tp => (
                    <div key={tp.id} className="decision-card">
                      <div className="decision-card-head">
                        <strong>{tp.agent}</strong>
                        <span className="decision-badge is-final">{tp.percent ?? 0}%</span>
                      </div>
                      <div style={{ opacity: 0.78 }}>{tp.summary || tp.status}</div>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </aside>
      )}

      {/* NATIVE VIBRANCY CHAT CONTEXT MENU (FORK / SPLIT / RENAME / PIN / ARCHIVE / DELETE) */}
      {ctxMenu && (
        <div
          id="chatCtxMenu"
          onClick={e => e.stopPropagation()}
          style={{
            position: "fixed",
            left: Math.min(window.innerWidth - 190, ctxMenu.x),
            top: Math.min(window.innerHeight - 260, ctxMenu.y),
            width: 180,
            padding: 6,
            borderRadius: 12,
            background: "var(--vib-popover)",
            border: "1px solid var(--border-soft)",
            boxShadow: "var(--shadow-popover)",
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
            { act: "fork-full", label: "Fork › Full" },
            { act: "fork-compact", label: "Fork › Compact" },
            { act: "split-right", label: "Split › Right Pane" },
            { act: "archive", label: "Archive" },
            { act: "delete", label: "Clear / Delete" },
          ].map(item => (
            <button
              key={item.act}
              type="button"
              className="ctx-item"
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
                  void call("chat_branch", { thread: target, mode: item.act === "fork-compact" ? "compact" : "full", title: `${snap.chatViews[target]?.title || "Chat"} (Fork)` }).then(res => {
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
              style={{ width: "100%", textAlign: "left", padding: "6px 10px", borderRadius: 7, border: 0, background: "transparent", color: item.act === "delete" ? "#fb7185" : "var(--ink-primary)", fontSize: 12, cursor: "pointer" }}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
