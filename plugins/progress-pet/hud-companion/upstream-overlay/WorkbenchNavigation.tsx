import { useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Folder,
  FolderOpen,
  ListChecks,
  MessageCircle,
  MessageSquare,
  Network,
  Plus,
  Settings,
  Sparkles,
  Trash2,
} from "lucide-react";

export type NavChat = {
  id: string;
  title: string;
  projectId?: string;
  contextPct: number | null;
};

export function ContextRing({ pct, showNumber = true }: { pct: number | null; showNumber?: boolean }) {
  if (pct === null) {
    return (
      <span className="ctx-ring-badge" aria-label="Context usage unknown" title="Context usage unknown">
        <svg className="ctx-ring-svg" viewBox="0 0 24 24" aria-hidden="true">
          <circle className="ctx-ring-unknown" cx="12" cy="12" r="8.8" />
        </svg>
        {showNumber && <span className="ctx-ring-label">?</span>}
      </span>
    );
  }
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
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
      aria-label={`Context usage ${clamped}% (${band})`}
      title={`Context usage ${clamped}%`}
    >
      <svg className="ctx-ring-svg" viewBox="0 0 24 24" aria-hidden="true">
        <circle className="ctx-ring-track" cx="12" cy="12" r="8.8" />
        {clamped > 0 && (
          <circle
            className="ctx-ring-fill"
            cx="12"
            cy="12"
            r="8.8"
            pathLength={100}
            stroke={color}
            strokeDasharray={`${clamped} 100`}
          />
        )}
      </svg>
      {showNumber && <span className={`ctx-ring-label ${labelClass}`}>{clamped}%</span>}
    </span>
  );
}

export function WorkbenchNavigation({
  collapsed,
  toggle,
  newChat,
  openGeneralChat,
  generalSelected,
  generalContextPct,
  projects,
  newProjectChat,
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
  settings,
}: {
  collapsed: boolean;
  toggle: () => void;
  newChat: () => void;
  openGeneralChat: () => void;
  generalSelected: boolean;
  generalContextPct: number | null;
  projects: { id: string; name: string }[];
  newProjectChat: (projectId: string) => void;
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
  settings?: () => void;
}) {
  const [openFolders, setOpenFolders] = useState<Record<string, boolean>>({});
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";

  const isFolderOpen = (id: string, index: number) => {
    if (id in openFolders) return openFolders[id];
    const hasSelected = chats.some(chat => chat.projectId === id && chat.id === thread);
    return hasSelected || index === 0;
  };
  const toggleFolder = (id: string, index: number) => {
    setOpenFolders(prev => ({ ...prev, [id]: !isFolderOpen(id, index) }));
  };

  const recentNonProjectChats = chats.filter(chat => !chat.projectId);

  return (
    <aside className="sidebar" aria-label="Motchi navigation" data-collapsed={collapsed}>
      <div className="motchi-window-drag" data-tauri-drag-region />
      <div className="sidebar-top">
        <div className="brand-lockup">
          <span className="brand-orb" aria-hidden="true" />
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
            {projects.length > 0 && (
              <div className="nav-group">
                <div className="nav-group-head">
                  <h2 className="nav-group-label">Project Folders</h2>
                  <span className="nav-group-hint">scoped</span>
                </div>
                {projects.map((project, index) => {
                  const open = isFolderOpen(project.id, index);
                  const folderChats = chats.filter(chat => chat.projectId === project.id);
                  return (
                    <div className={`folder-block ${open ? "is-open" : ""}`} key={project.id}>
                      <div className="folder-header-row">
                        <button
                          type="button"
                          className="folder-toggle-btn"
                          title={project.name}
                          aria-expanded={open}
                          onClick={() => toggleFolder(project.id, index)}
                        >
                          <ChevronRight className="folder-chevron" size={12} aria-hidden="true" />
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
                      {open && (
                        <div className="folder-children">
                          {folderChats.map(chat => (
                            <div className={`nav-chat-row ${chat.id === thread ? "is-selected" : ""}`} key={chat.id}>
                              <button
                                type="button"
                                className={`nav-item folder-chat-item ${chat.id === thread ? "is-selected" : ""}`}
                                title={chat.title}
                                aria-current={chat.id === thread ? "page" : undefined}
                                onClick={() => selectChat(chat.id, project.id)}
                              >
                                <span className="nav-label">{chat.title}</span>
                                <ContextRing pct={chat.contextPct} />
                              </button>
                              {deleteChat && (
                                <button
                                  type="button"
                                  className="nav-chat-delete-btn"
                                  title={`Delete chat: ${chat.title}`}
                                  aria-label={`Delete chat ${chat.title}`}
                                  onClick={() => deleteChat(chat)}
                                >
                                  <Trash2 size={12} aria-hidden="true" />
                                </button>
                              )}
                            </div>
                          ))}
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
            )}

            <div className="nav-group">
              <div className="nav-group-head">
                <h2 className="nav-group-label">Recent Chats</h2>
                <span className="nav-group-hint">non-project</span>
              </div>
              {recentNonProjectChats.map(chat => (
                <div className={`nav-chat-row ${chat.id === thread ? "is-selected" : ""}`} key={chat.id}>
                  <button
                    type="button"
                    className={`nav-item ${chat.id === thread ? "is-selected" : ""}`}
                    title={chat.title}
                    aria-current={chat.id === thread ? "page" : undefined}
                    onClick={() => selectChat(chat.id, "")}
                  >
                    <MessageSquare className="nav-icon" aria-hidden="true" />
                    <span className="nav-label">{chat.title}</span>
                    <ContextRing pct={chat.contextPct} />
                  </button>
                  {deleteChat && (
                    <button
                      type="button"
                      className="nav-chat-delete-btn"
                      title={`Delete chat: ${chat.title}`}
                      aria-label={`Delete chat ${chat.title}`}
                      onClick={() => deleteChat(chat)}
                    >
                      <Trash2 size={12} aria-hidden="true" />
                    </button>
                  )}
                </div>
              ))}
              {!recentNonProjectChats.length && <p className="motchi-muted nav-empty-note">No non-project chats yet</p>}
            </div>
          </>
        )}
      </nav>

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
