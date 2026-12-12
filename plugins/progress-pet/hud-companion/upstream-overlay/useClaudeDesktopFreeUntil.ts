import { useEffect, useState } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import type { Snapshot } from "@agent-hud/protocol";

export function useClaudeDesktopFreeUntil(snapshot: Snapshot): number | null {
  const [until, setUntil] = useState<number | null>(null);
  const enabled = snapshot.mode === "live" && !snapshot.status?.paused &&
    snapshot.providers.some((provider) => provider.id === "claude" && provider.enabled);
  useEffect(() => {
    if (!enabled || !isTauri() || !/Mac/.test(navigator.platform)) return;
    let disposed = false;
    let busy = false;
    let timer: ReturnType<typeof setInterval> | null = null;
    async function refresh() {
      if (document.hidden || busy) return;
      busy = true;
      try {
        const result = await invoke<number | null>("native_request", {
          method: "extension",
          params: { method: "motchi.claude-free-downtime", params: {} },
        });
        if (!disposed) setUntil(result !== null && result > Date.now() ? result : null);
      } catch {
        if (!disposed) setUntil(null);
      } finally {
        busy = false;
      }
    }
    const sync = () => {
      if (timer) { clearInterval(timer); timer = null; }
      if (!document.hidden) {
        void refresh();
        timer = setInterval(() => void refresh(), 15_000);
      }
    };
    sync();
    document.addEventListener("visibilitychange", sync);
    return () => {
      disposed = true;
      if (timer) clearInterval(timer);
      document.removeEventListener("visibilitychange", sync);
      setUntil(null);
    };
  }, [enabled]);
  return isTauri() ? (enabled ? until : null) : (snapshot.claudeDesktopFreeUntil ?? null);
}
