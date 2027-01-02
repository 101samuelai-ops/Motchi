import { useCallback, useEffect, useMemo, useRef, useState } from "react";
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
const PILL_WIDTH = 376;

/**
 * EndPill-styled dynamically expanding reply bubble anchored to the Husky button.
 * Mirrors Simple Mode appearance & transparency via `motchi.bubble_look`,
 * auto-resizes the transparent native window via `motchi.bubble_resize`,
 * and unifies Approvals + Messages + Quick Reply in one compact pill.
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

  const [look, setLook] = useState<PillLook>({ appearance: "dark", solidTransparency: 0.14 });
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

  // Keep native window background completely transparent around the rounded pill shell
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

  const light = look.appearance === "light" || (look.appearance === "system" && systemLight);
  const alpha = Math.max(0.72, Math.min(0.98, 1 - (look.solidTransparency ?? 0.14) * 0.55));
  const fill = light ? `rgba(245,245,247,${alpha})` : `rgba(0,0,0,${alpha})`;
  const cardBg = light ? "rgba(255,255,255,0.72)" : "rgba(28,28,30,0.82)";
  const outline = light ? "rgba(0,0,0,0.106)" : "rgba(255,255,255,0.085)";
  const divider = light ? "rgba(0,0,0,0.08)" : "rgba(255,255,255,0.08)";
  const ink = light ? "#1c1c1e" : "#f5f5f7";
  const ink2 = light ? "#6e6e73" : "#98989d";
  const approvalAccent = light ? "#a8521c" : "#e9a16d";
  const msgAccent = light ? "#2f62d0" : "#82aaff";
  const sysBlue = light ? "#007aff" : "#0a84ff";
  const shadow = "0 9px 30px rgba(0,0,0,0.22)";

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
    window.setTimeout(() => inputRef.current?.focus(), 40);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
    };
  }, [refresh]);

  // Smoothly expand/shrink transparent native window to hug pill content
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const syncSize = () => {
      window.cancelAnimationFrame(resizeRafRef.current);
      resizeRafRef.current = window.requestAnimationFrame(() => {
        const measured = Math.ceil(el.getBoundingClientRect().height);
        const clamped = Math.max(76, Math.min(480, measured));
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
    () => events.filter(e => !clearedIds[e.id]).slice(0, 8),
    [events, clearedIds],
  );
  const visibleTurns = useMemo(() => turns.slice(-4), [turns]);
  const hasMessages = visibleEvents.length > 0 || visibleTurns.length > 0;

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [visibleTurns.length, sending]);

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
    <div ref={stageRef} className="mpb-stage">
      <div
        className="mpb-shell"
        style={{
          background: fill,
          color: ink,
          boxShadow: `inset 0 0 0 1px ${outline}, ${shadow}`,
        }}
      >
        {(approvals.length > 0 || hasMessages) && (
          <div ref={scrollRef} className="mpb-scroll">
            {/* Approvals section */}
            {approvals.length > 0 && (
              <div className="mpb-section">
                <div className="mpb-section-head" style={{ color: approvalAccent }}>
                  <span>Approvals ({approvals.length})</span>
                </div>
                {approvals.map(item => (
                  <div
                    key={item.id}
                    className="mpb-card"
                    style={{ background: cardBg, boxShadow: `inset 0 0 0 1px ${outline}` }}
                  >
                    <div className="mpb-card-row">
                      <SimpleBotIcon agent={item.source || "codex"} size={18} state="waiting" />
                      <div className="mpb-card-body">
                        <div className="mpb-card-title" style={{ color: approvalAccent }}>
                          {item.source || "Agent"}
                        </div>
                        <div style={{ color: ink }}>
                          {item.summary || item.title || item.toolName || "Needs approval"}
                        </div>
                      </div>
                    </div>
                    <div className="mpb-actions">
                      {item.origin === "workbench" && item.options?.length ? (
                        item.options.slice(0, 3).map(opt => {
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
                            className="mpb-btn-deny"
                            style={{ color: light ? "#ff3b30" : "#ff453a" }}
                            onClick={() => void handleDecision(item, "deny")}
                          >
                            Deny
                          </button>
                          <button
                            type="button"
                            disabled={decidingId === item.id}
                            className="mpb-btn-allow"
                            onClick={() => void handleDecision(item, "allow")}
                          >
                            Allow
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Messages section */}
            {hasMessages && (
              <div className="mpb-section">
                <div className="mpb-section-head" style={{ color: msgAccent }}>
                  <span>Messages</span>
                  {visibleEvents.length > 0 && (
                    <button type="button" className="mpb-clear-btn" onClick={handleClearMessages}>
                      Clear
                    </button>
                  )}
                </div>
                {visibleEvents.map(ev => (
                  <div
                    key={ev.id}
                    className="mpb-msg-row"
                    style={{ background: cardBg, boxShadow: `inset 0 0 0 1px ${outline}` }}
                  >
                    <SimpleBotIcon agent={ev.source || "motchi"} size={16} state="idle" />
                    <div className="mpb-card-body">
                      <div className="mpb-card-title" style={{ color: msgAccent }}>{ev.source}</div>
                      <div style={{ color: ink2 }}>
                        {ev.message || ev.title || (ev.kind === "completion" ? "Task finished" : "Agent update")}
                      </div>
                    </div>
                  </div>
                ))}
                {visibleTurns.map(turn => (
                  <div key={turn.id} style={{ display: "flex", flexDirection: "column", gap: 5 }}>
                    {turn.question && (
                      <div
                        className="mpb-msg-row is-user"
                        style={{ background: light ? "rgba(0,122,255,0.12)" : "rgba(10,132,255,0.22)", color: ink }}
                      >
                        {turn.question}
                      </div>
                    )}
                    {(turn.answer || turn.status === "thinking") && (
                      <div
                        className="mpb-msg-row"
                        style={{ background: cardBg, boxShadow: `inset 0 0 0 1px ${outline}` }}
                      >
                        <SimpleBotIcon agent={turn.agent || "motchi"} size={16} state={turn.status === "thinking" ? "verifying" : "idle"} />
                        <div className="mpb-card-body" style={{ color: turn.status === "thinking" ? ink2 : ink }}>
                          {turn.answer || "Thinking…"}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {error && <div className="mpb-error">{error}</div>}

        {/* Compact pill reply bar */}
        <div
          className="mpb-composer"
          style={{ borderTop: approvals.length > 0 || hasMessages ? `1px solid ${divider}` : "none" }}
        >
          <textarea
            ref={inputRef}
            className="mpb-input"
            rows={1}
            value={draft}
            placeholder="Message Motchi or @agent…"
            style={{ color: ink }}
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
            className="mpb-icon-btn"
            aria-label="Open Motchi Hub"
            title="Open Motchi Hub"
            style={{ background: light ? "rgba(0,0,0,0.06)" : "rgba(255,255,255,0.09)", color: ink2 }}
            onClick={() => void request("motchi.open", { workbench: true }).catch(() => {})}
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
              <path d="M6 3h7v7M13 3L5 11" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
          <button
            type="button"
            className="mpb-icon-btn"
            aria-label="Send message"
            title="Send (Enter)"
            disabled={!draft.trim() || sending}
            style={{ background: sysBlue, color: "#ffffff" }}
            onClick={() => void handleSend()}
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none">
              <path d="M8 13V3.5M8 3.5L4 7.5M8 3.5l4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>
      </div>
    </div>
  );
}
