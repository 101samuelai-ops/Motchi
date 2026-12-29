// LOCKED-UI: chat-context-menu
// Native macOS vibrancy right-click / ⋯ menu matching Picture 1, wired to real backend RPCs.
import { useEffect, useState } from "react";

export type ChatMenuTarget = {
  threadId: string;
  title: string;
  pinned?: boolean;
  unread?: boolean;
  archived?: boolean;
  x: number;
  y: number;
};

export function ChatContextMenu({
  target,
  onClose,
  onRename,
  onTogglePin,
  onToggleUnread,
  onCopy,
  onFork,
  onSplit,
  onArchive,
  onDelete,
}: {
  target: ChatMenuTarget | null;
  onClose: () => void;
  onRename: (threadId: string) => void;
  onTogglePin: (threadId: string, pinned: boolean) => void;
  onToggleUnread: (threadId: string, unread: boolean) => void;
  onCopy: (threadId: string, format: "markdown" | "compact" | "id") => void;
  onFork: (threadId: string, mode: "full" | "compact") => void;
  onSplit: (threadId: string, side: "right" | "left") => void;
  onArchive: (threadId: string, archived: boolean) => void;
  onDelete: (threadId: string) => void;
}) {
  const [sub, setSub] = useState<"copy" | "fork" | "split" | null>(null);

  useEffect(() => {
    if (!target) return;
    setSub(null);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    const onClick = () => onClose();
    window.addEventListener("keydown", onKey);
    window.addEventListener("click", onClick);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("click", onClick);
    };
  }, [target, onClose]);

  if (!target) return null;

  const left = Math.min(target.x, Math.max(12, window.innerWidth - 220));
  const top = Math.min(target.y, Math.max(12, window.innerHeight - 310));

  return (
    <div
      className="mh3-ctx-menu"
      style={{ left, top }}
      onClick={(e) => e.stopPropagation()}
      onContextMenu={(e) => e.preventDefault()}
    >
      <button
        type="button"
        className="mh3-ctx-item"
        onMouseEnter={() => setSub(null)}
        onClick={() => {
          onRename(target.threadId);
          onClose();
        }}
      >
        <span>Rename</span>
      </button>
      <button
        type="button"
        className="mh3-ctx-item"
        onMouseEnter={() => setSub(null)}
        onClick={() => {
          onTogglePin(target.threadId, !target.pinned);
          onClose();
        }}
      >
        <span>{target.pinned ? "Unpin" : "Pin"}</span>
      </button>
      <button
        type="button"
        className="mh3-ctx-item"
        onMouseEnter={() => setSub(null)}
        onClick={() => {
          onToggleUnread(target.threadId, !target.unread);
          onClose();
        }}
      >
        <span>{target.unread ? "Mark Read" : "Mark Unread"}</span>
      </button>

      <div className="mh3-ctx-sep" />

      <div
        className="mh3-ctx-item"
        onMouseEnter={() => setSub("copy")}
        onClick={() => setSub((prev) => (prev === "copy" ? null : "copy"))}
      >
        <span>Copy</span>
        <span>›</span>
        {sub === "copy" && (
          <div className="mh3-ctx-sub">
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onCopy(target.threadId, "markdown");
                onClose();
              }}
            >
              <span>Copy as Markdown</span>
            </button>
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onCopy(target.threadId, "compact");
                onClose();
              }}
            >
              <span>Copy Compact Memo</span>
            </button>
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onCopy(target.threadId, "id");
                onClose();
              }}
            >
              <span>Copy Chat ID</span>
            </button>
          </div>
        )}
      </div>

      <div
        className="mh3-ctx-item"
        onMouseEnter={() => setSub("fork")}
        onClick={() => setSub((prev) => (prev === "fork" ? null : "fork"))}
      >
        <span>Fork</span>
        <span>›</span>
        {sub === "fork" && (
          <div className="mh3-ctx-sub">
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onFork(target.threadId, "full");
                onClose();
              }}
            >
              <span>Fork Full History</span>
            </button>
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onFork(target.threadId, "compact");
                onClose();
              }}
            >
              <span>Fork Compact Context</span>
            </button>
          </div>
        )}
      </div>

      <div
        className="mh3-ctx-item"
        onMouseEnter={() => setSub("split")}
        onClick={() => setSub((prev) => (prev === "split" ? null : "split"))}
      >
        <span>Split</span>
        <span>›</span>
        {sub === "split" && (
          <div className="mh3-ctx-sub">
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onSplit(target.threadId, "right");
                onClose();
              }}
            >
              <span>Split Right</span>
            </button>
            <button
              type="button"
              className="mh3-ctx-item"
              onClick={() => {
                onSplit(target.threadId, "left");
                onClose();
              }}
            >
              <span>Split Left</span>
            </button>
          </div>
        )}
      </div>

      <div className="mh3-ctx-sep" />

      <button
        type="button"
        className="mh3-ctx-item"
        onMouseEnter={() => setSub(null)}
        onClick={() => {
          onArchive(target.threadId, !target.archived);
          onClose();
        }}
      >
        <span>{target.archived ? "Unarchive" : "Archive"}</span>
      </button>
      <button
        type="button"
        className="mh3-ctx-item is-danger"
        onMouseEnter={() => setSub(null)}
        onClick={() => {
          onDelete(target.threadId);
          onClose();
        }}
      >
        <span>Delete</span>
      </button>
    </div>
  );
}
