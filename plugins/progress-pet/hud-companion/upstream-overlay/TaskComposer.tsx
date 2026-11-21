import {useRef,useState} from 'react';
import {Card,SmallButton} from '@agent-hud/app/extension';

export type ComposerRouting={setupComplete:boolean;coordinator:string;roles:Record<string,string>;roleProfiles?:Record<string,{name:string}>;connectedAgents?:string[]};
type Destination={kind:'native'|'mailbox';id:string;project:string;agent:string;label:string};
type Props={projects:{id:string;name:string}[];routing?:ComposerRouting;call:(action:string,args:unknown)=>Promise<unknown>;refresh:()=>Promise<void>;openAgents:()=>void;showMessages:()=>void};
const builtInRoles={coding:'Development',review:'Review',testing:'Testing',research:'Research',planning:'Planning',writing:'Writing'};
function read(){try{return JSON.parse(localStorage.getItem('motchi-task-draft')||'{}')}catch{return {}}}
export function TaskComposer({projects,routing,call,refresh,openAgents,showMessages}:Props){
 const [form,setForm]=useState<{text:string;project:string;role:string;agent:string}>(()=>({text:'',project:'',role:'',agent:'',...read()}));
 const [busy,setBusy]=useState(false),[notice,setNotice]=useState(''),[choices,setChoices]=useState<Destination[]>([]);
 const roleOptions={...builtInRoles,...Object.fromEntries(Object.entries(routing?.roleProfiles??{}).filter(([id])=>id!=='coordinator').map(([id,profile])=>[id,profile.name]))};
 const revision=useRef(0),inFlight=useRef(false);const project=form.project||(projects.length===1?projects[0].id:'');
 const update=(patch:Partial<typeof form>)=>{revision.current++;const next={...form,...patch};setForm(next);localStorage.setItem('motchi-task-draft',JSON.stringify(next));setNotice('');setChoices([])};
 const send=async(target?:Destination)=>{
  if(inFlight.current||!form.text.trim()||!project)return;inFlight.current=true;setBusy(true);setNotice('');setChoices([]);const submitted=revision.current;
  let routed=false;
  const clearSubmitted=()=>{if(submitted===revision.current){const next={...form,text:''};setForm(next);localStorage.setItem('motchi-task-draft',JSON.stringify(next));}};
  try{
   const result=await call('coordinate_task',{id:crypto.randomUUID(),project,text:form.text,...(form.role?{role:form.role}:{}),...(form.agent?{agent:form.agent}:{}),...(target?{target}:{})}) as {status:string;workflow?:{phase:string;status:string;target:{agent:string};issue?:string};reason?:string;choices?:Destination[];draft?:{id:string;revision:number};agent?:string;purpose?:string};
   if(result.status==='started'&&result.workflow){routed=true;clearSubmitted();setNotice(`Motchi is monitoring “${form.text.slice(0,100)}”. ${result.workflow.phase} → ${result.workflow.target.agent}. ${result.workflow.issue||''}`);return;}
   if(result.status!=='ready'||!result.draft){if(submitted===revision.current){setNotice(result.reason||'Choose a destination. Your task is saved.');setChoices(result.choices||[]);}return;}
   routed=true;
   const row=await call('send',{id:result.draft.id,revision:result.draft.revision}) as {status:string;receipt?:{reason?:string}};
   const purpose=routing?.roleProfiles?.[result.purpose??'']?.name??result.purpose;
   setNotice(['queued','taken','started','received','replied','done'].includes(row.status)?`“${form.text.slice(0,100)}” sent to ${result.agent} for ${purpose}.`:row.receipt?.reason||'Delivery is unconfirmed. Check the saved message before sending anything again.');
   clearSubmitted();
  }catch(e){setNotice(routed?'Your task is saved in Paper planes. Check its delivery status before sending again.':String(e));if(routed)clearSubmitted();}
  finally{await refresh();inFlight.current=false;setBusy(false)}
 };
 return <Card><div className="motchi-task-composer">
  <div className="motchi-line"><h3>Give Motchi a task</h3><SmallButton onClick={openAgents}>Agents & roles</SmallButton></div>
  {!routing?.setupComplete&&<p>Choose Motchi’s coordinator and your team’s roles in Agents first.</p>}
  <label>Project<select aria-label="Task project" value={project} disabled={busy} onChange={e=>update({project:e.target.value})}><option value="">Choose a project</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
  <label>Task<textarea aria-label="Task for Motchi" placeholder="What would you like your team to do?" value={form.text} onChange={e=>update({text:e.target.value})}/></label>
  <div className="motchi-task-options"><label>Purpose<select aria-label="Task purpose" value={form.role} disabled={busy} onChange={e=>update({role:e.target.value})}><option value="">Choose from the task</option>{Object.entries(roleOptions).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
  <label>Send to<select aria-label="Task recipient" value={form.agent} disabled={busy} onChange={e=>update({agent:e.target.value})}><option value="">Use the assigned role</option>{(routing?.connectedAgents||[]).map(id=><option key={id} value={id}>{id} · override</option>)}</select></label></div>
  <div className="motchi-actions"><SmallButton disabled={busy||!form.text.trim()||!project||!routing?.setupComplete} onClick={()=>void send()}><svg className={`motchi-plane ${busy?'is-flying':''}`} aria-hidden="true" viewBox="0 0 24 24"><path d="m3 3 19 9-19 9 4-9-4-9Zm4 9h15" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round"/></svg>{busy?'Sending task…':'Send task'}</SmallButton><SmallButton onClick={showMessages}>View deliveries</SmallButton></div>
  {notice&&<p role="status">{notice}</p>}
  {choices.length>0&&<div aria-label="Choose task destination" className="motchi-actions">{choices.map(choice=><SmallButton key={`${choice.kind}:${choice.id}`} disabled={busy} onClick={()=>void send(choice)}>Send to {choice.label}</SmallButton>)}</div>}
 </div></Card>;
}
