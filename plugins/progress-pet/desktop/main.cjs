'use strict';
const {app,BrowserWindow,ipcMain,dialog,shell,Tray,Menu,nativeImage,safeStorage,session,systemPreferences,screen,globalShortcut}=require('electron');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const crypto=require('node:crypto');
const {Runtime}=require('./lib/rpc.cjs');
const {Vault}=require('./lib/vault.cjs');
const {Agensi}=require('./lib/agensi.cjs');
const provider=require('./lib/provider.cjs');
const updates=require('./lib/updates.cjs');
const release=require('./release-config.json');
let checkedUpdate;

const arg=name=>process.argv.find(v=>v.startsWith(name+'='))?.slice(name.length+1);
const STATE=arg('--state') || path.join(process.platform==='win32'?(process.env.LOCALAPPDATA||app.getPath('appData')):app.getPath('appData'),'MotchiDesktop');
app.setPath('userData',STATE);
app.setName('Motchi Desktop');
if(!app.requestSingleInstanceLock()){app.quit();}
let win,runtime,tray,vault,agensi,poll,quitting=false,dialogOpen=false,autoHide,activeAnswer;
let history=[],snapshot={projects:[],drafts:[],questions:[]},selected=null;
let seenQuestions=new Set(),seenRuns=new Set();
let reviewing=false,reviewRetry=new Map(),reviewController,pointer;
const defaults={language:'auto',pause_style:'natural',spoken_replies:true,keep_conversation_open:true,
  unfinished_only:true,checklist_order:'priority',reduce_motion:false,theme:'forest',text_size:15,
  microphone:false,start_at_login:false,automatic_checklists:true,double_right_click:false,skill_slug:'motchi-project-companion'};
let settings={...defaults};
const page=pathToFileURL(path.join(__dirname,'renderer/index.html')).href;
function send(event,data={}) {if(win&&!win.isDestroyed())win.webContents.send('motchi:event',{event,...data});}
function persist(){fs.mkdirSync(STATE,{recursive:true,mode:0o700});const f=path.join(STATE,'settings.json');fs.writeFileSync(f+'.tmp',JSON.stringify(settings),{mode:0o600});fs.renameSync(f+'.tmp',f);}
function show(kind='chat') {
  clearTimeout(autoHide);
  const fresh=!win.isVisible();
  if(fresh){const area=screen.getPrimaryDisplay().workArea;win.setPosition(area.x+area.width-680-18,area.y+18);win.showInactive();}
  send('show',{fresh,kind});
  if(kind==='announcement')autoHide=setTimeout(()=>send('dismiss',{announcement:true}),settings.reduce_motion?1500:1100);
}
function hide(){clearTimeout(autoHide);send('hide');win.hide();}
function safeError(error){return error?.name==='AbortError'?'The question was cancelled.':String(error?.message||'Operation failed.').slice(0,500);}
function abortable(promise,signal){
  return new Promise((resolve,reject)=>{
    const abort=()=>reject(Error('The question timed out or was cancelled.'));
    if(signal.aborted)return abort();
    signal.addEventListener('abort',abort,{once:true});
    promise.then(resolve,reject).finally(()=>signal.removeEventListener('abort',abort));
  });
}

async function ask(question,spoken=false){
  if(typeof question!=='string'||!question.trim()||question.length>8000)throw Error('Enter a question up to 8,000 characters.');
  question=question.trim();
  reviewController?.abort();
  activeAnswer?.abort();const controller=new AbortController();activeAnswer=controller;
  const routing=provider.chooseProject(question,snapshot.projects,selected);
  if(routing.choices){send('project-choice',{question,choices:routing.choices});show();return;}
  selected=routing.projectId;
  const target=selected,projects=snapshot.projects;
  send('question',{text:question,projectId:selected});show();
  const started=Date.now();let cadence=0;
  const timer=setInterval(()=>{if(activeAnswer===controller)send('processing',{text:settings.language==='zh'
    ?['我在查看相关记录。','我正在整理重点。','还在处理，我会尽快回答。'][cadence++%3]
    :['I’m checking the relevant records.','I’m putting the important parts together.','I’m still working on your answer.'][cadence++%3]});},4000);
  const deadline=setTimeout(()=>controller.abort(),spoken?25000:35000);
  try{
    const skill=await abortable(agensi.loadSkill(settings.skill_slug),controller.signal);
    if(controller.signal.aborted)throw Error('The question timed out.');
    const contexts=await Promise.all(projects.filter(p=>!target||p.id===target).slice(0,12).map(p=>runtime.call('get_context',{project_id:p.id})));
    const result=await provider.answer({config:vault.get('ai-provider'),skill:skill.text,question,
      projects,projectId:target,contexts,history:history.filter(h=>h.projectId===target),signal:controller.signal});
    if(activeAnswer!==controller||controller.signal.aborted)return;
    history.push({role:'user',text:question,projectId:target},{role:'assistant',text:result.text,projectId:target});
    history=history.slice(-80);
    if(result.intent==='propose_work'){
      const p=snapshot.projects.find(p=>p.id===result.projectId);
      if(!p)throw Error('Choose the destination project before drafting work.');
      const run=p.runs.find(r=>r.status==='active')||p.runs[0];
      if(!run){result.text+='\nDraft only — connect an agent/run for this project before submitting: '+result.instruction;}
      else await runtime.call('propose_work',{project_id:p.id,agent_id:run.agent,conversation_id:run.conversation,
        run_id:run.run,operation_id:crypto.randomUUID(),instruction:result.instruction});
    }
    send('answer',{...result,elapsed_ms:Date.now()-started,skill_source:skill.source,spoken:settings.spoken_replies});show();
    await refresh();
  }catch(error){if(activeAnswer===controller){send('answer-error',{text:safeError(error)});show();}}
  finally{clearInterval(timer);clearTimeout(deadline);if(activeAnswer===controller){activeAnswer=null;send('settled');}}
}

async function refresh(){
  if(!runtime)return;
  try{
    snapshot=await runtime.call('snapshot',{},12000);
    if(snapshot.capabilities?.protocol!==release.protocol)throw Error('Companion/runtime protocol mismatch. Install matching versions before using project controls.');
    send('snapshot',{...snapshot,selected});
    for(const q of snapshot.questions){if(!seenQuestions.has(q.id)){seenQuestions.add(q.id);show();}}
    for(const p of snapshot.projects)for(const r of p.runs.filter(r=>r.status==='active')){
      const id=[p.id,r.agent,r.conversation,r.run].join(':');
      if(!seenRuns.has(id)){seenRuns.add(id);if(!win.isVisible()){show('announcement');send('announcement',{text:`I’m tracking the progress of ${p.name}.`});}}
    }
    reviewHistory().catch(()=>{});
  }catch(error){send('runtime-error',{text:safeError(error)});}
}

async function reviewHistory(){
  if(reviewing||activeAnswer||!settings.automatic_checklists||!vault.get('ai-provider')||(!agensi.developmentSkill&&!vault.get('agensi-tokens')))return;
  reviewing=true;
  const controller=new AbortController();reviewController=controller;
  try{
    const jobs=await runtime.call('pending_reviews');
    const job=jobs.find(j=>(reviewRetry.get([j.project,j.agent,j.conversation,j.run,j.generation].join(':'))||0)<Date.now());
    if(!job)return;
    const key=[job.project,job.agent,job.conversation,job.run,job.generation].join(':');
    reviewRetry.set(key,Date.now()+60000);
    const project=snapshot.projects.find(p=>p.id===job.project);if(!project)return;
    const skill=await agensi.loadSkill(settings.skill_slug);
    const context=await runtime.call('get_context',{project_id:job.project});
    const tasks=await provider.review({config:vault.get('ai-provider'),skill:skill.text,job,project,context,signal:controller.signal});
    if(controller.signal.aborted)return;
    await runtime.call('apply_review',{project_id:job.project,agent_id:job.agent,conversation_id:job.conversation,
      run_id:job.run,generation:job.generation,tasks});
  }catch(error){if(!controller.signal.aborted)send('review-status',{text:'Checklist review pending: '+safeError(error)});}
  finally{reviewing=false;if(reviewController===controller)reviewController=null;}
}

async function microphone(enable){
  if(!enable){settings.microphone=false;persist();send('capture-stop');await runtime.call('voice_pause');return {enabled:false};}
  if(process.platform==='darwin'){
    const allowed=await systemPreferences.askForMediaAccess('microphone');
    if(!allowed)throw Error('Allow Motchi Desktop in macOS Privacy & Security → Microphone.');
  }
  const result=await runtime.call('voice_setup',{language:settings.language,pause_style:settings.pause_style,keep_conversation_open:settings.keep_conversation_open});
  settings.microphone=true;persist();send('capture-start');return result;
}

function publicSettings(){return {...settings,providerConfigured:!!vault.get('ai-provider'),
  providerKind:vault.get('ai-provider')?.kind || '',agensiConnected:!!vault.get('agensi-tokens'),
  development:!app.isPackaged&&!!arg('--dev-skill'),platform:process.platform,version:app.getVersion()};}
function changeSettings(patch){
  const bool=['spoken_replies','keep_conversation_open','unfinished_only','reduce_motion','start_at_login','automatic_checklists','double_right_click'];
  const enums={language:['auto','en','zh'],pause_style:['natural','patient'],checklist_order:['priority','recorded'],theme:['forest','dark','light']};
  for(const [key,value]of Object.entries(patch)){
    if(bool.includes(key)){if(typeof value!=='boolean')throw Error('Invalid preference.');}
    else if(enums[key]){if(!enums[key].includes(value))throw Error('Invalid preference.');}
    else if(key==='text_size'){if(!Number.isInteger(value)||value<13||value>20)throw Error('Choose a text size from 13–20.');}
    else if(key==='skill_slug'){if(typeof value!=='string'||!/^[a-z0-9-]{1,100}$/.test(value))throw Error('Invalid skill slug.');}
    else throw Error('Unsupported preference.');
  }
  if('start_at_login'in patch)app.setLoginItemSettings({openAtLogin:patch.start_at_login});
  Object.assign(settings,patch);persist();send('settings',{settings:publicSettings()});
  runtime.call('voice_preferences',settings).catch(()=>{});
  if('double_right_click'in patch)pointerControl();
  return publicSettings();
}

async function handle(action,args={}){
  switch(action){
    case 'ready':send('settings',{settings:publicSettings()});await refresh();return publicSettings();
    case 'settings':return changeSettings(args);
    case 'select':if(args.project_id&&!snapshot.projects.some(p=>p.id===args.project_id))throw Error('Unknown project.');selected=args.project_id||null;return {selected};
    case 'add-project':{
      dialogOpen=true;let choice;try{choice=await dialog.showOpenDialog(win,{properties:['openDirectory','multiSelections']});}finally{dialogOpen=false;}
      if(!choice.canceled)for(const folder of choice.filePaths)await runtime.call('select_project',{path:folder});
      await refresh();return {cancelled:choice.canceled};
    }
    case 'ask':return ask(args.text,false);
    case 'confirm-work':{const result=await runtime.call('confirm_work',args);await refresh();return result;}
    case 'manual-task':{const result=await runtime.call('manual_task',args);await refresh();return result;}
    case 'undo':{const result=await runtime.call('undo',args);await refresh();return result;}
    case 'reply':{const result=await runtime.call('reply',args);await refresh();return result;}
    case 'microphone':return microphone(args.enabled===true);
    case 'talk':await runtime.call('voice_activate');show();return {};
    case 'finish':return runtime.call('voice_finish');
    case 'audio':if(!settings.microphone)return {};return runtime.call('audio',args,5000);
    case 'playback':return runtime.call('voice_playback',args);
    case 'end':activeAnswer?.abort();activeAnswer=null;await runtime.call('voice_end');send('dismiss');return {};
    case 'hide':hide();return {};
    case 'clear-chat':history=[];send('clear-chat');return {};
    case 'import-models':{
      dialogOpen=true;let choice;try{choice=await dialog.showOpenDialog(win,{properties:['openDirectory'],title:'Choose the folder containing wake.json and qwen.json or whisper.json'});}finally{dialogOpen=false;}
      if(choice.canceled)return {cancelled:true};
      await microphone(false);
      const result=await runtime.call('voice_setup',{model_root:choice.filePaths[0],language:settings.language,pause_style:settings.pause_style,keep_conversation_open:settings.keep_conversation_open});
      await runtime.call('voice_pause');send('settings',{settings:publicSettings()});return {...result,enabled:false};
    }
    case 'save-provider':{
      if(args.kind==='codex'){vault.set('ai-provider',{kind:'codex'});}
      else{
        provider.endpoint(args.endpoint);
        if(typeof args.model!=='string'||!args.model.trim()||args.model.length>200)throw Error('Enter a model name.');
        const old=vault.get('ai-provider');
        vault.set('ai-provider',{kind:'compatible',endpoint:args.endpoint,model:args.model,key:args.key||(old?.endpoint===args.endpoint?old.key:'')});
      }
      return publicSettings();
    }
    case 'connect-agensi':await agensi.connect(true);return publicSettings();
    case 'disconnect-agensi':await agensi.disconnect();return publicSettings();
    case 'open-docs':await shell.openExternal('https://www.agensi.io/docs/what-you-can-sell');return {};
    case 'check-updates':checkedUpdate=await updates.check(release,{platform:process.platform+'-'+process.arch,protocol:release.protocol,current:app.getVersion()});return checkedUpdate;
    case 'open-update':if(!checkedUpdate?.available)throw Error('Check the official update channel first.');await shell.openExternal(checkedUpdate.url);return {};
    case 'export-mcp':{
      const command=app.isPackaged?path.join(process.resourcesPath,'service/motchi-mcp',process.platform==='win32'?'motchi-mcp.exe':'motchi-mcp'):
        (arg('--python')||process.env.MOTCHI_PYTHON||'python3');
      const config={mcpServers:{motchi:{command,args:app.isPackaged?['--state',STATE]:[path.join(__dirname,'service/mcp_server.py'),'--state',STATE]}}};
      dialogOpen=true;let choice;try{choice=await dialog.showSaveDialog(win,{defaultPath:'motchi-mcp.json'});}finally{dialogOpen=false;}
      if(!choice.canceled)fs.writeFileSync(choice.filePath,JSON.stringify(config,null,2)+'\n',{mode:0o600});
      return {cancelled:choice.canceled};
    }
    default:throw Error('Unsupported companion action.');
  }
}

function pointerControl(){
  pointer?.close();pointer=null;if(!settings.double_right_click)return;
  const command=app.isPackaged?path.join(process.resourcesPath,'service/motchi-pointer',process.platform==='win32'?'motchi-pointer.exe':'motchi-pointer'):
    (arg('--python')||process.env.MOTCHI_PYTHON||'python3');
  pointer=new Runtime(command,app.isPackaged?[]:[path.join(__dirname,'service/pointer.py')]);
  pointer.on('event',value=>{if(value.event==='double-right-click')show();if(value.event==='permission-needed')send('runtime-error',{text:value.message});});
}

app.whenReady().then(async()=>{
  fs.mkdirSync(STATE,{recursive:true,mode:0o700});
  try{const saved=JSON.parse(fs.readFileSync(path.join(STATE,'settings.json'),'utf8'));for(const key of Object.keys(defaults))if(key in saved)settings[key]=saved[key];}catch{}
  vault=new Vault(path.join(STATE,'vault'),safeStorage);
  agensi=new Agensi({vault,openExternal:url=>shell.openExternal(url),developmentSkill:app.isPackaged?null:arg('--dev-skill')});
  let command,args;
  if(app.isPackaged){command=path.join(process.resourcesPath,'service/motchi-service',process.platform==='win32'?'motchi-service.exe':'motchi-service');args=['--state',STATE];}
  else{command=arg('--python')||process.env.MOTCHI_PYTHON||'python3';args=[path.join(__dirname,'service/bridge.py'),'--state',STATE];}
  runtime=new Runtime(command,args);
  win=new BrowserWindow({width:680,height:720,show:false,transparent:true,frame:false,resizable:false,hasShadow:false,
    alwaysOnTop:true,skipTaskbar:true,backgroundColor:'#00000000',
    webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true,backgroundThrottling:false}});
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  win.webContents.on('will-navigate',(event,url)=>{if(url!==page)event.preventDefault();});
  session.defaultSession.setPermissionRequestHandler((contents,permission,callback)=>callback(contents===win.webContents&&permission==='media'&&settings.microphone));
  session.defaultSession.setPermissionCheckHandler((contents,permission)=>contents===win.webContents&&permission==='media'&&settings.microphone);
  ipcMain.handle('motchi:action',async(event,{action,args})=>{
    if(event.sender!==win.webContents||event.senderFrame!==win.webContents.mainFrame||event.senderFrame.url!==page)throw Error('Untrusted companion frame.');
    try{return {ok:true,result:await handle(action,args)};}catch(error){return {ok:false,error:safeError(error)};}
  });
  runtime.on('event',value=>{
    if(value.event==='voice'){
      send('voice',value);
      if(value.kind==='activated')show();
      if(value.kind==='question')ask(value.text,true).catch(error=>send('answer-error',{text:safeError(error)}));
      if(value.kind==='dismissed'){activeAnswer?.abort();activeAnswer=null;send('dismiss');}
    }
  });
  runtime.on('disconnected',()=>send('runtime-error',{text:'Local runtime disconnected. Reopen Motchi to reconnect.'}));
  win.on('close',event=>{if(!quitting){event.preventDefault();hide();}});
  win.on('blur',()=>{if(!dialogOpen)hide();});
  await win.loadFile(path.join(__dirname,'renderer/index.html'));
  const icon=nativeImage.createFromPath(path.join(__dirname,'renderer/assets/tray.png'));
  tray=new Tray(icon);tray.setToolTip('Motchi Desktop');
  tray.setContextMenu(Menu.buildFromTemplate([{label:'Open Motchi',click:()=>show()},
    {label:'Pause microphone',click:()=>microphone(false).catch(()=>{})},
    {label:'Quit Motchi Desktop',click:()=>{quitting=true;app.quit();}}]));
  tray.on('click',()=>show());
  // Portable fallback; double-right-click native adapters are tracked separately.
  globalShortcut.register('CommandOrControl+Shift+M',()=>show());
  pointerControl();
  show();await refresh();poll=setInterval(refresh,2000);
  if(settings.microphone)microphone(true).catch(error=>{settings.microphone=false;persist();send('answer-error',{text:safeError(error)});});
  const capture=arg('--capture');
  if(capture){setTimeout(async()=>{const image=await win.webContents.capturePage();fs.writeFileSync(capture,image.toPNG());if(process.argv.includes('--exit-after-capture')){quitting=true;app.quit();}},1800);}
}).catch(error=>{console.error(safeError(error));app.quit();});
app.on('second-instance',()=>{if(win)show();});
app.on('window-all-closed',()=>{});
app.on('before-quit',()=>{quitting=true;clearInterval(poll);activeAnswer?.abort();reviewController?.abort();runtime?.close();pointer?.close();globalShortcut.unregisterAll();});
