import { useEffect, useState } from "react";
import { Button } from "@agent-hud/ui/components/button";
import { Notice, Section } from "../SettingsPrimitives";
import { ToggleRow } from "../SettingsControls";

export type Routing = {coordinator:string;model:string;setupComplete:boolean;autoDispatchTasks?:boolean;roles:Record<string,string>;suggestedRoles?:Record<string,string>;connectedAgents?:string[];notifyMonitoring:boolean;notifyTaskDone:boolean};
const roleNames=[['coding','Developer'],['review','Reviewer'],['testing','Tester'],['research','Researcher'],['planning','Planner'],['writing','Writer']] as const;
type Action=(method:string,params?:Record<string,unknown>)=>Promise<unknown>;

/** Account and role settings share this agent's page and the native route owner. */
export function AgentRoles({agent,ready,action}:{agent:string;ready:boolean;action:Action}) {
  const [saved,setSaved]=useState<Routing|null>(null),[draft,setDraft]=useState<Routing|null>(null);
  const [busy,setBusy]=useState(false),[issue,setIssue]=useState(''),[status,setStatus]=useState('');
  const call=(name:string,args:unknown={})=>action('extension',{method:'motchi.workbench',params:{action:name,arguments:args}});
  useEffect(()=>{let active=true;setSaved(null);setDraft(null);setIssue('');setStatus('');void call('snapshot').then(value=>{if(active)setSaved((value as {routing:Routing}).routing)}).catch(e=>{if(active)setIssue(String(e))});return()=>{active=false}},[agent]);
  const value=draft||saved;
  const change=(patch:Partial<Routing>)=>{if(value){setDraft({...value,...patch});setStatus('')}};
  const save=async()=>{if(!value)return;setBusy(true);setIssue('');try{const result=await call('configure_routing',{coordinator:value.coordinator,model:value.model,roles:value.roles,notifyMonitoring:value.notifyMonitoring,notifyTaskDone:value.notifyTaskDone,setupComplete:true,autoDispatchTasks:value.autoDispatchTasks!==false}) as Routing;setSaved(result);setDraft(null);setStatus('Assignments saved. Motchi will use these roles for new tasks.')}catch(e){setIssue(String(e))}finally{setBusy(false)}};
  const assignable=ready||!!value?.connectedAgents?.includes(agent);
  const agents=Array.from(new Set([...(value?.connectedAgents||[]),...(ready?[agent]:[]),value?.coordinator||''])).filter(Boolean);
  return <Section title="Motchi coordinator & roles" footer="Motchi allocates tasks. Your named recipient overrides a role; an unavailable assignment stays blocked until you choose.">
    {issue&&<Notice tone="error">{issue}</Notice>}
    {value&&<div className="motchi-agent-roles" style={{display:'grid',gap:14,padding:16}}>
      {!value.setupComplete&&<Notice>Set up your team. Keep your connected AI as coordinator, then choose who does each job.</Notice>}
      <label>Motchi coordinator<select aria-label="Motchi coordinator" value={value.coordinator} disabled={busy} onChange={e=>change({coordinator:e.target.value,model:''})}><option value="">Choose a connected agent</option>{agents.map(id=><option key={id} value={id}>{id}{id===value.coordinator&&!value.connectedAgents?.includes(id)?' · saved connection':''}</option>)}</select></label>
      <label>Coordinator model<input aria-label="Coordinator model" value={value.model} disabled={busy||value.coordinator!=='codex'} placeholder="Use the current configured model" onChange={e=>change({model:e.target.value})}/></label>
      <p style={{fontSize:12,opacity:.7,margin:0}}>{value.coordinator==='codex'?'Leave blank to use your signed-in Codex client’s configured model.':'This connected agent coordinates through the Motchi skill. Its own client controls the model.'}</p>
      {!value.setupComplete&&value.suggestedRoles&&<Button size="sm" disabled={busy} onClick={()=>change({roles:{...value.roles,...Object.fromEntries(Object.entries(value.suggestedRoles||{}).filter(([key])=>!value.roles[key]))}})}>Use suggested roles</Button>}
      <ToggleRow title="Automatically send clear tasks" subtitle="Use assigned roles when you ask Motchi to do work. Ambiguous destinations still need a choice." checked={value.autoDispatchTasks!==false} disabled={busy} change={autoDispatchTasks=>change({autoDispatchTasks})}/>
      <strong>{agent} · assigned work</strong>
      {roleNames.map(([role,label])=><ToggleRow key={role} title={label} subtitle={value.roles[role]&&value.roles[role]!==agent?`Currently assigned to ${value.roles[role]}. Turning this on reassigns it to ${agent}.`:undefined} checked={value.roles[role]===agent} disabled={busy||(!assignable&&value.roles[role]!==agent)} change={checked=>change({roles:{...value.roles,[role]:checked?agent:''}})}/>)}
      {!assignable&&<Notice>Connect this agent before assigning new work. Existing assignments are kept.</Notice>}
      <ToggleRow title="Announce monitoring" checked={value.notifyMonitoring!==false} disabled={busy} change={notifyMonitoring=>change({notifyMonitoring})}/>
      <ToggleRow title="Announce finished tasks" checked={value.notifyTaskDone!==false} disabled={busy} change={notifyTaskDone=>change({notifyTaskDone})}/>
      <Button size="sm" disabled={busy||!value.coordinator||(!draft&&value.setupComplete)} onClick={()=>void save()}>{busy?'Saving…':'Save coordinator & roles'}</Button>
      {status&&<p role="status">{status}</p>}
    </div>}
  </Section>;
}
