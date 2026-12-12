export const SWIPE_REVEAL_PX = 14;
export const SWIPE_COMMIT_PX = 56;
export const SWIPE_MAX_PX = 96;
export const TRACKPAD_COMMIT_DELTA = -72;
export const TRACKPAD_LOCK_QUIET_MS = 320;
export const TRACKPAD_MIN_LOCK_MS = 450;
export const TRACKPAD_IDLE_RESET_MS = 220;

export type SwipeGesture = {
  id: number;
  startX: number;
  startY: number;
  aborted: boolean;
  maxX: number;
};

export type WheelSwipeState = {
  sum: number;
  timer?: number;
  locked: boolean;
  committedAt: number;
};

export function resetWheelSwipeState(w: WheelSwipeState) {
  if (w.timer !== undefined) {
    clearTimeout(w.timer);
    w.timer = undefined;
  }
  w.sum = 0;
  w.locked = false;
  w.committedAt = 0;
}

export function beginPointerSwipe(id: number, clientX: number, clientY: number): SwipeGesture {
  return { id, startX: clientX, startY: clientY, aborted: false, maxX: 0 };
}

export function movePointerSwipe(
  g: SwipeGesture,
  clientX: number,
  clientY: number,
): { aborted: boolean; dragging: boolean; dragX: number } {
  const dx = clientX - g.startX;
  const dy = clientY - g.startY;
  if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx) * 0.75) {
    g.aborted = true;
    return { aborted: true, dragging: false, dragX: 0 };
  }
  if (dx >= SWIPE_REVEAL_PX) {
    g.maxX = Math.max(g.maxX, dx);
    return { aborted: false, dragging: true, dragX: Math.min(SWIPE_MAX_PX, dx) };
  }
  return { aborted: false, dragging: false, dragX: 0 };
}

export function shouldCommitPointerSwipe(commitX: number, dy: number): boolean {
  return commitX >= SWIPE_COMMIT_PX && Math.abs(commitX) > Math.abs(dy) * 1.8;
}

export type WheelStepResult = {
  action: "ignore" | "update" | "commit" | "locked";
  dragX: number;
  dragging: boolean;
  scheduleMs?: number;
  unlockTimer?: boolean;
};

export function stepWheelSwipe(
  w: WheelSwipeState,
  deltaX: number,
  deltaY: number,
  nowMs: number,
): WheelStepResult {
  if (Math.abs(deltaX) <= 4 || Math.abs(deltaX) <= Math.abs(deltaY) * 2.5) {
    return { action: "ignore", dragX: 0, dragging: false };
  }
  // Suppress inertial momentum bursts within the same horizontal trackpad swipe.
  if (w.locked || nowMs - w.committedAt < TRACKPAD_MIN_LOCK_MS) {
    return { action: "locked", dragX: 0, dragging: false, scheduleMs: TRACKPAD_LOCK_QUIET_MS, unlockTimer: true };
  }
  if (deltaX >= 0) {
    if (w.sum >= 0) return { action: "ignore", dragX: 0, dragging: false };
    w.sum = Math.min(0, w.sum + deltaX);
    const dragX = Math.min(SWIPE_MAX_PX, Math.abs(w.sum));
    return { action: "update", dragX, dragging: dragX > 0, scheduleMs: TRACKPAD_IDLE_RESET_MS, unlockTimer: false };
  }
  w.sum += deltaX;
  if (w.sum <= TRACKPAD_COMMIT_DELTA) {
    w.sum = 0;
    w.locked = true;
    w.committedAt = nowMs;
    return { action: "commit", dragX: 0, dragging: false, scheduleMs: TRACKPAD_LOCK_QUIET_MS, unlockTimer: true };
  }
  return {
    action: "update",
    dragX: Math.min(SWIPE_MAX_PX, Math.abs(w.sum)),
    dragging: true,
    scheduleMs: TRACKPAD_IDLE_RESET_MS,
    unlockTimer: false,
  };
}
