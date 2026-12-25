import { useEffect, useRef, useState } from "react";
import motchiIcon from "./motchi-hub-icon.png";
import {
  Archive,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Ellipsis,
  ExternalLink,
  Folder,
  FolderOpen,
  GitBranch,
  ListChecks,
  Mail,
  MessageCircle,
  MessageSquare,
  Network,
  Pencil,
  Pin,
  Plus,
  Settings,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  SWIPE_REVEAL_PX,
  beginPointerSwipe,
  movePointerSwipe,
  resetWheelSwipeState,
  shouldCommitPointerSwipe,
  stepWheelSwipe,
  type SwipeGesture,
  type WheelSwipeState,
} from "./sidebar-swipe";

export type NavChat = {
  id: string;
  title: string;
  projectId?: string;
  contextPct: number | null;
  pinned?: boolean;
  unread?: boolean;
  archived?: boolean;
};

export type SidebarChatAction =
  | { type: "rename"; chat: NavChat }
  | { type: "toggle_pin"; chat: NavChat }
  | { type: "toggle_unread"; chat: NavChat }
  | { type: "move_project"; chat: NavChat; projectId: string }
  | { type: "branch"; chat: NavChat }
  | { type: "copy"; chat: NavChat }
  | { type: "open_new_window"; chat: NavChat }
  | { type: "toggle_archive"; chat: NavChat }
  | { type: "delete"; chat: NavChat };

export function ContextRing({ pct, showNumber = true, detail }: { pct: number | null | undefined; showNumber?: boolean; detail?: string }) {
  const safePct = typeof pct === "number" && Number.isFinite(pct) ? pct : 0;
  const clamped = Math.max(0, Math.min(100, Math.round(safePct)));
  const band = clamped <= 30 ? "green" : clamped <= 60 ? "yellow" : "red";
  const color = band === "green" ? "#34d399" : band === "yellow" ? "#fbbf24" : "#fb7185";
  const labelClass = band === "green" ? "is-green" : band === "yellow" ? "is-yellow" : "is-red";
  return (
    <span
      className="ctx-ring-badge"
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={clamped}
      aria-label={detail || `Context usage ${clamped}% (${band})`}
      title={detail || `Context usage ${clamped}%`}
    >
      <svg className="ctx-ring-svg" viewBox="0 0 32 32" aria-hidden="true">
        <circle className="ctx-ring-track" cx="16" cy="16" r="13" />
        {clamped > 0 && (
          <circle
            className="ctx-ring-fill"
            cx="16"
            cy="16"
            r="13"
            pathLength={100}
            stroke={color}
            strokeDasharray={`${clamped} 100`}
          />
        )}
      </svg>
      {showNumber && <span className={`ctx-ring-center ${labelClass}`} aria-hidden="true">{clamped}%</span>}
    </span>
  );
}

function ChatNavRow({
  chat,
  inProjectFolder,
  selected,
  projects,
  menuOpen,
  onToggleMenu,
  onCloseMenu,
  onSelect,
  onAction,
}: {
  chat: NavChat;
  inProjectFolder: boolean;
  selected: boolean;
  projects: { id: string; name: string }[];
  menuOpen: boolean;
  onToggleMenu: () => void;
  onCloseMenu: () => void;
  onSelect: () => void;
  onAction: (action: SidebarChatAction) => void;
}) {
  const [dragX, setDragX] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [projectMenuOpen, setProjectMenuOpen] = useState(false);
  const rowRef = useRef<HTMLDivElement>(null);
  const menuBtnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const [menuPos, setMenuPos] = useState<{ left: number; top?: number; bottom?: number }>({ left: 8, top: 8 });
  const gestureRef = useRef<SwipeGesture | null>(null);
  const wheelRef = useRef<WheelSwipeState>({ sum: 0, locked: false, committedAt: 0 });
  const swallowClickRef = useRef(false);

  useEffect(() => () => {
    resetWheelSwipeState(wheelRef.current);
  }, []);

  useEffect(() => {
    if (!menuOpen) {
      setProjectMenuOpen(false);
      return;
    }
    const onPointerDown = (event: MouseEvent) => {
      if (rowRef.current && !rowRef.current.contains(event.target as Node)) {
        onCloseMenu();
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseMenu();
        menuBtnRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen, onCloseMenu]);

  useEffect(() => {
    if (!menuOpen) return;
    const btnRect = menuBtnRef.current?.getBoundingClientRect();
    if (btnRect) {
      const left = Math.max(8, Math.min(window.innerWidth - 208, btnRect.right - 196));
      if (btnRect.bottom + 270 > window.innerHeight && btnRect.top > 200) {
        setMenuPos({ left, bottom: Math.max(8, window.innerHeight - btnRect.top + 4) });
      } else {
        setMenuPos({ left, top: Math.min(window.innerHeight - 180, btnRect.bottom + 4) });
      }
    }
    const first = menuRef.current?.querySelector<HTMLElement>('[role="menuitem"]');
    first?.focus();
  }, [menuOpen]);

  function finishGesture(commitX: number, dy: number) {
    setDragging(false);
    setDragX(0);
    if (shouldCommitPointerSwipe(commitX, dy)) {
      swallowClickRef.current = true;
      window.setTimeout(() => { swallowClickRef.current = false; }, 120);
      onAction({ type: "delete", chat });
    }
  }

  function handleMenuKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (!menuRef.current) return;
    const items = Array.from(menuRef.current.querySelectorAll<HTMLElement>('[role="menuitem"]'));
    if (!items.length) return;
    const idx = items.indexOf(document.activeElement as HTMLElement);
    if (event.key === "ArrowDown") {
      event.preventDefault();
      items[(idx + 1) % items.length]?.focus();
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      items[(idx - 1 + items.length) % items.length]?.focus();
    }
  }

  function fireAction(action: SidebarChatAction, keepMenu = false) {
    if (!keepMenu) {
      onCloseMenu();
      menuBtnRef.current?.focus();
    }
    onAction(action);
  }

  return (
    <div
      ref={rowRef}
      className={`nav-chat-swipe-wrap ${menuOpen ? "is-menu-open" : ""}`}
      data-chat-id={chat.id}
    >
      {dragX >= SWIPE_REVEAL_PX && (
        <div className="nav-swipe-delete-bg" aria-hidden="true">
          <Trash2 size={12} aria-hidden="true" />
          <span>Delete</span>
        </div>
      )}
      <div
        className={`nav-chat-row ${selected ? "is-selected" : ""} ${chat.pinned ? "is-pinned" : ""} ${chat.unread ? "is-unread" : ""} ${dragging ? "is-swiping" : ""}`}
        style={dragX > 0 ? { transform: `translateX(${dragX}px)` } : undefined}
        onPointerDown={e => {
          if (e.button !== 0 || (e.target as HTMLElement).closest(".nav-chat-menu-btn, .nav-chat-menu")) return;
          gestureRef.current = beginPointerSwipe(e.pointerId, e.clientX, e.clientY);
        }}
        onPointerMove={e => {
          const g = gestureRef.current;
          if (!g || g.id !== e.pointerId || g.aborted) return;
          const step = movePointerSwipe(g, e.clientX, e.clientY);
          setDragging(step.dragging);
          setDragX(step.dragX);
        }}
        onPointerUp={e => {
          const g = gestureRef.current;
          gestureRef.current = null;
          if (!g || g.id !== e.pointerId || g.aborted) {
            setDragging(false);
            setDragX(0);
            return;
          }
          finishGesture(e.clientX - g.startX, e.clientY - g.startY);
        }}
        onPointerCancel={() => {
          gestureRef.current = null;
          setDragging(false);
          setDragX(0);
        }}
        onTouchStart={e => {
          if (e.touches.length !== 1 || (e.target as HTMLElement).closest(".nav-chat-menu-btn, .nav-chat-menu")) return;
          const t = e.touches[0];
          gestureRef.current = beginPointerSwipe(-99, t.clientX, t.clientY);
        }}
        onTouchMove={e => {
          const g = gestureRef.current;
          if (!g || g.id !== -99 || g.aborted || !e.touches[0]) return;
          const t = e.touches[0];
          const step = movePointerSwipe(g, t.clientX, t.clientY);
          setDragging(step.dragging);
          setDragX(step.dragX);
        }}
        onTouchEnd={e => {
          const g = gestureRef.current;
          if (!g || g.id !== -99) return;
          gestureRef.current = null;
          const t = e.changedTouches[0];
          if (g.aborted || !t) {
            setDragging(false);
            setDragX(0);
            return;
          }
          finishGesture(t.clientX - g.startX, t.clientY - g.startY);
        }}
        onWheel={e => {
          const w = wheelRef.current;
          const step = stepWheelSwipe(w, e.deltaX, e.deltaY, Date.now());
          if (step.action === "ignore") return;
          if (w.timer !== undefined) {
            clearTimeout(w.timer);
            w.timer = undefined;
          }
          if (step.scheduleMs !== undefined) {
            w.timer = window.setTimeout(() => {
              w.timer = undefined;
              w.sum = 0;
              if (step.unlockTimer) w.locked = false;
              else {
                setDragging(false);
                setDragX(0);
              }
            }, step.scheduleMs);
          }
          setDragging(step.dragging);
          setDragX(step.dragX);
          if (step.action === "commit") {
            swallowClickRef.current = true;
            window.setTimeout(() => { swallowClickRef.current = false; }, 160);
            onAction({ type: "delete", chat });
          }
        }}
      >
        <button
          type="button"
          className={`nav-item ${inProjectFolder ? "folder-chat-item" : ""} ${selected ? "is-selected" : ""}`}
          title={chat.title}
          aria-current={selected ? "page" : undefined}
          onClick={() => {
            if (swallowClickRef.current) {
              swallowClickRef.current = false;
              return;
            }
            onSelect();
          }}
        >
          {!inProjectFolder && <MessageSquare className="nav-icon" aria-hidden="true" />}
          {chat.unread && <span className="nav-chat-unread-dot" role="status" aria-label="Unread" title="Unread" />}
          {chat.pinned && <Pin className="nav-chat-pin-icon" size={11} aria-label="Pinned" />}
          <span className="nav-label">{chat.title}</span>
          <ContextRing pct={chat.contextPct} />
        </button>
        <button
          ref={menuBtnRef}
          type="button"
          className="nav-chat-menu-btn"
          title={`Chat actions for ${chat.title}`}
          aria-label={`Chat actions for ${chat.title}`}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          onClick={e => {
            e.stopPropagation();
            onToggleMenu();
          }}
        >
          <Ellipsis size={13} aria-hidden="true" />
        </button>
      </div>

      {menuOpen && (
        <div
          ref={menuRef}
          className="nav-chat-menu"
          role="menu"
          aria-label={`Actions for ${chat.title}`}
          onKeyDown={handleMenuKeyDown}
          style={{ position: "fixed", left: menuPos.left, top: menuPos.top, bottom: menuPos.bottom, right: "auto" }}
        >
          <button type="button" role="menuitem" className="nav-menu-item" onClick={() => fireAction({ type: "rename", chat })}>
            <Pencil size={13} aria-hidden="true" />
            <span>Rename</span>
          </button>
          <button type="button" role="menuitem" className="nav-menu-item" onClick={() => fireAction({ type: "toggle_pin", chat })}>
            <Pin size={13} aria-hidden="true" />
            <span>{chat.pinned ? "Unpin" : "Pin"}</span>
          </button>
          <button type="button" role="menuitem" className="nav-menu-item" onClick={() => fireAction({ type: "toggle_unread", chat })}>
            <Mail size={13} aria-hidden="true" />
            <span>{chat.unread ? "Mark as read" : "Mark as unread"}</span>
          </button>

          <div className="nav-menu-sep" role="separator" />

          <button
            type="button"
            role="menuitem"
            aria-expanded={projectMenuOpen}
            className="nav-menu-item nav-menu-has-sub"
            onClick={() => setProjectMenuOpen(open => !open)}
          >
            <Folder size={13} aria-hidden="true" />
            <span>Project</span>
            <ChevronRight size={12} className={`nav-menu-caret ${projectMenuOpen ? "is-open" : ""}`} aria-hidden="true" />
          </button>
          {projectMenuOpen && (
            <div className="nav-menu-submenu" role="group" aria-label="Move chat to project">
              {projects.map(p => (
                <button
                  type="button"
                  role="menuitem"
                  key={p.id}
                  className="nav-menu-item is-subitem"
                  onClick={() => fireAction({ type: "move_project", chat, projectId: p.id })}
                >
                  <span className="nav-menu-check" aria-hidden="true">
                    {chat.projectId === p.id ? <Check size={12} /> : null}
                  </span>
                  <span className="nav-label">{p.name}</span>
                </button>
              ))}
              {chat.projectId && (
                <button
                  type="button"
                  role="menuitem"
                  className="nav-menu-item is-subitem"
                  onClick={() => fireAction({ type: "move_project", chat, projectId: "" })}
                >
                  <span className="nav-menu-check" aria-hidden="true" />
                  <span className="nav-label">Remove from project</span>
                </button>
              )}
              {!projects.length && !chat.projectId && (
                <span className="nav-menu-empty">No project folders yet</span>
              )}
            </div>
          )}
          <button type="button" role="menuitem" className="nav-menu-item" onClick={() => fireAction({ type: "branch", chat })}>
            <GitBranch size={13} aria-hidden="true" />
            <span>Branch chat</span>
          </button>
          <button type="button" role="menuitem" className="nav-menu-item" onClick={() => fireAction({ type: "copy", chat })}>
            <Copy size={13} aria-hidden="true" />
            <span>Copy</span>
          </button>
          <button
            type="button"
            role="menuitem"
            className="nav-menu-item"
            onClick={() => fireAction({ type: "open_new_window", chat })}
          >
            <ExternalLink size={13} aria-hidden="true" />
            <span>Open in new window</span>
          </button>

          <div className="nav-menu-sep" role="separator" />

          <button type="button" role="menuitem" className="nav-menu-item" onClick={() => fireAction({ type: "toggle_archive", chat })}>
            <Archive size={13} aria-hidden="true" />
            <span>{chat.archived ? "Unarchive" : "Archive"}</span>
          </button>
          <button type="button" role="menuitem" className="nav-menu-item is-danger" onClick={() => fireAction({ type: "delete", chat })}>
            <Trash2 size={13} aria-hidden="true" />
            <span>Permanently delete</span>
          </button>
        </div>
      )}
    </div>
  );
}

export type PinnedSidebarQuestion = {
  id: string;
  slotId: string;
  agentKey: string;
  agentLabel: string;
  color: string;
  title: string;
};

export function WorkbenchNavigation({
  collapsed,
  toggle,
  newChat,
  openGeneralChat,
  generalSelected,
  generalContextPct,
  projects,
  newProjectChat,
  onOpenProjectGroup,
  onAddProjectFolder,
  onRenameProjectFolder,
  onDeleteProjectFolder,
  activeView,
  showChecklist,
  showSkills,
  showOrchestra,
  orchestraCount,
  skillCount,
  chats,
  thread,
  selectChat,
  deleteChat,
  chatAction,
  settings,
  pinnedQuestions,
  activePinnedQuestionId,
  onSelectPinnedQuestion,
}: {
  collapsed: boolean;
  toggle: () => void;
  newChat: () => void;
  openGeneralChat: () => void;
  generalSelected: boolean;
  generalContextPct: number | null;
  projects: { id: string; name: string }[];
  newProjectChat: (projectId: string) => void;
  onOpenProjectGroup?: (projectId: string) => void;
  onAddProjectFolder?: () => void;
  onRenameProjectFolder?: (project: { id: string; name: string }) => void;
  onDeleteProjectFolder?: (project: { id: string; name: string }) => void;
  activeView: string;
  showChecklist: () => void;
  showSkills: () => void;
  showOrchestra: () => void;
  orchestraCount?: number;
  skillCount: number;
  chats: NavChat[];
  thread: string;
  selectChat: (id: string, projectId?: string) => void;
  deleteChat?: (chat: NavChat) => void;
  chatAction?: (action: SidebarChatAction) => void;
  settings?: () => void;
  pinnedQuestions?: PinnedSidebarQuestion[];
  activePinnedQuestionId?: string | null;
  onSelectPinnedQuestion?: (id: string, rect: DOMRect) => void;
}) {
  const [openFolders, setOpenFolders] = useState<Record<string, boolean>>({});
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const [archivedOpen, setArchivedOpen] = useState(false);
  const [recentOpen, setRecentOpen] = useState(() => {
    try { return JSON.parse(localStorage.getItem("motchi-recent-chats-open") || "true") !== false; }
    catch { return true; }
  });
  const toggleRecent = () => setRecentOpen(prev => {
    const next = !prev;
    try { localStorage.setItem("motchi-recent-chats-open", JSON.stringify(next)); } catch {}
    return next;
  });
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";

  const handleAction = (action: SidebarChatAction) => {
    if (chatAction) {
      chatAction(action);
    } else if (action.type === "delete" && deleteChat) {
      deleteChat(action.chat);
    }
  };

  const renderChatRow = (chat: NavChat, projectId: string, inProjectFolder = false) => (
    <ChatNavRow
      key={chat.id}
      chat={chat}
      inProjectFolder={inProjectFolder}
      selected={chat.id === thread}
      projects={projects}
      menuOpen={openMenuId === chat.id}
      onToggleMenu={() => setOpenMenuId(cur => (cur === chat.id ? null : chat.id))}
      onCloseMenu={() => setOpenMenuId(null)}
      onSelect={() => {
        setOpenMenuId(null);
        selectChat(chat.id, projectId);
      }}
      onAction={handleAction}
    />
  );

  const activeChats = chats.filter(chat => !chat.archived);
  const archivedChats = chats.filter(chat => chat.archived);
  const sortPinnedFirst = (list: NavChat[]) => [
    ...list.filter(c => c.pinned),
    ...list.filter(c => !c.pinned),
  ];

  const isFolderOpen = (id: string, index: number) => {
    if (id in openFolders) return openFolders[id];
    const hasSelected = activeChats.some(chat => chat.projectId === id && chat.id === thread);
    return hasSelected || index === 0;
  };
  const toggleFolder = (id: string, index: number) => {
    setOpenFolders(prev => ({ ...prev, [id]: !isFolderOpen(id, index) }));
  };

  const [folderMenu, setFolderMenu] = useState<{ id: string; name: string; x: number; y: number } | null>(null);
  useEffect(() => {
    if (!folderMenu) return;
    const close = () => setFolderMenu(null);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        close();
      }
    };
    window.addEventListener("click", close);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("click", close);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [folderMenu]);

  const recentNonProjectChats = sortPinnedFirst(activeChats.filter(chat => !chat.projectId));

  return (
    <aside className="sidebar" aria-label="Motchi navigation" data-collapsed={collapsed}>
      <div className="motchi-window-drag" data-tauri-drag-region />
      <div className="sidebar-top">
        <div className="brand-lockup">
          <img className="brand-icon" src={motchiIcon} alt="" />
          <span className="brand-name">Motchi Hub</span>
          <span className="brand-sub">desktop</span>
        </div>
        <button
          type="button"
          className="rail-toggle"
          title={toggleLabel}
          aria-label={toggleLabel}
          aria-expanded={!collapsed}
          aria-controls="motchi-chat-navigation"
          onClick={toggle}
        >
          {collapsed ? <ChevronRight size={15} aria-hidden="true" /> : <ChevronLeft size={15} aria-hidden="true" />}
        </button>
      </div>

      <nav id="motchi-chat-navigation" className="sidebar-scroll">
        <div className="nav-group">
          <button type="button" className="nav-item nav-primary-action" aria-label="New Chat" title="New Chat" onClick={newChat}>
            <Plus className="nav-icon" aria-hidden="true" />
            <span className="nav-label">New Chat</span>
          </button>

          <button
            type="button"
            data-question-slot="general"
            className={`nav-item is-general-chat ${generalSelected ? "is-selected" : ""}`}
            aria-label="General Chat"
            title="General Chat"
            aria-current={generalSelected ? "page" : undefined}
            onClick={openGeneralChat}
          >
            <MessageCircle className="nav-icon" aria-hidden="true" />
            <span className="nav-label">General Chat</span>
            {!collapsed && <ContextRing pct={generalContextPct} />}
          </button>
          {!collapsed && (pinnedQuestions ?? []).filter(q => q.slotId === "general").map(q => (
            <button
              key={`pin-q-${q.id}`}
              type="button"
              className={`nav-item nav-pinned-question ${activePinnedQuestionId === q.id ? "is-selected" : ""}`}
              title={q.title || `${q.agentLabel} has a question`}
              aria-label={`Answer question from ${q.agentLabel}`}
              onClick={e => onSelectPinnedQuestion?.(q.id, e.currentTarget.getBoundingClientRect())}
            >
              <span className="nav-pinned-q-orb" style={{ background: q.color, boxShadow: `0 0 8px ${q.color}` }} aria-hidden="true" />
              <span className="nav-label">{q.agentLabel}</span>
              <span className="nav-pinned-q-badge">?</span>
            </button>
          ))}

          <button
            type="button"
            className={`nav-item ${activeView === "Skills" ? "is-selected" : ""}`}
            aria-label="Skills"
            title="Skills"
            aria-current={activeView === "Skills" ? "page" : undefined}
            onClick={showSkills}
          >
            <Sparkles className="nav-icon" aria-hidden="true" />
            <span className="nav-label">Skills</span>
            {skillCount > 0 && <span className="nav-meta">{skillCount}</span>}
          </button>

          <button
            type="button"
            className={`nav-item ${activeView === "Checklist" ? "is-selected" : ""}`}
            aria-label="Checklist"
            title="Checklist"
            aria-current={activeView === "Checklist" ? "page" : undefined}
            onClick={showChecklist}
          >
            <ListChecks className="nav-icon" aria-hidden="true" />
            <span className="nav-label">Checklist</span>
            {projects.length > 0 && <span className="nav-meta">{projects.length}</span>}
          </button>

          <button
            type="button"
            className={`nav-item ${activeView === "Orchestra" ? "is-selected" : ""}`}
            aria-label="Orchestra"
            title="Orchestra"
            aria-current={activeView === "Orchestra" ? "page" : undefined}
            onClick={showOrchestra}
          >
            <Network className="nav-icon" aria-hidden="true" />
            <span className="nav-label">Orchestra</span>
            {(orchestraCount ?? 0) > 0 && <span className="nav-meta">{orchestraCount}</span>}
          </button>

          {collapsed && recentNonProjectChats.length > 0 && (
            <button type="button" className="nav-item" aria-label="Recent Chats" title="Recent Chats" onClick={toggle}>
              <MessageSquare className="nav-icon" aria-hidden="true" />
            </button>
          )}
        </div>

        {!collapsed && (
          <>
            <div className="nav-group">
              <div className="nav-group-head">
                <h2 className="nav-group-label">Project Folders</h2>
                {onAddProjectFolder && (
                  <button
                    type="button"
                    className="folder-add-btn"
                    title="Add project folder"
                    aria-label="Add project folder"
                    onClick={onAddProjectFolder}
                    style={{ width: "auto", padding: "2px 7px", gap: 4, display: "inline-flex", alignItems: "center", fontSize: 11 }}
                  >
                    <Plus size={11} aria-hidden="true" />
                    <span>Add</span>
                  </button>
                )}
              </div>
              {projects.map((project, index) => {
                const open = isFolderOpen(project.id, index);
                const folderChats = sortPinnedFirst(activeChats.filter(chat => chat.projectId === project.id));
                const folderQuestions = (pinnedQuestions ?? []).filter(q => q.slotId === project.id);
                return (
                  <div className={`folder-block ${open ? "is-open" : ""}`} key={project.id} data-question-slot={project.id}>
                    <div
                      className="folder-header-row"
                      onContextMenu={e => {
                        e.preventDefault();
                        setFolderMenu({ id: project.id, name: project.name, x: e.clientX, y: e.clientY });
                      }}
                    >
                      <button
                        type="button"
                        className="folder-toggle-btn"
                        title={`Open ${project.name} group chat`}
                        aria-expanded={open}
                        onClick={() => {
                          setOpenFolders(prev => ({ ...prev, [project.id]: true }));
                          onOpenProjectGroup?.(project.id);
                        }}
                      >
                        <ChevronRight
                          className="folder-chevron"
                          size={12}
                          aria-hidden="true"
                          onClick={e => {
                            e.stopPropagation();
                            toggleFolder(project.id, index);
                          }}
                        />
                        {open ? (
                          <FolderOpen className="nav-icon" size={14} aria-hidden="true" />
                        ) : (
                          <Folder className="nav-icon" size={14} aria-hidden="true" />
                        )}
                        <span className="nav-label">{project.name}</span>
                        {folderChats.length > 0 && <span className="nav-meta">{folderChats.length}</span>}
                      </button>
                      <button
                        type="button"
                        className="folder-add-btn"
                        title={`New chat in ${project.name}`}
                        aria-label={`New chat in ${project.name}`}
                        onClick={() => {
                          setOpenFolders(prev => ({ ...prev, [project.id]: true }));
                          newProjectChat(project.id);
                        }}
                      >
                        <Plus size={12} aria-hidden="true" />
                      </button>
                    </div>
                    {folderQuestions.length > 0 && (
                      <div className="folder-questions">
                        {folderQuestions.map(q => (
                          <button
                            key={`pin-q-${q.id}`}
                            type="button"
                            className={`nav-item nav-pinned-question ${activePinnedQuestionId === q.id ? "is-selected" : ""}`}
                            title={q.title || `${q.agentLabel} has a question`}
                            aria-label={`Answer question from ${q.agentLabel}`}
                            onClick={e => onSelectPinnedQuestion?.(q.id, e.currentTarget.getBoundingClientRect())}
                          >
                            <span className="nav-pinned-q-orb" style={{ background: q.color, boxShadow: `0 0 8px ${q.color}` }} aria-hidden="true" />
                            <span className="nav-label">{q.agentLabel}</span>
                            <span className="nav-pinned-q-badge">?</span>
                          </button>
                        ))}
                      </div>
                    )}
                    {open && (
                      <div className="folder-children">
                        {folderChats.map(chat => renderChatRow(chat, project.id, true))}
                        {!folderChats.length && (
                          <button
                            type="button"
                            className="nav-item folder-empty-btn"
                            onClick={() => newProjectChat(project.id)}
                          >
                            <span className="nav-label">+ Start project chat</span>
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="nav-group">
              <button
                type="button"
                className="nav-group-head nav-group-toggle"
                aria-expanded={recentOpen}
                onClick={toggleRecent}
              >
                <span className="nav-group-label-row">
                  <ChevronRight className={`folder-chevron ${recentOpen ? "is-open" : ""}`} size={11} aria-hidden="true" />
                  <h2 className="nav-group-label">Recent Chats</h2>
                </span>
              </button>
              {recentOpen && recentNonProjectChats.map(chat => renderChatRow(chat, ""))}
              {recentOpen && !recentNonProjectChats.length && <p className="motchi-muted nav-empty-note">No chats yet</p>}
            </div>

            {archivedChats.length > 0 && (
              <div className="nav-group">
                <button
                  type="button"
                  className="nav-archived-toggle"
                  aria-expanded={archivedOpen}
                  onClick={() => setArchivedOpen(open => !open)}
                >
                  <Archive size={12} aria-hidden="true" />
                  <span>Archived ({archivedChats.length})</span>
                  <ChevronRight className={`folder-chevron ${archivedOpen ? "is-open" : ""}`} size={11} aria-hidden="true" />
                </button>
                {archivedOpen && archivedChats.map(chat => renderChatRow(chat, chat.projectId || ""))}
              </div>
            )}
          </>
        )}
      </nav>

      {folderMenu && (
        <div
          role="menu"
          aria-label={`Folder actions for ${folderMenu.name}`}
          style={{
            position: "fixed",
            left: Math.max(8, Math.min(folderMenu.x, (typeof window !== "undefined" ? window.innerWidth : 800) - 168)),
            top: Math.max(8, Math.min(folderMenu.y, (typeof window !== "undefined" ? window.innerHeight : 600) - 96)),
            zIndex: 120,
            minWidth: 148,
            padding: 4,
            borderRadius: 10,
            border: "1px solid rgba(255,255,255,0.14)",
            background: "rgba(20, 22, 32, 0.98)",
            boxShadow: "0 12px 32px rgba(0,0,0,0.55)",
            display: "flex",
            flexDirection: "column",
            gap: 2,
          }}
          onClick={e => e.stopPropagation()}
        >
          <button
            type="button"
            role="menuitem"
            className="nav-menu-item"
            onClick={() => {
              const target = { id: folderMenu.id, name: folderMenu.name };
              setFolderMenu(null);
              onRenameProjectFolder?.(target);
            }}
          >
            <Pencil size={12} aria-hidden="true" />
            <span>Rename folder</span>
          </button>
          <button
            type="button"
            role="menuitem"
            className="nav-menu-item is-danger"
            onClick={() => {
              const target = { id: folderMenu.id, name: folderMenu.name };
              setFolderMenu(null);
              onDeleteProjectFolder?.(target);
            }}
          >
            <Trash2 size={12} aria-hidden="true" />
            <span>Delete folder</span>
          </button>
        </div>
      )}

      {settings && (
        <button className="sidebar-footer" type="button" aria-label="Settings" title="Settings" onClick={settings}>
          <span className="status-dot" aria-hidden="true" />
          <Settings size={13} aria-hidden="true" />
          <span className="sidebar-footer-text">Motchi Hub Settings</span>
        </button>
      )}
    </aside>
  );
}
