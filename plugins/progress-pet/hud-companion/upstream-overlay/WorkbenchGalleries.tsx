import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, ChevronLeft, ChevronRight, Copy, Download, ExternalLink, PackagePlus, Search, X } from "lucide-react";
import bundledSkills from "./bundled-skills.json";

type ProjectTask = {
  id: string;
  title: string;
  status: string;
  evidence?: { agent_id?: string };
};

type Progress = {
  scope: string;
  completed: number | null;
  total: number | null;
  percent: number | null;
};

export type WorkbenchProject = {
  id: string;
  name: string;
  path?: string;
  description?: string;
  progress: Progress;
  overall?: Progress;
  remaining: ProjectTask[];
  tasks?: ProjectTask[];
  runs?: { status: string; updated: number }[];
};

const categories = ["All", "Packages", "Runtime", "Design", "Code", "Verification"] as const;
export const bundledSkillCount = bundledSkills.length;
export function validSkillNames(value: unknown): string[] {
  return Array.isArray(value)
    ? [...new Set(value.filter((name): name is string =>
        typeof name === "string" && name.trim().length > 0 && name.length <= 80 && !/[\r\n]/.test(name)))]
    : [];
}

export function GalleryDialog({ kind, title, subtitle, close, children }: {
  kind: "skills" | "checklist" | "assignment";
  title: string;
  subtitle?: string;
  close: () => void;
  children: ReactNode;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = modal.current;
    if (dialog && !dialog.open) dialog.showModal();
    return () => {
      if (dialog?.open) dialog.close();
    };
  }, []);

  return (
    <dialog ref={modal} className="overlay-backdrop motchi-gallery-dialog"
      id={kind === "checklist" ? "checklistModalBackdrop" : undefined}
      aria-labelledby="motchi-gallery-title"
      onClose={close} onClick={event => {
        if (event.target === event.currentTarget) modal.current?.close();
      }}>
      <div className="skill-modal">
        <div className="modal-header">
          <div className="modal-title-group">
            <h2 className="modal-title" id="motchi-gallery-title">{title}</h2>
            {subtitle && <span className="modal-subtitle">{subtitle}</span>}
          </div>
          <button type="button" className="icon-close" aria-label="Close" onClick={() => modal.current?.close()}>
            <X size={15} strokeWidth={1.6} aria-hidden="true" />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}

type GitHubSkill = { name: string; repository: string; path: string; url: string; downloadUrl: string };
type GitHubRepo = {
  fullName: string; name: string; description: string; stars: number;
  language: string; topics: string[]; updatedAt: string; defaultBranch: string; url: string;
};
type SkillPreview = { body: string; truncated: boolean };
export type GitHubSkillLibrary = {
  search: (query: string) => Promise<{ items: GitHubSkill[]; partial: boolean }>;
  searchRepos?: (query: string) => Promise<{ items: GitHubRepo[]; total?: number; partial: boolean }>;
  download: (url: string) => Promise<GitHubSkill>;
  downloadRepo?: (repository: string) => Promise<{ repository: string; revision: string; skills: GitHubSkill[] }>;
  list: () => Promise<GitHubSkill[]>;
  preview: (url: string) => Promise<SkillPreview>;
};

function CopySkillPath({ url }: { url: string }) {
  const [status, setStatus] = useState<"copied" | "failed">();
  return <>
    <button type="button" className="back-gallery-btn" title="Copy download path"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(url);
          setStatus("copied");
        } catch {
          setStatus("failed");
        }
      }}>
      {status === "copied" ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}
      <span aria-live="polite">{status === "copied" ? "Copied" : "Copy download path"}</span>
    </button>
    {status === "failed" && <input className="skill-search" aria-label="Download path" value={url}
      readOnly onFocus={event => event.target.select()} />}
  </>;
}

function GitHubRepoCard({ repo, gallery, addedCount, onAdded }: {
  repo: GitHubRepo; gallery: GitHubSkillLibrary; addedCount: number; onAdded: (skills: GitHubSkill[]) => void;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const added = addedCount > 0;
  const stars = repo.stars >= 1000 ? `${(repo.stars / 1000).toFixed(1)}k` : String(repo.stars);

  return <div className="gallery-card github-repo-card">
    <div className="github-repo-row">
      <div className="github-repo-main">
        <a href={repo.url} target="_blank" rel="noopener noreferrer" className="github-repo-title">
          <strong>{repo.fullName}</strong>
          <ExternalLink size={12} aria-hidden="true" />
        </a>
        {repo.description && <p className="github-repo-desc">{repo.description}</p>}
        {repo.topics.length > 0 && (
          <div className="github-repo-topics">
            {repo.topics.slice(0, 5).map(topic => <span key={topic} className="github-topic-pill">{topic}</span>)}
          </div>
        )}
        <div className="github-repo-meta">
          {repo.language && <span>{repo.language}</span>}
          <span>★ {stars}</span>
        </div>
      </div>
      <button type="button" className={`github-repo-add-btn ${added ? "is-added" : ""}`}
        disabled={pending || !gallery.downloadRepo}
        onClick={async () => {
          if (!gallery.downloadRepo) return;
          setPending(true);
          setError("");
          try {
            const out = await gallery.downloadRepo(repo.fullName);
            onAdded(out.skills);
          } catch (failure) {
            setError(failure instanceof Error ? failure.message : String(failure));
          } finally {
            setPending(false);
          }
        }}>
        {added ? <Check size={13} aria-hidden="true" /> : <Download size={13} aria-hidden="true" />}
        <span>{pending ? "Adding…" : added ? `Added (${addedCount})` : "Add"}</span>
      </button>
    </div>
    {error && <p className="motchi-gallery-empty" role="alert">{error}</p>}
  </div>;
}

function GitHubSkills({ gallery, downloaded }: { gallery: GitHubSkillLibrary; downloaded: GitHubSkill[] }) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<{ items: GitHubRepo[]; total?: number; partial: boolean }>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [addedByRepo, setAddedByRepo] = useState<Record<string, number>>({});

  return <>
    <form className="github-skill-search" onSubmit={async event => {
      event.preventDefault();
      if (pending || !query.trim()) return;
      setPending(true);
      setResult(undefined);
      setError("");
      try {
        if (gallery.searchRepos) {
          setResult(await gallery.searchRepos(query.trim()));
        } else {
          const legacy = await gallery.search(query.trim());
          const byRepo = new Map<string, GitHubRepo>();
          for (const item of legacy.items) {
            if (!byRepo.has(item.repository)) {
              byRepo.set(item.repository, {
                fullName: item.repository, name: item.repository.split("/")[1] || item.name,
                description: item.path, stars: 0, language: "", topics: [], updatedAt: "",
                defaultBranch: "main", url: `https://github.com/${item.repository}`,
              });
            }
          }
          setResult({ items: [...byRepo.values()], partial: legacy.partial });
        }
      } catch (failure) {
        setError(failure instanceof Error ? failure.message : String(failure));
      } finally {
        setPending(false);
      }
    }}>
      <input type="search" className="skill-search" aria-label="Search GitHub repositories"
        placeholder="Search GitHub repositories (e.g. skills, agent, motchi)…" maxLength={120} value={query}
        onChange={event => setQuery(event.target.value)} />
      <button type="submit" className="back-gallery-btn" disabled={pending || !query.trim()}>
        <Search size={14} aria-hidden="true" />Search
      </button>
    </form>
    <div className="gallery-scroll" aria-busy={pending}>
      {pending && <p className="motchi-gallery-empty" role="status">Searching GitHub repositories…</p>}
      {error && <p className="motchi-gallery-empty" role="alert">{error}</p>}
      {result?.partial && <p className="motchi-gallery-empty" role="status">GitHub returned partial results.</p>}
      {result && !result.items.length && <p className="motchi-gallery-empty">No matching repositories.</p>}
      <div className="github-repo-list">
        {result?.items.map(repo => {
          const existing = downloaded.filter(entry => entry.repository === repo.fullName).length;
          const count = addedByRepo[repo.fullName] ?? existing;
          return (
            <GitHubRepoCard key={repo.fullName} repo={repo} gallery={gallery} addedCount={count}
              onAdded={skills => setAddedByRepo(prev => ({ ...prev, [repo.fullName]: skills.length }))} />
          );
        })}
      </div>
    </div>
  </>;
}

function DownloadedSkills({ gallery, skills, issue, attachment }: {
  gallery: GitHubSkillLibrary; skills?: GitHubSkill[]; issue: string;
  attachment?: { selected: string[]; toggle: (name: string) => void };
}) {
  const [activeBundle, setActiveBundle] = useState<string>();
  const [selection, setSelection] = useState<{ skill: GitHubSkill; preview?: SkillPreview; error?: string }>();

  const bundles = new Map<string, GitHubSkill[]>();
  for (const skill of skills ?? []) {
    const list = bundles.get(skill.repository) ?? [];
    list.push(skill);
    bundles.set(skill.repository, list);
  }

  if (selection) return <div className="detail-scroll">
    <button type="button" className="back-gallery-btn" onClick={() => setSelection(undefined)}>
      <ChevronLeft size={13} aria-hidden="true" />Back to {selection.skill.repository}
    </button>
    <div className="inspect-head">
      <div>
        <strong className="inspect-name">{selection.skill.name}</strong>
        <div className="inspect-uri">{selection.skill.repository} · {selection.skill.path}</div>
      </div>
      <div className="github-skill-actions">
        {attachment && (
          <button
            type="button"
            className="toggle-switch"
            role="switch"
            aria-checked={attachment.selected.includes(selection.skill.name)}
            aria-label={`Toggle ${selection.skill.name}`}
            onClick={() => attachment.toggle(selection.skill.name)}
          />
        )}
        <CopySkillPath url={selection.skill.downloadUrl} />
      </div>
    </div>
    <h3 className="inspect-section-title">SKILL.md Preview</h3>
    {selection.error ? <p role="alert">{selection.error}</p> : selection.preview ? <>
      <pre className="inspect-code">{selection.preview.body}</pre>
      {selection.preview.truncated && <p className="motchi-gallery-empty">Preview truncated.</p>}
    </> : <p role="status">Loading skill…</p>}
  </div>;

  if (activeBundle) {
    const bundleSkills = bundles.get(activeBundle) ?? [];
    return <div className="gallery-scroll">
      <button type="button" className="back-gallery-btn" style={{ marginBottom: 10 }} onClick={() => setActiveBundle(undefined)}>
        <ChevronLeft size={13} aria-hidden="true" />All Repository Bundles
      </button>
      <div className="inspect-head" style={{ marginBottom: 12 }}>
        <div>
          <strong className="inspect-name">{activeBundle}</strong>
          <div className="inspect-uri">{bundleSkills.length} {bundleSkills.length === 1 ? "skill" : "skills"} in bundle</div>
        </div>
      </div>
      <div className="skill-gallery-grid">
        {bundleSkills.map(skill => (
          <div key={skill.url} className="gallery-card is-browse-card">
            <button type="button" className="gallery-card-body" style={{ textAlign: "left", background: "none", border: 0, padding: 0, color: "inherit", cursor: "pointer" }} onClick={async () => {
              const pending = { skill };
              setSelection(pending);
              try {
                const preview = await gallery.preview(skill.url);
                setSelection(current => current === pending ? { skill, preview } : current);
              } catch (failure) {
                const error = failure instanceof Error ? failure.message : String(failure);
                setSelection(current => current === pending ? { skill, error } : current);
              }
            }}>
              <strong className="gallery-card-name">{skill.name}</strong>
              <span className="gallery-card-desc">{skill.path}</span>
            </button>
            {attachment && (
              <button
                type="button"
                className="toggle-switch"
                role="switch"
                aria-checked={attachment.selected.includes(skill.name)}
                aria-label={`Toggle ${skill.name}`}
                onClick={() => attachment.toggle(skill.name)}
              />
            )}
          </div>
        ))}
      </div>
    </div>;
  }

  const bundleEntries = [...bundles.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  return <div className="gallery-scroll">
    {issue ? <p className="motchi-gallery-empty" role="alert">{issue}</p>
      : !skills ? <p className="motchi-gallery-empty" role="status">Loading library…</p>
      : !bundleEntries.length && <p className="motchi-gallery-empty">No downloaded repository bundles yet. Search GitHub to add one.</p>}
    <div className="skill-gallery-grid">
      {bundleEntries.map(([repo, repoSkills]) => (
        <button type="button" key={repo} className="gallery-card is-browse-card" onClick={() => setActiveBundle(repo)}>
          <span className="gallery-card-body">
            <strong className="gallery-card-name">{repo.split("/")[1] || repo}</strong>
            <span className="gallery-card-meta">{repo}</span>
            <span className="gallery-card-desc">Bundle · {repoSkills.length} {repoSkills.length === 1 ? "skill" : "skills"}</span>
          </span>
          <ChevronRight className="browse-chevron" size={14} aria-hidden="true" />
        </button>
      ))}
    </div>
  </div>;
}

export function SkillLibraryContent({ packages, attachment, returnToChat, github }: {
  packages: boolean;
  attachment?: { selected: string[]; toggle: (name: string) => void };
  returnToChat?: () => void;
  github?: GitHubSkillLibrary;
}) {
  const [category, setCategory] = useState<(typeof categories)[number]>(packages ? "Packages" : "All");
  const [search, setSearch] = useState("");
  const [detail, setDetail] = useState<(typeof bundledSkills)[number]>();
  const [source, setSource] = useState<"Bundled" | "GitHub" | "Downloaded">("Bundled");
  const [downloaded, setDownloaded] = useState<GitHubSkill[]>();
  const [libraryIssue, setLibraryIssue] = useState("");
  const query = search.trim().toLowerCase();
  const visible = bundledSkills.filter(skill =>
    (category === "All" || skill.category === category) &&
    (skill.name.toLowerCase().includes(query) || skill.description.toLowerCase().includes(query)));

  if (detail) {
    return (
      <div className="detail-scroll">
        <button type="button" className="back-gallery-btn" onClick={() => setDetail(undefined)}>
          <ChevronLeft size={13} aria-hidden="true" />Back to Library
        </button>
        <div className="inspect-head">
          <div>
            <strong className="inspect-name">{detail.name}</strong>
            <div className="inspect-uri">{detail.category}{detail.version && ` · v${detail.version}`}</div>
          </div>
          {attachment && (
            <button
              type="button"
              className="toggle-switch"
              role="switch"
              aria-checked={attachment.selected.includes(detail.name)}
              aria-label={`Toggle ${detail.name}`}
              onClick={() => attachment.toggle(detail.name)}
            />
          )}
        </div>
        <section>
          <h3 className="inspect-section-title">Full Skill Description</h3>
          <p className="inspect-desc">{detail.description}</p>
        </section>
        <section>
          <h3 className="inspect-section-title">SKILL.md Preview</h3>
          <pre className="inspect-code">{detail.body}</pre>
        </section>
      </div>
    );
  }

  return (
    <>
      {github && (
        <div className="skill-filters github-skill-tabs" aria-label="Skill sources">
          {(["Bundled", "GitHub", "Downloaded"] as const).map(tab => (
            <button key={tab} type="button" aria-pressed={source === tab}
              className={`filter-pill ${source === tab ? "is-active" : ""}`}
              onClick={() => {
                setSource(tab);
                if (tab === "Bundled") return;
                setLibraryIssue("");
                void github.list().then(setDownloaded, failure => {
                  setLibraryIssue(failure instanceof Error ? failure.message : String(failure));
                });
              }}>{tab}</button>
          ))}
        </div>
      )}
      {source === "GitHub" && github ? <GitHubSkills gallery={github} downloaded={downloaded ?? []} />
        : source === "Downloaded" && github ? <DownloadedSkills gallery={github} skills={downloaded} issue={libraryIssue} attachment={attachment} /> : <>
      <div className="gallery-controls">
        <div className="gallery-controls-left">
          <input type="search" className="skill-search" placeholder="Search skills or packages…"
            aria-label="Search skills and packages" value={search} onChange={event => setSearch(event.target.value)} />
          <div className="skill-filters" aria-label="Skill categories">
            {categories.map(item => (
              <button type="button" key={item} aria-pressed={item === category}
                className={`filter-pill ${item === category ? "is-active" : ""} ${item === "Packages" ? "is-pkg-tab" : ""}`}
                onClick={() => setCategory(item)}>{item}</button>
            ))}
          </div>
        </div>
        {returnToChat ? (
          <button type="button" className="back-gallery-btn" onClick={returnToChat}>
            <ChevronLeft size={13} aria-hidden="true" />Return to Chat
          </button>
        ) : (
          <button type="button" className="pkg-import-btn" disabled title="Package import is unavailable">
            <PackagePlus size={13} aria-hidden="true" />Attach Package (.pkg)
          </button>
        )}
      </div>
      <div className="gallery-scroll">
        <div className="skill-gallery-grid">
          {visible.map(skill => {
            const selected = attachment?.selected.includes(skill.name) ?? false;
            const body = <span className="gallery-card-body">
                <span className="gallery-card-title-row">
                  <strong className="gallery-card-name">{skill.name}</strong>
                  {selected && !attachment && <span className="gallery-on-tag">ON</span>}
                </span>
                <span className="gallery-card-desc">{skill.preview}</span>
                <span className="gallery-card-meta">{skill.category}{skill.version && ` · v${skill.version}`}</span>
              </span>;
            return attachment ? (
              <div className={`gallery-card ${selected ? "is-on" : ""}`} key={skill.name}>
                {body}
                <button type="button" className="toggle-switch" role="switch" aria-checked={selected}
                  aria-label={skill.name} onClick={() => attachment.toggle(skill.name)} />
              </div>
            ) : (
              <button type="button" className="gallery-card is-browse-card" key={skill.name}
                onClick={() => setDetail(skill)}>
                {body}
                <ChevronRight className="browse-chevron" size={14} aria-hidden="true" />
              </button>
            );
          })}
          {!visible.length && <p className="motchi-gallery-empty">{query ? "No matches." : category === "Packages" ? "No packages in the library." : "No skills in this category."}</p>}
        </div>
      </div>
      </>}
    </>
  );
}

export function SkillLibrary({ packages, close, attachment }: {
  packages: boolean;
  close: () => void;
  attachment?: { selected: string[]; toggle: (name: string) => void };
}) {
  return (
    <GalleryDialog kind="skills" title={attachment ? "Attach Skills" : "Skill Library"} close={close}
      subtitle={attachment ? "Toggle skills for this draft" : "Click any skill card to inspect its full description"}>
      <SkillLibraryContent packages={packages} attachment={attachment} />
    </GalleryDialog>
  );
}

const columns = [
  { key: "undone", title: "Undone", pill: "Undone" },
  { key: "doing", title: "Currently Doing", pill: "Doing" },
  { key: "finished", title: "Finished", pill: "Done" },
] as const;

function checklist(project: WorkbenchProject) {
  const undone: ProjectTask[] = [];
  const doing: ProjectTask[] = [];
  const finished: ProjectTask[] = [];
  for (const task of project.tasks ?? project.remaining) {
    if (task.status === "deferred" || task.status === "superseded") continue;
    if (task.status === "completed") finished.push(task);
    else if (task.status === "in_progress") doing.push(task);
    else undone.push(task);
  }
  return { undone, doing, finished };
}

function ChecklistRing({ percent, active }: { percent: number | null; active: boolean }) {
  const safePct = typeof percent === "number" && Number.isFinite(percent)
    ? Math.max(0, Math.min(100, Math.round(percent)))
    : null;
  return (
    <span className="project-ring-wrap" role={safePct === null ? undefined : "progressbar"}
      aria-label="Project progress" aria-valuenow={safePct ?? undefined}>
      <svg className="project-ring-svg" viewBox="0 0 46 46" aria-hidden="true">
        <circle className="project-ring-track" cx="23" cy="23" r="19" />
        {safePct !== null && safePct > 0 && <circle className="project-ring-progress" cx="23" cy="23" r="19"
          pathLength="100" strokeDasharray={`${safePct} 100`}
          stroke={active ? "var(--accent-cobalt)" : "var(--accent-violet)"} />}
      </svg>
      <span className="project-ring-pct">{safePct === null ? "—" : `${safePct}%`}</span>
    </span>
  );
}

function ProjectBadges({ active, running }: { active: boolean; running: boolean }) {
  return <>
    {running && <span className="running-badge"><span className="motchi-running-dot" aria-hidden="true"/>Running</span>}
    {active && <span className="running-badge is-current-tag">Active Workspace</span>}
  </>;
}

export function ProjectChecklistsContent({ projects, activeId, initialId, activate, manage, returnToChat }: {
  projects: WorkbenchProject[];
  activeId?: string;
  initialId?: string;
  activate: (id: string) => void;
  manage: () => void;
  returnToChat?: () => void;
}) {
  const [selectedId, setSelectedId] = useState(initialId);
  useEffect(() => {
    setSelectedId(initialId);
  }, [initialId]);
  const project = projects.find(item => item.id === selectedId);
  const board = project && checklist(project);
  const running = (item: WorkbenchProject) => item.runs?.some(run => run.status === "active" && Date.now() / 1000 - run.updated < 300) ?? false;
  const overall = (item: WorkbenchProject) => item.overall ?? (item.progress.scope === "project" ? item.progress : undefined);

  if (project && board) {
    return (
      <div className="checklist-board-scroll">
        <div className="checklist-top-nav">
          <button type="button" className="back-gallery-btn" onClick={() => setSelectedId(undefined)}>
            <ChevronLeft size={13} aria-hidden="true" />Back to Projects
          </button>
          {returnToChat && (
            <button type="button" className="back-gallery-btn" onClick={returnToChat}>
              Return to Chat
            </button>
          )}
        </div>
        <div className="checklist-project-bar">
          <div>
            <div className="inspect-name">{project.name}<ProjectBadges active={project.id === activeId} running={running(project)} /></div>
            {project.path && <div className="inspect-uri">{project.path}</div>}
          </div>
          <div className="checklist-project-actions">
            <button type="button" className="back-gallery-btn" onClick={() => activate(project.id)}>
              {project.id === activeId ? "Return to Active Project" : "Open Project"}<ChevronRight size={13} aria-hidden="true" />
            </button>
            <ChecklistRing percent={overall(project)?.percent ?? null} active={project.id === activeId} />
          </div>
        </div>
        <div className="task-sections-wrap">
          {columns.map(column => (
            <section className="task-section" key={column.key} aria-label={`${column.title} tasks`}>
              <div className="task-section-head">
                <span className="task-section-title"><span className={`task-status-dot st-${column.key}`} aria-hidden="true" />{column.title}</span>
                <span className="task-section-count">{column.key === "finished" ? overall(project)?.completed ?? board.finished.length : board[column.key].length}</span>
              </div>
              <div className="task-column-list">
                {board[column.key].map(task => (
                  <article className={`task-item-row ${column.key === "finished" ? "is-finished" : ""}`} key={task.id}>
                    <div className="task-card-top"><span className="task-item-text">{task.title}</span></div>
                    {(task.evidence?.agent_id || task.status === "blocked") && <div className="task-card-footer">
                      {task.evidence?.agent_id && <span className="task-agent-tag">{task.evidence.agent_id}</span>}
                      {task.status === "blocked" && <span className="task-agent-tag">Blocked</span>}
                    </div>}
                  </article>
                ))}
                {!board[column.key].length && <p className="task-empty-hint">{column.key === "finished" && !project.tasks && (overall(project)?.completed ?? 0) > 0 ? "Finished task details unavailable" : "No tasks"}</p>}
              </div>
            </section>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="gallery-scroll">
      {returnToChat && (
        <div className="inline-gallery-head">
          <div>
            <strong className="inline-gallery-title">Running Projects Gallery</strong>
            <div className="inline-gallery-sub">Click a project to open its horizontal 3-column checklist board</div>
          </div>
          <button type="button" className="back-gallery-btn" onClick={returnToChat}>
            <ChevronLeft size={13} aria-hidden="true" />Return to Chat
          </button>
        </div>
      )}
      <div className="project-list-gallery">
        {projects.map(item => {
          const tasks = checklist(item);
          const current = item.id === activeId;
          const progress = overall(item);
          const counts = { undone: tasks.undone.length, doing: tasks.doing.length, finished: progress?.completed ?? tasks.finished.length };
          return (
            <button type="button" className={`project-gallery-row ${current ? "is-active-project" : ""}`}
              key={item.id} onClick={() => setSelectedId(item.id)}>
              <span className="project-row-main">
                <span className="project-row-head"><strong className="project-row-name">{item.name}</strong>
                  <ProjectBadges active={current} running={running(item)} /></span>
                {item.description && <span className="project-row-desc">{item.description}</span>}
                <span className="project-row-stats">
                  {columns.map(column => <span className="stat-pill" key={column.key}>
                    <span className={`task-status-dot st-${column.key}`} aria-hidden="true" />{counts[column.key]} {column.pill}
                  </span>)}
                  {item.path && <span className="project-row-path" title={item.path}>{item.path}</span>}
                </span>
              </span>
              <span className="project-row-right"><ChecklistRing percent={progress?.percent ?? null} active={current} />
                <ChevronRight size={14} className="browse-chevron" aria-hidden="true" /></span>
            </button>
          );
        })}
        {!projects.length && <button type="button" className="back-gallery-btn" onClick={manage}>Add a project</button>}
      </div>
    </div>
  );
}

export function ProjectChecklists({ projects, activeId, initialId, activate, manage, close }: {
  projects: WorkbenchProject[];
  activeId?: string;
  initialId?: string;
  activate: (id: string) => void;
  manage: () => void;
  close: () => void;
}) {
  return (
    <GalleryDialog kind="checklist" title="Project Checklists" close={close}
      subtitle="Click a project to view Undone, Currently Doing, and Finished tasks">
      <ProjectChecklistsContent projects={projects} activeId={activeId} initialId={initialId} activate={activate} manage={manage} />
    </GalleryDialog>
  );
}
