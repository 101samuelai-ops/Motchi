/* Actual built settings with synthetic accounts and mocked native transports. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert');
(async()=>{
 const dist=path.resolve(process.env.MOTCHI_UPSTREAM_DIST),fixture=JSON.parse(fs.readFileSync(process.env.MOTCHI_UPSTREAM_FIXTURE));
 assert.equal(fixture.mode,'demo');
 const output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 for(const key of ['accounts','quotas','sessions','approvals','billing','timeline'])fixture[key]=[];
 fixture.providers=Object.entries({
  copilot:'GitHub Copilot',codex:'Codex',cursor:'Cursor',qwen:'Qwen Code',claude:'Claude Code',
  hermes:'Hermes',antigravity:'Antigravity',opencode:'OpenCode',
 }).map(([id,name])=>({id,name,detected:true,enabled:true,notice:null,sessions:0,dataStatus:'supported',accountStatus:{status:'unavailable',notice:null}}));
 fixture.providers[0].enabled=false;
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
  page.on('console',message=>{if(/same key|unique.*key/i.test(message.text()))errors.push(message.text())});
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
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  await page.getByLabel('Workspace menu',{exact:true}).waitFor();
  await page.evaluate(()=>{
   window.isTauri=true;window.nativeCalls=[];window.loginFailure=false;
   let downloaded=false;
   const skill={
    name:'repo-review',repository:'owner/library',path:'skills/repo-review/SKILL.md',
    url:'https://github.com/owner/library/blob/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/skills/repo-review/SKILL.md',
    downloadUrl:'https://raw.githubusercontent.com/owner/library/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/skills/repo-review/SKILL.md',
   };
   Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
    writeText:async text=>{window.copiedSkillPath=text;},
   }});
   let routing={coordinator:'codex',model:'',setupComplete:true,roles:{},roleProfiles:{},
    notifyMonitoring:true,notifyTaskDone:true,connectedAgents:['codex']};
   const callbacks=new Map(),listeners=new Map();let sequence=1;
   window.__TAURI_INTERNALS__={metadata:{currentWindow:{label:'main'},currentWebview:{label:'main'}},transformCallback:fn=>{const id=sequence++;callbacks.set(id,fn);return id},unregisterCallback:id=>callbacks.delete(id),invoke:async(command,args)=>{
    nativeCalls.push({command,args});
    if(command==='plugin:event|listen'){const id=sequence++;listeners.set(id,args);return id;}
    if(command==='plugin:event|unlisten'){listeners.delete(args.eventId);return null;}
    if(command==='cached_snapshot')return {snapshot:await window.fixtureNative({method:'snapshot',params:{}}),error:null};
    if(command==='startup_mode')return {demo:false};
    if(command!=='native_request')return null;
    if(args.method==='antigravity_cli_status')return {installable:true,defaultSettings:'/fixture/agy/settings.json'};
    if(args.method!=='extension'){const result=await window.fixtureNative(args);for(const [id,l] of listeners)if(l.event==='hud:snapshot-json')callbacks.get(l.handler)?.({id,event:l.event,payload:JSON.stringify(result)});return result;}
    const method=args.params.method,params=args.params.params;
    if(method==='motchi.account.status')return {available:params.client!=='cursor'&&(params.client!=='antigravity-cli'||window.antigravityInstalled===true),signedIn:params.client==='antigravity-cli'&&params.checkAccount?!!window.antigravitySignedIn:null,canLaunch:true,kind:'terminal',desktopAccountDetected:params.client==='claude',signOutLabel:params.client==='copilot'?'Sign out…':'Sign out in Claude',instruction:'Finish official sign-in, then check the account.',notice:params.client==='cursor'?'Install the official client using its setup guide.':null,incoming:{results:1,lastReplyAt:Date.now()/1000}};
    if(method==='motchi.account.open'){
     if(window.loginFailure)throw Error('The official sign-in client is not installed.');
     if(params.client==='antigravity-cli')window.antigravitySignedIn=!params.signOut;
     return {opened:true,instruction:'Complete the account action in the official client.'};
    }
    if(method==='motchi.settings'){
     if(params.operation==='logout')window.codexSignedIn=false;
     return {status:window.codexSignedIn?'connected':'notConnected',mode:'configured',home:'/fixture/codex',windows:[]};
    }
    if(method==='motchi.workbench'){
      if(params.action==='snapshot')return {routing};
      if(params.action==='search_github_skills'){
        if(params.arguments.query==='offline')throw Error('GitHub search is unavailable.');
        return {partial:false,items:params.arguments.query==='review'?[skill]:[]};
      }
      if(params.action==='download_github_skill'&&params.arguments.url===skill.url){downloaded=true;return skill;}
      if(params.action==='list_downloaded_skills')return downloaded?[skill]:[];
      if(params.action==='preview_downloaded_skill'&&downloaded&&params.arguments.url===skill.url)return {body:'# Review fixture',truncated:false};
      if(params.action==='kimi_desktop_setup')return {installed:true,command:'/Applications/Motchi Hub.app/Contents/Resources/motchi-workbench/motchi-workbench',
        projects:[{id:'project-a',name:'Project A',path:'/fixture/Project A'},{id:'project-b',name:'Project B',path:'/fixture/Project B'}],
        mailboxes:[{id:'other-session',project:'project-b',conversation:'Kimi task B'}]};
      if(params.action==='generate_role_prompt')return {prompt:'Review the supplied changes.'};
      if(params.action==='configure_routing'){
        routing={...routing,roles:{...routing.roles,...params.arguments.roles},
          roleProfiles:{...routing.roleProfiles,...params.arguments.roleProfiles}};
        return routing;
      }
    }
    return {opened:true};
   }};
  });
  await page.getByRole('complementary',{name:'Motchi navigation'}).getByRole('button',{name:'Skills',exact:true}).click();
  await page.getByRole('button',{name:'GitHub',exact:true}).click();
  const githubSearch=page.getByRole('searchbox',{name:'Search GitHub skills',exact:true});
  for(const query of ['review','missing','offline']){
   await githubSearch.fill(query);
   await githubSearch.press('Enter');
   if(query==='review'){
    const skill=page.getByRole('link',{name:/repo-review/});
    await skill.waitFor();
    assert.match(await skill.getAttribute('href'),/^https:\/\/github\.com\/owner\/library\/blob\/[a-f0-9]{40}\/skills\/repo-review\/SKILL\.md$/);
    await page.getByRole('button',{name:'Copy download path',exact:true}).click();
    await page.getByRole('button',{name:'Copied',exact:true}).waitFor();
    assert.match(await page.evaluate(()=>window.copiedSkillPath),/^https:\/\/raw\.githubusercontent\.com\/owner\/library\/[a-f0-9]{40}\/skills\/repo-review\/SKILL\.md$/);
    await page.getByRole('button',{name:'Download to library',exact:true}).click();
    await page.getByRole('button',{name:'Downloaded',exact:true,disabled:true}).waitFor();
   }else if(query==='missing'){
    await page.getByText('No matching skills.',{exact:true}).waitFor();
   }else{
    await page.getByRole('alert').filter({hasText:'GitHub search is unavailable.'}).waitFor();
   }
  }
  await page.locator('.github-skill-tabs').getByRole('button',{name:'Downloaded',exact:true}).click();
  await page.getByRole('button',{name:/repo-review/}).click();
  await page.getByText('# Review fixture',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Back to Library',exact:true}).click();
  await page.getByRole('button',{name:'Bundled',exact:true}).click();
  await page.getByRole('searchbox',{name:'Search skills and packages'}).waitFor();
  await page.getByRole('button',{name:'Return to Chat',exact:true}).click();
  await page.getByLabel('Workspace menu',{exact:true}).click();
  await page.getByRole('button',{name:'Agents & roles',exact:true}).click();
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  const agentList = page.getByRole('navigation', { name: 'Agents', exact: true });
  const freeLabels = {
    'GitHub Copilot': 'Free · MCP route',
    'Codex': 'Free · native route',
    'Claude Code': 'Desktop Free tested',
    'Cursor': 'Free · MCP unverified',
    'Qwen Code': 'Paid Qwen sign-in',
    'Hermes': 'MCP · local model option',
    'Antigravity': 'Free · CLI MCP option',
    'OpenCode': 'MCP · free models vary',
    'Gemini agy': 'Free · MCP route',
    'Kimi Desktop': 'MCP · Free unverified',
  };
  for (const [name, label] of Object.entries(freeLabels)) {
    const row = agentList.getByRole('button', { name, exact: true });
    assert.equal(await row.locator('.agents-list-free-link').innerText(), label);
  }
  await page.waitForFunction(()=>nativeCalls.some(c=>c.args?.params?.method==='motchi.account.status'));
  assert.equal(await page.evaluate(()=>nativeCalls.filter(c=>c.args?.params?.method==='motchi.account.open').length),0);
  assert.equal(calls.filter(c=>c.method==='set_setting').length,0);
  await page.getByText('Monitoring off',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Assign agent roles',exact:true}).count(),0);
  assert(await page.getByRole('button',{name:'Link account and refresh',exact:true}).isEnabled());
  connect=true;
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByText('Account linked',{exact:true}).waitFor();
  await page.getByRole('heading',{name:'Motchi coordinator & roles',exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Assign agent roles',exact:true}).count(),0);
  assert.equal(calls.filter(c=>c.method==='set_setting'&&c.params.key==='readCopilotQuota'&&c.params.value===true).length,1);
  assert.equal(await page.evaluate(()=>nativeCalls.filter(c=>c.args?.params?.method==='motchi.account.open'&&c.args.params.params.client==='copilot').length),1);
  await page.getByText('Fixture free account',{exact:true}).first().waitFor();
  await page.getByText(/150 of 200 credits remaining/).first().waitFor();
  assert.equal(await page.getByRole('button',{name:'Sign in',exact:true}).count(),0);
  assert(await page.getByRole('button',{name:'Sign out…',exact:true}).isEnabled());
  assert(await page.getByRole('button',{name:'Refresh account',exact:true}).isEnabled());
  await page.getByRole('button',{name:'Sign out…',exact:true}).click();
  assert.equal(await page.evaluate(()=>nativeCalls.filter(c=>c.args?.params?.params?.signOut===true).length),1);
  await page.getByText('Account linked',{exact:true}).waitFor();
  await page.getByText('Watching 1 recent chat',{exact:true}).waitFor();
  assert(await page.getByText(/native clarification questions do not yet/).count());
  await page.screenshot({path:path.join(output,'linked-free-account.png'),fullPage:true});
  await page.getByRole('button',{name:'Stop checking',exact:true}).click();connect=false;
  fixture.providers[0].accountStatus.failure='signedOut';
  fixture.quotas[0].status='stale';
  await page.getByRole('button',{name:'Refresh limits',exact:true}).click();
  await page.getByText('Sign in again',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Assign agent roles',exact:true}).count(),0);
  assert(await page.getByRole('button',{name:'Sign in',exact:true}).isEnabled());
  await page.getByText(/Last reported · 150 of 200 credits remaining/).waitFor();
  await page.evaluate(()=>{loginFailure=true});
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.getByText(/The official sign-in client is not installed/).waitFor();
  await page.getByRole('button',{name:/Cursor/}).first().click();
  await page.getByText(/Install the official client using its setup guide/).waitFor();
  assert(await page.getByRole('button',{name:'Sign in',exact:true}).isDisabled());
  await page.getByRole('button',{name:/Qwen Code/}).first().click();
  await page.getByText(/Current account access requires Plus or Pro/).waitFor();
  await page.getByText('Remaining unavailable',{exact:true}).waitFor();
  await page.getByRole('button',{name:/Claude Code/}).first().click();
  await page.getByText('Desktop account detected',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Sign in',exact:true}).count(),0);
  assert(await page.getByRole('button',{name:'Sign out in Claude',exact:true}).isEnabled());
  assert.equal(await page.getByRole('button',{name:'Assign agent roles',exact:true}).count(),0);
  fixture.providers.find(p=>p.id==='claude').accountStatus={status:'ready',notice:'Claude account connected, but remaining allowance is unavailable.'};
  fixture.accounts.push({id:'claude-a',provider:'claude',label:'Fixture Claude account',plan:null,current:true,stale:false,checkedAt:new Date().toISOString()});
  await page.getByRole('button',{name:/Claude Code/}).first().click();
  await page.getByRole('button',{name:'Refresh limits',exact:true}).click();
  await page.getByText('Account linked',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Sign in',exact:true}).count(),0);
  assert(await page.getByRole('button',{name:'Sign out in Claude',exact:true}).isEnabled());
  await page.getByText('Remaining unavailable',{exact:true}).waitFor();
  await page.getByText('Published Claude Free policy',{exact:true}).waitFor();
  await page.getByText(/message allowance varies with demand/).waitFor();
  fixture.accounts.find(a=>a.id==='claude-a').checkedAt=new Date(Date.now()-3600000).toISOString();
  await page.getByRole('button',{name:'Refresh limits',exact:true}).click();
  await page.getByText('Desktop account detected',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Sign in',exact:true}).count(),0);
  await page.getByRole('button',{name:/Hermes/}).first().click();
  await page.getByText('Existing desktop setup',{exact:true}).waitFor();
  assert(await page.getByRole('button',{name:'Selected',exact:true}).isDisabled());
  await page.getByRole('button',{name:'Use account monitoring',exact:true}).click();
  await page.getByRole('button',{name:'Use desktop setup',exact:true}).click();
  const patches=await page.evaluate(()=>nativeCalls.filter(c=>c.args?.params?.method==='motchi.settings'&&c.args.params.params.patch).map(c=>c.args.params.params.patch));
  assert.deepEqual(patches,[{hermesConnection:'account'},{hermesConnection:'desktop'}]);
  await page.screenshot({path:path.join(output,'hermes-desktop-connection.png'),fullPage:true});
  await page.evaluate(()=>{window.codexSignedIn=true});
  await page.getByRole('button',{name:/Codex/}).first().click();
  await page.getByText('Sign in with ChatGPT',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await page.waitForFunction(()=>nativeCalls.some(c=>c.args?.params?.params?.operation==='logout'));
  await page.evaluate(()=>{loginFailure=false});
  assert.equal(await page.getByRole('button',{name:'Gemini',exact:true}).count(),0);
  const gemini = page.getByRole('button',{name:'Gemini agy',exact:true});
  await gemini.click();
  await page.getByRole('heading',{name:'Gemini agy',exact:true}).waitFor();
  const geminiEnabled = page.getByRole('switch',{name:'Enabled',exact:true});
  assert(await geminiEnabled.isChecked());
  await geminiEnabled.click();
  await gemini.getByText('Off',{exact:true}).waitFor();
  assert.equal(await geminiEnabled.isChecked(), false);
  assert.equal(fixture.settings.geminiAgyEnabled, false);
  await geminiEnabled.click();
  await gemini.getByText('Off',{exact:true}).waitFor({state:'detached'});
  assert(await geminiEnabled.isChecked());
  assert.equal(fixture.settings.geminiAgyEnabled, true);
  assert(await gemini.locator('img').evaluate(img=>img.decode().then(()=>img.naturalWidth>0)));
  await page.getByText('Gemini agy quota connection',{exact:true}).waitFor();
  await page.getByText('Gemini agy · assigned work',{exact:true}).waitFor();
  await page.getByText('Connect this agent before assigning new work. Existing assignments are kept.').waitFor();
  const googleRequests=()=>page.evaluate(()=>nativeCalls.filter(c=>c.args?.params?.method==='motchi.account.open').map(c=>c.args.params.params).filter(p=>['gemini-cli','antigravity-cli'].includes(p.client??p.documentation)));
  assert.deepEqual(await googleRequests(),[]);
  await page.getByText('Client not detected',{exact:true}).waitFor();
  assert(await page.getByRole('button',{name:'Sign in',exact:true}).isDisabled());
  await page.screenshot({path:path.join(output,'antigravity-cli-setup.png'),fullPage:true});
  await page.getByRole('button',{name:'Setup guide',exact:true}).click();
  await page.evaluate(()=>{window.antigravityInstalled=true;window.dispatchEvent(new Event('focus'))});
  await page.getByText('Client detected',{exact:true}).waitFor();
  fixture.quotas.push(
    {id:'agy',vendor:'antigravity',source:'antigravity_cli',name:'Gemini weekly',usedPercent:27,observedAt:new Date().toISOString(),resetAt:new Date(Date.now()+3600000).toISOString(),status:'normal'},
    {id:'ide',vendor:'antigravity',name:'IDE weekly',usedPercent:100,status:'critical'},
  );
  await page.getByRole('button',{name:'Refresh limits',exact:true}).click();
  await page.getByText('73% remaining',{exact:true}).waitFor();
  assert.equal(await page.getByText('IDE weekly',{exact:true}).count(),0);
  await page.getByRole('button',{name:'Add role',exact:true}).click();
  await page.getByLabel('Role name',{exact:true}).fill('Release reviewer');
  await page.getByLabel('Purpose',{exact:true}).fill('Review releases');
  await page.getByLabel('What it will do',{exact:true}).fill('Check the supplied changes');
  await page.getByRole('button',{name:'Generate prompt',exact:true}).click();
  await page.getByRole('button',{name:'Save new role',exact:true}).click();
  await page.getByText('Release reviewer added.',{exact:true}).waitFor();
  const savedRole=await page.evaluate(()=>nativeCalls
    .filter(c=>c.args?.params?.params?.action==='configure_routing')
    .flatMap(c=>Object.values(c.args.params.params.arguments.roleProfiles??{})));
  assert.equal(savedRole.at(-1)?.purpose,'Review releases');
  await page.getByRole('button',{name:'Sign in',exact:true}).click();
  await page.waitForFunction(()=>nativeCalls.some(c=>c.args?.params?.method==='motchi.account.open'&&c.args.params.params.client==='antigravity-cli'));
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.getByText('Signed in',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Sign in',exact:true}).count(),0);
  await page.getByRole('button',{name:'Sign out',exact:true}).click();
  await page.waitForFunction(()=>nativeCalls.some(c=>c.args?.params?.params?.client==='antigravity-cli'&&c.args.params.params.signOut===true));
  await page.evaluate(()=>window.dispatchEvent(new Event('focus')));
  await page.getByRole('button',{name:'Sign in',exact:true}).waitFor();
  assert.deepEqual(await googleRequests(),[
   {documentation:'antigravity-cli'},{client:'antigravity-cli'},{client:'antigravity-cli',signOut:true},
  ]);
  assert.equal(calls.filter(c=>['answer_request','set_credentials','open_session'].includes(c.method)).length,0);
  await page.getByRole('button',{name:'Kimi Desktop',exact:true}).click();
  await page.getByRole('heading',{name:'Kimi Desktop',exact:true}).waitFor();
  await page.getByText('Client detected',{exact:true}).waitFor();
  const projectSelect=page.getByRole('combobox',{name:'Paper Plane project'});
  const configuration=page.getByRole('textbox',{name:'Local MCP configuration'});
  assert.equal(await configuration.count(),0);
  await projectSelect.selectOption('project-a');
  await page.getByText('Waiting for Kimi to open a mailbox',{exact:true}).waitFor();
  const mcp=JSON.parse(await configuration.inputValue()).mcpServers['motchi-paper-plane'];
  assert.deepEqual(mcp.args,['--mcp','--agent','kimi-desktop','--project','/fixture/Project A']);
  await projectSelect.selectOption('project-b');
  await page.getByText('Kimi task B',{exact:true}).waitFor();
  await page.screenshot({path:path.join(output,'kimi-desktop-setup.png'),fullPage:true});
  assert.equal(calls.filter(c=>c.method==='set_setting'&&!['readCopilotQuota','geminiAgyEnabled'].includes(c.params.key)).length,0);
  await page.getByRole('button',{name:'Updates',exact:true}).click();
  await page.getByText('HUD + companion',{exact:true}).waitFor();
  assert(await page.getByRole('button',{name:'Not configured',exact:true}).isDisabled());
  await page.screenshot({path:path.join(output,'paired-updates.png'),fullPage:true});
  assert.deepEqual(errors,[]);
  console.log('PASS: official account routes, Gemini and Antigravity CLI selection, client detection, account refresh, quota and incoming activity');
 }finally{await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exit(1)});
