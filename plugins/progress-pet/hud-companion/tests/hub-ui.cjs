/* Actual built settings with synthetic accounts and mocked native transports. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert');
(async()=>{
 const dist=path.resolve(process.env.MOTCHI_UPSTREAM_DIST),fixture=JSON.parse(fs.readFileSync(process.env.MOTCHI_UPSTREAM_FIXTURE));
 assert.equal(fixture.mode,'demo');
 const output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 for(const key of ['accounts','quotas','sessions','approvals','billing','timeline'])fixture[key]=[];
 fixture.providers=['copilot','codex','cursor','qwen','claude','hermes'].map(id=>({id,name:{copilot:'GitHub Copilot',codex:'Codex',cursor:'Cursor',qwen:'Qwen Code',claude:'Claude Code',hermes:'Hermes'}[id],detected:true,enabled:true,notice:null,sessions:0,dataStatus:'supported',accountStatus:{status:'unavailable',notice:null}}));
 fixture.providers[0].enabled=true;
 fixture.settings={...fixture.settings,appearance:'dark',language:'en',readCopilotQuota:false};
 fixture.connection.clientHooks={enabled:true,supported:true,installed:true,clients:[{source:'copilot',installed:true,active:false,notice:null}]};
 fixture.islandEvents={revision:1,items:[]};
 const server=http.createServer((req,res)=>{
  const file=path.resolve(dist,'.'+new URL(req.url,'http://localhost').pathname);
  if(file!==dist&&!file.startsWith(dist+path.sep)){res.writeHead(403).end();return;}
  const target=file===dist?path.join(dist,'index.html'):file;
  if(!fs.existsSync(target)){res.writeHead(404).end();return;}
  res.setHeader('Content-Type',target.endsWith('.js')?'text/javascript':target.endsWith('.css')?'text/css':'text/html');res.end(fs.readFileSync(target));
 });
 await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
 try{
  const page=await browser.newPage({viewport:{width:1100,height:950}}),errors=[],calls=[];
  page.on('pageerror',e=>errors.push(e.message));
  let connect=false;
  const respond=b=>{
   calls.push(b);
   if(b.method==='set_provider')fixture.providers.find(p=>p.id===b.params.id).enabled=b.params.enabled;
   if(b.method==='set_setting')fixture.settings[b.params.key]=b.params.value;
   if(b.method==='refresh'&&connect){
    const checked=new Date().toISOString();
    fixture.providers[0].accountStatus={status:'ready',notice:null};
    fixture.accounts=[{id:'free-a',provider:'copilot',label:'Fixture free account',plan:'free',stale:false,current:true,checkedAt:checked}];
    fixture.quotas=[{id:'free-quota',accountId:'free-a',vendor:'copilot',name:'Monthly credits',account:'Fixture free account',nativeUsage:{capacity:200,used:50,unit:'credits'},usedPercent:25,status:'normal',observedAt:checked,resetAt:new Date(Date.now()+86400000).toISOString()}];
    fixture.sessions=[{id:'copilot:fixture',source:'copilot',title:'Fixture project',model:'example',state:'idle',tokens:0,cost:null,contextPercent:null,logPath:null,parentId:null,cwd:'/fixture',updatedAt:checked}];
   }
   return fixture;
  };
  await page.route('**/__bridge',async route=>route.fulfill({json:{result:respond(route.request().postDataJSON())}}));
  await page.exposeFunction('fixtureNative',respond);
  await page.addInitScript(()=>{
   window.isTauri=true;window.nativeCalls=[];window.loginFailure=false;
   window.routing={coordinator:'codex',model:'',setupComplete:false,roles:{coding:'',review:'',testing:'',research:'',planning:'',writing:''},suggestedRoles:{coding:'copilot',review:'codex'},connectedAgents:['codex','copilot'],notifyMonitoring:true,notifyTaskDone:true};
   const review={id:'review',title:'Review the finished page',status:'in_progress'};
   const publish={id:'publish',title:'Publish the site',status:'pending'};
   window.wb={queue:[],enquiries:[{id:'previous',thread:'recent-chat',question:'What changed in the portfolio?',answer:'The landing page is in review.',status:'answered',created:100}],questions:[],nativeQuestions:[],projects:[{id:'sample',name:'Design portfolio',path:'/fixture/portfolio',progress:{scope:'request',completed:3,total:5,percent:60},overall:{scope:'project',completed:1,total:3,percent:33},remaining:[review,publish],tasks:[review,publish,{id:'draft',title:'Draft a layout',status:'completed'}],runs:[{status:'active',updated:Date.now()/1000}]}],targets:{sessions:[]},mailboxes:[],planes:[],roles:{},provider:{codex:true},messages:[],notices:[],replies:{},
    taskProgress:[{id:'assignment',title:'Review portfolio',agent:'Codex',projectId:'sample',status:'active',completed:1,total:2,percent:50,stale:false,steps:[],estimate:null},
      {id:'older',title:'Another task '.repeat(20),agent:'codex',projectId:'sample',status:'finished',completed:null,total:null,percent:null,stale:false,steps:[],estimate:null}]};

   const callbacks=new Map(),listeners=new Map();let sequence=1;
   window.__TAURI_EVENT_PLUGIN_INTERNALS__={unregisterListener(_event,id){callbacks.delete(listeners.get(id)?.handler);}};
   window.__TAURI_INTERNALS__={metadata:{currentWindow:{label:'main'},currentWebview:{label:'main'}},transformCallback:fn=>{const id=sequence++;callbacks.set(id,fn);return id},unregisterCallback:id=>callbacks.delete(id),invoke:async(command,args)=>{
    nativeCalls.push({command,args});
    if(command==='plugin:event|listen'){const id=sequence++;listeners.set(id,args);return id;}
    if(command==='plugin:event|unlisten'){listeners.delete(args.eventId);return null;}
    if(command==='cached_snapshot')return {snapshot:await window.fixtureNative({method:'snapshot',params:{}}),error:null};
    if(command==='startup_mode')return {demo:false};
    if(command==='window_activity')return {active:true};
    if(command==='plugin:app|version')return '0.23.0';
    if(command!=='native_request')return null;
    if(args.method!=='extension'){const result=await window.fixtureNative(args);for(const [id,l] of listeners)if(l.event==='hud:snapshot-json')callbacks.get(l.handler)?.({id,event:l.event,payload:JSON.stringify(result)});return result;}
    const method=args.params.method,params=args.params.params;
    if(method==='motchi.workbench'){
      if(params.action==='snapshot')return {...window.wb,routing:window.routing};
      if(params.action==='chat_clear'){
        const {thread}=params.arguments;
        window.wb.enquiries=window.wb.enquiries.filter(row=>row.thread!==thread);
        const view={memo:'',historyVersion:1};
        window.wb.chatViews={...window.wb.chatViews,[thread]:view};
        return view;
      }
      if(params.action==='route_task'){
        const row={id:params.arguments.id,text:params.arguments.text,revision:1,status:'draft',receipt:{},target:{kind:'native',id:'fixture-chat',label:'Codex · Portfolio'}};
        window.wb.queue.push(row);return {status:'ready',draft:row};
      }
      if(params.action==='configure_routing'){if(window.failRoleSave)throw Error('Connection changed. Review your assignment.');window.routing={...window.routing,...params.arguments};return window.routing;}
    }
    if(method==='motchi.account.status')return {available:params.client!=='cursor',kind:'terminal',desktopAccountDetected:params.client==='claude',signOutLabel:params.client==='copilot'?'Sign out…':'Sign out in Claude',instruction:'Finish official sign-in, then check the account.',notice:params.client==='cursor'?'Install the official client using its setup guide.':null,incoming:{results:1,lastReplyAt:Date.now()/1000}};
    if(method==='motchi.account.open'){if(window.loginFailure)throw Error('The official sign-in client is not installed.');return {opened:true,instruction:'Complete sign-in in the official client.'};}
    if(method==='motchi.settings')return {status:'notConnected',mode:'configured',home:'/fixture/codex',windows:[]};
    return {opened:true};
   }};
  });
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  const navigation=page.getByRole('complementary',{name:'Motchi navigation'});
  if (await navigation.getByRole('button',{name:'Expand sidebar'}).count()) {
    await navigation.getByRole('button',{name:'Expand sidebar'}).click();
  }
  const recent=navigation.getByTitle('What changed in the portfolio?',{exact:true});
  const workspaceMenu=page.getByLabel('Workspace menu',{exact:true});
  await recent.click();
  await workspaceMenu.click();
  await page.getByRole('button',{name:'Delete chat',exact:true}).click();
  const deletion=page.getByRole('dialog',{name:'Delete this chat?'});
  await deletion.getByRole('button',{name:'Cancel',exact:true}).click();
  assert(await recent.isVisible());
  await workspaceMenu.click();
  await page.getByRole('button',{name:'Delete chat',exact:true}).click();
  await deletion.getByRole('button',{name:'Delete chat',exact:true}).click();
  await recent.waitFor({state:'detached'});
  await page.getByRole('heading',{name:'General Chat',exact:true}).waitFor();
  await page.evaluate(()=>window.wb.enquiries.push({
    id:'voice-turn',thread:'motchi-general-chat',question:'Shared voice question',answer:'Shared voice answer',status:'answered',
  }));
  await page.getByText('Shared voice question',{exact:true}).waitFor();
  await workspaceMenu.click();
  await page.getByRole('button',{name:'Clear history',exact:true}).click();
  await page.getByRole('dialog',{name:'Clear General Chat history?'}).getByRole('button',{name:'Clear history',exact:true}).click();
  await page.getByText('Shared voice question',{exact:true}).waitFor({state:'detached'});
  assert(await navigation.getByRole('button',{name:'General Chat',exact:true}).isVisible());
  if(process.env.MOTCHI_HISTORY_ONLY){
    assert.deepEqual(errors,[]);
    console.log('Hub history UI: cancellation, confirmed deletion and navigation passed');
    return;
  }
  await page.reload();
  await recent.click();
  await page.getByText('The landing page is in review.',{exact:true}).waitFor();
  const projectPicker=page.getByRole('combobox',{name:'Chat project'});
  assert.equal(await projectPicker.inputValue(),'');
  await projectPicker.selectOption('sample');
  const composer=page.getByRole('textbox',{name:'Message Motchi'});
  await composer.fill('Portfolio draft');
  await navigation.getByRole('button',{name:'New Chat',exact:true}).click();
  assert.equal(await projectPicker.inputValue(),'');
  assert.equal(await composer.inputValue(),'');
  await composer.fill('New chat draft');
  await recent.click();
  assert.equal(await projectPicker.inputValue(),'sample');
  assert.equal(await composer.inputValue(),'Portfolio draft');
  await page.getByRole('progressbar',{name:'Review portfolio step progress'}).waitFor();
  assert.equal(await page.locator('.agents-rail .agent-item').count(),1);
  await composer.fill('Review the design');
  await page.getByRole('button',{name:'Ask Motchi',exact:true}).click();
  await page.getByText('Send this task to Codex · Portfolio?',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>nativeCalls.some(call=>call.args?.params?.params?.action==='send')),false);
  assert.equal(await page.evaluate(()=>nativeCalls.find(call=>call.args?.params?.params?.action==='route_task').args.params.params.arguments.project),'sample');
  await composer.fill('Portfolio draft');
  await page.screenshot({path:path.join(output,'chat-expanded.png'),animations:'disabled'});
  await navigation.getByRole('button',{name:'Collapse sidebar'}).click();
  await navigation.getByRole('button',{name:'Expand sidebar'}).waitFor();
  await navigation.getByRole('button',{name:'New Chat',exact:true}).waitFor();
  assert.equal(await recent.count(),0);
  await page.reload();
  await navigation.getByRole('button',{name:'Expand sidebar'}).waitFor();
  assert.equal(await composer.inputValue(),'Portfolio draft');
  assert.equal(await projectPicker.inputValue(),'sample');
  await page.setViewportSize({width:620,height:720});
  await page.screenshot({path:path.join(output,'chat-collapsed.png'),animations:'disabled'});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),620);
  await page.setViewportSize({width:1100,height:950});
  await navigation.getByRole('button',{name:'Expand sidebar'}).click();
  const attach=page.getByRole('button',{name:'Attach Skill',exact:true});
  await attach.click();
  const picker=page.getByRole('dialog',{name:'Attach Skills'});
  const skillSwitch=picker.getByRole('switch',{name:'motchi-hub',exact:true});
  const attachCards=picker.locator('.gallery-card');
  const catalogSize=await attachCards.count();
  assert.equal(catalogSize,3);
  assert.equal(await picker.getByRole('switch',{name:'motchi-companion',exact:true}).count(),0);
  assert.equal(await picker.getByRole('switch',{name:'orchestra',exact:true}).count(),1);
  assert.equal(await attachCards.getByRole('switch').count(),catalogSize);
  assert.equal(await skillSwitch.getAttribute('aria-checked'),'false');
  assert.equal(await skillSwitch.evaluate(el=>getComputedStyle(el).width),'38px');
  await skillSwitch.click();
  assert.equal(await skillSwitch.getAttribute('aria-checked'),'true');
  assert.equal(await picker.locator('.gallery-card.is-on').count(),1);
  await page.screenshot({path:path.join(output,'attach-skills.png'),animations:'disabled'});
  await picker.getByRole('button',{name:'Close',exact:true}).click();
  const removeSkill=page.getByRole('button',{name:'Remove motchi-hub',exact:true});
  await removeSkill.waitFor();
  await navigation.getByRole('button',{name:'New Chat',exact:true}).click();
  assert.equal(await removeSkill.count(),0);
  await recent.click();
  await removeSkill.click();
  await attach.click();
  assert.equal(await skillSwitch.getAttribute('aria-checked'),'false');
  await picker.getByRole('button',{name:'Close',exact:true}).click();
  await navigation.getByRole('button',{name:'Skills',exact:true}).click();
  const skills=page.getByRole('dialog',{name:'Skill Library'});
  await skills.waitFor();
  const search=skills.getByRole('searchbox',{name:'Search skills and packages'});
  assert.equal(await skills.locator('.gallery-card').count(),catalogSize);
  await page.screenshot({path:path.join(output,'skill-library.png'),animations:'disabled'});
  await search.fill('motchi-hub');
  assert.equal(await skills.locator('.gallery-card').count(),1);
  await skills.getByRole('button',{name:/^motchi-hub/}).click();
  await page.getByRole('heading',{name:'SKILL.md Preview'}).waitFor();
  await page.getByRole('button',{name:'Back to Library'}).click();
  await search.fill('');
  await skills.getByRole('button',{name:'Verification',exact:true}).click();
  assert.equal(await skills.locator('.gallery-card').count(),1);
  await page.keyboard.press('Escape');
  await navigation.getByRole('button',{name:'Checklist',exact:true}).click();
  const projects=page.getByRole('dialog',{name:'Project Checklists'});
  await projects.getByText('1 Undone',{exact:true}).waitFor();
  assert.equal(await projects.getByRole('progressbar').getAttribute('aria-valuenow'),'33');
  await page.screenshot({path:path.join(output,'project-checklists.png'),animations:'disabled'});
  await projects.getByRole('button',{name:/Design portfolio/}).click();
  await page.getByRole('region',{name:'Undone tasks'}).getByText('Publish the site').waitFor();
  await page.getByRole('region',{name:'Currently Doing tasks'}).getByText('Review the finished page').waitFor();
  await page.getByRole('region',{name:'Finished tasks'}).getByText('Draft a layout').waitFor();
  await page.screenshot({path:path.join(output,'checklist-board.png'),animations:'disabled'});
  await page.getByRole('button',{name:'Back to Projects'}).click();
  await projects.getByRole('button',{name:'Close',exact:true}).click();
  await navigation.getByRole('button',{name:'Design portfolio',exact:true}).click();
  await page.getByText('Review the finished page',{exact:false}).waitFor();
  await page.getByRole('dialog').getByRole('button',{name:'Close',exact:true}).click();
  await navigation.getByRole('button',{name:'Settings',exact:true}).click();
  assert.equal(await page.locator('.motchi-hub-palette').evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(9, 10, 13)');
  await page.getByRole('button',{name:'Notifications',exact:true}).click();
  const notifications=page.frameLocator('iframe[title="Motchi general settings"]');
  await notifications.locator('body.motchi-hub-palette').waitFor();
  assert.equal(await notifications.locator('body').evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(9, 10, 13)');
  assert.equal(await notifications.locator('.settings-card').first().evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(18, 20, 26)');
  await page.getByRole('button',{name:'Agents',exact:true}).click();
  await page.getByLabel('Motchi coordinator',{exact:true}).selectOption('codex');
  await page.getByRole('button',{name:'Use suggested roles',exact:true}).click();
  const roles=page.locator('section').filter({has:page.getByRole('heading',{name:'Motchi coordinator & roles',exact:true})});
  await page.getByLabel('Coordinator model',{exact:true}).fill('gpt-6.1-sol');
  await page.evaluate(()=>{window.failRoleSave=true});
  await page.getByRole('button',{name:'Save coordinator & roles',exact:true}).click();
  await page.getByText('Error: Connection changed. Review your assignment.',{exact:true}).waitFor();
  assert.equal(await page.getByLabel('Coordinator model',{exact:true}).inputValue(),'gpt-6.1-sol');
  await page.evaluate(()=>{window.failRoleSave=false});
  await page.getByRole('button',{name:'Save coordinator & roles',exact:true}).click();
  await page.getByText('Coordinator and roles saved.',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.routing.roles.coding),'copilot');
  assert.equal(await page.evaluate(()=>window.routing.roles.review),'codex');
  await page.setViewportSize({width:1100,height:1450});
  await roles.scrollIntoViewIfNeeded();
  await roles.screenshot({path:path.join(output,'team.png')});
  await page.screenshot({path:path.join(output,'motchi-hub.png')});
  await page.setViewportSize({width:1100,height:950});
  await page.locator('nav[aria-label="Settings"] button').filter({hasText:/^Motchi$/}).click();
  await workspaceMenu.click();
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  await page.getByLabel('Task for Motchi',{exact:true}).fill('Build the portfolio landing page');
  await page.getByLabel('Task purpose',{exact:true}).selectOption('coding');
  await page.locator('.motchi-task-composer').screenshot({path:path.join(output,'task.png')});
  await page.evaluate(()=>{window.wb.messages=[{id:'done',source:'copilot',message:'Build the portfolio landing page is finished',at:new Date().toISOString()},{id:'watch',source:'copilot',message:'Motchi is monitoring Build the portfolio landing page',at:new Date().toISOString()},{id:'sent',source:'codex',message:'Build the portfolio landing page sent to copilot for coding',at:new Date().toISOString()}]});
  await page.getByText('Build the portfolio landing page is finished',{exact:false}).waitFor();
  await page.getByRole('heading',{name:'Agent updates',exact:true}).scrollIntoViewIfNeeded();
  await page.locator('.motchi-updates').screenshot({path:path.join(output,'updates.png')});
  assert.deepEqual(errors,[]);
  console.log('Hub UI: coordinator model, suggested roles, failed-save draft preservation, unified Agents and task presentation pass');
 }finally{await browser.close();server.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
