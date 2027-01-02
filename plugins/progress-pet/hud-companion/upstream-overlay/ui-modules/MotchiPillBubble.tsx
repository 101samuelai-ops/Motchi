import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode, type WheelEvent } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import {
  HUDGroundProvider,
  RequestActions,
  type Approval,
  type IslandEvent,
  type RequestDecision,
} from "@agent-hud/app/extension";
import { SimpleBotIcon } from "../SimpleBotIcon";
import "./motchi-pill-bubble.css";

interface PillLook {
  appearance: string;
  solidTransparency: number;
}

interface WorkbenchQuestion {
  id: string;
  source?: string;
  title?: string;
  options: string[];
}

interface ChatTurn {
  id: string;
  question?: string;
  answer?: string;
  agent?: string;
  status?: string;
}

type BubbleAgentId = "all" | "claude" | "codex" | "hermes" | "antigravity" | "gemini";

interface BubbleAgentDef {
  id: BubbleAgentId;
  label: string;
  agentKey: string;
  mention: string;
  color: string;
}

// Matches Workbench.tsx GENERAL_AGENTS verbatim; icons strictly use locked SimpleBotIcon.
const BUBBLE_AGENTS: BubbleAgentDef[] = [
  { id: "all", label: "Motchi", agentKey: "motchi", mention: "@motchi", color: "#34d399" },
  { id: "claude", label: "Claude", agentKey: "claude", mention: "@claude", color: "#D97757" },
  { id: "codex", label: "Codex", agentKey: "codex", mention: "@codex", color: "#10A37F" },
  { id: "hermes", label: "Hermes", agentKey: "hermes", mention: "@hermes", color: "#F472B6" },
  { id: "antigravity", label: "Antigravity", agentKey: "antigravity", mention: "@antigravity", color: "#4285F4" },
  { id: "gemini", label: "Gemini", agentKey: "gemini", mention: "@gemini", color: "#4285F4" },
];

const MESSAGE_TTL_MS = 10 * 60 * 1000;
const PILL_WIDTH = 364;
const OPEN_HANDOFF_KEY = "motchi-open-agent-handoff";
const CLEARED_AT_KEY = "motchi-pill-cleared-at";
const AUTO_DISMISS_MS = 8000;

function normalizeAgentSource(source: string | undefined): BubbleAgentId | null {
  if (!source) return null;
  const s = source.trim().toLowerCase();
  if (s.startsWith("claude")) return "claude";
  if (s === "codex" || s === "chatgpt" || s === "openai" || s.startsWith("codex")) return "codex";
  if (s.startsWith("hermes")) return "hermes";
  if (s.startsWith("antigravity")) return "antigravity";
  if (s.startsWith("gemini")) return "gemini";
  if (s.startsWith("motchi")) return "all";
  return null;
}

/** Formats inline `code`, **bold**, and *italic* cleanly without raw markdown asterisks. */
function renderInlineMarkdown(text: string): ReactNode[] {
  const tokenRegex = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
  const parts = text.split(tokenRegex);
  return parts.map((part, i) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={i} className="mpb-code">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={i}>{part.slice(1, -1)}</em>;
    }
    return <span key={i}>{part}</span>;
  });
}

/**
 * Formats agent replies inside the compact bubble: turns inline ` - ` or newline
 * `- ` / `• ` bullets into clean list items and renders bold/italic/inline code.
 */
function formatBubbleText(raw: string): ReactNode {
  const normalized = raw.replace(/\r\n/g, "\n").replace(/:\s+-\s+/g, ":\n- ").replace(/\.\s+-\s+/g, ".\n- ");
  const lines = normalized.split("\n");
  const blocks: ReactNode[] = [];
  let bullets: string[] = [];

  const flushBullets = (keyPrefix: string) => {
    if (!bullets.length) return;
    blocks.push(
      <ul key={`${keyPrefix}-ul`} className="mpb-bullets">
        {bullets.map((b, idx) => (
          <li key={idx}>{renderInlineMarkdown(b)}</li>
        ))}
      </ul>,
    );
    bullets = [];
  };

  lines.forEach((line, idx) => {
    const trimmed = line.trim();
    if (!trimmed) {
      flushBullets(`l${idx}`);
      return;
    }
    const bulletMatch = trimmed.match(/^(?:[-*•])\s+(.+)$/);
    if (bulletMatch) {
      bullets.push(bulletMatch[1]);
    } else {
      flushBullets(`l${idx}`);
      blocks.push(
        <div key={`p${idx}`} style={{ marginTop: blocks.length > 0 ? 4 : 0 }}>
          {renderInlineMarkdown(trimmed)}
        </div>,
      );
    }
  });
  flushBullets("end");
  return blocks;
}

/** Lightweight fuzzy substring match for `@` agent picker. */
function fuzzyMatch(query: string, candidate: string): boolean {
  const q = query.toLowerCase();
  if (!q) return true;
  const c = candidate.toLowerCase();
  if (c.includes(q)) return true;
  let qi = 0;
  for (let i = 0; i < c.length && qi < q.length; i++) {
    if (c[i] === q[qi]) qi++;
  }
  return qi === q.length;
}

interface MentionMatch {
  start: number;
  end: number;
  query: string;
}

function findMentionBeforeCaret(text: string, caret: number): MentionMatch | null {
  const before = text.slice(0, caret);
  const match = before.match(/(^|\s)@([a-zA-Z0-9_-]*)$/);
  if (!match) return null;
  const query = match[2];
  return {
    start: caret - query.length - 1,
    end: caret,
    query,
  };
}

function readClearedAt(): number {
  try {
    const n = Number(window.localStorage.getItem(CLEARED_AT_KEY) || "0");
    return Number.isFinite(n) && n > 0 ? n : 0;
  } catch {
    return 0;
  }
}

/**
 * Motchi Hub Single-Slot Liquid Glass side bubble.
 * - Sole owner of ALL agent approvals, multi-choice/custom questions, plans, and direct agent messages.
 * - Direct agent messages live strictly inside this bubble (never synced to Motchi Hub Workbench).
 * - User-initiated bubble messages (`pill-*`) and their replies DO sync to Motchi Hub with full context memory.
 * - Motchi pill = unified live inbox; individual agent pills = strictly that agent's direct messages + pill-* turns.
 */
export function MotchiPillBubble({
  request,
}: {
  request: (method: string, params?: unknown) => Promise<unknown>;
}) {
  const stageRef = useRef<HTMLDivElement>(null);
  const stripRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const lastHeightRef = useRef<number>(0);
  const resizeRafRef = useRef<number>(0);

  const [look, setLook] = useState<PillLook>({ appearance: "dark", solidTransparency: 0.18 });
  const [systemLight, setSystemLight] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: light)").matches === true,
  );
  const [selectedAgent, setSelectedAgent] = useState<BubbleAgentId>("all");
  const [hostApprovals, setHostApprovals] = useState<Approval[]>([]);
  const [wbQuestions, setWbQuestions] = useState<WorkbenchQuestion[]>([]);
  const [selectedApprovalId, setSelectedApprovalId] = useState<string | null>(null);
  const [events, setEvents] = useState<IslandEvent[]>([]);
  const [bubbleTurnsByThread, setBubbleTurnsByThread] = useState<Record<string, ChatTurn[]>>({});
  const [clearedAt, setClearedAt] = useState<number>(readClearedAt);
  const [clearedIds, setClearedIds] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState("");
  const [caretPos, setCaretPos] = useState(0);
  const [mentionDismissedAt, setMentionDismissedAt] = useState<number | null>(null);
  const [mentionIndex, setMentionIndex] = useState(0);
  const [sending, setSending] = useState(false);
  const [decidingWbId, setDecidingWbId] = useState<string | null>(null);
  const [isPinned, setIsPinned] = useState(false);
  const [isHovered, setIsHovered] = useState(false);
  const [error, setError] = useState("");

  const activeAgent = useMemo(
    () => BUBBLE_AGENTS.find(a => a.id === selectedAgent) ?? BUBBLE_AGENTS[0],
    [selectedAgent],
  );
  const activeThread = selectedAgent === "all" ? "general" : `agent-chat:${selectedAgent}`;

  // Keep WKWebView root transparent so native NSVisualEffectView Liquid Glass shows through
  useEffect(() => {
    const prevHtmlBg = document.documentElement.style.background;
    const prevBodyBg = document.body.style.background;
    const root = document.getElementById("root");
    const prevRootBg = root?.style.background ?? "";
    document.documentElement.style.background = "transparent";
    document.body.style.background = "transparent";
    document.body.style.margin = "0";
    document.body.style.overflow = "hidden";
    if (root) root.style.background = "transparent";
    return () => {
      document.documentElement.style.background = prevHtmlBg;
      document.body.style.background = prevBodyBg;
      if (root) root.style.background = prevRootBg;
    };
  }, []);

  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: light)");
    if (!mq) return;
    const onChange = (e: MediaQueryListEvent) => setSystemLight(e.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  // Track pinned state from host coordinator
  useEffect(() => {
    if (!isTauri()) return;
    const sub = listen<{ visible: boolean; pinned: boolean }>("motchi:bubble-state", ({ payload }) => {
      setIsPinned(Boolean(payload?.pinned));
    });
    return () => void sub.then(unlisten => unlisten());
  }, []);

  // Sync cleared timestamp across windows (MotchiDock <-> MotchiPillBubble)
  useEffect(() => {
    const onStorage = (ev: StorageEvent) => {
      if (ev.key === CLEARED_AT_KEY && ev.newValue) {
        const ts = Number(ev.newValue);
        if (Number.isFinite(ts) && ts > 0) setClearedAt(ts);
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  // Exact Simple Mode background color & hairline sync (mirrors useHUDLayout.ts)
  const light = look.appearance === "light" || (look.appearance === "system" && systemLight);
  const surfaceAlpha = Math.max(0.28, Math.min(1, 1 - (look.solidTransparency ?? 0.18)));
  const fill = light ? `rgba(245,245,247,${surfaceAlpha})` : `rgba(0,0,0,${surfaceAlpha})`;
  const outline = light ? "rgba(0,0,0,0.106)" : "rgba(255,255,255,0.10)";
  const divider = light ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.08)";
  const topRim = light ? "rgba(255,255,255,0.68)" : "rgba(255,255,255,0.16)";
  const agentBubbleBg = light ? "rgba(0,0,0,0.055)" : "rgba(255,255,255,0.09)";
  const agentBubbleEdge = light ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.10)";
  const pillIdleBg = light ? "rgba(0,0,0,0.045)" : "rgba(255,255,255,0.06)";
  const pillIdleEdge = light ? "rgba(0,0,0,0.09)" : "rgba(255,255,255,0.10)";
  const popoverBg = light ? "rgba(245,245,247,0.94)" : "rgba(28,28,30,0.94)";
  const popoverActiveBg = light ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.14)";
  const userBubbleBg = light ? "#007aff" : "rgba(10,132,255,0.86)";
  const capsuleBg = light ? "rgba(0,0,0,0.05)" : "rgba(255,255,255,0.08)";
  const capsuleEdge = light ? "rgba(0,0,0,0.09)" : "rgba(255,255,255,0.11)";
  const ink = light ? "#1c1c1e" : "#f5f5f7";
  const ink2 = light ? "#6e6e73" : "#98989d";
  const msgAccent = light ? "#2f62d0" : "#82aaff";
  const approvalAccent = light ? "#a8521c" : "#e9a16d";
  const sysBlue = light ? "#007aff" : "#0a84ff";

  const refresh = useCallback(async () => {
    try {
      const lookRes = (await request("motchi.bubble_look", {})) as { look?: PillLook } | null;
      if (lookRes?.look) setLook(lookRes.look);
    } catch {
      // keep default look
    }

    let nextHostApprovals: Approval[] = [];
    if (isTauri()) {
      try {
        const snap = (await invoke("native_request", { method: "snapshot", params: {} })) as {
          approvals?: Approval[];
          islandEvents?: { items?: IslandEvent[] };
        } | null;
        // Preserve FULL Approval objects so upstream RequestActions can answer multi-choice/custom questions & plans.
        nextHostApprovals = Array.isArray(snap?.approvals) ? snap.approvals : [];
        const cutoff = Date.now() - MESSAGE_TTL_MS;
        const recent = (snap?.islandEvents?.items || []).filter(e => {
          const ts = Date.parse(e.at);
          return !Number.isFinite(ts) || ts >= cutoff;
        });
        setEvents(recent);
      } catch {
        // host snapshot optional
      }
    }

    try {
      const wb = (await request("motchi.workbench", { action: "snapshot", arguments: {} })) as {
        questions?: Array<{ id: string; source?: string; title?: string; question?: string; options?: string[] }>;
        chatViews?: Record<string, { turns?: ChatTurn[] }>;
      } | null;
      const nextWbQuestions: WorkbenchQuestion[] = [];
      for (const q of wb?.questions || []) {
        if (nextHostApprovals.some(a => a.id === q.id)) continue;
        nextWbQuestions.push({
          id: q.id,
          source: q.source || "motchi",
          title: q.question || q.title || "Needs approval",
          options: Array.isArray(q.options) && q.options.length > 0 ? q.options : ["Approve", "Reject"],
        });
      }
      setWbQuestions(nextWbQuestions);

      // Selective sync: ONLY show turns initiated from Motchi bubble (`pill-*`), NEVER unrelated Hub desktop chats.
      if (wb?.chatViews) {
        const nextViews: Record<string, ChatTurn[]> = {};
        for (const [thread, view] of Object.entries(wb.chatViews)) {
          if (Array.isArray(view?.turns)) {
            const pillOnly = view.turns.filter(t => typeof t.id === "string" && t.id.startsWith("pill-"));
            if (pillOnly.length > 0) {
              nextViews[thread] = pillOnly.slice(-6);
            }
          }
        }
        setBubbleTurnsByThread(nextViews);
      }
    } catch {
      // workbench snapshot optional
    }
    setHostApprovals(nextHostApprovals);
  }, [request]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => {
      if (!document.hidden) void refresh();
    }, 2500);
    const onFocus = () => {
      void refresh();
      window.setTimeout(() => inputRef.current?.focus(), 20);
    };
    window.addEventListener("focus", onFocus);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [refresh]);

  const pinBubble = useCallback(() => {
    setIsPinned(true);
    void request("motchi.bubble_pin", {}).catch(() => {});
  }, [request]);

  const selectAgent = useCallback((id: BubbleAgentId) => {
    setSelectedAgent(id);
    setError("");
    pinBubble();
    window.setTimeout(() => inputRef.current?.focus(), 10);
  }, [pinBubble]);

  // Cmd+1..Cmd+6 switches agent pills directly
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
      const idx = Number(e.key) - 1;
      if (idx >= 0 && idx < BUBBLE_AGENTS.length && e.key.length === 1) {
        e.preventDefault();
        selectAgent(BUBBLE_AGENTS[idx].id);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectAgent]);

  // Keep selectedApprovalId pointing at a live host approval
  useEffect(() => {
    if (hostApprovals.length === 0) {
      setSelectedApprovalId(null);
      return;
    }
    if (!selectedApprovalId || !hostApprovals.some(a => a.id === selectedApprovalId)) {
      setSelectedApprovalId(hostApprovals[0].id);
    }
  }, [hostApprovals, selectedApprovalId]);

  const activeHostApproval = useMemo(
    () => hostApprovals.find(a => a.id === selectedApprovalId) ?? hostApprovals[0] ?? null,
    [hostApprovals, selectedApprovalId],
  );

  // Active `@` mention query detection
  const mentionMatch = useMemo(() => {
    const m = findMentionBeforeCaret(draft, caretPos);
    if (!m) return null;
    if (mentionDismissedAt === m.start) return null;
    return m;
  }, [draft, caretPos, mentionDismissedAt]);

  const mentionOptions = useMemo(() => {
    if (!mentionMatch) return [];
    return BUBBLE_AGENTS.filter(
      ag =>
        fuzzyMatch(mentionMatch.query, ag.label) ||
        fuzzyMatch(mentionMatch.query, ag.agentKey) ||
        fuzzyMatch(mentionMatch.query, ag.mention),
    );
  }, [mentionMatch]);

  const mentionOpen = mentionMatch !== null && mentionOptions.length > 0;

  useEffect(() => {
    setMentionIndex(0);
  }, [mentionMatch?.query, mentionMatch?.start]);

  // All non-cleared direct agent messages
  const allUnreadDirectEvents = useMemo(() => {
    return events.filter(e => {
      if (clearedIds[e.id]) return false;
      const ts = Date.parse(e.at);
      if (Number.isFinite(ts) && clearedAt > 0 && ts <= clearedAt) return false;
      return true;
    });
  }, [events, clearedIds, clearedAt]);

  // Unread direct message / pending approval dots per agent pill
  const agentDotColor = useMemo(() => {
    const map: Partial<Record<BubbleAgentId, string>> = {};
    for (const ev of allUnreadDirectEvents) {
      const id = normalizeAgentSource(ev.source);
      if (id && id !== "all") map[id] = msgAccent;
    }
    for (const a of hostApprovals) {
      const id = normalizeAgentSource(a.source);
      if (id && id !== "all") map[id] = approvalAccent;
    }
    for (const q of wbQuestions) {
      const id = normalizeAgentSource(q.source);
      if (id && id !== "all") map[id] = approvalAccent;
    }
    return map;
  }, [allUnreadDirectEvents, hostApprovals, wbQuestions, msgAccent, approvalAccent]);

  // Per-pill feed: Motchi = unified inbox (all direct events + general pill-* turns); Agent pill = strictly that agent
  const visibleEvents = useMemo(() => {
    const filtered =
      selectedAgent === "all"
        ? allUnreadDirectEvents
        : allUnreadDirectEvents.filter(e => normalizeAgentSource(e.source) === selectedAgent);
    return filtered.slice(0, 8);
  }, [allUnreadDirectEvents, selectedAgent]);

  const activeTurns = useMemo(
    () => (bubbleTurnsByThread[activeThread] || []).slice(-6),
    [bubbleTurnsByThread, activeThread],
  );
  const visibleTurns = useMemo(() => activeTurns.slice(-4), [activeTurns]);
  const hasMessages = visibleEvents.length > 0 || visibleTurns.length > 0;
  const totalPendingCount = hostApprovals.length + wbQuestions.length;

  // Smoothly resize transparent native window to hug pill content
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const syncSize = () => {
      window.cancelAnimationFrame(resizeRafRef.current);
      resizeRafRef.current = window.requestAnimationFrame(() => {
        const measured = Math.ceil(el.getBoundingClientRect().height);
        const clamped = Math.max(96, Math.min(600, measured));
        if (Math.abs(clamped - lastHeightRef.current) < 4) return;
        lastHeightRef.current = clamped;
        if (isTauri()) {
          void request("motchi.bubble_resize", { width: PILL_WIDTH, height: clamped }).catch(() => {});
        }
      });
    };
    syncSize();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(syncSize);
    ro.observe(el);
    return () => {
      ro.disconnect();
      window.cancelAnimationFrame(resizeRafRef.current);
    };
  }, [
    request,
    totalPendingCount,
    selectedApprovalId,
    visibleEvents.length,
    visibleTurns.length,
    selectedAgent,
    mentionOpen,
    mentionOptions.length,
    draft,
    error,
  ]);

  // Auto-grow reply textarea cleanly up to 92px
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 92)}px`;
  }, [draft]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [selectedAgent, visibleTurns.length, sending]);

  const handleStripWheel = (e: WheelEvent<HTMLDivElement>) => {
    const el = stripRef.current;
    if (!el) return;
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      el.scrollLeft += e.deltaY;
      e.preventDefault();
    }
  };

  const applyMention = (ag: BubbleAgentDef) => {
    if (!mentionMatch) return;
    const insert = `${ag.mention} `;
    const nextDraft = draft.slice(0, mentionMatch.start) + insert + draft.slice(mentionMatch.end);
    const nextCaret = mentionMatch.start + insert.length;
    setDraft(nextDraft);
    setCaretPos(nextCaret);
    setMentionDismissedAt(null);
    pinBubble();
    window.setTimeout(() => {
      const el = inputRef.current;
      if (el) {
        el.focus();
        el.setSelectionRange(nextCaret, nextCaret);
      }
    }, 0);
  };

  const handleHostDecision = async (id: string, decision: RequestDecision) => {
    setError("");
    await invoke("native_request", {
      method: "answer_request",
      params: { id, decision },
    });
    await refresh();
  };

  const handleWorkbenchDecision = async (item: WorkbenchQuestion, optionText: string) => {
    if (decidingWbId === item.id) return;
    setDecidingWbId(item.id);
    setError("");
    try {
      await request("motchi.workbench", {
        action: "reply",
        arguments: { id: item.id, text: optionText },
      });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send response");
    } finally {
      setDecidingWbId(null);
    }
  };

  const handleClearMessages = () => {
    const next: Record<string, boolean> = {};
    for (const e of events) next[e.id] = true;
    setClearedIds(prev => ({ ...prev, ...next }));
    const now = Date.now();
    setClearedAt(now);
    try {
      window.localStorage.setItem(CLEARED_AT_KEY, String(now));
    } catch {
      // ignore storage errors
    }
  };

  const handleSend = async () => {
    const text = draft.trim();
    if (!text || sending) return;
    setSending(true);
    setError("");
    setDraft("");
    setCaretPos(0);
    setMentionDismissedAt(null);
    const id = `pill-${Date.now().toString(36)}`;
    const hasMention = /@[a-zA-Z0-9_-]+/.test(text);
    const outbound = selectedAgent !== "all" && !hasMention ? `@${selectedAgent} ${text}` : text;
    const thread = activeThread;

    setBubbleTurnsByThread(prev => ({
      ...prev,
      [thread]: [...(prev[thread] || []), { id, question: outbound, agent: activeAgent.agentKey, status: "thinking" }],
    }));

    try {
      await request("motchi.workbench", {
        action: "enquire",
        arguments: { thread, text: outbound, id },
      });
      await refresh();
    } catch (err) {
      setDraft(prev => (prev.trim() ? prev : text));
      setError(err instanceof Error ? err.message : "Failed to send");
    } finally {
      setSending(false);
      window.setTimeout(() => inputRef.current?.focus(), 0);
    }
  };

  const handleEnlarge = () => {
    try {
      window.localStorage.setItem(
        OPEN_HANDOFF_KEY,
        JSON.stringify({ agent: selectedAgent, draft: draft.trim(), at: Date.now() }),
      );
    } catch {
      // ignore storage errors
    }
    void request("motchi.workbench.open", {}).catch(() => {});
  };

  const hideBubble = () => {
    void request("motchi.bubble_hide", {}).catch(() => {});
  };

  const formatUserQuestion = (q: string): string => {
    if (selectedAgent === "all") return q;
    const prefix = new RegExp(`^@${selectedAgent}\\s+`, "i");
    return q.replace(prefix, "");
  };

  const showAutoDismissBar = !isPinned && !isHovered && (totalPendingCount > 0 || visibleEvents.length > 0);
  const autoDismissKey = `${activeHostApproval?.id ?? ""}:${visibleEvents[0]?.id ?? ""}`;

  return (
    <div
      ref={stageRef}
      className="mpb-stage"
      onPointerDown={pinBubble}
      onPointerEnter={() => {
        setIsHovered(true);
        void request("motchi.bubble_hover", { keepAlive: true }).catch(() => {});
      }}
      onPointerLeave={() => {
        setIsHovered(false);
        void request("motchi.bubble_hover", { open: false, onlyIfUnpinned: true, delayMs: 220 }).catch(() => {});
      }}
    >
      <div
        className="mpb-shell"
        style={{
          background: fill,
          color: ink,
          boxShadow: `inset 0 1px 0 ${topRim}, inset 0 0 0 1px ${outline}`,
        }}
      >
        {/* Top bar: selected agent Simple Mode icon + name left, Clear & Enlarge icons right */}
        <div className="mpb-header">
          <div className="mpb-brand">
            <SimpleBotIcon agent={activeAgent.agentKey} size={16} state={sending ? "verifying" : "idle"} />
            <span>{activeAgent.label}</span>
          </div>
          <div className="mpb-header-actions">
            {visibleEvents.length > 0 && (
              <button
                type="button"
                className="mpb-subtle-btn"
                aria-label="Clear alerts"
                title="Clear alerts"
                style={{ color: ink }}
                onClick={handleClearMessages}
              >
                <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
                  <path d="M9.5 2.5 13.5 6.5 6.8 13.2H3.5L2 11.7l7.5-9.2ZM6.8 13.2h7" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
            )}
            <button
              type="button"
              className="mpb-subtle-btn"
              aria-label="Open Motchi Hub"
              title="Open Motchi Hub"
              style={{ color: ink }}
              onClick={handleEnlarge}
            >
              <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
                <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5 9 7M2.5 13.5 7 9" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        </div>

        <div className="mpb-header-divider" style={{ background: divider }} />

        {/* Slim swipeable 6-agent pill row using canonical Simple Mode icons & brand colors */}
        <div
          ref={stripRef}
          className="mpb-agent-strip"
          onWheel={handleStripWheel}
          role="tablist"
          aria-label="Select agent chat"
        >
          {BUBBLE_AGENTS.map((ag, idx) => {
            const isActive = ag.id === selectedAgent;
            const dotColor = agentDotColor[ag.id];
            return (
              <button
                key={ag.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                title={`${ag.label} (⌘${idx + 1})`}
                className={`mpb-agent-pill${isActive ? " is-active" : ""}`}
                style={
                  isActive
                    ? {
                        background: `${ag.color}28`,
                        borderColor: `${ag.color}99`,
                        color: light ? ink : "#ffffff",
                      }
                    : {
                        background: pillIdleBg,
                        borderColor: pillIdleEdge,
                        color: ink2,
                      }
                }
                onClick={() => selectAgent(ag.id)}
              >
                <SimpleBotIcon agent={ag.agentKey} size={13} state="idle" />
                <span>{ag.label}</span>
                {dotColor && !isActive && (
                  <span className="mpb-pill-dot" style={{ background: dotColor }} aria-hidden="true" />
                )}
              </button>
            );
          })}
        </div>

        {/* Full interactive Question / Plan / Permission cards (sole owner — never on Main Pill) */}
        {totalPendingCount > 0 && (
          <HUDGroundProvider look={look}>
            <div className="mpb-approval-wrap" onFocusCapture={pinBubble} onClickCapture={pinBubble}>
              {hostApprovals.length > 1 && (
                <div className="mpb-queue-row" role="tablist" aria-label="Pending requests">
                  {hostApprovals.map((item, idx) => {
                    const active = item.id === activeHostApproval?.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="tab"
                        aria-selected={active}
                        className="mpb-queue-chip"
                        style={
                          active
                            ? { background: "rgba(233,161,109,0.22)", borderColor: "rgba(233,161,109,0.52)", color: ink }
                            : { background: pillIdleBg, borderColor: pillIdleEdge, color: ink2 }
                        }
                        onClick={() => {
                          setSelectedApprovalId(item.id);
                          pinBubble();
                        }}
                      >
                        <SimpleBotIcon agent={item.source || "motchi"} size={11} state="waiting" />
                        <span>{idx + 1} · {item.vendor || item.source || "Agent"}</span>
                      </button>
                    );
                  })}
                </div>
              )}

              {activeHostApproval && (
                <div className="mpb-approval-card">
                  <div className="mpb-approval-head">
                    <span className="mpb-approval-head-left" style={{ color: approvalAccent }}>
                      <SimpleBotIcon agent={activeHostApproval.source || "motchi"} size={14} state="waiting" />
                      <span>
                        {activeHostApproval.vendor || activeHostApproval.source || "Agent"} ·{" "}
                        {activeHostApproval.kind === "question"
                          ? "Question"
                          : activeHostApproval.kind === "plan"
                            ? "Plan"
                            : "Approval"}
                      </span>
                    </span>
                    {hostApprovals.length > 1 && (
                      <span className="mpb-approval-count" style={{ color: ink2 }}>
                        {hostApprovals.findIndex(a => a.id === activeHostApproval.id) + 1} / {hostApprovals.length}
                      </span>
                    )}
                  </div>
                  {activeHostApproval.summary && activeHostApproval.kind !== "question" && (
                    <div className="mpb-approval-summary" style={{ color: ink }}>
                      {activeHostApproval.summary}
                    </div>
                  )}
                  <RequestActions
                    key={`${activeHostApproval.id}:${JSON.stringify(activeHostApproval.questions ?? [])}`}
                    request={activeHostApproval}
                    light={light}
                    onOpenSettings={() => void request("motchi.account.plugins", {}).catch(() => {})}
                    onDecision={decision => handleHostDecision(activeHostApproval.id, decision)}
                  />
                </div>
              )}

              {wbQuestions.map(item => (
                <div key={item.id} className="mpb-approval-bar">
                  <span className="mpb-approval-bang" aria-hidden="true">!</span>
                  <div className="mpb-approval-text">
                    <div className="mpb-approval-title" style={{ color: ink, display: "flex", alignItems: "center", gap: 5 }}>
                      <SimpleBotIcon agent={item.source || "motchi"} size={14} state="waiting" />
                      <span>{item.source ? `${item.source} · Question` : "Question"}</span>
                    </div>
                    <div style={{ color: ink2 }}>{item.title}</div>
                  </div>
                  <div className="mpb-approval-btns">
                    {item.options.slice(0, 2).map(opt => {
                      const isApprove = opt.toLowerCase().includes("approve") || opt.toLowerCase().includes("allow");
                      return (
                        <button
                          key={opt}
                          type="button"
                          disabled={decidingWbId === item.id}
                          className={isApprove ? "mpb-btn-allow" : "mpb-btn-opt"}
                          style={isApprove ? undefined : { background: "transparent", color: ink, border: `1px solid ${outline}` }}
                          onClick={() => void handleWorkbenchDecision(item, opt)}
                        >
                          {opt}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          </HUDGroundProvider>
        )}

        {/* Direct unsynced agent messages + user-initiated bubble-sent turns (`pill-*`) */}
        {hasMessages && (
          <div ref={scrollRef} className="mpb-scroll">
            {visibleEvents.map(ev => (
              <div key={ev.id} className="mpb-agent-row">
                <span className="mpb-agent-avatar">
                  <SimpleBotIcon agent={ev.source || "motchi"} size={18} state="idle" />
                </span>
                <div
                  className="mpb-agent-bubble"
                  style={{ background: agentBubbleBg, boxShadow: `inset 0 0 0 1px ${agentBubbleEdge}`, color: ink }}
                >
                  <div className="mpb-alert-meta" style={{ color: msgAccent }}>{ev.source}</div>
                  {formatBubbleText(ev.message || ev.title || (ev.kind === "completion" ? "Task finished" : "Agent update"))}
                </div>
              </div>
            ))}
            {visibleTurns.map(turn => (
              <div key={turn.id} className="mpb-turn">
                {turn.question && (
                  <div className="mpb-user-bubble" style={{ background: userBubbleBg }}>
                    {formatUserQuestion(turn.question)}
                  </div>
                )}
                {(turn.answer || turn.status === "thinking") && (
                  <div className="mpb-agent-row">
                    <span className="mpb-agent-avatar">
                      <SimpleBotIcon
                        agent={turn.agent || activeAgent.agentKey}
                        size={18}
                        state={turn.status === "thinking" ? "verifying" : "idle"}
                      />
                    </span>
                    <div
                      className="mpb-agent-bubble"
                      style={{
                        background: agentBubbleBg,
                        boxShadow: `inset 0 0 0 1px ${agentBubbleEdge}`,
                        color: turn.status === "thinking" ? ink2 : ink,
                      }}
                    >
                      {turn.answer ? formatBubbleText(turn.answer) : "Thinking…"}
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {error && <div className="mpb-error">{error}</div>}

        {/* Composer + in-flow Liquid Glass `@` core agent picker popover */}
        <div className="mpb-composer-wrap">
          {mentionOpen && (
            <div
              className="mpb-mention-pop"
              role="listbox"
              aria-label="Mention agent"
              style={{
                background: popoverBg,
                boxShadow: `inset 0 1px 0 ${topRim}, inset 0 0 0 1px ${outline}, 0 12px 30px rgba(0,0,0,0.34)`,
              }}
            >
              {mentionOptions.map((ag, idx) => {
                const isSelected = idx === mentionIndex;
                return (
                  <button
                    key={ag.id}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    className="mpb-mention-item"
                    style={{
                      background: isSelected ? popoverActiveBg : "transparent",
                      color: ink,
                    }}
                    onMouseEnter={() => setMentionIndex(idx)}
                    onMouseDown={e => {
                      e.preventDefault();
                      applyMention(ag);
                    }}
                  >
                    <SimpleBotIcon agent={ag.agentKey} size={14} state="idle" />
                    <span className="mpb-mention-handle">{ag.mention}</span>
                    <span className="mpb-mention-label" style={{ color: ink2 }}>{ag.label}</span>
                    {isSelected && (
                      <span
                        className="mpb-mention-key"
                        style={{ color: ink2, borderColor: outline }}
                        aria-hidden="true"
                      >
                        ↵
                      </span>
                    )}
                  </button>
                );
              })}
              <div className="mpb-mention-foot" style={{ color: ink2, borderTopColor: divider }}>
                ↑↓ navigate · ↵ select
              </div>
            </div>
          )}

          <div
            className="mpb-capsule"
            style={{ background: capsuleBg, boxShadow: `inset 0 0 0 1px ${capsuleEdge}` }}
          >
            <textarea
              ref={inputRef}
              className="mpb-input"
              rows={1}
              value={draft}
              placeholder={selectedAgent === "all" ? "Message Motchi or @agent…" : `Message ${activeAgent.label} or @agent…`}
              style={{ color: ink }}
              onFocus={pinBubble}
              onClick={e => setCaretPos((e.target as HTMLTextAreaElement).selectionStart ?? draft.length)}
              onKeyUp={e => setCaretPos((e.target as HTMLTextAreaElement).selectionStart ?? draft.length)}
              onChange={e => {
                const val = e.target.value;
                const pos = e.target.selectionStart ?? val.length;
                setDraft(val);
                setCaretPos(pos);
                setMentionDismissedAt(null);
                if (val.length > 0) pinBubble();
              }}
              onKeyDown={e => {
                if (mentionOpen) {
                  if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setMentionIndex(i => (i + 1) % mentionOptions.length);
                    return;
                  }
                  if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setMentionIndex(i => (i - 1 + mentionOptions.length) % mentionOptions.length);
                    return;
                  }
                  if (e.key === "Enter" || e.key === "Tab") {
                    e.preventDefault();
                    const picked = mentionOptions[mentionIndex] ?? mentionOptions[0];
                    if (picked) applyMention(picked);
                    return;
                  }
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setMentionDismissedAt(mentionMatch?.start ?? null);
                    return;
                  }
                }
                if (e.key === "Escape") {
                  e.preventDefault();
                  hideBubble();
                  return;
                }
                if ((e.key === "Enter" && !e.shiftKey) || (e.key === "Enter" && (e.metaKey || e.ctrlKey))) {
                  e.preventDefault();
                  void handleSend();
                }
              }}
            />
            <button
              type="button"
              className="mpb-send-btn"
              aria-label="Send message"
              title="Send (Enter)"
              disabled={!draft.trim() || sending}
              style={{ background: sysBlue }}
              onClick={() => void handleSend()}
            >
              <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
                <path d="M8 13V3.5M8 3.5L4 7.5M8 3.5l4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        </div>

        {/* Subtle warm-amber auto-dismiss hairline when unpinned & unhovered */}
        {showAutoDismissBar && (
          <div
            key={autoDismissKey}
            aria-hidden="true"
            className="mpb-autodismiss-bar"
            style={{
              background: totalPendingCount > 0 ? approvalAccent : msgAccent,
              animationDuration: `${AUTO_DISMISS_MS}ms`,
            }}
          />
        )}
      </div>
    </div>
  );
}
