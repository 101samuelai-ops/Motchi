import { TaskComposer, type ComposerRouting } from "./TaskComposer";
import { useEffect, useRef, useState } from "react";
import { Card, Footnote, SmallButton, useOpenSettingsPage } from "@agent-hud/app/extension";
import { isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import "./workbench.css";

type Request = (method:string,params?:unknown)=>Promise<unknown>;
type Target = {kind:"native"|"mailbox";id:string;label:string;project?:string};
type Draft = {id:string;target:Target;text:string;revision:number;status:string;receipt:Record<string,unknown>};
type Enquiry = {id:string;thread:string;question:string;answer:string;status:string;regenerable?:boolean;generationId?:string;created?:number};
type EnquiryEvent = {
  event: "start" | "delta" | "status" | "done" | "cancelled" | "error";
  requestId: string;
  generationId: string;
  thread: string;
  sequence: number;
  row?: Enquiry;
  text?: string;
  phase?: string;
};
type EnquiryRun = {
  request: string;
  thread: string;
  sequence: number;
  replaces?: string;
  row?: Enquiry;
  statusText?: string;
};
type Question = {id:string;source?:string;title?:string;question?:string;answersQuestion?:boolean;questions?:{answerKey:string;question?:string;header?:string;options?:{label:string;description?:string}[]}[]};
type Session = {id:string;source?:string;client?:string;title?:string;state?:string;reachable?:boolean};
type Project = {id:string;name:string;progress:{scope:string;completed:number|null;total:number|null;percent:number|null};remaining:{id:string;title:string;status:string}[]};
type Proposal={id:string;body:string;digest:string;status:string;project:string;agent:string;conversation:string};
type TaskProgress = {
  id: string; title: string; agent: string; projectId: string; status: string;
  completed: number | null; total: number | null; percent: number | null; stale: boolean;
  steps: {id: string; title: string; status: string}[];
  estimate: {minSeconds: number; maxSeconds: number; basis: string; reportedAt: number; source?: string} | null;
  etaStatus?: string;
};
type State = {taskProgress?:TaskProgress[];chatViews?:Record<string,{memo:string;compressionIssue?:string}>;workflows?:{id:string;text:string;phase:string;status:string;target:{agent:string};issue?:string;history:{phase:string;summary:string}[]}[];routing?:ComposerRouting & {model:string;notifyMonitoring:boolean;notifyTaskDone:boolean};proposals?:Proposal[];queue:Draft[];enquiries:Enquiry[];nativeQuestions:Question[];questions:Question[];projects:Project[];targets?:{sessions?:Session[];reason?:string;error?:string};mailboxes:{id:string;agent:string;conversation:string;project:string}[];planes:{id:string;from_agent:string;to_agent:string;body:string;status:string}[];roles:Record<string,string>;provider:{codex:boolean};messages?:{id:string;at?:string;source?:string;message?:string;text?:string;title?:string}[];notices?:{id:string;at?:string;text?:string;title?:string;message?:string;source?:string}[];replies?:Record<string,{text:string;source:string}>};
const empty:State={queue:[],enquiries:[],nativeQuestions:[],questions:[],projects:[],mailboxes:[],planes:[],roles:{},provider:{codex:false}};
const uid=():string=>crypto.randomUUID();
const enquiryPhases: Record<string, string> = {
  checking_context: "Checking context…",
  preparing_memory: "Preparing conversation memory…",
};
const taskState: Record<string, string> = {
  active: "Agent updating plan", finished: "Run finished", failed: "Run failed", interrupted: "Run interrupted",
  queued: "Queued", received: "Received", replied: "Replied", started: "Started", "turn-ended": "Turn ended",
  pending: "To do", in_progress: "In progress", blocked: "Blocked", completed: "Done",
};
const taskEtaSources: Record<string, string> = {
  agent: "Agent estimate", history: "Measured step history", baseline: "Low confidence",
};
const taskEtaStates: Record<string, string> = {
  "not-started": "Queued for the agent", "waiting-input": "Waiting for your answer",
  blocked: "Waiting on a blocker", confirming: "Waiting for completion confirmation",
  complete: "0 min · run finished", finished: "0 min · run finished", ended: "Run ended",
  interrupted: "Run interrupted", failed: "Run failed", "awaiting-update": "Waiting for an agent update",
};
function duration(seconds: number) {
  if (seconds < 60) return `${seconds} sec`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60), rest = minutes % 60;
  return rest ? `${hours} hr ${rest} min` : `${hours} hr`;
}
function TaskProgressCard({task, project}: {task: TaskProgress; project?: string}) {
  const remaining = task.steps.filter(step => step.status !== "completed");
  const hiddenRemaining = (task.total ?? 0) - (task.completed ?? 0) - remaining.length;
  const estimate = task.estimate;
  const range = estimate && [duration(estimate.minSeconds), duration(estimate.maxSeconds)];
  const etaState = taskEtaStates[task.etaStatus ?? task.status] ?? taskEtaStates["awaiting-update"];
  const value = task.percent === null ? "—" : `${task.percent}%`;
  return <Card><article className="motchi-task-progress">
    <header>
      <div className="motchi-task-ring" role={task.percent === null ? undefined : "progressbar"}
        aria-label={`${task.title} step progress`} aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={task.percent ?? undefined}>
        <svg viewBox="0 0 44 44" aria-hidden="true">
          <circle cx="22" cy="22" r="18"/><circle cx="22" cy="22" r="18" pathLength="100"
            strokeDasharray={`${task.percent ?? 0} 100`} transform="rotate(-90 22 22)"/>
        </svg>
        <span>{value}</span>
      </div>
      <div><strong>{task.title}</strong><p>{[task.agent, project, taskState[task.status] || task.status].filter(Boolean).join(" · ")}</p></div>
    </header>
    <p>{task.stale ? "Plan update is stale." : task.total === null ? "No checklist reported." : `${task.completed} of ${task.total} steps done`}</p>
    {remaining.length > 0 && <details>
      <summary>Remaining work</summary>
      <ol>{remaining.map(step => <li key={step.id}>{step.title} <small>· {taskState[step.status] || step.status}</small></li>)}</ol>
      {hiddenRemaining > 0 && <p>{hiddenRemaining} more unfinished steps</p>}
    </details>}
    <p>ETA · {range && estimate ? <>{range[0] === range[1] ? range[0] : range.join(" – ")}
      <small title={estimate.basis}> · {taskEtaSources[estimate.source ?? "agent"] ?? taskEtaSources.agent}{task.stale ? " · last plan" : ""}</small>
    </> : etaState}</p>
  </article></Card>;
}
function Plane({flying=false}:{flying?:boolean}){return <svg className={`motchi-plane ${flying?"is-flying":""}`} viewBox="0 0 24 24" aria-hidden="true"><path d="m3 11 18-8-7 18-3-7-8-3Zm8 3L21 3" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"/></svg>}
function saved<T>(key:string,fallback:T):T{try{return JSON.parse(localStorage.getItem(key)||"null")??fallback}catch{return fallback}}
function QuestionCard({card,native,call,refresh}:{card:Question;native:boolean;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>}){
  const [answers,setAnswers]=useState<Record<string,string>>(()=>saved(`motchi-answer-${card.id}`,{}));
  const [error,setError]=useState("");const [sending,setSending]=useState(false);
  const [uncertain,setUncertain]=useState(()=>saved(`motchi-answer-uncertain-${card.id}`,false));
  const fields=card.questions??[{answerKey:"answer",question:card.question}];
  const change=(key:string,value:string)=>{const next={...answers,[key]:value};setAnswers(next);localStorage.setItem(`motchi-answer-${card.id}`,JSON.stringify(next));};
  const submit=async()=>{
    setSending(true);setError("");
    // Persist before dispatch. Reload cannot turn a lost response into a replay.
    localStorage.setItem(`motchi-answer-uncertain-${card.id}`,"true");setUncertain(true);
    try{
      const result=await call(native?"answer":"reply",native?{expected:card,answers:Object.fromEntries(fields.map(field=>[field.answerKey,answers[field.answerKey]]))}:{id:card.id,text:answers.answer}) as {accepted?:boolean;delivery?:string;error?:string};
      if(result.accepted===false){
        if(result.delivery==="not_submitted"){localStorage.removeItem(`motchi-answer-uncertain-${card.id}`);setUncertain(false);}
        setError(result.error||"Your answer was not confirmed.");await refresh();return;
      }
      localStorage.removeItem(`motchi-answer-${card.id}`);localStorage.removeItem(`motchi-answer-uncertain-${card.id}`);setUncertain(false);await refresh();
    }catch(e){setError(String(e))}finally{setSending(false)}
  };
  return <Card><div className="motchi-question"><strong>{card.source||"Connected agent"} asks {card.title&&`· ${card.title}`}</strong>{fields.map(q=><label key={q.answerKey}>{q.question||q.header||"Your answer"}<textarea value={answers[q.answerKey]||""} onChange={e=>change(q.answerKey,e.target.value)}/>{q.options?.map(o=><button className="motchi-choice" key={o.label} onClick={()=>change(q.answerKey,o.label)} title={o.description}>{o.label}</button>)}</label>)}{native&&!card.answersQuestion?<Footnote>This request has no reply connection. Your draft is saved; its original agent must reconnect.</Footnote>:<SmallButton disabled={sending||uncertain||fields.some(q=>!answers[q.answerKey]?.trim())} onClick={()=>void submit()}>{sending?"Sending…":uncertain?"Delivery unconfirmed":"Reply through Motchi"}</SmallButton>}{error&&<p role="alert">{error}</p>}{uncertain&&!sending&&<Footnote>Your answer is retained. Refresh the original request before any new send.</Footnote>}</div></Card>
}
function QueueCard({row,call,refresh}:{row:Draft;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>}){
  const [text,setText]=useState(row.text),[busy,setBusy]=useState(false),[issue,setIssue]=useState("");
  const action=async(name:string)=>{setBusy(true);setIssue("");try{await call(name,{id:row.id,revision:row.revision,text});await refresh()}catch(e){setIssue(String(e));await refresh()}finally{setBusy(false)}};
  return <Card><div className="motchi-queue-card"><div className="motchi-line"><Plane flying={busy||row.status==="dispatching"}/><strong>{row.target.label}</strong><span role="status">{busy?"Sending…":row.status==="dispatching"?"Delivery unconfirmed":row.status}</span></div>{row.status==="draft"?<textarea aria-label="Edit queued instruction" value={text} onChange={e=>setText(e.target.value)}/>:<p className="motchi-body">{row.text}</p>}<div className="motchi-actions">{row.status==="draft"?<><SmallButton disabled={busy||text===row.text||!text.trim()} onClick={()=>void action("edit")}>Save edit</SmallButton><SmallButton disabled={busy||text!==row.text} onClick={()=>void action("send")}><Plane/> Send paper plane</SmallButton><SmallButton disabled={busy} onClick={()=>void action("cancel")}>Discard</SmallButton></>:row.status!=="cancelled"&&(row.target.kind==="mailbox"||typeof row.receipt.id==="string")?<SmallButton disabled={busy} onClick={()=>void action("refresh_receipt")}>Check reply</SmallButton>:null}</div>{typeof row.receipt.reason==="string"&&<Footnote>{row.receipt.reason}</Footnote>}{typeof row.receipt.answer==="string"&&<p className="motchi-body">{row.receipt.answer}</p>}{issue&&<p role="alert">{issue}</p>}</div></Card>
}
function ProposalCard({row,call,refresh}:{row:Proposal;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>}){
  const [text,setText]=useState(row.body),[busy,setBusy]=useState(false),[issue,setIssue]=useState("");
  const act=async(action:string)=>{setBusy(true);try{await call(action,{id:row.id,project:row.project,digest:row.digest,text});await refresh()}catch(e){setIssue(String(e))}finally{setBusy(false)}};
  return <Card><div className="motchi-queue-card"><div className="motchi-line"><Plane flying={busy}/><strong>{row.agent} · {row.conversation}</strong><span>{row.status}</span></div>{row.status==="draft"?<><textarea aria-label="Edit agent proposal" value={text} onChange={e=>setText(e.target.value)}/><div className="motchi-actions"><SmallButton disabled={busy||!text.trim()} onClick={()=>void act("confirm_work")}><Plane/> Queue instruction</SmallButton><SmallButton disabled={busy} onClick={()=>void act("discard_work")}>Discard</SmallButton></div></>:<p className="motchi-body">{row.body}</p>}{issue&&<p role="alert">{issue}</p>}</div></Card>;
}
export function Workbench({request}:{request:Request}){
  const [data,setData]=useState<State>(empty),[issue,setIssue]=useState("");
  const [tab,setTab]=useState("Overview"),[text,setText]=useState(()=>saved("motchi-workbench-composer",""));
  const [target,setTarget]=useState(""),[busy,setBusy]=useState(false);
  const [thread,setThread]=useState(()=>saved("motchi-enquiry-thread",uid()));
  const [question,setQuestion]=useState(()=>saved("motchi-enquiry-draft",""));
  const [asking,setAsking]=useState(false),[folder,setFolder]=useState("");
  const composerRevision=useRef(0),enquiryRevision=useRef(0);
  const currentEnquiry=useRef<EnquiryRun|null>(null);
  const enquiryListener=useRef<Promise<() => void>|null>(null);
  const [liveEnquiry,setLiveEnquiry]=useState<EnquiryRun|null>(null);
  const [stopping,setStopping]=useState("");
  useEffect(()=>{
    if(!isTauri())return;
    let active=true;
    const subscription=listen<EnquiryEvent>("motchi:enquiry",({payload})=>{
      const run=currentEnquiry.current;
      if(!active||!run||payload.requestId!==run.request||payload.thread!==run.thread||
         payload.sequence<=run.sequence)return;
      if(payload.event==="start"){
        if(run.row||payload.row?.id!==payload.generationId||payload.row.thread!==run.thread)return;
        run.row=payload.row;
      }else{
        if(!run.row||run.row.id!==payload.generationId||
           !["thinking","stopping"].includes(run.row.status))return;
        if(payload.event==="delta"&&run.row.status==="thinking"&&typeof payload.text==="string"){
          run.row={...run.row,answer:run.row.answer+payload.text};
        }else if(payload.event==="status"&&payload.phase){
          run.statusText=enquiryPhases[payload.phase];
        }else if(payload.row?.id===run.row.id&&payload.row.thread===run.thread){
          run.row=payload.row;
        }
      }
      run.sequence=payload.sequence;
      setLiveEnquiry({...run});
    });
    enquiryListener.current=subscription;
    void subscription.catch(()=>{});
    return()=>{active=false;enquiryListener.current=null;void subscription.then(unlisten=>unlisten(),()=>{});};
  },[]);
  const seenQuestions=useRef(new Set<string>());
  useEffect(()=>{const ids=[...data.nativeQuestions,...data.questions].map(q=>q.id);if(ids.some(id=>!seenQuestions.current.has(id)))setTab("Questions");ids.forEach(id=>seenQuestions.current.add(id));},[data.nativeQuestions,data.questions]);
  const requestRef=useRef(request);requestRef.current=request;
  const openPage=useOpenSettingsPage();
  const call=(action:string,args:unknown)=>requestRef.current("motchi.workbench",{action,arguments:args});
  const refresh=async()=>{try{setData(await call("snapshot",{}) as State);setIssue("")}catch(e){setIssue(String(e))}};
  useEffect(()=>{let mounted=true,pending=false;const poll=async()=>{if(pending)return;pending=true;try{const state=await call("snapshot",{});if(mounted){setData(state as State);setIssue("")}}catch(e){if(mounted)setIssue(String(e))}finally{pending=false}};void poll();const timer=setInterval(()=>void poll(),3000);return()=>{mounted=false;clearInterval(timer)}},[]);
  const targets:Target[]=[...(data.targets?.sessions||[]).filter(s=>s.reachable===true).map(s=>({kind:"native" as const,id:s.id,label:`${s.client||s.source} · ${s.title||s.id}`})),...data.mailboxes.filter(m=>m.agent!=="motchi").map(m=>({kind:"mailbox" as const,id:m.id,project:m.project,label:`${m.agent} · ${m.conversation}`}))];
  const add=async()=>{const destination=targets.find(t=>t.id===target);if(!destination)return;setBusy(true);const revision=composerRevision.current;try{await call("draft",{id:uid(),target:destination,text});if(composerRevision.current===revision){setText("");localStorage.removeItem("motchi-workbench-composer");}await refresh();setTab("Paper planes")}catch(e){setIssue(String(e))}finally{setBusy(false)}};
  const ask=async(retry?:Enquiry)=>{
    const submitted=retry?.question||question;
    if(currentEnquiry.current||!submitted.trim())return;
    setAsking(true);
    const run:EnquiryRun={request:uid(),thread,sequence:0,replaces:retry?.id};
    currentEnquiry.current=run;
    const revision=enquiryRevision.current;
    if(!retry){setQuestion("");localStorage.removeItem("motchi-enquiry-draft");}
    localStorage.setItem("motchi-enquiry-thread",JSON.stringify(thread));
    try{
      await enquiryListener.current;
      const row=await call("enquire",{id:run.request,thread,text:submitted,...(retry?{regenerate:retry.id}:{})}) as Enquiry;
      run.row=row;
      setLiveEnquiry({...run});
      await refresh();
    }catch(e){
      setIssue(String(e));
      if(!run.row&&!retry&&enquiryRevision.current===revision){
        setQuestion(submitted);
        localStorage.setItem("motchi-enquiry-draft",JSON.stringify(submitted));
      }else if(run.row?.status==="thinking"||run.row?.status==="stopping"){
        run.row={...run.row,status:"interrupted"};
        setLiveEnquiry({...run});
      }
    }finally{
      currentEnquiry.current=null;
      setAsking(false);
    }
  };
  const questions=[...data.nativeQuestions.map(card=>({card,native:true})),...data.questions.map(card=>({card,native:false}))];
  const live=liveEnquiry?.row?.thread===thread?liveEnquiry:null;
  const savedTurn=live?.row&&data.enquiries.find(e=>e.id===live.row?.id);
  const streamTurn=!savedTurn||["thinking","stopping"].includes(savedTurn.status)?live?.row:undefined;
  const turns=data.enquiries.filter(e=>e.thread===thread&&e.id!==live?.replaces&&e.id!==streamTurn?.id);
  if(streamTurn)turns.push(streamTurn);
  turns.sort((a,b)=>(a.created||0)-(b.created||0));
  if(turns.length>4)turns.splice(0,turns.length-4);
  const active=turns.find(e=>["thinking","stopping"].includes(e.status));
  const stop=async()=>{
    if(!active||stopping===active.id||active.status==="stopping")return;
    setStopping(active.id);
    try{
      const row=await call("cancel_enquiry",{id:active.generationId||active.id,thread:active.thread}) as Enquiry;
      const run=currentEnquiry.current;
      if(run?.row?.id===row.id&&["thinking","stopping"].includes(run.row.status)){
        run.row=row;
        setLiveEnquiry({...run});
      }
      await refresh();
    }catch(e){setIssue(String(e))}
    finally{setStopping("");}
  };
  const [archive,setArchive]=useState<Enquiry[]>([]);
  return <div className="motchi-workbench"><div className="motchi-workbench-heading"><div><h2>Talk with Motchi</h2><p>Your agents, questions and next steps in one place.</p></div><SmallButton onClick={()=>openPage?.("agents")}>Agents & roles</SmallButton></div><nav aria-label="Motchi workspace">{["Overview","Questions","Enquiries","Paper planes"].map(name=><button key={name} className={tab===name?"selected":""} onClick={()=>setTab(name)}>{name}{name==="Questions"&&questions.length>0?` · ${questions.length}`:""}</button>)}</nav>{issue&&<p role="alert" className="motchi-issue">{issue}</p>}
  {tab==="Overview"&&<><TaskComposer projects={data.projects} routing={data.routing} call={call} refresh={refresh} openAgents={()=>openPage?.("agents")} showMessages={()=>setTab("Paper planes")}/><h3>Team workflow</h3>{(data.workflows||[]).map(w=><Card key={w.id}><div className="motchi-project"><strong>{w.text}</strong><p>Development → Review → Fix → Verify</p><p role="status">{w.phase} · {w.target.agent} · {w.status}</p>{w.issue&&<p>{w.issue}</p>}{w.history.slice(-2).map((h,i)=><p key={i}>{h.phase}: {h.summary}</p>)}{!["completed","cancelled"].includes(w.status)&&<SmallButton onClick={()=>void call("cancel_workflow",{id:w.id}).then(refresh)}>Stop next handoffs</SmallButton>}</div></Card>)}{!!data.taskProgress?.length&&<><h3>Task progress</h3><div className="motchi-task-progress-list">{data.taskProgress.map(task=><TaskProgressCard key={task.id} task={task} project={data.projects.find(p=>p.id===task.projectId)?.name}/>)}</div></>}<h3>Project progress</h3>{!data.projects.length&&<Footnote>Add a project folder, then connect its agents with the bundled Motchi skill/MCP settings.</Footnote>}{data.projects.map(p=><Card key={p.id}><div className="motchi-project"><strong>{p.name}</strong><p>{p.progress.total===null?"Current progress unavailable":`${p.progress.completed} / ${p.progress.total} recorded steps`} · {p.progress.scope==="request"?"Current task":"Overall project"}</p>{p.progress.percent!==null&&<progress max={100} value={p.progress.percent}/>}<ul>{p.remaining.slice(0,6).map(t=><li key={t.id}>{t.title} <small>· {t.status}</small></li>)}</ul></div></Card>)}<div className="motchi-actions"><input aria-label="Project folder" placeholder="Full project folder path" value={folder} onChange={e=>setFolder(e.target.value)}/><SmallButton disabled={!folder.trim()} onClick={()=>void call("register",{path:folder}).then(()=>{setFolder("");return refresh()}).catch(e=>setIssue(String(e)))}>Add project</SmallButton></div><h3>Latest agent replies</h3>{Object.entries(data.replies||{}).map(([id,r])=><Card key={id}><div className="motchi-project"><strong>{r.source}</strong><p className="motchi-body">{r.text}</p></div></Card>)}<div className="motchi-updates"><h3>Agent updates</h3>{[...(data.messages||[]),...(data.notices||[])].sort((a,b)=>(Date.parse(b.at||"")||0)-(Date.parse(a.at||"")||0)).slice(0,30).map(n=><p key={n.id}><strong>{n.source}</strong> {n.text||n.message||n.title||"Agent activity updated"}</p>)}</div><Footnote>Recorded progress is evidence supplied by agents, not a release certification. Voice is available only in the qualified Mac companion.</Footnote></>}
  {tab==="Questions"&&<>{!questions.length&&<Footnote>No agent is waiting for an answer.</Footnote>}{questions.map(({card,native})=><QuestionCard key={card.id} card={card} native={native} call={call} refresh={refresh}/>)}</>}
  {tab==="Enquiries"&&<>
    <div className="motchi-line"><h3>Independent enquiry</h3><SmallButton onClick={()=>{const id=uid();setThread(id);setArchive([]);localStorage.setItem("motchi-enquiry-thread",JSON.stringify(id))}}>New enquiry chat</SmallButton></div>
    <Footnote>Ask about progress or discuss a change while the task continues. This uses your configured coordinator connection in a separate read-only conversation. To send instructions, create a paper-plane draft.</Footnote>
    {!data.provider.codex&&<p>Standalone enquiries need a connected Codex coordinator. Other coordinators use their own client with the Motchi skill. Existing task questions keep their original reply connection.</p>}
    <select aria-label="Enquiry chat" value={thread} onChange={e=>{setThread(e.target.value);setArchive([]);localStorage.setItem("motchi-enquiry-thread",JSON.stringify(e.target.value))}}>
      <option value={thread}>Current enquiry</option>{Array.from(new Set(data.enquiries.map(e=>e.thread))).filter(t=>t!==thread).map(t=><option key={t} value={t}>{data.enquiries.find(e=>e.thread===t)?.question.slice(0,60)}</option>)}
    </select>
    {data.chatViews?.[thread]?.memo&&<details><summary>Conversation memo</summary><p className="motchi-body">{data.chatViews[thread].memo}</p></details>}
    {data.chatViews?.[thread]?.compressionIssue&&<Footnote>{data.chatViews[thread].compressionIssue}</Footnote>}
    {turns.map((e,i)=><Card key={e.id}>
      <div className="motchi-enquiry">
        <p className="motchi-user-turn">{e.question}</p>
        <p className="motchi-body motchi-assistant-turn" aria-busy={e.status==="thinking"}>
          {e.answer||(e.status==="thinking"?(e.id===live?.row?.id?live.statusText:undefined)||"Thinking…":e.status)}
          {e.status==="thinking"&&<span aria-hidden="true" className="motchi-stream-cursor"/>}
          {e.status==="cancelled"&&<small>【已停止】</small>}
        </p>
        {i===turns.length-1&&e.regenerable&&!active&&<SmallButton disabled={asking} onClick={()=>void ask(e)}>重新生成</SmallButton>}
      </div>
    </Card>)}
    <details key={thread} onToggle={e=>{if(e.currentTarget.open)void call("chat_archive",{thread}).then(v=>setArchive(v as Enquiry[])).catch(x=>setIssue(String(x)))}}>
      <summary>Local history</summary>{archive.filter(e=>e.thread===thread).map(e=><p className="motchi-body" key={e.id}>{e.question}{"\n"}{e.answer}</p>)}
    </details>
    <label>Ask Motchi<textarea placeholder="What changed? Why is this blocked?" value={question} onChange={e=>{enquiryRevision.current++;setQuestion(e.target.value);localStorage.setItem("motchi-enquiry-draft",JSON.stringify(e.target.value))}}/></label>
    <SmallButton disabled={active?.status==="stopping"||!!stopping||(!active&&(asking||!question.trim()))} onClick={()=>active?void stop():void ask()}>{active?"停止":asking?"Connecting…":"Ask Motchi"}</SmallButton>
  </>}
  {tab==="Paper planes"&&<><Footnote>Draft and edit instructions here. Sending to a native chat queues the next turn; a cooperative mailbox is picked up at the agent’s next safe check. Neither interrupts its current task.</Footnote><label>Destination<select aria-label="Destination" value={target} onChange={e=>setTarget(e.target.value)}><option value="">Choose a connected agent/chat</option>{targets.map(t=><option key={t.id} value={t.id}>{t.label}</option>)}</select></label>{!targets.length&&<p>No reachable destination. Connect the agent’s native HUD plugin or open its Motchi MCP mailbox. Browser sign-in alone does not enable messaging.</p>}<label>Additional instruction<textarea aria-label="Additional instruction" value={text} onChange={e=>{composerRevision.current++;setText(e.target.value);localStorage.setItem("motchi-workbench-composer",JSON.stringify(e.target.value))}} placeholder="Add this detail to the task…"/></label><SmallButton disabled={busy||!text.trim()||!targets.some(t=>t.id===target)} onClick={()=>void add()}>Save editable draft</SmallButton>{data.queue.map(r=><QueueCard key={`${r.id}:${r.revision}`} row={r} call={call} refresh={refresh}/>)}<h3>Agent task proposals</h3>{(data.proposals||[]).map(p=><ProposalCard key={p.id+":"+p.status} row={p} call={call} refresh={refresh}/>)}<h3>Agent-to-agent paper planes</h3>{data.planes.map(p=><Card key={p.id}><div className="motchi-queue-card"><div className="motchi-line"><Plane/><strong>{p.from_agent} → {p.to_agent}</strong><span>{p.status}</span></div><p className="motchi-body">{p.body}</p></div></Card>)}</>}
  </div>;
}
