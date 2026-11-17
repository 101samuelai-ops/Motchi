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
   window.wb={queue:[],enquiries:[],questions:[],nativeQuestions:[],projects:[{id:'sample',name:'Design portfolio',progress:{scope:'request',completed:3,total:5,percent:60},remaining:[{id:'review',title:'Review the finished page',status:'in_progress'}]}],targets:{sessions:[]},mailboxes:[],planes:[],roles:{},provider:{codex:true},messages:[],notices:[],replies:{}};

   const callbacks=new Map(),listeners=new Map();let sequence=1;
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
      if(params.action==='configure_routing'){if(window.failRoleSave)throw Error('Connection changed. Review your assignment.');window.routing={...window.routing,...params.arguments};return window.routing;}
    }
    if(method==='motchi.account.status')return {available:params.client!=='cursor',kind:'terminal',desktopAccountDetected:params.client==='claude',signOutLabel:params.client==='copilot'?'Sign out…':'Sign out in Claude',instruction:'Finish official sign-in, then check the account.',notice:params.client==='cursor'?'Install the official client using its setup guide.':null,incoming:{results:1,lastReplyAt:Date.now()/1000}};
    if(method==='motchi.account.open'){if(window.loginFailure)throw Error('The official sign-in client is not installed.');return {opened:true,instruction:'Complete sign-in in the official client.'};}
    if(method==='motchi.settings')return {status:'notConnected',mode:'configured',home:'/fixture/codex',windows:[]};
    return {opened:true};
   }};
  });
  await page.goto(`http://127.0.0.1:${server.address().port}`);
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
  await page.getByText('Assignments saved. Motchi will use these roles for new tasks.',{exact:true}).waitFor();
  assert.equal(await page.evaluate(()=>window.routing.roles.coding),'copilot');
  assert.equal(await page.evaluate(()=>window.routing.roles.review),'codex');
  await page.setViewportSize({width:1100,height:1450});
  await roles.scrollIntoViewIfNeeded();
  await roles.screenshot({path:path.join(output,'team.png')});
  await page.screenshot({path:path.join(output,'motchi-hub.png')});
  await page.setViewportSize({width:1100,height:950});
  await page.locator('nav[aria-label="Settings"] button').filter({hasText:/^Motchi$/}).click();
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
