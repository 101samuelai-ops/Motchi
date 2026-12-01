import { TaskComposer, type ComposerRouting } from "./TaskComposer";
import { useEffect, useRef, useState } from "react";
import { ArrowUp, ChevronRight, Ellipsis, Folder, Mic, Package, PanelRight, Sparkles, Square, X } from "lucide-react";
import { Card, Footnote, SmallButton, useOpenSettingsPage } from "@agent-hud/app/extension";
import { isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { WorkbenchNavigation } from "./WorkbenchNavigation";
import { TaskProgressCard, taskState, type TaskProgress } from "./TaskProgressCard";
import { Orchestra, type OrchestraRun, type OrchestraTeam } from "./Orchestra";
import { GalleryDialog, ProjectChecklists, SkillLibrary, bundledSkillCount, validSkillNames, type WorkbenchProject } from "./WorkbenchGalleries";
import "./motchi-palette.css";
import "./workbench.css";
import "./antigravity-chat.css";

const chatClock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
function messageTime(created?: number) {
  return created && Number.isFinite(created) ? chatClock.format(new Date(created * 1000)) : "";
}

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
type Project = WorkbenchProject;
type Proposal={id:string;body:string;digest:string;status:string;project:string;agent:string;conversation:string};
type State = {taskProgress?:TaskProgress[];chatViews?:Record<string,{memo:string;compressionIssue?:string}>;workflows?:OrchestraRun[];orchestraTeams?:OrchestraTeam[];routing?:ComposerRouting & {model:string;notifyMonitoring:boolean;notifyTaskDone:boolean};proposals?:Proposal[];queue:Draft[];enquiries:Enquiry[];nativeQuestions:Question[];questions:Question[];projects:Project[];targets?:{sessions?:Session[];reason?:string;error?:string};mailboxes:{id:string;agent:string;conversation:string;project:string}[];planes:{id:string;from_agent:string;to_agent:string;body:string;status:string}[];roles:Record<string,string>;provider:{codex:boolean};messages?:{id:string;at?:string;source?:string;message?:string;text?:string;title?:string}[];notices?:{id:string;at?:string;text?:string;title?:string;message?:string;source?:string}[];replies?:Record<string,{text:string;source:string}>};
const empty:State={queue:[],enquiries:[],nativeQuestions:[],questions:[],projects:[],mailboxes:[],planes:[],roles:{},provider:{codex:false}};
const uid=():string=>crypto.randomUUID();
const enquiryPhases: Record<string, string> = {
  checking_context: "Checking context…",
  preparing_memory: "Preparing conversation memory…",
};
function Plane({flying=false}:{flying?:boolean}){return <svg className={`motchi-plane ${flying?"is-flying":""}`} viewBox="0 0 24 24" aria-hidden="true"><path d="m3 11 18-8-7 18-3-7-8-3Zm8 3L21 3" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"/></svg>}
function saved<T>(key:string,fallback:T):T{try{return JSON.parse(localStorage.getItem(key)||"null")??fallback}catch{return fallback}}
const enquiryDraftKey = (thread: string) => `motchi-enquiry-draft:${thread}`;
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
const railMonograms: Record<string, string> = {
  codex: "CX",
  claude: "CL",
  "claude-desktop": "CL",
  gemini: "GM",
  antigravity: "AG",
  copilot: "CP",
  cursor: "CR",
  opencode: "OC",
  qwen: "QW",
  hermes: "HM",
};
const railAgentColors: Record<string, string> = {
  codex: "#60a5fa",
  claude: "#34d399",
  "claude-desktop": "#34d399",
  gemini: "#a78bfa",
  antigravity: "#a78bfa",
  copilot: "#38bdf8",
  cursor: "#22d3ee",
  opencode: "#fbbf24",
  qwen: "#fb923c",
  hermes: "#f472b6",
};
function QueueCard({row,call,refresh,onSend}:{row:Draft;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>;onSend?:(origin:HTMLElement|null,targetLabel:string)=>void}){
  const [text,setText]=useState(row.text),[busy,setBusy]=useState(false),[issue,setIssue]=useState("");
  const cardRef=useRef<HTMLDivElement>(null);
  const action=async(name:string)=>{
    setBusy(true);setIssue("");
    if(name==="send")onSend?.(cardRef.current,row.target.label);
    try{await call(name,{id:row.id,revision:row.revision,text});await refresh()}catch(e){setIssue(String(e));await refresh()}finally{setBusy(false)}
  };
  return <Card><div ref={cardRef} className="motchi-queue-card"><div className="motchi-line"><Plane flying={busy||row.status==="dispatching"}/><strong>{row.target.label}</strong><span role="status">{busy?"Sending…":row.status==="dispatching"?"Delivery unconfirmed":row.status}</span></div>{row.status==="draft"?<textarea aria-label="Edit queued instruction" value={text} onChange={e=>setText(e.target.value)}/>:<p className="motchi-body">{row.text}</p>}<div className="motchi-actions">{row.status==="draft"?<><SmallButton disabled={busy||text===row.text||!text.trim()} onClick={()=>void action("edit")}>Save edit</SmallButton><SmallButton disabled={busy||text!==row.text} onClick={()=>void action("send")}><Plane/> Send paper plane</SmallButton><SmallButton disabled={busy} onClick={()=>void action("cancel")}>Discard</SmallButton></>:row.status!=="cancelled"&&(row.target.kind==="mailbox"||typeof row.receipt.id==="string")?<SmallButton disabled={busy} onClick={()=>void action("refresh_receipt")}>Check reply</SmallButton>:null}</div>{typeof row.receipt.reason==="string"&&<Footnote>{row.receipt.reason}</Footnote>}{typeof row.receipt.answer==="string"&&<p className="motchi-body">{row.receipt.answer}</p>}{issue&&<p role="alert">{issue}</p>}</div></Card>
}
function ProposalCard({row,call,refresh}:{row:Proposal;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>}){
  const [text,setText]=useState(row.body),[busy,setBusy]=useState(false),[issue,setIssue]=useState("");
  const act=async(action:string)=>{setBusy(true);try{await call(action,{id:row.id,project:row.project,digest:row.digest,text});await refresh()}catch(e){setIssue(String(e))}finally{setBusy(false)}};
  return <Card><div className="motchi-queue-card"><div className="motchi-line"><Plane flying={busy}/><strong>{row.agent} · {row.conversation}</strong><span>{row.status}</span></div>{row.status==="draft"?<><textarea aria-label="Edit agent proposal" value={text} onChange={e=>setText(e.target.value)}/><div className="motchi-actions"><SmallButton disabled={busy||!text.trim()} onClick={()=>void act("confirm_work")}><Plane/> Queue instruction</SmallButton><SmallButton disabled={busy} onClick={()=>void act("discard_work")}>Discard</SmallButton></div></>:<p className="motchi-body">{row.body}</p>}{issue&&<p role="alert">{issue}</p>}</div></Card>;
}
export function Workbench({request}:{request:Request}){
  const [data,setData]=useState<State>(empty),[issue,setIssue]=useState("");
  const [snapshotIssue,setSnapshotIssue]=useState("");
  const [preparing,setPreparing]=useState(false);
  const [draftsByChat,setDraftsByChat]=useState<Record<string,string[]>>(()=>saved("motchi-chat-paper-planes",{}));
  const [tab,setTab]=useState("Enquiries"),[text,setText]=useState(()=>saved("motchi-workbench-composer",""));
  const [target,setTarget]=useState(""),[busy,setBusy]=useState(false);
  const [thread,setThread]=useState(()=>saved("motchi-enquiry-thread",uid()));
  const [question,setQuestion]=useState(()=>saved(enquiryDraftKey(thread),saved("motchi-enquiry-draft","")));
  const [sidebarCollapsed,setSidebarCollapsed]=useState(()=>saved("motchi-chat-sidebar-collapsed",false));
  const [rightRailCollapsed,setRightRailCollapsed]=useState(()=>saved("motchi-chat-right-rail-collapsed",false));
  const shellRef=useRef<HTMLDivElement>(null);
  const flightLayerRef=useRef<HTMLDivElement>(null);
  const [projectId,setProjectId]=useState(()=>saved(`motchi-chat-project:${thread}`,""));
  const [voiceAvailable,setVoiceAvailable]=useState(false);
  const [overlay,setOverlay]=useState<"Skills"|"Attach"|"Packages"|"Checklist"|"Task"|null>(null);
  const [selectedSkills,setSelectedSkills]=useState(()=>validSkillNames(saved(`motchi-draft-skills:${thread}`,[])));
  const [checklistProject,setChecklistProject]=useState<string>();
  const [companionInfo,setCompanionInfo]=useState(false);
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
  useEffect(() => {
    if (!isTauri() || !/Mac/.test(navigator.platform)) return;
    let mounted = true;
    void requestRef.current("motchi.status", {}).then(status => {
      if (mounted) setVoiceAvailable((status as { installed?: boolean }).installed === true);
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);
  const call=(action:string,args:unknown)=>requestRef.current("motchi.workbench",{action,arguments:args});
  const refresh=async()=>{try{setData({...empty,...await call("snapshot",{}) as Partial<State>});setSnapshotIssue("")}catch(e){setSnapshotIssue(String(e))}};
  useEffect(() => {
    let mounted = true, pending = false;
    let timer: number | undefined;
    const poll = async () => {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const state = await call("snapshot", {});
        if (mounted) {
          setData({ ...empty, ...state as Partial<State> });
          setSnapshotIssue("");
        }
      } catch (error) {
        if (mounted) setSnapshotIssue(String(error));
      } finally {
        pending = false;
      }
    };
    const syncVisibility = () => {
      window.clearInterval(timer);
      if (document.hidden) return;
      void poll();
      timer = window.setInterval(() => void poll(), 3000);
    };
    document.addEventListener("visibilitychange", syncVisibility);
    syncVisibility();
    return () => {
      mounted = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", syncVisibility);
    };
  }, []);
  const targets:Target[]=[...(data.targets?.sessions||[]).filter(s=>s.reachable===true).map(s=>({kind:"native" as const,id:s.id,label:`${s.client||s.source} · ${s.title||s.id}`})),...data.mailboxes.filter(m=>m.agent!=="motchi").map(m=>({kind:"mailbox" as const,id:m.id,project:m.project,label:`${m.agent} · ${m.conversation}`}))];
  const add=async()=>{const destination=targets.find(t=>t.id===target);if(!destination)return;setBusy(true);const revision=composerRevision.current;try{await call("draft",{id:uid(),target:destination,text});if(composerRevision.current===revision){setText("");localStorage.removeItem("motchi-workbench-composer");}await refresh();setTab("Paper planes")}catch(e){setIssue(String(e))}finally{setBusy(false)}};
  const ask=async(retry?:Enquiry)=>{
    const submitted=retry?.question||question;
    if(currentEnquiry.current||!submitted.trim())return;
    setIssue("");
    setAsking(true);
    const run:EnquiryRun={request:uid(),thread,sequence:0,replaces:retry?.id};
    currentEnquiry.current=run;
    const revision=enquiryRevision.current;
    if(!retry){setQuestion("");localStorage.removeItem(enquiryDraftKey(thread));localStorage.removeItem("motchi-enquiry-draft");}
    localStorage.setItem("motchi-enquiry-thread",JSON.stringify(thread));
    try{
      await enquiryListener.current;
      const row=await call("enquire",{id:run.request,thread,text:submitted,project:project?.id,...(retry?{regenerate:retry.id}:{})}) as Enquiry;
      run.row=row;
      setLiveEnquiry({...run});
      await refresh();
    }catch(e){
      setIssue(String(e));
      if(!run.row&&!retry){
        const draftKey=enquiryDraftKey(run.thread);
        if(localStorage.getItem(draftKey)===null)localStorage.setItem(draftKey,JSON.stringify(submitted));
        if(enquiryRevision.current===revision)setQuestion(submitted);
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
  const [archive,setArchive]=useState<Record<string,Enquiry[]>>({});
  const transcript=useRef<HTMLDivElement>(null);
  const followTranscript=useRef(true);
  useEffect(() => {
    followTranscript.current=true;
    const area=transcript.current;
    if(area)area.scrollTop=tab==="Enquiries"?area.scrollHeight:0;
  },[thread,tab]);
  const lastTurn=turns.at(-1);
  useEffect(()=>{
    const area=transcript.current;
    if(area&&tab==="Enquiries"&&followTranscript.current)area.scrollTop=area.scrollHeight;
  },[tab,lastTurn?.id,lastTurn?.answer]);
  const chatThreads = new Map<string,{id:string;title:string;first:number;last:number}>();
  for (const turn of data.enquiries) {
    const stamp = turn.created ?? 0;
    const existing = chatThreads.get(turn.thread);
    if (!existing) chatThreads.set(turn.thread,{id:turn.thread,title:turn.question,first:stamp,last:stamp});
    else {
      existing.last=Math.max(existing.last,stamp);
      if(stamp<existing.first){existing.title=turn.question;existing.first=stamp;}
    }
  }
  const chats = [...chatThreads.values()].sort((a,b)=>b.last-a.last);
  const project = data.projects.find(p=>p.id===projectId);
  const railTasks = (data.taskProgress ?? []).filter(task=>task.projectId===project?.id);
  const assignments = [...new Map(railTasks.slice().reverse().map(task=>[task.agent.toLowerCase(),task])).values()].reverse();
  const [inspectedTask,setInspectedTask]=useState<TaskProgress>();
  function selectChat(id:string) {
    if(id!==thread){
      enquiryRevision.current++;
      if(question)localStorage.setItem(enquiryDraftKey(thread),JSON.stringify(question));
      localStorage.removeItem("motchi-enquiry-draft");
      setThread(id);
      setProjectId(saved(`motchi-chat-project:${id}`,""));
      setSelectedSkills(validSkillNames(saved(`motchi-draft-skills:${id}`,[])));
      setQuestion(saved(enquiryDraftKey(id),""));
      localStorage.setItem("motchi-enquiry-thread",JSON.stringify(id));
    }
    setIssue("");
    setTab("Enquiries");
  }
  function toggleSkill(name:string){
    const next=selectedSkills.includes(name)?selectedSkills.filter(skill=>skill!==name):[...selectedSkills,name];
    setSelectedSkills(next);
    localStorage.setItem(`motchi-draft-skills:${thread}`,JSON.stringify(next));
  }
  function updateQuestion(value:string){
    enquiryRevision.current++;
    setQuestion(value);
    localStorage.removeItem("motchi-enquiry-draft");
    localStorage.setItem(enquiryDraftKey(thread),JSON.stringify(value));
  }
  function showProject(id?:string){
    setChecklistProject(id);
    setOverlay("Checklist");
  }
  function activateProject(id:string){
    setProjectId(id);
    localStorage.setItem(`motchi-chat-project:${thread}`,JSON.stringify(id));
    setTab("Enquiries");
    setOverlay(null);
  }
  async function submitMessage() {
    const submitted=question.trim();
    if(!submitted||active||asking||preparing)return;
    // Explicit requests can prepare a draft here. The exact destination is
    // reviewed before the existing Paper Plane send action runs.
    const address=/^@team\s+/i.test(submitted);
    const task=address||/^(?:(?:please|can you)\s+)*(?:build|implement|fix|create|add|update|write|refactor|design|review|audit|verify|test|prepare|polish|sync|wire|run|deploy|dispatch|plan|research|analyze|analyse)\b/i.test(submitted)
      || /^(?:请|帮我|麻烦)?(?:创建|制作|设计|修复|审查|测试|规划|分析|研究|整理|写|更新)/.test(submitted);
    if(!task){await ask();return;}
    if(!project){setIssue("Choose a chat project before assigning this task.");return;}
    setIssue("");
    setPreparing(true);
    const draftId=uid();
    const revision=enquiryRevision.current;
    try {
      const useOrchestra=address||data.orchestraTeams?.some(team=>team.project===project.id);
      const result=await call(useOrchestra?"coordinate_task":"route_task",
        {id:draftId,project:project.id,text:submitted,...(useOrchestra?{draftOnly:true}:{})}) as
        {status:string;draft?:Draft;reason?:string;workflow?:OrchestraRun};
      if(result.status==="started"&&result.workflow){
        if(enquiryRevision.current===revision){
          localStorage.removeItem(enquiryDraftKey(thread));
          setQuestion("");
        }
        setTab("Orchestra");
        await refresh();
        return;
      }
      if(result.status!=="ready"||!result.draft){
        setIssue(result.reason||"Choose an available agent in Overview.");
        return;
      }
      setDraftsByChat(previous=>{
        const next={...previous,[thread]:[...(previous[thread]??[]),draftId]};
        localStorage.setItem("motchi-chat-paper-planes",JSON.stringify(next));
        return next;
      });
      if(localStorage.getItem(enquiryDraftKey(thread))===JSON.stringify(question)){
        localStorage.removeItem(enquiryDraftKey(thread));
      }
      if(revision===enquiryRevision.current)setQuestion("");
      await refresh();
    }catch(error){setIssue(String(error));}
    finally{setPreparing(false);}
  }
  function toggleSidebar(){
      localStorage.setItem("motchi-chat-sidebar-collapsed",JSON.stringify(!sidebarCollapsed));
      setSidebarCollapsed(!sidebarCollapsed);
  }
  function toggleRightRail(){
      localStorage.setItem("motchi-chat-right-rail-collapsed",JSON.stringify(!rightRailCollapsed));
      setRightRailCollapsed(!rightRailCollapsed);
  }
  function launchPaperPlaneFlight(origin:HTMLElement|null,targetLabel:string){
    const shell=shellRef.current,layer=flightLayerRef.current;
    if(!shell||!layer||!origin||window.matchMedia("(prefers-reduced-motion: reduce)").matches)return;
    const agentKey=targetLabel.split(/[·\s]/)[0]?.toLowerCase()||"";
    const destination=(agentKey&&shell.querySelector<HTMLElement>(`[data-rail-agent="${CSS.escape(agentKey)}"]`))
      ||shell.querySelector<HTMLElement>("#motchi-agents-rail .agent-item, #motchi-agents-rail .rail-agent-chip")
      ||shell.querySelector<HTMLElement>("#motchi-agents-rail");
    if(!destination)return;
    const sr=shell.getBoundingClientRect(),or=origin.getBoundingClientRect(),dr=destination.getBoundingClientRect();
    if(dr.width<24||dr.height<20)return;
    const x0=or.left-sr.left+or.width*0.64,y0=or.top-sr.top+or.height*0.36;
    const x2=dr.left-sr.left+Math.min(28,dr.width*0.2),y2=dr.top-sr.top+Math.min(28,dr.height*0.5);
    const cx=(x0+x2)/2,cy=Math.max(18,Math.min(y0,y2)-96);
    const accent=railAgentColors[agentKey]||"#60a5fa";
    const ns="http://www.w3.org/2000/svg";
    const gradId=`wb-arc-${Date.now()}-${Math.floor(Math.random()*9999)}`;
    const svg=document.createElementNS(ns,"svg");
    svg.setAttribute("width",String(sr.width));
    svg.setAttribute("height",String(sr.height));
    svg.style.cssText="position:absolute;inset:0;overflow:visible;pointer-events:none;";
    const defs=document.createElementNS(ns,"defs");
    const grad=document.createElementNS(ns,"linearGradient");
    grad.setAttribute("id",gradId);grad.setAttribute("gradientUnits","userSpaceOnUse");
    grad.setAttribute("x1",String(x0));grad.setAttribute("y1",String(y0));
    grad.setAttribute("x2",String(x2));grad.setAttribute("y2",String(y2));
    for(const [off,col,op] of [["0%",accent,"0.08"],["52%",accent,"0.85"],["100%","#f2f3f6","0.96"]]){
      const st=document.createElementNS(ns,"stop");
      st.setAttribute("offset",off);st.setAttribute("stop-color",col);st.setAttribute("stop-opacity",op);
      grad.appendChild(st);
    }
    defs.appendChild(grad);svg.appendChild(defs);
    const path=document.createElementNS(ns,"path");
    path.setAttribute("d",`M ${x0} ${y0} Q ${cx} ${cy} ${x2} ${y2}`);
    path.setAttribute("fill","none");path.setAttribute("stroke",`url(#${gradId})`);
    path.setAttribute("stroke-width","1.9");path.setAttribute("stroke-linecap","round");
    svg.appendChild(path);layer.appendChild(svg);
    const len=path.getTotalLength();
    path.style.strokeDasharray=String(len);path.style.strokeDashoffset=String(len);
    const plane=document.createElement("div");
    plane.className="wb-flying-plane";
    plane.innerHTML=`<svg viewBox="0 0 28 28" width="26" height="26" fill="none"><path d="M25.5 3.5L10.8 14.4L3 11.4L25.5 3.5Z" fill="#f2f3f6"/><path d="M25.5 3.5L15.4 24.5L10.8 14.4L25.5 3.5Z" fill="${accent}"/><path d="M10.8 14.4L15.4 24.5L12.6 17.6L10.8 14.4Z" fill="#0e1015" opacity="0.45"/></svg>`;
    layer.appendChild(plane);
    const start=performance.now(),duration=780;
    const frame=(now:number)=>{
      const raw=Math.min(1,(now-start)/duration);
      const t=1-Math.pow(1-raw,2.8);
      const mt=1-t;
      const x=mt*mt*x0+2*mt*t*cx+t*t*x2,y=mt*mt*y0+2*mt*t*cy+t*t*y2;
      const dx=2*mt*(cx-x0)+2*t*(x2-cx),dy=2*mt*(cy-y0)+2*t*(y2-cy);
      const angle=(Math.atan2(dy,dx)*180)/Math.PI+45;
      path.style.strokeDashoffset=String(len*(1-t));
      plane.style.transform=`translate3d(${x}px,${y}px,0) rotate(${angle}deg) scale(${0.86+Math.sin(raw*Math.PI)*0.22})`;
      plane.style.opacity=raw>0.84?String(Math.max(0,(1-raw)/0.16)):"1";
      if(raw<1){requestAnimationFrame(frame);}else{
        destination.classList.add("is-receiving");
        window.setTimeout(()=>destination.classList.remove("is-receiving"),1000);
        svg.style.transition="opacity 300ms ease";svg.style.opacity="0";
        window.setTimeout(()=>{svg.remove();plane.remove();},320);
      }
    };
    requestAnimationFrame(frame);
  }
  useEffect(()=>{
    const keydown=(event:KeyboardEvent)=>{
      const typing=event.target instanceof Element && event.target.closest("textarea,input,[contenteditable]");
      if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==="k"&&!overlay){event.preventDefault();setOverlay("Attach");}
      else if(event.key==="["&&!typing&&!overlay){event.preventDefault();toggleSidebar();}
      else if(event.key==="]"&&!typing&&!overlay){event.preventDefault();toggleRightRail();}
    };
    window.addEventListener("keydown",keydown);
    return ()=>window.removeEventListener("keydown",keydown);
  },[overlay,sidebarCollapsed,rightRailCollapsed]);
  const orchestraAgents=[...new Set([
    ...(data.routing?.connectedAgents??[]),
    ...(data.targets?.sessions??[]).filter(s=>s.reachable===true).map(s=>s.client||s.source||""),
    ...data.mailboxes.map(m=>m.agent),
  ])].filter(a=>a&&a!=="motchi").sort();
  const projectTeam=(data.orchestraTeams??[]).find(t=>t.project===project?.id&&t.default)||(data.orchestraTeams??[]).find(t=>t.project===project?.id);
  const railRoster=[...new Set([
    ...(projectTeam?Object.values(projectTeam.roles):[]),
    ...orchestraAgents,
  ])].filter(a=>a&&a!=="motchi");
  const teamRolesByAgent=(agentName:string)=>{
    if(!projectTeam)return "";
    const roleLabels:Record<string,string>={planning:"Planner",coding:"Developer",review:"Reviewer",testing:"Verifier"};
    return Object.entries(projectTeam.roles).filter(([,v])=>v.toLowerCase()===agentName.toLowerCase()).map(([k])=>roleLabels[k]||k).join(" · ");
  };
  return <div ref={shellRef} className={`motchi-workbench app-shell ${sidebarCollapsed?"sidebar-collapsed":""} ${rightRailCollapsed?"right-rail-collapsed":""}`} data-sidebar-collapsed={sidebarCollapsed} data-right-rail-collapsed={rightRailCollapsed}>
    <WorkbenchNavigation collapsed={sidebarCollapsed} toggle={toggleSidebar}
      newChat={()=>selectChat(uid())} projects={data.projects} showProject={showProject}
      showChecklist={()=>showProject()} showSkills={()=>setOverlay("Skills")}
      showOrchestra={()=>setTab("Orchestra")} orchestraSelected={tab==="Orchestra"}
      orchestraCount={(data.orchestraTeams??[]).length} skillCount={bundledSkillCount}
      chats={chats} thread={tab==="Enquiries"?thread:""} selectChat={selectChat}
      settings={openPage?()=>openPage("general"):undefined}/>
    <section className="main-pane" aria-label="Conversation workspace">
    <header className="main-header" data-tauri-drag-region="deep">
      <div className="header-left">
        <h1 className="thread-title">{tab==="Enquiries"?chatThreads.get(thread)?.title||"New Chat":tab==="Overview"?"Projects & tasks":tab}</h1>
        <span className="header-sep" aria-hidden="true">/</span>
        <label className="project-breadcrumb" title={project?.name ?? "Choose a project"}>
          <Folder size={12} aria-hidden="true"/>
          <select aria-label="Chat project" value={project?.id ?? ""} disabled={!!active||asking||preparing}
            onChange={event=>activateProject(event.target.value)}>
            <option value="">No project</option>
            {data.projects.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}
          </select>
        </label>
      </div>
      <div className="header-right">
        {voiceAvailable&&<button className="companion-pill" type="button" aria-expanded={companionInfo}
          onClick={()=>setCompanionInfo(!companionInfo)}><span className="companion-pulse" aria-hidden="true"/>Companion</button>}
        <button type="button" className="rail-toggle right-rail-toggle"
          title={rightRailCollapsed?"Show assigned agents":"Hide assigned agents"}
          aria-label={rightRailCollapsed?"Show assigned agents":"Hide assigned agents"}
          aria-expanded={!rightRailCollapsed} aria-controls="motchi-agents-rail" onClick={toggleRightRail}>
          <PanelRight size={16} aria-hidden="true"/>
        </button>
        <details className="motchi-chat-menu">
          <summary aria-label="Workspace menu" title="Workspace menu"><Ellipsis size={17} aria-hidden="true"/></summary>
          <nav aria-label="Motchi workspace">{["Enquiries","Overview","Questions","Paper planes","Orchestra"].map(name=><button type="button" key={name} aria-current={tab===name?"page":undefined} onClick={e=>{setTab(name);e.currentTarget.closest("details")?.removeAttribute("open");}}>{name}{name==="Questions"&&questions.length>0?` · ${questions.length}`:""}</button>)}
            {openPage&&<button type="button" onClick={()=>openPage("agents")}>Agents & roles</button>}</nav>
        </details>
      </div>
    </header>
    {companionInfo&&<div className="companion-notch is-visible"><div className="notch-head"><strong>Motchi Companion</strong></div>
      <button className="voice-btn" type="button" onClick={()=>void requestRef.current("motchi.open",{}).catch(e=>setIssue(String(e)))}>Open text bubble</button></div>}
    <div ref={transcript} className="transcript-scroll" onScroll={e=>{
      const area=e.currentTarget;
      followTranscript.current=area.scrollHeight-area.scrollTop-area.clientHeight<48;
    }}>
    <div className="transcript-inner">
    {(issue||snapshotIssue)&&<p role="alert" className="motchi-issue">{issue||snapshotIssue}</p>}
  {tab==="Overview"&&<><TaskComposer projects={data.projects} routing={data.routing} call={call} refresh={refresh} openAgents={()=>openPage?.("agents")} showMessages={()=>setTab("Paper planes")}/><h3>Team workflow</h3>{(data.workflows||[]).map(w=><Card key={w.id}><div className="motchi-project"><strong>{w.text}</strong><p>Development → Review → Fix → Verify</p><p role="status">{w.phase} · {w.target.agent} · {w.status}</p>{w.issue&&<p>{w.issue}</p>}{w.history.slice(-2).map((h,i)=><p key={i}>{h.phase}: {h.summary}</p>)}{!["completed","cancelled"].includes(w.status)&&<SmallButton onClick={()=>void call("cancel_workflow",{id:w.id}).then(refresh)}>Stop next handoffs</SmallButton>}</div></Card>)}<h3>Project progress</h3>{!data.projects.length&&<Footnote>Add a project folder, then connect its agents with the bundled Motchi skill/MCP settings.</Footnote>}{(project?[project]:data.projects).map(p=><Card key={p.id}><div className="motchi-project"><strong>{p.name}</strong><p>{p.progress.total===null?"Current progress unavailable":`${p.progress.completed} / ${p.progress.total} recorded steps`} · {p.progress.scope==="request"?"Current task":"Overall project"}</p>{p.progress.percent!==null&&<progress max={100} value={p.progress.percent}/>}<ul>{p.remaining.slice(0,6).map(t=><li key={t.id}>{t.title} <small>· {t.status}</small></li>)}</ul></div></Card>)}<div className="motchi-actions"><input aria-label="Project folder" placeholder="Full project folder path" value={folder} onChange={e=>setFolder(e.target.value)}/><SmallButton disabled={!folder.trim()} onClick={()=>void call("register",{path:folder}).then(()=>{setFolder("");return refresh()}).catch(e=>setIssue(String(e)))}>Add project</SmallButton></div><h3>Latest agent replies</h3>{Object.entries(data.replies||{}).map(([id,r])=><Card key={id}><div className="motchi-project"><strong>{r.source}</strong><p className="motchi-body">{r.text}</p></div></Card>)}<div className="motchi-updates"><h3>Agent updates</h3>{[...(data.messages||[]),...(data.notices||[])].sort((a,b)=>(Date.parse(b.at||"")||0)-(Date.parse(a.at||"")||0)).slice(0,30).map(n=><p key={n.id}><strong>{n.source}</strong> {n.text||n.message||n.title||"Agent activity updated"}</p>)}</div><Footnote>Recorded progress is evidence supplied by agents, not a release certification. Voice is available only in the qualified Mac companion.</Footnote></>}
  {tab==="Orchestra"&&<Orchestra teams={data.orchestraTeams??[]} runs={data.workflows??[]} projects={data.projects}
    project={project?.id} agents={orchestraAgents} planes={data.planes} tasks={data.taskProgress??[]}
    call={call} refresh={refresh} openOverview={()=>setTab("Overview")}/>}
  {tab==="Questions"&&<>{!questions.length&&<Footnote>No agent is waiting for an answer.</Footnote>}{questions.map(({card,native})=><QuestionCard key={card.id} card={card} native={native} call={call} refresh={refresh}/>)}</>}
  {tab==="Enquiries"&&<>
    <div className="split-lane-header"><span className="split-lane-left"><span className="motchi-lane-dot"/>Motchi</span>
      <span className="split-lane-center">Conversation</span><span className="split-lane-right">You<span className="motchi-lane-dot is-user"/></span></div>
    {!data.provider.codex&&<p className="motchi-muted">Connect Codex as coordinator to use standalone enquiries.</p>}
    {data.chatViews?.[thread]?.memo&&<details><summary>Conversation memo</summary><p className="motchi-body">{data.chatViews[thread].memo}</p></details>}
    {data.chatViews?.[thread]?.compressionIssue&&<Footnote>{data.chatViews[thread].compressionIssue}</Footnote>}
    <div className="transcript-lanes" role="log" aria-label="Conversation transcript">
    {turns.map((e,i)=><article className="motchi-transcript-turn" key={e.id}>
      <div className="msg-row side-right motchi-user-turn">
        <div className="msg-head"><time className="msg-time">{messageTime(e.created)}</time><span className="msg-source-tag">Desktop</span><strong className="msg-author">You</strong></div>
        <p className="msg-content motchi-body">{e.question}</p>
      </div>
      <div className="msg-row side-left">
        <div className="msg-head"><strong className="msg-author is-motchi"><span className="motchi-lane-dot"/>Motchi</strong><time className="msg-time">{messageTime(e.created)}</time></div>
        <p className="msg-content motchi-body" aria-busy={e.status==="thinking"}>
          {e.answer||(e.status==="thinking"?(e.id===live?.row?.id?live.statusText:undefined)||"Thinking…":e.status)}
          {e.status==="thinking"&&<span aria-hidden="true" className="motchi-stream-cursor"/>}
          {e.status==="cancelled"&&<small>【已停止】</small>}
        </p>
        {i===turns.length-1&&e.regenerable&&!active&&<SmallButton disabled={asking} onClick={()=>void ask(e)}>重新生成</SmallButton>}
      </div>
    </article>)}
    {data.queue.filter(row=>(draftsByChat[thread]??[]).includes(row.id)).map(row=><div className="msg-row side-left" key={`${row.id}:${row.revision}`}>
      <strong className="msg-author is-motchi">Motchi</strong>
      {row.status==="draft"&&<p>Send this task to {row.target.label}?</p>}
      <QueueCard row={row} call={call} refresh={refresh} onSend={launchPaperPlaneFlight}/>
    </div>)}
    </div>
    {turns.length>0&&<details key={thread} onToggle={e=>{if(e.currentTarget.open)void call("chat_archive",{thread})
      .then(v=>setArchive(prev=>({...prev,[thread]:v as Enquiry[]}))).catch(x=>setIssue(String(x)))}}>
      <summary>Local history</summary>{(archive[thread]??[]).map(e=><p className="motchi-body" key={e.id}>{e.question}{"\n"}{e.answer}</p>)}
    </details>}
  </>}
  {tab==="Paper planes"&&<><Footnote>Draft and edit instructions here. Sending to a native chat queues the next turn; a cooperative mailbox is picked up at the agent’s next safe check. Neither interrupts its current task.</Footnote><label>Destination<select aria-label="Destination" value={target} onChange={e=>setTarget(e.target.value)}><option value="">Choose a connected agent/chat</option>{targets.map(t=><option key={t.id} value={t.id}>{t.label}</option>)}</select></label>{!targets.length&&<p>No reachable destination. Connect the agent’s native HUD plugin or open its Motchi MCP mailbox. Browser sign-in alone does not enable messaging.</p>}<label>Additional instruction<textarea aria-label="Additional instruction" value={text} onChange={e=>{composerRevision.current++;setText(e.target.value);localStorage.setItem("motchi-workbench-composer",JSON.stringify(e.target.value))}} placeholder="Add this detail to the task…"/></label><SmallButton disabled={busy||!text.trim()||!targets.some(t=>t.id===target)} onClick={()=>void add()}>Save editable draft</SmallButton>{data.queue.map(r=><QueueCard key={`${r.id}:${r.revision}`} row={r} call={call} refresh={refresh} onSend={launchPaperPlaneFlight}/>)}<h3>Agent task proposals</h3>{(data.proposals||[]).map(p=><ProposalCard key={p.id+":"+p.status} row={p} call={call} refresh={refresh}/>)}<h3>Agent-to-agent paper planes</h3>{data.planes.map(p=><Card key={p.id}><div className="motchi-queue-card"><div className="motchi-line"><Plane/><strong>{p.from_agent} → {p.to_agent}</strong><span>{p.status}</span></div><p className="motchi-body">{p.body}</p></div></Card>)}</>}
    </div>
    </div>
    {tab==="Enquiries"&&<form className="composer-wrap" onSubmit={e=>{e.preventDefault();void submitMessage();}}>
      <div className="composer-shell">
      <textarea className="composer-input" rows={2} aria-label="Message Motchi" placeholder="Message Motchi or describe a task…" value={question}
        onChange={e=>updateQuestion(e.target.value)} onKeyDown={e=>{
          if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void submitMessage();}
        }}/>
      <div className="composer-toolbar">
        <div className="toolbar-left">
          <button className="tool-btn" type="button" onClick={()=>setOverlay("Attach")}><Sparkles size={14} aria-hidden="true"/>Attach Skill</button>
          <button className="tool-btn" type="button" onClick={()=>setOverlay("Packages")}><Package size={14} aria-hidden="true"/>Package</button>
        </div>
        <div className="composer-inline-skills" aria-label="Selected skills">
          {selectedSkills.map(name=><span key={name} className="mini-skill-pill">
            <Sparkles size={10} aria-hidden="true"/><span className="mini-label" title={name}>{name}</span>
            <button className="mini-x" type="button" aria-label={`Remove ${name}`} onClick={()=>toggleSkill(name)}><X size={10} aria-hidden="true"/></button>
          </span>)}
        </div>
        <div className="toolbar-right">
        {voiceAvailable&&<button className="voice-btn" title="Open Motchi voice" aria-label="Open Motchi voice"
          type="button" onClick={()=>void requestRef.current("motchi.open",{}).catch(e=>setIssue(String(e)))}>
          <Mic size={14} aria-hidden="true"/>Voice</button>}
        {active?<button className="send-btn" type="button" title="Stop response" aria-label="停止"
          disabled={active.status==="stopping"||!!stopping} onClick={()=>void stop()}><Square size={14} aria-hidden="true"/></button>
          :<button className="send-btn" type="submit" title="Ask Motchi" aria-label="Ask Motchi"
            disabled={asking||preparing||!question.trim()} aria-busy={asking||preparing}><ArrowUp size={16} aria-hidden="true"/></button>}
        </div>
      </div>
      </div>
      {selectedSkills.length>0&&<p className="composer-footnote" role="status">Runtime skill delivery unavailable</p>}
    </form>}
    </section>
    <aside id="motchi-agents-rail" className="agents-rail" aria-label="Assigned agents and project progress" aria-hidden={rightRailCollapsed || undefined}>
      <div className="rail-header">
        <h2 className="rail-title">Assigned Agents</h2>
        <div className="rail-header-actions">
          <span className="rail-count">{assignments.length} assigned</span>
          <button type="button" className="rail-close-btn" title="Hide assigned agents" aria-label="Hide assigned agents panel" onClick={toggleRightRail}>
            <ChevronRight size={13} aria-hidden="true"/>
          </button>
        </div>
      </div>
      <div className="agents-scroll">
        {assignments.map(task=>{
          const known=task.percent!==null&&!task.stale;
          const name=task.agent.replace(/^./,letter=>letter.toUpperCase());
          const key=task.agent.toLowerCase();
          return <button type="button" className="agent-item" data-rail-agent={key} key={task.id} title={task.title} onClick={()=>{setInspectedTask(task);setOverlay("Task");}}>
            <span className="ring-wrap" role={known?"progressbar":undefined} aria-label={`${task.title} step progress`} aria-valuenow={known?task.percent??undefined:undefined}>
              <svg className="ring-svg" viewBox="0 0 34 34" aria-hidden="true"><circle className={known?"ring-track":"ring-unknown"} cx="17" cy="17" r="14"/>
                {known&&!!task.percent&&<circle className="ring-progress" cx="17" cy="17" r="14" pathLength="100" stroke="#34d399" strokeDasharray={`${task.percent} 100`}/>}</svg>
              <span className="ring-monogram">{railMonograms[key]??name.slice(0,2).toUpperCase()}</span>
            </span>
            <span className="agent-info"><span className="agent-top-line"><strong className="agent-name">{name}</strong>
              <span className="agent-step-label">{known?`${task.completed}/${task.total}`:"Unknown"}</span></span>
              <span className="agent-role">{task.title}</span>
              <span className="agent-meta-line"><span className="agent-meta-dot" style={{background:known?"#34d399":"#666c7a"}}/>{known?taskState[task.status]||task.status:"Progress unknown"}</span>
            </span>
          </button>;
        })}
        {!assignments.length&&<p className="motchi-muted">No assignments yet</p>}
        {railRoster.length>0&&<div className="rail-available-section">
          <div className="rail-subhead">
            <h2 className="rail-title">{projectTeam?projectTeam.name:"Connected Agents"}</h2>
            <span className="rail-count">{railRoster.length}</span>
          </div>
          {railRoster.map(agentName=>{
            const key=agentName.toLowerCase();
            const color=railAgentColors[key]||"#a78bfa";
            const teamRole=teamRolesByAgent(agentName);
            const connected=orchestraAgents.includes(agentName);
            return <button type="button" className="rail-agent-chip" data-rail-agent={key} key={agentName}
              onClick={()=>setTab("Orchestra")} title={`Open Orchestra team settings (${agentName})`}>
              <span className="rail-chip-dot" style={{background:color}} aria-hidden="true"/>
              <span className="rail-chip-text">
                <strong className="rail-chip-name">{agentName}</strong>
                <span className="rail-chip-meta">{teamRole||(connected?"Connected":"Team member")}</span>
              </span>
            </button>;
          })}
          <button type="button" className="rail-orchestra-link" onClick={()=>setTab("Orchestra")}>
            <span>{projectTeam?"Manage Orchestra team":"Set up Orchestra team"}</span>
            <ChevronRight size={12} aria-hidden="true"/>
          </button>
        </div>}
      </div>
      {project&&<div className="checklist-footer">
        <h2 className="rail-title">Project Folder Checklist</h2>
        <button type="button" className="checklist-link-btn" onClick={()=>showProject(project.id)}><span>
          <span className="checklist-path">{project.name}</span>
          <span className="checklist-sub">{project.progress.total!=null?`${project.progress.completed} of ${project.progress.total} recorded steps`:"Progress unknown"}</span>
        </span><ChevronRight size={13} aria-hidden="true"/></button>
      </div>}
    </aside>
    <div ref={flightLayerRef} className="wb-flight-layer" aria-hidden="true"/>
    {(overlay==="Skills"||overlay==="Attach"||overlay==="Packages")&&<SkillLibrary key={overlay}
      packages={overlay==="Packages"} attachment={overlay==="Skills"?undefined:{selected:selectedSkills,toggle:toggleSkill}}
      close={()=>setOverlay(null)}/>}
    {overlay==="Checklist"&&<ProjectChecklists projects={data.projects} activeId={project?.id} initialId={checklistProject}
      activate={activateProject} manage={()=>{setOverlay(null);setTab("Overview");}} close={()=>setOverlay(null)}/>}
    {overlay==="Task"&&inspectedTask&&<GalleryDialog kind="assignment" title="Assignment" close={()=>setOverlay(null)}>
      <div className="gallery-scroll"><TaskProgressCard task={inspectedTask} project={project?.name}/></div>
    </GalleryDialog>}
  </div>;
}
