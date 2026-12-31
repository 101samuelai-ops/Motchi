/** Account authentication and observed allowances alongside the existing API form.
 * Provider clients own execution credentials; quota-only web logins stay separate. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import type { NativeMethod, Provider, Snapshot, SourcePreferences } from "@agent-hud/protocol";
import { Button } from "@agent-hud/ui/components/button";
import { Notice, Pill, Row, Section, type Text } from "../SettingsPrimitives";

import { accountView, allowanceText, observedUsage, claudeFreePolicy } from "./agent-connection-state";

type AccountState = {status:string;mode:"configured"|"account";home:string;busy?:boolean;label?:string;plan?:string;notice?:string;authUrl?:string;checkedAt?:number;error?:string;windows?:{id:string;name:string;windowMinutes:number|null;remainingPercent:number|null;resetAt:number|null}[]};
type Action=(method:NativeMethod,params?:Record<string,unknown>)=>Promise<unknown>;
const clients:Record<string,{name:string;detail:string;docs:string;launch?:boolean}>={
 codex:{name:"Codex client account",detail:"Your account in the official Codex client.",docs:"https://developers.openai.com/codex/auth",launch:true},
 claude:{name:"Claude account",detail:"Sign in through Claude Code or Claude. Claude Code supports eligible Pro, Max, Ultra, Teams and Enterprise subscriptions; a free Claude chat account alone does not establish Claude Code access. API billing remains separate.",docs:"https://code.claude.com/docs/en/authentication",launch:true},
 copilot:{name:"GitHub account",detail:"Sign in with GitHub to read your Free or paid Copilot allowance. Motchi reads the GitHub CLI account first, then supported Copilot client credentials. Copilot itself is needed to receive chat activity.",docs:"https://docs.github.com/en/copilot/get-started/plans",launch:true},
 cursor:{name:"Cursor account",detail:"Sign in through Cursor Settings. Free access is limited; paid plans have larger usage pools. Third-party model access and extra usage depend on your plan. Your account’s reported windows appear below.",docs:"https://cursor.com/docs/account/pricing",launch:true},
 antigravity:{name:"Google account",detail:"Sign in through Antigravity or Antigravity CLI (agy). Both app and CLI quotas and local usage appear under Antigravity. Extra AI credits are separate from included quota.",docs:"https://antigravity.google/docs/plans",launch:true},
 gemini:{name:"Google account",detail:"Sign in through Gemini or Gemini CLI. Observed local usage and subscription limits appear below when reported. Gemini stays separate from Antigravity.",docs:"https://github.com/google-gemini/gemini-cli",launch:true},
 hermes:{name:"Nous Portal account",detail:"Connect a Nous Portal credential through Hermes. Motchi reads its reported credits. Your selected Hermes model provider stays separate; other providers do not inherit Portal limits.",docs:"https://github.com/NousResearch/hermes-agent",launch:true},
 qwen:{name:"Qwen account",detail:"Sign in through Qwen Code /auth. Current account access requires Plus or Pro. Incoming activity can be monitored, but subscription quota and native question replies are not yet available.",docs:"https://qwenlm.github.io/qwen-code-docs/en/users/configuration/auth/",launch:true},
 windsurf:{name:"Windsurf account",detail:"Sign in in Windsurf. Account access and remaining usage depend on the plan reported by the client.",docs:"https://windsurf.com/pricing",launch:true},
 trae:{name:"TRAE account",detail:"Sign in in TRAE. Use Quota sign-in below for website limits. The client login is separate and does not yet provide incoming chat support in this build.",docs:"https://www.trae.ai/",launch:true},
};
function date(value:string|number|null|undefined){if(value==null)return "Unknown";const d=new Date(typeof value==="number"?value*1000:value);return Number.isFinite(+d)?d.toLocaleString():"Unknown";}
export function remaining(used:number|null|undefined){return typeof used==="number"&&Number.isFinite(used)&&used>=0&&used<=100?`${Number((100-used).toFixed(1))}% remaining`:"Remaining unavailable";}
function resetCountdown(value:string|null|undefined,now:number){
 const reset=value?Date.parse(value):NaN;if(!Number.isFinite(reset))return "Reset time unavailable";
 const minutes=Math.ceil((reset-now)/60000);if(minutes<=0)return "Reset time passed · awaiting a fresh reading";
 return `Resets in ${Math.floor(minutes/60)}h ${minutes%60}m`;
}
async function extension(method:string,params:Record<string,unknown>){return invoke("native_request",{method:"extension",params:{method,params}});}

function HermesConnection({available,t}:{available:boolean;t:Text}){
 const [mode,setMode]=useState<string|null>(null),[error,setError]=useState("");
 const [busy,setBusy]=useState(false);
 useEffect(()=>{let active=true;if(isTauri())void extension("motchi.settings",{action:"settings"}).then(v=>{if(active)setMode((v as {settings?:{hermesConnection?:string}}).settings?.hermesConnection??"desktop")}).catch(e=>{if(active)setError(String(e))});return()=>{active=false}},[]);
 async function select(value:string){setBusy(true);setError("");try{const result=await extension("motchi.settings",{action:"settings",patch:{hermesConnection:value}}) as {error?:string;settings?:{hermesConnection?:string}};if(result.error)throw Error(result.error);setMode(result.settings?.hermesConnection??value)}catch(e){setError(String(e))}finally{setBusy(false)}}
 return <Section title={t("Hermes task connection","Hermes 任务连接")} footer={t("This chooses how Motchi starts Hermes tasks. Motchi’s own conversation model is unchanged. Nous Portal sign-in and its credits remain available below.","选择 Motchi 如何启动 Hermes 任务。Motchi 自身的对话模型不变。下方仍可登录 Nous Portal 并查看额度。")}>
  <Row title={t("Existing desktop setup","现有桌面配置")} subtitle={available?t("Use the installed Hermes and its current model, tools and credentials. New tasks open an interactive Hermes session in Terminal; permission and clarification prompts remain there. Local history is monitored in Motchi.","使用已安装 Hermes 的模型、工具和凭据。新任务在终端打开交互式 Hermes 会话；权限与澄清请求仍由其处理。Motchi 监控本地历史。"):t("Local Hermes is not detected. Install it using the setup guide, then refresh.","未检测到本地 Hermes。请按设置指南安装后刷新。")}><Button size="sm" variant={mode==="desktop"?"secondary":"outline"} disabled={busy||!available||!mode||mode==="desktop"} onClick={()=>void select("desktop")}>{mode==="desktop"?t("Selected","已选择"):t("Use desktop setup","使用桌面配置")}</Button></Row>
  <Row title={t("Account / Portal","账户 / Portal")} subtitle={t("Keep account and credit monitoring available. This option does not replace the local Hermes model configuration or provide a new task transport.","保留账户与额度监控。此选项不会替换本地 Hermes 模型配置，也不会添加新的任务传输。")}><Button size="sm" variant={mode==="account"?"secondary":"outline"} disabled={busy||!mode||mode==="account"} onClick={()=>void select("account")}>{mode==="account"?t("Selected","已选择"):t("Use account monitoring","使用账户监控")}</Button></Row>
  {error&&<Notice tone="error">{error}</Notice>}
 </Section>;
}

function CodexAccount({snapshot,action,t}:{snapshot:Snapshot;action:Action;t:Text}){
 const [state,setState]=useState<AccountState|null>(null),[error,setError]=useState(""),[pending,setPending]=useState(false);
 const active=useRef(true), busy=useRef(false), openLogin=useRef(false);
 const request=async(operation:string,extra:Record<string,unknown>={})=>{
  const value=await extension("motchi.settings",{action:"accountConnection",operation,...extra}) as AccountState;
  if(value.error)throw Error(value.error);
  if(active.current)setState(value);return value;
 };
 const isMac = /Mac/.test(navigator.platform);
 useEffect(()=>{
  active.current=true;
  const read=async()=>{if(busy.current)return;busy.current=true;try{await request("status")}catch(e){if(active.current)setError(String(e))}finally{busy.current=false}};
  const initialRefresh=async()=>{if(busy.current)return;busy.current=true;try{await request("refresh")}catch(e){if(active.current)setError(String(e))}finally{busy.current=false}};
  if(isTauri()&&isMac)void initialRefresh();
  const timer=setInterval(()=>void read(),1500);
  return()=>{active.current=false;clearInterval(timer)};
 },[]);
 useEffect(()=>{
  if(state?.status!=="awaitingSignIn"||!state.authUrl||!openLogin.current)return;
  openLogin.current=false;
  void extension("motchi.account.open",{url:state.authUrl}).catch(e=>setError(String(e)));
 },[state?.status,state?.authUrl]);
 async function perform(job:()=>Promise<unknown>){setPending(true);setError("");try{await job()}catch(e){setError(String(e))}finally{if(active.current)setPending(false)}}
 async function register(){
  if(!state?.home)throw Error("Account destination unavailable.");
  const homes=snapshot.settings.codexHomes??[];
  if(!homes.includes(state.home))await action("set_setting",{key:"codexHomes",value:[...homes,state.home]});
 }
 const connected=state?.status==="connected",waiting=state?.status==="awaitingSignIn";
 return <>
  <Section title={t("Motchi conversation connection","Motchi 对话连接")} footer={t("Changes apply to Motchi’s next conversation turn. Existing agent chats keep their original account, API provider and approval owner. API charges and subscription allowances are separate.","更改应用于 Motchi 的下一轮对话。现有智能体聊天保留原账户、API 提供商和审批归属。API 费用与订阅额度分开计算。") }>
   <Row title={t("Configured provider / API","已配置的提供商 / API")} subtitle={t("Use the existing Codex configuration.","使用现有 Codex 配置。") }><Button size="sm" variant={state?.mode==="configured"?"secondary":"outline"} disabled={pending||state?.busy||!state||state.mode==="configured"} onClick={()=>void perform(()=>request("select",{mode:"configured"}))}>{state?.mode==="configured"?t("Selected","已选择"):t("Use configured provider","使用已配置的提供商")}</Button></Row>
   <Row title={t("Sign in with ChatGPT","使用 ChatGPT 登录")} subtitle={connected?`${state?.label??"Account"} · ${state?.plan??"Plan unknown"}`:state?.status==="starting"?t("Preparing secure sign-in…","正在准备安全登录…"):waiting?t("Finish signing in in your browser.","请在浏览器完成登录。"):t("A separate account connection; your API configuration is preserved.","单独的账户连接；保留现有 API 配置。") } below={<>
    {state?.notice&&<p>{state.notice}</p>}
    {connected&&<p>{t("Last checked","最近检查")}: {date(state?.checkedAt)}</p>}
    {state?.windows?.map(w=><p key={w.id}>{w.name}{w.windowMinutes?` · ${w.windowMinutes>=60?`${w.windowMinutes/60}h`:`${w.windowMinutes}m`}`:""} · {w.remainingPercent==null?"Remaining unavailable":`${w.remainingPercent}% remaining`} · Reset {date(w.resetAt)}</p>)}
   </>}>
    <div style={{display:"flex",gap:6,flexWrap:"wrap",justifyContent:"flex-end"}}>
    {!connected&&!waiting&&<Button size="sm" disabled={pending||state?.busy||!isTauri()} onClick={()=>{openLogin.current=true;void perform(()=>request("login"))}}>{t("Sign in","登录")}</Button>}
    {waiting&&state.authUrl&&<Button size="sm" disabled={pending} onClick={()=>void perform(()=>extension("motchi.account.open",{url:state.authUrl}))}>{t("Continue in browser","在浏览器继续")}</Button>}
    {waiting&&<Button size="sm" variant="outline" disabled={pending||state?.busy} onClick={()=>void perform(()=>request("cancel"))}>{t("Cancel","取消")}</Button>}
    {connected&&<Button size="sm" variant="outline" disabled={pending||state?.busy||!isTauri()} onClick={()=>void perform(async()=>{await request("logout");await action("refresh")})}>{t("Sign out","退出登录")}</Button>}
    {connected&&<Button size="sm" disabled={pending||state?.busy||state.mode==="account"} onClick={()=>void perform(async()=>{await register();await request("select",{mode:"account"});await action("refresh")})}>{state.mode==="account"?t("Selected","已选择"):t("Use account for Motchi","Motchi 使用此账户")}</Button>}
    {connected&&!(snapshot.settings.codexHomes??[]).includes(state.home)&&<Button size="sm" variant="outline" disabled={pending} onClick={()=>void perform(async()=>{await register();await action("refresh")})}>{t("Show in Motchi Hub","在 Motchi Hub 显示")}</Button>}
    <Button size="sm" variant="outline" disabled={pending||state?.busy||waiting||!isTauri()} onClick={()=>void perform(()=>request("refresh"))}>{t("Check account","检查账户")}</Button>
    </div>
   </Row>
  </Section>
  {error&&<Notice tone="error">{error}</Notice>}
 </>;
}
type ClientStatus={available:boolean;kind:string;instruction?:string;notice?:string;desktopAccountDetected?:boolean;signOutLabel?:string;signOutInstruction?:string;incoming?:{results:number;lastReplyAt:number|null}};
export function AgentConnections({source,snapshot,action,t,active=true,preferences,onPreferences,children}:{
 source:Provider;snapshot:Snapshot;action:Action;t:Text;active?:boolean;children?:ReactNode;
 preferences:Record<string,SourcePreferences>;onPreferences:(source:string,patch:SourcePreferences)=>Promise<unknown>;
}){
 const [quotaNow,setQuotaNow]=useState(Date.now());
 useEffect(()=>{const timer=setInterval(()=>setQuotaNow(Date.now()),30000);return()=>clearInterval(timer)},[]);
 const [pending,setPending]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState(""),[watching,setWatching]=useState(false);
 const [client,setClient]=useState<ClientStatus|null>(null);
 const mounted=useRef(true),refreshing=useRef(false),latest=useRef({action,snapshot,onPreferences});
 latest.current={action,snapshot,onPreferences};
 const info=clients[source.id],view=accountView(snapshot,source);
 const usage=observedUsage(snapshot,source.id);
 const desktopDetected=source.id==="claude"&&!view.signedOut&&client?.desktopAccountDetected===true;
 const manageAccount=view.linked||view.canManageAccount||desktopDetected;
 const live=source.enabled&&preferences[source.id]?.live!==false;
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false}},[]);
 useEffect(()=>{
  if(!active||!isTauri())return;
  let stopped=false,running=false;
  const read=async()=>{if(running)return;running=true;try{
   const value=await extension("motchi.account.status",{client:source.id}) as ClientStatus;
   if(!stopped)setClient(value);
  }catch(e){if(!stopped)setError(String(e))}finally{running=false}};
  void read();const timer=setInterval(()=>void read(),5000);
  return()=>{stopped=true;clearInterval(timer)};
 },[source.id,active]);
 async function refresh(){
  if(refreshing.current)return;
  refreshing.current=true;
  try{await latest.current.action("refresh")}finally{refreshing.current=false}
 }
 // A sign-in action starts a bounded refresh window. Merely opening settings
 // never launches OAuth, enables quota access or starts an agent turn.
 useEffect(()=>{
  if(!watching||!active)return;
  const timer=setInterval(()=>void refresh().catch(e=>{if(mounted.current)setError(String(e))}),8000);
  const end=setTimeout(()=>setWatching(false),120000);
  return()=>{clearInterval(timer);clearTimeout(end)};
 },[watching,active]);
 async function perform(job:()=>Promise<unknown>){
  if(pending)return;setPending(true);setError("");
  try{await job()}catch(e){if(mounted.current)setError(String(e))}finally{if(mounted.current)setPending(false)}
 }
 async function link(){
  if(!source.enabled)await latest.current.action("set_provider",{id:source.id,enabled:true});
  if(source.id==="copilot"&&latest.current.snapshot.settings.readCopilotQuota!==true)
   await latest.current.action("set_setting",{key:"readCopilotQuota",value:true});
  if(preferences[source.id]?.live===false)await latest.current.onPreferences(source.id,{live:true});
  await refresh();
  if(mounted.current){setNotice("Account check requested. The account and quota readings below show the result; existing chats are monitored when this client exposes them.");setWatching(true)}
 }
 async function open(params:Record<string,unknown>){
  const result=await extension("motchi.account.open",params) as {instruction?:string};
  if(params.signOut){
   await refresh();
   if(mounted.current){setNotice(result.instruction??"Complete sign-out in the official client. Motchi will check its account again.");setWatching(true)}
  } else if(params.client){
   await link();
   if(mounted.current){setNotice(result.instruction??"Finish signing in, then choose Link account and refresh.");setWatching(true)}
  }
 }
 const incomingLabel=!live?"Incoming updates off":source.dataStatus==="detection-only"||source.dataStatus==="account-only"?"Incoming chats not supported":view.sessions.length?`Watching ${view.sessions.length} recent chat${view.sessions.length===1?"":"s"}`:"Waiting for a client chat";
 const isMac = /Mac/.test(navigator.platform);
 return <>
  {isMac&&source.id==="hermes"&&<HermesConnection available={client?.available===true} t={t}/>}
  <Section title={t("1 · Connect this agent","1 · 连接此智能体")} footer={t("Sign-in links an account for usage readings. Incoming activity comes from the agent client on this computer. Existing chats keep their original model, account and approval owner.","登录用于连接账户并读取用量。接收更新来自这台电脑上的智能体客户端。现有聊天保留原模型、账户和审批归属。")}>
   <Row title={info?.name??t("Client account","客户端账户")} subtitle={info?.detail??t("Link an account already signed in through the official client. If this agent provides website quota sign-in, use that control below. Some agents expose only API balances or model-provider accounts.","连接已通过官方客户端登录的账户。如支持网站额度登录，可使用下方控件。部分智能体仅提供 API 余额或模型提供商账户。")}>
    <Pill tone={view.linked?"green":"gray"} dot>{desktopDetected&&!view.linked?t("Desktop account detected","已检测到桌面账户"):view.accountLabel}</Pill>
   </Row>
   <Row title={view.linked?t("Signed in","已登录"):desktopDetected?t("Desktop account","桌面账户"):view.canManageAccount?t("Account connection","账户连接"):t("Connect account","连接账户")} subtitle={desktopDetected&&!view.linked?t("Claude has a saved desktop account. Its current sign-in and quota access must be checked separately; an unavailable quota does not mean you need another login.","Claude 有已保存的桌面账户。当前登录与额度访问需分别检查；额度不可用不代表需要重新登录。"):view.linked?(client?.signOutInstruction??t("Your account is connected. Refresh to check its latest allowance.","账户已连接。刷新可检查最新额度。")):view.canManageAccount?t("This account was linked previously. Refresh to check its current sign-in and allowance.","此账户曾连接。刷新可检查当前登录状态与额度。"):client?.notice??(watching?t("Checking for account changes for up to two minutes.","最多两分钟内自动检查账户变化。"):client?.instruction)}>
    <div style={{display:"flex",gap:6,flexWrap:"wrap",justifyContent:"flex-end"}}>
     {info?.launch&&!manageAccount&&<Button size="sm" disabled={pending||!isTauri()||client?.available!==true} onClick={()=>void perform(()=>open({client:source.id}))}>{t("Sign in","登录")}</Button>}
     {info?.launch&&manageAccount&&<Button size="sm" variant="outline" disabled={pending||!isTauri()||client?.available!==true} onClick={()=>void perform(()=>open({client:source.id,signOut:true}))}>{client?.signOutLabel??t("Sign out in client","在客户端退出登录")}</Button>}
     <Button size="sm" variant="outline" disabled={pending} onClick={()=>void perform(link)}>{manageAccount?t("Refresh account","刷新账户"):t("Link account and refresh","连接账户并刷新")}</Button>
     {info&&<Button size="sm" variant="outline" disabled={pending||!isTauri()} onClick={()=>void perform(()=>open({documentation:source.id}))}>{t("Setup guide","设置指南")}</Button>}
     {watching&&<Button size="sm" variant="ghost" onClick={()=>setWatching(false)}>{t("Stop checking","停止检查")}</Button>}
    </div>
   </Row>
   <Row title={t("Current allowance","当前额度")} subtitle={view.windows.filter(view.quotaFresh).length
    ?view.windows.filter(view.quotaFresh).map(q=>`${q.name} · ${allowanceText(q)}`).join(" · ")
    :source.accountStatus?.notice??source.notice??t("No current allowance reported. Check Account limits below for details.","暂无当前额度报告。请查看下方账户额度详情。")} detail={view.windows.filter(view.quotaFresh).map(q=>`Reset ${date(q.resetAt)}`).join(" · ")||undefined}/>
   {source.id==="copilot"&&<Row title={t("GitHub quota access","GitHub 额度访问")} subtitle={t("Sign in or Link account and refresh enables the existing GitHub quota reader. It reads the currently selected GitHub account; it does not change the account used by your existing Copilot chats.","登录或连接账户并刷新会启用现有 GitHub 额度读取器。它读取当前 GitHub 账户，不会更改现有 Copilot 聊天使用的账户。")}/>}
   {notice&&<Row title="" subtitle={notice}/>}
  </Section>
  {isMac&&source.id==="codex"&&<CodexAccount key={source.id} snapshot={snapshot} action={action} t={t}/>}
  {children}
  <Section title={t("2 · Account limits","账户额度")} action={<Pill>{view.quotaLabel}</Pill>} footer={t("Free plans have limits too. Readings older than 15 minutes or past their reset are labeled last reported. Unknown is not zero or unlimited. API balances and subscription limits remain separate.","免费套餐也有限制。超过 15 分钟或重置时间的读数标记为上次报告。未知不代表零或无限。API 余额与订阅额度分开显示。")}>
   {source.id==="claude"&&<Row title={t("Published Claude Free policy","Claude 免费套餐公开规则")} subtitle={claudeFreePolicy.text} detail={`Policy checked ${claudeFreePolicy.checked}. No fixed capacity is assumed for your account.`}><a href={claudeFreePolicy.url} target="_blank" rel="noreferrer" onClick={e=>{if(isTauri()){e.preventDefault();void perform(()=>extension("motchi.account.open",{url:claudeFreePolicy.url}));}}}>{t("Official policy","官方规则")}</a></Row>}
   {source.id==="claude"&&<Row title={t("Claude Free live observations","Claude 免费额度观察")} subtitle={t("The optional local browser observer records allowance and reset time only when Claude reports them. Free may report neither. Readings belong to the observed browser account; desktop-only messages cannot update them. Regional service restrictions also block web messaging. Free sign-in does not unlock Claude Code.","可选本地浏览器观察器仅记录 Claude 实际返回的额度与重置时间，免费套餐可能不提供这些数据。读数属于所观察的浏览器账户；仅桌面消息无法更新。地区服务限制也会阻止网页通信。免费账户登录不会解锁 Claude Code。")}><a href="https://github.com/101samuelai-ops/Motchi/tree/main/plugins/progress-pet/hud-companion/claude-free-observer" target="_blank" rel="noreferrer" onClick={e=>{if(isTauri()){e.preventDefault();void perform(()=>extension("motchi.account.open",{url:"https://github.com/101samuelai-ops/Motchi/tree/main/plugins/progress-pet/hud-companion/claude-free-observer"}));}}}>{t("Observer setup","设置观察器")}</a></Row>}
   <Row title={t("Observed local usage","已观察到的本地用量")} subtitle={usage.chats?`${usage.tokens.toLocaleString()} logged tokens across ${usage.chats} recent local chats · Last activity ${usage.lastActivity?new Date(usage.lastActivity).toLocaleString():"Unknown"}`:t("No readable local chat usage yet.","尚无可读取的本地聊天用量。")} detail={t("Updates as the client writes its logs. Recent local history only; website chats, other devices and account attribution may be unavailable. These totals cannot calculate a variable subscription allowance or its reset time.","随客户端日志更新。仅涵盖近期本地历史；网页聊天、其他设备及账户归属可能不可见。这些总数无法推算可变订阅额度或重置时间。")}/>
   {view.accounts.map(a=><Row key={a.id} title={a.name??a.label??"Account"} subtitle={`${a.planLabel??a.plan??"Plan not reported"} · ${a.stale?"Stale · ":""}Checked ${date(a.checkedAt)}`} detail={a.warning??a.notice}/>)}
   {view.windows.map(q=><Row key={q.id} title={q.name} subtitle={`${q.account??source.name} · ${view.quotaFresh(q)?"":"Last reported · "}${allowanceText(q)}`} detail={`${resetCountdown(q.resetAt,quotaNow)} · ${date(q.resetAt)} · Observed ${date(q.observedAt)}`}/>)}
   {view.balances.map(b=><Row key={b.id} title={b.label} subtitle={`${Number.isFinite(b.amount)?b.amount.toLocaleString():"Unknown"} ${b.currency} · Balance`} detail={b.notice}/>)}
   {!view.windows.length&&!view.balances.length&&<Row title={t("Remaining unavailable","剩余额度不可用")} subtitle={source.accountStatus?.notice??source.notice??t("No supported allowance reading yet. Account sign-in does not guarantee the provider exposes remaining limits.","尚无受支持的额度读数。账户登录不代表提供商公开剩余额度。")}/>}
   <Row title=""><Button size="sm" variant="outline" disabled={pending} onClick={()=>void perform(refresh)}>{t("Refresh limits","刷新额度")}</Button></Row>
  </Section>
  <Section title={t("Recent history and incoming messages","近期历史与接收消息")} action={<Pill tone={live&&view.sessions.length?"green":"gray"}>{incomingLabel}</Pill>} footer={t("Activity is grouped by the exact client chat. These logs do not establish which signed-in account paid for each chat. Supported results and questions use Motchi’s existing conversation; sign-in alone does not add a missing question-reply adapter.","活动按原客户端聊天分组。日志不能证明每个聊天使用了哪个登录账户。受支持的结果和问题进入 Motchi 现有对话；登录本身不会补充缺失的问题回复适配器。")}>
   <Row title={t("Client connection","客户端连接")} subtitle={view.hook?.notice??(view.hook?.active?"Client callbacks are reporting activity.":view.hook?.installed?"Client hooks are installed. Open a chat in the client; any hook trust request stays in that client.":"Available local chat history is read automatically. Configure Agent plugins for supported live callbacks.") }>
    <Button size="sm" variant="outline" disabled={!isTauri()||pending} onClick={()=>void perform(()=>extension("motchi.account.plugins",{}))}>{t("Connection settings","连接设置")}</Button>
   </Row>
   {client?.incoming&&client.incoming.results>0&&<Row title={t("Results received by Motchi","Motchi 已收到的结果")} subtitle={`${client.incoming.results} chat result${client.incoming.results===1?"":"s"} available · Latest ${date(client.incoming.lastReplyAt)}`}/>}
   {["copilot","cursor","qwen","hermes"].includes(source.id)&&<Row title={t("Question support","问题支持")} subtitle={t("Activity and completion monitoring are available. This client's native clarification questions do not yet have the same reply connection as Claude and Codex.","支持活动与完成监控。此客户端的原生澄清问题暂未具备与 Claude、Codex 相同的回复连接。")}/>}
   {view.questions.map(q=><Row key={q.id} title={q.title} subtitle={q.answersQuestion?"A question is waiting through its original reply connection.":q.answerNote??"This question currently needs its original client."}/>)}
   {view.sessions.slice(0,5).map(s=><Row key={s.id} title={s.title||source.name} subtitle={`${s.client??source.name} · ${s.state} · ${s.modelName??s.model??"Model unknown"}`} detail={`Last activity ${date(s.lastMessageAt??s.updatedAt)}`}/>)}
   {!view.sessions.length&&<Row title={t("No recent chat observed","尚未发现近期聊天")} subtitle={t("After signing in, use the official client normally. Supported activity will appear here and in Motchi. Website chatbot conversations are not imported by an account login.","登录后正常使用官方客户端，受支持的活动会出现在这里及 Motchi 中。账户登录不会导入网页聊天记录。")}/>}
   <Row title=""><Button size="sm" variant="outline" disabled={pending||!isTauri()} onClick={()=>void perform(()=>extension("motchi.open",{}))}>{t("Open Motchi conversation","打开 Motchi 对话")}</Button></Row>
  </Section>
  {error&&<Notice tone="error">{error}</Notice>}
 </>;
}
