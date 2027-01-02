import type { Approval, IslandEvent, RequestDecision } from "@agent-hud/protocol";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import "./motchi-pet.js";
import type { NativeHUDGeometry } from "./lib/use-hud-geometry";

type Pet = { state:string; setState(s:string):void; setEngaged(v:boolean):void; setHover(v:boolean):void; setReducedMotion(v:boolean):void; setPaused(v:boolean):void; destroy():void };
declare global { interface Window { MotchiPet: { mount(container:HTMLElement,options?:{compact:boolean}):Pet } } }

interface NativePointerLike {
  inside: boolean;
  point: { x: number; y: number } | null;
  altKey?: boolean | null;
}

const MESSAGE_TTL_MS = 2 * 60 * 60 * 1000;
const HOVER_OPEN_DELAY_MS = 110;
const HOVER_LEAVE_DELAY_MS = 250;
const AUTO_DISMISS_MS = 8000;
const READ_AT_KEY = "motchi-pill-read-at";
const PREV_READ_AT_KEY = "motchi-pill-prev-read-at";
const CLEARED_AT_KEY = "motchi-pill-cleared-at";

function readStorageTs(key: string): number {
  try {
    const n = Number(window.localStorage.getItem(key) || "0");
    return Number.isFinite(n) && n > 0 ? n : 0;
  } catch {
    return 0;
  }
}

function readClearedAt(): number {
  return readStorageTs(CLEARED_AT_KEY);
}

function readLastReadAt(): number {
  return readStorageTs(READ_AT_KEY);
}

/**
 * Motchi Husky companion button & single unified notification hub.
 * - Flush-width with vertical Simple Mode agent pill (exact strip width, 6px gap).
 * - Main Pill shows token/quota usage only; all approvals, questions & messages route here.
 * - Auto-pops MotchiPillBubble with 8s auto-dismiss on NEW questions/approvals or messages
 *   without clearing Husky's top-left badge until the user actually hovers/clicks/answers.
 * - Option A Single-Slot swap: clicking .hud-resting-strip hides a pinned Motchi bubble cleanly.
 */
export function MotchiDock({
  edge,
  mode,
  geometry,
  primary,
  look,
  nativePointer,
  approvals = [],
  islandEvents = [],
}: {
  edge: string;
  mode: string;
  geometry: NativeHUDGeometry | null;
  primary: boolean;
  look: { appearance: string; solidTransparency: number; panelWidth: number; layoutDensity: string };
  nativePointer?: NativePointerLike;
  approvals?: Approval[];
  islandEvents?: IslandEvent[];
  onDecision?: (id: string, decision: RequestDecision) => void | Promise<void>;
}) {
  const petNode = useRef<HTMLSpanElement>(null), pet = useRef<Pet | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const [rect, setRect] = useState<{
    x: number;
    y: number;
    width: number;
    height: number;
    vertical: boolean;
    stripLeft: number;
    stripRight: number;
    stripWidth: number;
    flipped?: boolean;
  } | null>(null);
  const [issue, setIssue] = useState("");
  const [notice, setNotice] = useState<{ id: string; source: string; at: string; title?: string; message?: string; kind?: string } | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [ownsPet, setOwnsPet] = useState(false), [engaged, setEngaged] = useState(false), [leaseLost, setLeaseLost] = useState(false);
  const lastLease = useRef(0), opening = useRef(0);
  const hoverTimerRef = useRef<number | undefined>(undefined);
  const pointerZoneRef = useRef<"none" | "husky" | "strip">("none");
  const seenApprovalIdsRef = useRef<Set<string> | null>(null);
  const seenEventIdsRef = useRef<Set<string> | null>(null);
  const [petState, setPetState] = useState("idle");
  const [motion, setMotion] = useState("system");
  const [systemLight, setSystemLight] = useState(
    () => typeof window !== "undefined" && window.matchMedia?.("(prefers-color-scheme: light)").matches === true,
  );
  const [readAt, setReadAt] = useState<number>(readLastReadAt);
  const [clearedAt, setClearedAt] = useState<number>(readClearedAt);
  const [dismissedIds, setDismissedIds] = useState<Record<string, boolean>>({});
  const [badgeShowBang, setBadgeShowBang] = useState(true);
  const cameraCutout = mode === "notch" ? geometry?.notchInViewport : null;

  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-color-scheme: light)");
    if (!mq) return;
    const onChange = (e: MediaQueryListEvent) => setSystemLight(e.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  const light = look.appearance === "light" || (look.appearance === "system" && systemLight);
  const alpha = Math.max(0.25, Math.min(1, 1 - (look.solidTransparency ?? 0.18)));
  const fill = light ? `rgba(245,245,247,${alpha})` : `rgba(0,0,0,${alpha})`;
  const outline = light ? `rgba(0,0,0,${0.106 * alpha})` : `rgba(255,255,255,${0.075 * alpha})`;
  const shadow = `0 9px 30px rgba(0,0,0,${0.133 * alpha})`;
  const approvalAccent = light ? "#a8521c" : "#e9a16d";
  const msgAccent = light ? "#2f62d0" : "#82aaff";
  const badgeInk = light ? "#ffffff" : "#000000";

  // Sync read & cleared timestamps across windows
  useEffect(() => {
    const onStorage = (ev: StorageEvent) => {
      if (ev.key === READ_AT_KEY && ev.newValue) {
        const ts = Number(ev.newValue);
        if (Number.isFinite(ts) && ts > 0) setReadAt(ts);
      }
      if (ev.key === CLEARED_AT_KEY && ev.newValue) {
        const ts = Number(ev.newValue);
        if (Number.isFinite(ts) && ts > 0) {
          setClearedAt(ts);
          setReadAt(prev => Math.max(prev, ts));
        }
        const next: Record<string, boolean> = {};
        for (const e of islandEvents) next[e.id] = true;
        if (notice?.id) next[notice.id] = true;
        setDismissedIds(prev => ({ ...prev, ...next }));
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [islandEvents, notice?.id]);

  // Option A click-to-swap: clicking an agent on the Main Pill dismisses a pinned Motchi bubble cleanly
  useEffect(() => {
    if (!isTauri() || !primary) return;
    const onPointerDownCapture = (ev: PointerEvent) => {
      const target = ev.target as Element | null;
      if (!target) return;
      if (target.closest(".motchi-dock-target")) return;
      if (target.closest(".hud-resting-strip")) {
        (window as unknown as { __motchiBubbleState?: { visible: boolean; pinned: boolean } }).__motchiBubbleState = {
          visible: false,
          pinned: false,
        };
        void invoke("native_request", {
          method: "extension",
          params: { method: "motchi.bubble_hide", params: {} },
        }).catch(() => {});
      }
    };
    document.addEventListener("pointerdown", onPointerDownCapture, true);
    return () => document.removeEventListener("pointerdown", onPointerDownCapture, true);
  }, [primary]);

  const unreadEvents = useMemo(() => {
    const cutoff = Date.now() - MESSAGE_TTL_MS;
    const hideCutoff = Math.max(clearedAt, readAt);
    const list: Array<{ id: string; source: string; at: string; title?: string; message?: string | null; kind?: string }> = [];
    const seen = new Set<string>();
    for (const e of islandEvents) {
      const ts = Date.parse(e.at);
      if (Number.isFinite(ts) && (ts < cutoff || (hideCutoff > 0 && ts <= hideCutoff))) continue;
      if (dismissedIds[e.id] || seen.has(e.id)) continue;
      seen.add(e.id);
      list.push(e);
    }
    if (notice && !dismissedIds[notice.id] && !seen.has(notice.id)) {
      const ts = Date.parse(notice.at);
      if (!Number.isFinite(ts) || (ts >= cutoff && !(hideCutoff > 0 && ts <= hideCutoff))) list.unshift(notice);
    }
    list.sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
    return list;
  }, [islandEvents, notice, dismissedIds, clearedAt, readAt]);

  // Auto-pop MotchiPillBubble with 8s auto-dismiss on NEW approvals/questions OR NEW agent messages
  useEffect(() => {
    if (!isTauri() || !primary || !rect) return;
    if (seenApprovalIdsRef.current === null) {
      seenApprovalIdsRef.current = new Set(approvals.map(a => a.id));
    }
    if (seenEventIdsRef.current === null) {
      seenEventIdsRef.current = new Set(islandEvents.map(e => e.id));
      return;
    }
    let freshSource: string | undefined;
    let hasFreshApproval = false;
    for (const a of approvals) {
      if (!seenApprovalIdsRef.current.has(a.id)) {
        seenApprovalIdsRef.current.add(a.id);
        hasFreshApproval = true;
        if (!freshSource && a.source) freshSource = a.source;
      }
    }
    let hasFreshEvent = false;
    const now = Date.now();
    for (const e of unreadEvents) {
      if (!seenEventIdsRef.current.has(e.id)) {
        seenEventIdsRef.current.add(e.id);
        const ts = Date.parse(e.at);
        if (!Number.isFinite(ts) || now - ts <= 30_000) {
          hasFreshEvent = true;
          if (!freshSource && e.source) freshSource = e.source;
        }
      }
    }
    if (hasFreshApproval || hasFreshEvent) {
      void invoke("native_request", {
        method: "extension",
        params: {
          method: "motchi.bubble_hover",
          params: { open: true, autoDismissMs: AUTO_DISMISS_MS, focusAgent: freshSource || "all" },
        },
      }).catch(() => {});
    }
  }, [approvals, islandEvents, unreadEvents, primary, rect]);

  // Clears Husky's top-left blue badge WITHOUT updating clearedAt (so MotchiPillBubble still shows unread messages!).
  const markMessagesRead = useCallback(() => {
    const now = Date.now();
    const hadUnread = unreadEvents.length > 0;
    const prevRead = readLastReadAt();
    if (hadUnread) {
      try {
        window.localStorage.setItem(PREV_READ_AT_KEY, String(prevRead));
      } catch {
        // ignore storage errors
      }
    }
    setReadAt(now);
    const next: Record<string, boolean> = {};
    for (const e of islandEvents) next[e.id] = true;
    if (notice?.id) next[notice.id] = true;
    if (Object.keys(next).length > 0) {
      setDismissedIds(prev => ({ ...prev, ...next }));
    }
    try {
      window.localStorage.setItem(READ_AT_KEY, String(now));
    } catch {
      // ignore storage errors
    }
  }, [islandEvents, notice?.id, unreadEvents.length]);

  const pendingApprovals = approvals;
  const totalCount = pendingApprovals.length + unreadEvents.length;
  const hasApprovals = pendingApprovals.length > 0;

  // Alternate single top-left badge between yellow `!` and amber count while approvals wait
  useEffect(() => {
    if (!hasApprovals) {
      setBadgeShowBang(true);
      return;
    }
    if (motion === "reduced") {
      setBadgeShowBang(true);
      return;
    }
    const timer = window.setInterval(() => setBadgeShowBang(v => !v), 1800);
    return () => window.clearInterval(timer);
  }, [hasApprovals, motion]);

  useEffect(() => () => {
    window.clearTimeout(hoverTimerRef.current);
  }, []);

  useLayoutEffect(() => {
    let stripEl: Element | null = null;
    let resizeObs: ResizeObserver | null = null;
    let attrObs: MutationObserver | null = null;
    let surfaceObs: MutationObserver | null = null;
    const clearStripObservers = () => {
      stripEl = null;
      resizeObs?.disconnect();
      resizeObs = null;
      attrObs?.disconnect();
      attrObs = null;
    };
    const update = () => {
      if (document.hidden) return;
      if (mode === "notch" && isTauri() && !geometry) { clearStripObservers(); setRect(null); return; }
      const strip = document.querySelector(".hud-resting-strip");
      if (!strip) { clearStripObservers(); setRect(null); return; }
      if (strip !== stripEl) {
        stripEl = strip;
        resizeObs?.disconnect();
        attrObs?.disconnect();
        resizeObs = new ResizeObserver(update);
        resizeObs.observe(strip);
        attrObs = new MutationObserver(update);
        attrObs.observe(strip, { attributes: true, attributeFilter: ["style", "class"] });
      }
      const b = strip.getBoundingClientRect();
      const vertical = edge === "left" || edge === "right";
      const notch = mode === "notch" ? cameraCutout ?? b : null;
      let flipped = false;
      let left: number;
      let top: number;
      let pillW = 46;
      let pillH = 32;
      if (notch) {
        left = notch.x - 52;
        top = left < 2 ? notch.y + notch.height + 6 : notch.y + (notch.height - 32) / 2;
      } else if (vertical) {
        // Flush 1:1 width with the Simple Mode vertical pill strip
        pillW = Math.max(28, Math.round(b.width));
        pillH = pillW;
        left = b.x;
        if (b.y - pillH - 6 >= 2) {
          top = b.y - pillH - 6;
        } else {
          top = b.y + b.height + 6;
          flipped = true;
        }
      } else {
        left = b.x - 52;
        top = b.y + (b.height - 32) / 2;
      }
      const x = Math.max(2, Math.min(innerWidth - pillW - 2, left));
      const y = Math.max(2, Math.min(innerHeight - pillH - 2, top));
      setRect(previous => (
        previous?.x === x &&
        previous?.y === y &&
        previous?.width === pillW &&
        previous?.height === pillH &&
        previous?.vertical === (vertical && !notch) &&
        previous?.stripLeft === b.x &&
        previous?.stripRight === b.x + b.width &&
        previous?.stripWidth === b.width &&
        previous?.flipped === flipped
          ? previous
          : {
              x,
              y,
              width: pillW,
              height: pillH,
              vertical: vertical && !notch,
              stripLeft: b.x,
              stripRight: b.x + b.width,
              stripWidth: b.width,
              flipped,
            }
      ));
    };
    update();
    if (document.body) {
      surfaceObs = new MutationObserver(() => {
        if (stripEl?.isConnected && document.querySelector(".hud-resting-strip") === stripEl) return;
        update();
      });
      surfaceObs.observe(document.body, { childList: true, subtree: true });
    }
    window.addEventListener("resize", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      surfaceObs?.disconnect();
      clearStripObservers();
      window.removeEventListener("resize", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, [edge, mode, cameraCutout, Boolean(geometry)]);

  // Unified atomic generation-stamped hover bridge between Husky, Main Pill, and Liquid Glass bubble
  useEffect(() => {
    if (!rect || !isTauri() || !primary || !nativePointer) return;
    if (!nativePointer.inside || !nativePointer.point) {
      window.clearTimeout(hoverTimerRef.current);
      if (pointerZoneRef.current === "husky") {
        pointerZoneRef.current = "none";
        pet.current?.setHover(false);
        void invoke("native_request", {
          method: "extension",
          params: { method: "motchi.bubble_hover", params: { open: false, onlyIfUnpinned: true, delayMs: HOVER_LEAVE_DELAY_MS } },
        }).catch(() => {});
      } else if (pointerZoneRef.current !== "none") {
        pointerZoneRef.current = "none";
        pet.current?.setHover(false);
      }
      return;
    }
    const { x, y } = nativePointer.point;
    const hit = document.elementFromPoint(x, y);
    const onHusky = Boolean(hit?.closest(".motchi-dock-target"));
    const onStrip = !onHusky && Boolean(hit?.closest(".hud-resting-strip"));

    if (onHusky && pointerZoneRef.current !== "husky") {
      pointerZoneRef.current = "husky";
      pet.current?.setHover(true);
      markMessagesRead();
      window.clearTimeout(hoverTimerRef.current);
      void invoke("native_request", {
        method: "extension",
        params: { method: "motchi.bubble_hover", params: { keepAlive: true } },
      }).catch(() => {});
      hoverTimerRef.current = window.setTimeout(() => {
        void invoke("native_request", {
          method: "extension",
          params: { method: "motchi.bubble_hover", params: { open: true } },
        }).catch(() => {});
      }, HOVER_OPEN_DELAY_MS);
    } else if (onStrip && pointerZoneRef.current !== "strip") {
      pointerZoneRef.current = "strip";
      pet.current?.setHover(false);
      window.clearTimeout(hoverTimerRef.current);
      void invoke("native_request", {
        method: "extension",
        params: { method: "motchi.bubble_hover", params: { open: false, onlyIfUnpinned: true, delayMs: 0 } },
      }).catch(() => {});
    } else if (!onHusky && !onStrip && pointerZoneRef.current !== "none") {
      const wasHusky = pointerZoneRef.current === "husky";
      pointerZoneRef.current = "none";
      pet.current?.setHover(false);
      window.clearTimeout(hoverTimerRef.current);
      if (wasHusky) {
        void invoke("native_request", {
          method: "extension",
          params: { method: "motchi.bubble_hover", params: { open: false, onlyIfUnpinned: true, delayMs: HOVER_LEAVE_DELAY_MS } },
        }).catch(() => {});
      }
    }
  }, [nativePointer, rect, primary, markMessagesRead]);

  useEffect(() => {
    if (!rect || !isTauri() || !primary || !geometry || (geometry.coordinateSpace !== "global-logical-top-left" && /Mac/.test(navigator.platform))) return;
    let cancelled = false, busy = false, timer: ReturnType<typeof setInterval> | null = null;
    const heartbeat = async () => {
      if (document.hidden || busy) return; busy = true;
      try {
        const state = await invoke<{ expanded?: boolean; characterOwner?: string; engaged?: boolean; petState?: string; character?: string; microphone?: boolean; motion?: string; notice?: { id: string; source: string; at: string; title?: string; message?: string; kind?: string } }>(
          "native_request",
          {
            method: "extension",
            params: {
              method: "motchi.anchor",
              params: {
                x: rect.x + geometry.canvas.x,
                y: rect.y + geometry.canvas.y,
                stripLeft: rect.stripLeft + geometry.canvas.x,
                stripRight: rect.stripRight + geometry.canvas.x,
                stripWidth: rect.stripWidth,
                edge,
                look,
                characterOwner: "hud",
                window: getCurrentWindow().label,
              },
            },
          },
        );
        if (!cancelled) {
          lastLease.current = performance.now(); setLeaseLost(false); setOwnsPet(state.characterOwner === "hud"); setEngaged(!!state.engaged);
          if (state.expanded || (opening.current && performance.now() - opening.current >= 3000)) {
            opening.current = 0; pet.current?.setEngaged(!!state.engaged);
          }
          setExpanded(!!state.expanded); setNotice(state.notice || null); setPetState(state.petState || "idle"); setMotion(state.motion || "system");
        }
      } catch { if (!cancelled && performance.now() - lastLease.current > 2000) setLeaseLost(true); }
      finally { busy = false; }
    };
    const syncHeartbeat = () => {
      if (timer) { clearInterval(timer); timer = null; }
      if (!document.hidden) {
        void heartbeat();
        timer = setInterval(() => void heartbeat(), 2500);
      }
    };
    syncHeartbeat();
    document.addEventListener("visibilitychange", syncHeartbeat);
    return () => { cancelled = true; if (timer) clearInterval(timer); document.removeEventListener("visibilitychange", syncHeartbeat); };
  }, [rect, edge, geometry, primary, look.appearance, look.solidTransparency, look.panelWidth, look.layoutDensity]);

  useLayoutEffect(() => {
    if (!petNode.current) return;
    const mounted = window.MotchiPet.mount(petNode.current, { compact: true }); pet.current = mounted;
    mounted.setReducedMotion(motion === "reduced"); mounted.setPaused(leaseLost || (expanded && !ownsPet));
    return () => { mounted.destroy(); pet.current = null; };
  }, [!!rect, primary]);

  useEffect(() => { pet.current?.setReducedMotion(motion === "reduced"); pet.current?.setPaused(leaseLost || (expanded && !ownsPet)); }, [motion, expanded, ownsPet, leaseLost]);

  const effectivePetState = hasApprovals ? "question" : unreadEvents.length > 0 && petState === "idle" ? "listening" : petState;
  useEffect(() => {
    if (pet.current && pet.current.state !== effectivePetState) pet.current.setState(effectivePetState);
    if (!opening.current) pet.current?.setEngaged(engaged || totalCount > 0);
  }, [effectivePetState, expanded, engaged, totalCount, !!rect]);

  const [friendFlight, setFriendFlight] = useState(0);
  const flightTimerRef = useRef<number | undefined>(undefined);
  useEffect(() => {
    const trigger = () => {
      window.clearTimeout(flightTimerRef.current);
      setFriendFlight(Date.now());
      flightTimerRef.current = window.setTimeout(() => setFriendFlight(0), 1900);
    };
    const onStorage = (ev: StorageEvent) => {
      if (ev.key === "motchi-friend-plane-flight" && ev.newValue) trigger();
    };
    window.addEventListener("storage", onStorage);
    window.addEventListener("motchi-friend-plane-flight", trigger);
    return () => {
      window.clearTimeout(flightTimerRef.current);
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("motchi-friend-plane-flight", trigger);
    };
  }, []);

  if (!rect || !primary) return null;

  const openPillBubble = () => {
    window.clearTimeout(hoverTimerRef.current);
    markMessagesRead();
    if (!isTauri()) { setIssue("Open the native Motchi Hub to talk."); return; }
    if ((opening.current && performance.now() - opening.current < 3000) || (expanded && engaged)) return;
    const attempt = performance.now(); opening.current = attempt; setIssue(""); pet.current?.setEngaged(true);
    if (!ownsPet) setExpanded(true);
    void invoke<{ bubble?: boolean; workbench?: boolean; closed?: boolean }>("native_request", { method: "extension", params: { method: "motchi.open", params: { fromDock: true } } }).then(result => {
      if ((result.bubble || result.workbench) && opening.current === attempt) {
        opening.current = 0; setExpanded(false); setEngaged(false); pet.current?.setEngaged(totalCount > 0);
      }
    }).catch(e => {
      if (opening.current !== attempt) return;
      opening.current = 0; pet.current?.setEngaged(engaged || totalCount > 0); setExpanded(false); setIssue(String(e));
    });
  };

  const active = expanded || engaged || totalCount > 0 || petState !== "idle";
  const countLabel = totalCount > 99 ? "99+" : String(totalCount);
  const showSingleBadge = totalCount > 0;
  const showingBang = hasApprovals && badgeShowBang;
  const petPad = rect.vertical ? 3 : 0;

  const flightKeyframes = `@keyframes motchiPlaneLeft{0%{opacity:0;transform:scale(.4) rotate(45deg)}15%{opacity:1;transform:scale(1) translate(16px,0) rotate(45deg)}45%{opacity:1;transform:translate(78px,-6px) rotate(30deg)}100%{opacity:0;transform:translate(110px,-140px) rotate(-20deg)}}@keyframes motchiPlaneRight{0%{opacity:0;transform:scale(.4) rotate(-135deg)}15%{opacity:1;transform:scale(1) translate(-16px,0) rotate(-135deg)}45%{opacity:1;transform:translate(-78px,-6px) rotate(-120deg)}100%{opacity:0;transform:translate(-110px,-140px) rotate(-70deg)}}@keyframes motchiPlaneTop{0%{opacity:0;transform:scale(.4) rotate(135deg)}22%{opacity:1;transform:scale(1) translate(0,54px) rotate(135deg)}52%{opacity:1;transform:translate(44px,72px) rotate(45deg)}78%{opacity:1;transform:translate(64px,28px) rotate(-45deg)}100%{opacity:0;transform:translate(64px,-12px) rotate(-45deg)}}@keyframes motchiPlaneBottom{0%{opacity:0;transform:scale(.4) rotate(-45deg)}18%{opacity:1;transform:scale(1) translate(0,-20px) rotate(-45deg)}100%{opacity:0;transform:translate(0,-160px) rotate(-45deg)}}`;
  const planeAnim = edge === "left" ? "motchiPlaneLeft" : edge === "right" ? "motchiPlaneRight" : edge === "top" ? "motchiPlaneTop" : "motchiPlaneBottom";

  return (
    <>
      <style>{`
        @keyframes motchiBreathe{0%,100%{transform:translateY(0) scaleY(1)}50%{transform:translateY(-1px) scaleY(1.035)}}
        @keyframes motchiTail{0%,100%{transform:rotate(-4deg)}50%{transform:rotate(5deg)}}
        @keyframes motchiBadgePop{0%{opacity:0.4;transform:scale(0.8)}100%{opacity:1;transform:scale(1)}}
        .motchi-dock-target>svg{overflow:visible;transform-origin:center bottom}
        .motchi-dock-target:hover>svg,.motchi-dock-target[data-active=true]>svg{animation:motchiBreathe 4.8s ease-in-out infinite}
        .motchi-dock-target:hover .motchi-rest-tail{animation:motchiTail .5s ease-in-out infinite;transform-origin:77px 45px}
        .motchi-dock-target[data-motion=reduced] *{animation:none!important}
        @media(prefers-reduced-motion:reduce){.motchi-dock-target *{animation:none!important}}
        ${flightKeyframes}
      `}</style>

      <button
        ref={btnRef}
        type="button"
        data-motion={motion}
        data-active={active}
        className="motchi-dock-target"
        aria-label={hasApprovals ? `Talk with Motchi — ${pendingApprovals.length} approval waiting` : totalCount > 0 ? `Talk with Motchi — ${totalCount} updates` : "Talk with Motchi"}
        title={issue || (hasApprovals ? `${pendingApprovals.length} approval waiting` : "Talk with Motchi")}
        style={{
          position: "absolute",
          left: rect.x,
          top: rect.y,
          width: rect.width,
          height: rect.height,
          zIndex: 20,
          border: 0,
          borderRadius: rect.vertical ? 999 : 16,
          padding: 0,
          display: "grid",
          placeItems: "center",
          background: fill,
          boxShadow: `inset 0 0 0 1px ${outline}, ${shadow}`,
          cursor: "pointer",
          overflow: "visible",
          opacity: leaseLost || (expanded && !ownsPet) ? 0 : 1,
          pointerEvents: leaseLost || (expanded && !ownsPet) ? "none" : "auto",
          transition: "transform 0.2s cubic-bezier(0.2, 0.8, 0.2, 1), opacity 0.2s ease",
        }}
        onPointerEnter={() => {
          pet.current?.setHover(true);
          markMessagesRead();
          if (!nativePointer) {
            window.clearTimeout(hoverTimerRef.current);
            void invoke("native_request", {
              method: "extension",
              params: { method: "motchi.bubble_hover", params: { keepAlive: true } },
            }).catch(() => {});
            hoverTimerRef.current = window.setTimeout(() => {
              void invoke("native_request", {
                method: "extension",
                params: { method: "motchi.bubble_hover", params: { open: true } },
              }).catch(() => {});
            }, HOVER_OPEN_DELAY_MS);
          }
        }}
        onPointerLeave={() => {
          pet.current?.setHover(false);
          if (!nativePointer) {
            window.clearTimeout(hoverTimerRef.current);
            void invoke("native_request", {
              method: "extension",
              params: { method: "motchi.bubble_hover", params: { open: false, onlyIfUnpinned: true, delayMs: HOVER_LEAVE_DELAY_MS } },
            }).catch(() => {});
          }
        }}
        onFocus={() => pet.current?.setHover(true)}
        onBlur={() => pet.current?.setHover(false)}
        onClick={openPillBubble}
      >
        <span
          ref={petNode}
          className="motchi-husky"
          style={{
            display: "block",
            width: Math.max(22, rect.width - petPad * 2),
            height: Math.max(22, rect.height - petPad * 2),
          }}
        />

        {/* Single synchronized top-left badge: alternates yellow `!` <-> amber count for approvals, or blue count for messages */}
        {showSingleBadge && (
          <span
            key={showingBang ? "bang" : countLabel}
            aria-hidden="true"
            style={{
              position: "absolute",
              left: -4,
              top: -5,
              minWidth: 15,
              height: 15,
              padding: showingBang ? 0 : "0 4px",
              borderRadius: 999,
              background: showingBang ? "#ffd23f" : hasApprovals ? approvalAccent : msgAccent,
              color: showingBang ? "#000000" : badgeInk,
              fontSize: showingBang ? 10 : 9.5,
              fontWeight: showingBang ? 900 : 700,
              lineHeight: "15px",
              textAlign: "center",
              fontVariantNumeric: "tabular-nums",
              boxShadow: "0 2px 6px rgba(0,0,0,0.34), 0 0 0 1px rgba(0,0,0,0.28)",
              animation: motion === "reduced" ? "none" : "motchiBadgePop 0.24s cubic-bezier(0.2, 0.8, 0.2, 1) both",
            }}
          >
            {showingBang ? "!" : countLabel}
          </span>
        )}
      </button>

      {friendFlight > 0 && (
        <span
          key={friendFlight}
          aria-hidden="true"
          style={{
            position: "absolute",
            left: rect.x + Math.round(rect.width / 2) - 10,
            top: rect.y + Math.round(rect.height / 2) - 10,
            zIndex: 45,
            pointerEvents: "none",
            color: "#6cd8ac",
            filter: "drop-shadow(0 0 6px rgba(61,220,132,0.65))",
            animation: `${planeAnim} 1.75s cubic-bezier(0.2, 0.8, 0.2, 1) forwards`,
          }}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round">
            <path d="m3 11 18-8-7 18-3-7-8-3Zm8 3L21 3" />
          </svg>
        </span>
      )}
    </>
  );
}
