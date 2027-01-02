import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { SimpleBotIcon } from "../SimpleBotIcon";
import "./motchi-pill-bubble.css";

interface PillLook {
  appearance: string;
  solidTransparency: number;
}

interface HostApproval {
  id: string;
  source?: string;
  title?: string;
  summary?: string;
  toolName?: string;
  kind?: string;
  options?: string[];
  origin: "host" | "workbench";
}

interface HostEvent {
  id: string;
  source: string;
  at: string;
  title?: string;
  message?: string | null;
  kind?: string;
}

interface ChatTurn {
  id: string;
  question?: string;
  answer?: string;
  agent?: string;
  status?: string;
}

const MESSAGE_TTL_MS = 10 * 60 * 1000;
const PILL_WIDTH = 364;

/** Formats inline `code` chips cleanly inside a text fragment. */
function renderInlineCode(text: string): ReactNode[] {
  const parts = text.split(/(`[^`\n]+`)/g);
  return parts.map((part, i) =>
    part.startsWith("`") && part.endsWith("`") && part.length > 2 ? (
      <code key={i} className="mpb-code">
        {part.slice(1, -1)}
      </code>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

/**
 * Formats agent replies inside the compact bubble: turns inline ` - ` or newline
 * `- ` / `• ` bullets into clean list items and preserves line breaks.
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
          <li key={idx}>{renderInlineCode(b)}</li>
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
          {renderInlineCode(trimmed)}
        </div>,
      );
    }
  });
  flushBullets("end");
  return blocks;
}

/**
 * True macOS Liquid Glass side text bubble synced 1:1 to Simple Mode's
 * background color, transparency, Light/Dark appearance, and 6px pill gap.
 * Header shows Motchi icon + "Motchi" on left and subtle Clear/Expand icons on right.
 */
export function MotchiPillBubble({
  request,
}: {
  request: (method: string, params?: unknown) => Promise<unknown>;
}) {
  const stageRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const lastHeightRef = useRef<number>(0);
  const resizeRafRef = useRef<number>(0);

  const [look, setLook] = useState<PillLook>({ appearance: "dark", solidTransparency: 0.18 });
  const [systemLight, setSystemLight] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: light)").matches === true,
  );
  const [approvals, setApprovals] = useState<HostApproval[]>([]);
  const [events, setEvents] = useState<HostEvent[]>([]);
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [clearedIds, setClearedIds] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [decidingId, setDecidingId] = useState<string | null>(null);
  const [error, setError] = useState("");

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

  // Exact Simple Mode background color & hairline sync (mirrors useHUDLayout.ts)
  const light = look.appearance === "light" || (look.appearance === "system" && systemLight);
  const surfaceAlpha = Math.max(0.28, Math.min(1, 1 - (look.solidTransparency ?? 0.18)));
  const fill = light ? `rgba(245,245,247,${surfaceAlpha})` : `rgba(0,0,0,${surfaceAlpha})`;
  const outline = light ? `rgba(0,0,0,${0.106})` : `rgba(255,255,255,${0.10})`;
  const topRim = light ? "rgba(255,255,255,0.68)" : "rgba(255,255,255,0.16)";
  const agentBubbleBg = light ? "rgba(0,0,0,0.055)" : "rgba(255,255,255,0.09)";
  const agentBubbleEdge = light ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.10)";
  const userBubbleBg = light ? "#007aff" : "rgba(10,132,255,0.86)";
  const capsuleBg = light ? "rgba(0,0,0,0.05)" : "rgba(255,255,255,0.08)";
  const capsuleEdge = light ? "rgba(0,0,0,0.09)" : "rgba(255,255,255,0.11)";
  const ink = light ? "#1c1c1e" : "#f5f5f7";
  const ink2 = light ? "#6e6e73" : "#98989d";
  const msgAccent = light ? "#2f62d0" : "#82aaff";
  const sysBlue = light ? "#007aff" : "#0a84ff";

  const refresh = useCallback(async () => {
    try {
      const lookRes = (await request("motchi.bubble_look", {})) as { look?: PillLook } | null;
      if (lookRes?.look) setLook(lookRes.look);
    } catch {
      // keep default look
    }

    const nextApprovals: HostApproval[] = [];
    if (isTauri()) {
      try {
        const snap = (await invoke("native_request", { method: "snapshot", params: {} })) as {
          approvals?: Array<{ id: string; source?: string; title?: string; summary?: string; toolName?: string; kind?: string }>;
          islandEvents?: { items?: HostEvent[] };
        } | null;
        for (const a of snap?.approvals || []) {
          nextApprovals.push({
            id: a.id,
            source: a.source,
            title: a.title,
            summary: a.summary,
            toolName: a.toolName,
            kind: a.kind || "permission",
            origin: "host",
          });
        }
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
      for (const q of wb?.questions || []) {
        if (nextApprovals.some(a => a.id === q.id)) continue;
        nextApprovals.push({
          id: q.id,
          source: q.source || "motchi",
          title: q.question || q.title || "Needs approval",
          options: Array.isArray(q.options) && q.options.length > 0 ? q.options : ["Approve", "Reject"],
          kind: "question",
          origin: "workbench",
        });
      }
      const generalTurns = wb?.chatViews?.general?.turns || [];
      setTurns(generalTurns.slice(-6));
    } catch {
      // workbench snapshot optional
    }
    setApprovals(nextApprovals);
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

  // Smoothly resize transparent native window to hug pill content
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const syncSize = () => {
      window.cancelAnimationFrame(resizeRafRef.current);
      resizeRafRef.current = window.requestAnimationFrame(() => {
        const measured = Math.ceil(el.getBoundingClientRect().height);
        const clamped = Math.max(88, Math.min(520, measured));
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
  }, [request, approvals.length, events.length, turns.length, draft, error]);

  // Auto-grow reply textarea cleanly up to 92px
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 92)}px`;
  }, [draft]);

  const visibleEvents = useMemo(
    () => events.filter(e => !clearedIds[e.id]).slice(0, 6),
    [events, clearedIds],
  );
  const visibleTurns = useMemo(() => turns.slice(-4), [turns]);
  const hasMessages = visibleEvents.length > 0 || visibleTurns.length > 0;

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [visibleTurns.length, sending]);

  const pinBubble = () => {
    void request("motchi.bubble_pin", {}).catch(() => {});
  };

  const handleDecision = async (item: HostApproval, kind: "allow" | "deny", optionText?: string) => {
    if (decidingId === item.id) return;
    setDecidingId(item.id);
    setError("");
    try {
      if (item.origin === "host" && isTauri()) {
        await invoke("native_request", {
          method: "answer_request",
          params: { id: item.id, decision: { kind } },
        });
      } else {
        await request("motchi.workbench", {
          action: "reply",
          arguments: { id: item.id, text: optionText || (kind === "allow" ? "Approve" : "Reject") },
        });
      }
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send response");
    } finally {
      setDecidingId(null);
    }
  };

  const handleClearMessages = () => {
    const next: Record<string, boolean> = {};
    for (const e of events) next[e.id] = true;
    setClearedIds(prev => ({ ...prev, ...next }));
    try {
      window.localStorage.setItem("motchi-pill-cleared-at", String(Date.now()));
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
    const id = `pill-${Date.now().toString(36)}`;
    setTurns(prev => [...prev, { id, question: text, status: "thinking" }]);
    try {
      await request("motchi.workbench", {
        action: "enquire",
        arguments: { thread: "general", text, id },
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

  const hideBubble = () => {
    void request("motchi.bubble_hide", {}).catch(() => {});
  };

  return (
    <div ref={stageRef} className="mpb-stage" onPointerDown={pinBubble}>
      <div
        className="mpb-shell"
        style={{
          background: fill,
          color: ink,
          boxShadow: `inset 0 1px 0 ${topRim}, inset 0 0 0 1px ${outline}`,
        }}
      >
        {/* Top bar: Motchi icon + "Motchi" left, subtle Clear & Expand icons right */}
        <div className="mpb-header">
          <div className="mpb-brand">
            <SimpleBotIcon agent="motchi" size={16} state={sending ? "verifying" : "idle"} />
            <span>Motchi</span>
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
              onClick={() => void request("motchi.open", { workbench: true }).catch(() => {})}
            >
              <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
                <path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5 9 7M2.5 13.5 7 9" stroke="currentColor" strokeWidth="1.45" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        </div>

        {/* Slim amber glass Approval card pinned under header */}
        {approvals.length > 0 && (
          <div className="mpb-approval-wrap">
            {approvals.map(item => (
              <div key={item.id} className="mpb-approval-bar">
                <span className="mpb-approval-bang" aria-hidden="true">!</span>
                <div className="mpb-approval-text">
                  <div className="mpb-approval-title" style={{ color: ink }}>
                    Approval required
                  </div>
                  <div style={{ color: ink2 }}>
                    {item.summary || item.title || item.toolName || `${item.source || "Agent"} needs input`}
                  </div>
                </div>
                <div className="mpb-approval-btns">
                  {item.origin === "workbench" && item.options?.length ? (
                    item.options.slice(0, 2).map(opt => {
                      const isApprove = opt.toLowerCase().includes("approve") || opt.toLowerCase().includes("allow");
                      return (
                        <button
                          key={opt}
                          type="button"
                          disabled={decidingId === item.id}
                          className={isApprove ? "mpb-btn-allow" : "mpb-btn-opt"}
                          style={isApprove ? undefined : { background: "transparent", color: ink, border: `1px solid ${outline}` }}
                          onClick={() => void handleDecision(item, isApprove ? "allow" : "deny", opt)}
                        >
                          {opt}
                        </button>
                      );
                    })
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={decidingId === item.id}
                        className="mpb-btn-allow"
                        onClick={() => void handleDecision(item, "allow")}
                      >
                        Allow
                      </button>
                      <button
                        type="button"
                        disabled={decidingId === item.id}
                        className="mpb-btn-deny"
                        style={{ color: light ? "#ff3b30" : "#ff453a" }}
                        onClick={() => void handleDecision(item, "deny")}
                      >
                        Deny
                      </button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Asymmetric iMessage-style Liquid Glass message feed */}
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
                    {turn.question}
                  </div>
                )}
                {(turn.answer || turn.status === "thinking") && (
                  <div className="mpb-agent-row">
                    <span className="mpb-agent-avatar">
                      <SimpleBotIcon agent={turn.agent || "motchi"} size={18} state={turn.status === "thinking" ? "verifying" : "idle"} />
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

        {/* Floating frosted glass capsule input */}
        <div className="mpb-composer-wrap">
          <div
            className="mpb-capsule"
            style={{ background: capsuleBg, boxShadow: `inset 0 0 0 1px ${capsuleEdge}` }}
          >
            <textarea
              ref={inputRef}
              className="mpb-input"
              rows={1}
              value={draft}
              placeholder="Message Motchi or @agent…"
              style={{ color: ink }}
              onFocus={pinBubble}
              onChange={e => setDraft(e.target.value)}
              onKeyDown={e => {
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
      </div>
    </div>
  );
}
