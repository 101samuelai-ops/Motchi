import { useEffect, useState } from "react";
import { Plus, Sparkles } from "lucide-react";
import { Button } from "@agent-hud/ui/components/button";
import { Notice, Section } from "../SettingsPrimitives";
import { ToggleRow } from "../SettingsControls";

type RoleProfile = {
  name: string;
  purpose: string;
  duties: string;
  prompt: string;
  promptEnabled: boolean;
};

type Routing = {
  coordinator: string;
  model: string;
  setupComplete: boolean;
  autoDispatchTasks?: boolean;
  roles: Record<string, string>;
  roleProfiles?: Record<string, RoleProfile>;
  suggestedRoles?: Record<string, string>;
  connectedAgents?: string[];
  notifyMonitoring: boolean;
  notifyTaskDone: boolean;
};

const roleNames = {
  coding: "Developer",
  review: "Reviewer",
  testing: "Tester",
  research: "Researcher",
  planning: "Planner",
  writing: "Writer",
  personal_assistant: "Personal assistant",
};

type NewRole = Omit<RoleProfile, "prompt"> & { prompt: string | null };

const emptyProfile: NewRole = {
  name: "",
  purpose: "",
  duties: "",
  prompt: null,
  promptEnabled: false,
};

type Action = (method: string, params?: Record<string, unknown>) => Promise<unknown>;

/** Account, task assignments and role prompts share this agent's settings page. */
export function AgentRoles({ agent, agentLabel = agent, ready, enabled = true, action }: {
  agent: string;
  agentLabel?: string;
  ready: boolean;
  enabled?: boolean;
  action: Action;
}) {
  const [saved, setSaved] = useState<Routing | null>(null);
  const [draft, setDraft] = useState<Routing | null>(null);
  const [newRole, setNewRole] = useState<NewRole | null>(null);
  const [generating, setGenerating] = useState(false);
  const [draftIssue, setDraftIssue] = useState("");
  const [busy, setBusy] = useState(false);
  const [issue, setIssue] = useState("");
  const [status, setStatus] = useState("");

  const call = (name: string, args: unknown = {}) =>
    action("extension", { method: "motchi.workbench", params: { action: name, arguments: args } });

  useEffect(() => {
    let active = true;
    void call("snapshot").then(value => {
      if (active) setSaved((value as { routing: Routing }).routing);
    }).catch(error => {
      if (active) setIssue(String(error));
    });
    return () => { active = false; };
  }, [agent]);

  const value = draft ?? saved;
  const profiles = value?.roleProfiles;
  const assignments = { ...roleNames, ...Object.fromEntries(
    Object.entries(profiles ?? {}).filter(([id]) => id !== "coordinator").map(([id, profile]) => [id, profile.name]),
  ) };
  const assignable = enabled && (ready || !!value?.connectedAgents?.includes(agent));
  const agents = Array.from(new Set([
    ...(value?.connectedAgents ?? []).filter(id => enabled || id !== agent),
    ...(ready && enabled ? [agent] : []), value?.coordinator ?? "",
  ])).filter(Boolean);
  const editingFrozen = busy || generating;

  function change(patch: Partial<Routing>) {
    if (!value) return;
    setDraft({ ...value, ...patch });
    setStatus("");
    setIssue("");
  }

  function changeProfile(id: string, patch: Partial<RoleProfile>) {
    if (!profiles?.[id]) return;
    change({ roleProfiles: { ...profiles, [id]: { ...profiles[id], ...patch } } });
  }

  async function generatePrompt() {
    if (!newRole || generating || !newRole.name.trim() || !newRole.purpose.trim() || !newRole.duties.trim()) return;
    setGenerating(true);
    setDraftIssue("");
    try {
      const { name, purpose, duties } = newRole;
      const result = await call("generate_role_prompt", { name: name.trim(), purpose: purpose.trim(), duties: duties.trim() }) as { prompt?: string };
      if (!result.prompt?.trim()) throw new Error("No prompt was returned. Try again.");
      setNewRole({ ...newRole, prompt: result.prompt });
    } catch (error) {
      setDraftIssue(String(error));
    } finally {
      setGenerating(false);
    }
  }

  async function save(addedRole?: RoleProfile) {
    if (!value || !saved) return;
    const changedProfiles: Record<string, Partial<RoleProfile>> = {};
    for (const [id, profile] of Object.entries(profiles ?? {})) {
      const previous = saved.roleProfiles?.[id];
      const patch = Object.fromEntries(Object.entries(profile).filter(([key, field]) =>
        field !== previous?.[key as keyof RoleProfile]));
      if (Object.keys(patch).length) changedProfiles[id] = patch;
    }
    const roles = Object.fromEntries(Object.entries(value.roles).filter(([id, agent]) => agent !== saved.roles[id]));
    if (addedRole) {
      const id = "custom-" + crypto.randomUUID();
      changedProfiles[id] = addedRole;
      roles[id] = "";
    }
    const flags = {
      coordinator: value.coordinator,
      model: value.model,
      notifyMonitoring: value.notifyMonitoring,
      notifyTaskDone: value.notifyTaskDone,
      setupComplete: value.setupComplete || !!value.coordinator,
      autoDispatchTasks: value.autoDispatchTasks,
    };
    const changedFlags = Object.fromEntries(Object.entries(flags).filter(([key, field]) =>
      field !== saved[key as keyof typeof flags] || (key === "coordinator" && !saved.setupComplete && Boolean(field))));
    setBusy(true);
    setIssue("");
    setDraftIssue("");
    try {
      const result = await call("configure_routing", {
        ...changedFlags, roles,
        ...(Object.keys(changedProfiles).length ? { roleProfiles: changedProfiles } : {}),
      }) as Routing;
      setSaved(result);
      setDraft(null);
      if (addedRole) setNewRole(null);
      setStatus(addedRole ? `${addedRole.name} added.` : "Coordinator and roles saved.");
    } catch (error) {
      if (addedRole) setDraftIssue(String(error));
      else setIssue(String(error));
    } finally {
      setBusy(false);
    }
  }

  const canGenerate = !!(newRole?.name.trim() && newRole.purpose.trim() && newRole.duties.trim());
  const canSaveProfiles = Object.values(profiles ?? {}).every(profile => profile.prompt.trim());

  function changeBrief(field: "name" | "purpose" | "duties", text: string) {
    if (!newRole) return;
    setNewRole({ ...newRole, [field]: text, prompt: null });
    setDraftIssue("");
  }

  return <Section title="Motchi coordinator & roles" footer="Motchi allocates tasks. Your named recipient overrides a role; an unavailable assignment stays blocked until you choose.">
    {issue && <Notice tone="error">{issue}</Notice>}
    {value && <div className="motchi-agent-roles" style={{ display: "grid", gap: 14, padding: 16 }}>
      {!value.setupComplete && <Notice>Set up your team. Keep your connected AI as coordinator, then choose who does each job.</Notice>}
      <label>Motchi coordinator<select aria-label="Motchi coordinator" value={value.coordinator} disabled={busy} onChange={e => change({ coordinator: e.target.value, model: "" })}>
        <option value="">Choose a connected agent</option>
        {agents.map(id => <option key={id} value={id}>{id === agent ? agentLabel : id}{id === value.coordinator && !value.connectedAgents?.includes(id) ? " · saved connection" : ""}</option>)}
      </select></label>
      <label>Coordinator model<input aria-label="Coordinator model" value={value.model} disabled={busy || value.coordinator !== "codex"} placeholder="Use the current configured model" onChange={e => change({ model: e.target.value })} /></label>
      <p style={{ fontSize: 12, opacity: .7, margin: 0 }}>
        {value.coordinator === "codex" ? "Leave blank to use your signed-in Codex client’s configured model." : "This connected agent coordinates through the Motchi skill. Its own client controls the model."}
      </p>
      {!value.setupComplete && value.suggestedRoles && <Button type="button" size="sm" disabled={busy} onClick={() => change({
        roles: { ...value.roles, ...Object.fromEntries(Object.entries(value.suggestedRoles ?? {}).filter(([id]) => !value.roles[id])) },
      })}>Use suggested roles</Button>}
      <ToggleRow title="Automatically send clear tasks" subtitle="Use assigned roles when you ask Motchi to do work. Ambiguous destinations still need a choice." checked={value.autoDispatchTasks !== false} disabled={busy} change={autoDispatchTasks => change({ autoDispatchTasks })} />

      <strong>{agentLabel} · assigned work</strong>
      {Object.entries(assignments).map(([id, name]) => <ToggleRow key={id} title={name}
        subtitle={value.roles[id] && value.roles[id] !== agent ? `Currently assigned to ${value.roles[id]}. Turning this on reassigns it to ${agentLabel}.` : undefined}
        checked={value.roles[id] === agent} disabled={busy || (!assignable && value.roles[id] !== agent)}
        change={checked => change({ roles: { ...value.roles, [id]: checked ? agent : "" } })} />)}
      {!assignable && <Notice>Connect this agent before assigning new work. Existing assignments are kept.</Notice>}

      {profiles && <div className="motchi-role-prompts">
        <div className="motchi-role-prompts-heading">
          <strong>Role prompts</strong>
          {!newRole && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => { setNewRole(emptyProfile); setDraftIssue(""); setStatus(""); }}>
            <Plus aria-hidden="true" className="size-4" /> Add role
          </Button>}
        </div>
        {Object.entries(profiles).map(([id, profile]) => <details key={id} className="motchi-role-editor">
          <summary>{profile.name} <span>{profile.promptEnabled ? "Prompt on" : "Prompt off"}</span></summary>
          <ToggleRow title={`Use ${profile.name} prompt`} checked={profile.promptEnabled} disabled={busy}
            change={promptEnabled => changeProfile(id, { promptEnabled })} />
          <label>Prompt
            <textarea aria-label={`${profile.name} prompt`} value={profile.prompt} rows={5} maxLength={4000} disabled={busy}
              onChange={e => changeProfile(id, { prompt: e.target.value })} />
          </label>
          {!profile.prompt.trim() && <Notice tone="error">Enter a prompt for {profile.name}.</Notice>}
        </details>)}
        {newRole && <div className="motchi-role-editor motchi-role-create" role="group" aria-label="New role">
          <label>Role name<input value={newRole.name} maxLength={64} disabled={editingFrozen} onChange={e => changeBrief("name", e.target.value)} /></label>
          <label>Purpose<textarea rows={2} value={newRole.purpose} maxLength={600} disabled={editingFrozen} onChange={e => changeBrief("purpose", e.target.value)} /></label>
          <label>What it will do<textarea rows={2} value={newRole.duties} maxLength={1200} disabled={editingFrozen} onChange={e => changeBrief("duties", e.target.value)} /></label>
          {newRole.prompt !== null && <>
            <label>Prompt draft<textarea rows={6} value={newRole.prompt} maxLength={4000} disabled={editingFrozen}
              onChange={e => setNewRole({ ...newRole, prompt: e.target.value })} /></label>
            <ToggleRow title="Use prompt for this role" checked={newRole.promptEnabled} disabled={editingFrozen}
              change={promptEnabled => setNewRole({ ...newRole, promptEnabled })} />
          </>}
          {draftIssue && <Notice tone="error">{draftIssue}</Notice>}
          <div className="motchi-role-prompts-heading">
            <Button type="button" size="sm" variant="outline" disabled={editingFrozen || !canGenerate} onClick={() => void generatePrompt()}>
              <Sparkles aria-hidden="true" className="size-4" /> {generating ? "Drafting…" : "Generate prompt"}
            </Button>
            <Button type="button" size="sm" disabled={editingFrozen || !canGenerate || !canSaveProfiles || !newRole.prompt?.trim()}
              onClick={() => { if (newRole.prompt !== null) void save({ ...newRole, prompt: newRole.prompt }); }}>Save new role</Button>
            <Button type="button" size="sm" variant="ghost" disabled={editingFrozen} onClick={() => { setNewRole(null); setDraftIssue(""); }}>Cancel</Button>
          </div>
        </div>}
      </div>}

      <ToggleRow title="Announce monitoring" checked={value.notifyMonitoring !== false} disabled={busy} change={notifyMonitoring => change({ notifyMonitoring })} />
      <ToggleRow title="Announce finished tasks" checked={value.notifyTaskDone !== false} disabled={busy} change={notifyTaskDone => change({ notifyTaskDone })} />
      <Button type="button" size="sm" disabled={editingFrozen || !canSaveProfiles || (!draft && (!value.coordinator || value.setupComplete))}
        onClick={() => void save()}>{busy ? "Saving…" : "Save coordinator & roles"}</Button>
      {status && <p role="status">{status}</p>}
    </div>}
  </Section>;
}
