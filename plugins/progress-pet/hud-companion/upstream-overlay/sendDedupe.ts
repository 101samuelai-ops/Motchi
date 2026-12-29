/**
 * Frontend duplicate-send prevention helpers for Motchi Hub v3.
 * Guards against:
 *   1. React async `sending` state races (double Enter / rapid click).
 *   2. IME composition Enter misfires (Chinese/Japanese/Korean input).
 *   3. `You` + `You sending…` overlap when a snapshot refreshes before `finally`.
 *   4. Cross-thread `motchi:enquiry` event bleed (`general` <-> `motchi-general-chat`).
 */

export interface DedupeTurn {
  id: string;
  requestId?: string;
  generationId?: string;
  question?: string;
}

export interface PendingTurn {
  thread: string;
  question: string;
  requestId?: string;
}

export function normalizeQuestionText(text: string): string {
  return String(text ?? "").trim().replace(/\s+/g, " ");
}

export function canonicalThreadKey(thread: string | null | undefined): string {
  const key = String(thread ?? "").trim();
  if (!key || key === "general" || key === "motchi-general-chat") {
    return "general";
  }
  return key;
}

export function isEventForThread(eventThread: string | null | undefined, activeThread: string): boolean {
  if (!eventThread) return false;
  return canonicalThreadKey(eventThread) === canonicalThreadKey(activeThread);
}

export function isComposingEvent(
  event: { isComposing?: boolean; keyCode?: number; nativeEvent?: { isComposing?: boolean; keyCode?: number } } | null | undefined,
): boolean {
  if (!event) return false;
  const native = event.nativeEvent ?? event;
  return Boolean(native.isComposing || native.keyCode === 229);
}

export interface SendGuard {
  isBusy: () => boolean;
  tryAcquire: (thread: string, text: string, requestId?: string) => { ok: true; requestId: string } | { ok: false; reason: "busy" | "empty" | "duplicate" };
  release: (requestId?: string) => void;
}

/**
 * Synchronous ref-safe send lock preventing rapid double-Enter / double-click dispatches
 * before React re-renders `sending === true`.
 */
export function createSendGuard(dedupeWindowMs = 1500): SendGuard {
  let activeRequestId: string | null = null;
  let lastSig = "";
  let lastAt = 0;

  return {
    isBusy: () => activeRequestId !== null,
    tryAcquire(thread: string, text: string, requestId?: string) {
      const norm = normalizeQuestionText(text);
      if (!norm) return { ok: false, reason: "empty" };
      if (activeRequestId !== null) return { ok: false, reason: "busy" };
      const now = Date.now();
      const sig = `${canonicalThreadKey(thread)}::${norm}`;
      if (sig === lastSig && now - lastAt < dedupeWindowMs) {
        return { ok: false, reason: "duplicate" };
      }
      const rid = requestId || `req-${now}-${Math.random().toString(36).slice(2, 8)}`;
      activeRequestId = rid;
      lastSig = sig;
      lastAt = now;
      return { ok: true, requestId: rid };
    },
    release(requestId?: string) {
      if (!requestId || activeRequestId === requestId) {
        activeRequestId = null;
      }
    },
  };
}

/**
 * Prevent rendering a duplicate optimistic `You sending…` bubble once the saved snapshot
 * already contains that exact turn (by requestId/generationId or trailing matching text).
 */
export function shouldRenderPendingTurn(
  turns: DedupeTurn[] | null | undefined,
  pendingTurn: PendingTurn | null | undefined,
  effectiveThread: string,
): boolean {
  if (!pendingTurn) return false;
  if (canonicalThreadKey(pendingTurn.thread) !== canonicalThreadKey(effectiveThread)) return false;
  const list = Array.isArray(turns) ? turns : [];
  if (list.length === 0) return true;

  if (pendingTurn.requestId) {
    const hasId = list.some(
      (t) =>
        t.id === pendingTurn.requestId ||
        t.requestId === pendingTurn.requestId ||
        t.generationId === pendingTurn.requestId,
    );
    if (hasId) return false;
  }

  const normPending = normalizeQuestionText(pendingTurn.question);
  if (!normPending) return false;
  const tail = list.slice(-2);
  return !tail.some((t) => normalizeQuestionText(t.question || "") === normPending);
}
