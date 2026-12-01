import { Folder, ListChecks, MessageSquare, Network, PanelLeft, Plus, Settings, Sparkles } from "lucide-react";

export function WorkbenchNavigation({
  collapsed, toggle, newChat, projects, showProject, showChecklist, showSkills, showOrchestra, orchestraSelected, orchestraCount, skillCount, chats, thread, selectChat, settings,
}: {
  collapsed: boolean;
  toggle: () => void;
  newChat: () => void;
  projects: { id: string; name: string }[];
  showProject: (id: string) => void;
  showChecklist: () => void;
  showSkills: () => void;
  showOrchestra: () => void;
  orchestraSelected?: boolean;
  orchestraCount?: number;
  skillCount: number;
  chats: { id: string; title: string }[];
  thread: string;
  selectChat: (id: string) => void;
  settings?: () => void;
}) {
  const toggleLabel = collapsed ? "Expand sidebar" : "Collapse sidebar";
  return (
    <aside className="sidebar" aria-label="Motchi navigation" data-collapsed={collapsed}>
      <div className="motchi-window-drag" data-tauri-drag-region />
      <div className="sidebar-top">
        <div className="brand-lockup"><span className="brand-orb" aria-hidden="true"/><span className="brand-name">Motchi Hub</span></div>
        <button type="button" className="rail-toggle" title={toggleLabel} aria-label={toggleLabel}
          aria-expanded={!collapsed} aria-controls="motchi-chat-navigation" onClick={toggle}>
          <PanelLeft size={16} aria-hidden="true" />
        </button>
      </div>
      <nav id="motchi-chat-navigation" className="sidebar-scroll">
        <div className="nav-group">
          <button type="button" className="nav-item nav-primary-action" aria-label="New Chat" title="New Chat" onClick={newChat}>
            <Plus className="nav-icon" aria-hidden="true" /><span className="nav-label">New Chat</span>
          </button>
          <button type="button" className="nav-item" aria-label="Skills" title="Skills" onClick={showSkills}>
            <Sparkles className="nav-icon" aria-hidden="true"/><span className="nav-label">Skills</span>
            {skillCount>0&&<span className="nav-meta">{skillCount}</span>}
          </button>
          <button type="button" className="nav-item" aria-label="Checklist" title="Checklist" onClick={showChecklist}>
            <ListChecks className="nav-icon" aria-hidden="true"/><span className="nav-label">Checklist</span>
            {projects.length>0&&<span className="nav-meta">{projects.length}</span>}
          </button>
          <button type="button" className={`nav-item ${orchestraSelected?"is-selected":""}`} aria-label="Orchestra" title="Orchestra"
            aria-current={orchestraSelected ? "page" : undefined} onClick={showOrchestra}>
            <Network className="nav-icon" aria-hidden="true"/><span className="nav-label">Orchestra</span>
            {(orchestraCount ?? 0) > 0 && <span className="nav-meta">{orchestraCount}</span>}
          </button>
          {collapsed&&chats.length>0&&<button type="button" className="nav-item" aria-label="Recent Chats" title="Recent Chats" onClick={toggle}><MessageSquare className="nav-icon" aria-hidden="true"/></button>}
        </div>
        {!collapsed && (
          <>
            {projects.length > 0 && <div className="nav-group">
              <h2 className="nav-group-label">Project Files</h2>
              {projects.map(project => <button type="button" className="nav-item" key={project.id} title={project.name}
                onClick={() => showProject(project.id)}><Folder className="nav-icon" aria-hidden="true" /><span className="nav-label">{project.name}</span></button>)}
            </div>}
            <div className="nav-group">
              <h2 className="nav-group-label">Recent Chats</h2>
              {chats.map(chat => <button type="button" className={`nav-item ${chat.id===thread?"is-selected":""}`} key={chat.id} title={chat.title}
                aria-current={chat.id === thread ? "page" : undefined} onClick={() => selectChat(chat.id)}>
                <MessageSquare className="nav-icon" aria-hidden="true" /><span className="nav-label">{chat.title}</span>
              </button>)}
              {!chats.length && <p className="motchi-muted">No recent chats</p>}
            </div>
          </>
        )}
      </nav>
      {settings && <button className="sidebar-footer" type="button" aria-label="Settings"
        title="Settings" onClick={settings}><Settings size={14} aria-hidden="true" /><span className="sidebar-footer-text">Motchi Hub Settings</span></button>}
    </aside>
  );
}
