const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs'),http=require('http');
(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS,output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
 const errors=[];
 try{
  const page=await browser.newPage({viewport:{width:480,height:700}});page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}}});
  await page.goto('file://'+path.resolve(assets,'dialog.html'));await page.waitForSelector('.hud-island');
  const item={id:'test',threadId:'test',title:'Motchi interface',cwd:'/fixture/project',status:'idle',agentName:'Codex',agentSource:'codex',hudMessageTarget:true,approvals:[],questions:[],progress:{},checklist:{tasks:[]}};
  await page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id,uiPreferences:{appearance:'dark',animations:true}});setHudState(true);receive({type:'desktopVoice',state:{enabled:false,stage:'idle'},events:[]});},item);
  assert.equal(await page.locator('body').getAttribute('data-theme'),'dark');
  await page.getByRole('button',{name:'Enable microphone',exact:true}).click();
  assert.equal(await page.locator('#desktopMic').textContent(),'Starting…');assert(await page.locator('#desktopMic').isDisabled());
  const request=await page.evaluate(()=>sent.filter(s=>s.requestId?.startsWith("microphone-")).at(-1));assert(request.requestId.startsWith('microphone-'));
  await page.evaluate(()=>receive({type:'desktopVoice',state:{enabled:false,stage:'idle'},events:[]}));
  assert(await page.locator('#desktopMic').isDisabled()); // Stale snapshots cannot settle a command.
  await page.evaluate(r=>receive({type:'desktopVoice',requestId:r.requestId,state:{enabled:true,starting:true},events:[]}),request);
  assert.equal(await page.locator('#desktopMicState').textContent(),'Starting microphone…');
  assert(!(await page.locator('#desktopMic').isDisabled())); // Can pause while waiting for PCM.
  await page.getByRole('button',{name:'Pause microphone',exact:true}).click();
  const pause=await page.evaluate(()=>sent.filter(s=>s.requestId?.startsWith("microphone-")).at(-1));assert.equal(pause.enabled,false);
  await page.evaluate(r=>receive({type:'desktopVoice',requestId:r.requestId,state:{enabled:false},events:[]}),pause);
  assert.equal(await page.locator('#desktopMicState').textContent(),'Microphone paused');
  await page.evaluate(()=>{openSettings('voice');receive({type:'answer',action:'settings',settings:{appearance:{character:'husky'},keepConversationOpen:true},voiceState:{enabled:false}})});
  assert(!(await page.getByRole('switch',{name:'Microphone',exact:true}).isChecked()));
  assert.equal(await page.locator('.settings-card').count()>0,true);
  await page.getByRole('switch',{name:'Microphone',exact:true}).click();
  const attempt=await page.evaluate(()=>sent.filter(s=>s.requestId?.startsWith("microphone-")).at(-1));
  await page.evaluate(r=>receive({type:'desktopVoice',requestId:r.requestId,state:{enabled:false},error:'Microphone permission is unavailable.',events:[]}),attempt);
  assert.equal(await page.locator('[data-microphone-status]').textContent(),'Microphone permission is unavailable.');
  assert(!(await page.getByRole('switch',{name:'Microphone',exact:true}).isDisabled()));
  await page.screenshot({path:path.join(output,'voice-dark.png')});
  await page.evaluate(()=>{receive({type:'snapshot',items:[],uiPreferences:{appearance:'light',animations:true}});});
  assert.equal(await page.locator('body').getAttribute('data-theme'),'light');
  await page.screenshot({path:path.join(output,'voice-light.png')});
  await page.evaluate(i=>{closeSettings();receive({type:'snapshot',items:[i],selection:i.id});receive({type:'desktopVoice',state:{enabled:false},events:[]});conversations.set(i.id,[{role:'user',text:'What changed in Motchi?'},{role:'mochi',text:'Your questions and answers stay here. Settings now share the HUD’s appearance, and the microphone shows when it is starting or paused.'}]);redrawMessages();renderPetSpeech();},item);
  await page.screenshot({path:path.join(output,'conversation-light.png')});
  await page.evaluate(()=>{
    const thread='general',question='Ask Hermes what is unread';
    const handoff={agent:'Hermes',messageId:'fixture-plane'};
    const view=(answer,status)=>({thread,turns:[{id:'fixture-turn',question,answer,status:'done',result:{deliveryStatus:status,chatHandoff:handoff}}]});
    discussionScope='open';
    applyChatView(view('Waiting for Hermes…','waiting'));redrawMessages();
    window.completeFixtureHandoff=()=>{applyChatView(view('Hermes reported:\n\nTwo fixture messages are unread.','replied'));redrawMessages();};
  });
  await page.getByText('Waiting for Hermes…',{exact:true}).waitFor();
  await page.evaluate(()=>window.completeFixtureHandoff());
  await page.getByText(/Hermes reported:.*Two fixture messages are unread\./s).waitFor();
  assert.equal(await page.getByText('Waiting for Hermes…',{exact:true}).count(),0);
  assert.equal(await page.getByText('Delivery: replied',{exact:true}).count(),0);
  assert.deepEqual(errors,[]);
  // Embedded settings use one outer sidebar/scroll area and follow parent appearance.
  const embedded=process.env.MOTCHI_EMBED_ASSETS;
  const server=http.createServer((req,res)=>{const name=new URL(req.url,'http://localhost').pathname.slice(1)||'settings.html';if(name.includes('..')){res.writeHead(400).end();return;}const p=path.join(embedded,name);if(!fs.existsSync(p)){res.writeHead(404).end();return;}res.setHeader('Content-Type',name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':'text/html');res.end(fs.readFileSync(p));});
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{
   const embed=await browser.newPage({viewport:{width:600,height:900}});embed.on('pageerror',e=>errors.push(e.message));
   await embed.goto(`http://127.0.0.1:${server.address().port}/settings.html?section=voice`);
   await embed.evaluate(()=>{receive({type:'answer',action:'settings',settings:{appearance:{character:'husky'},keepConversationOpen:true},voiceState:{enabled:false}});dispatchEvent(new MessageEvent('message',{source:parent,origin:location.origin,data:{channel:'motchi-settings-theme',theme:'light'}}));});
   assert.equal(await embed.locator('body').getAttribute('data-theme'),'light');assert.equal(await embed.locator('html').getAttribute('data-theme'),'light');
   assert(!(await embed.locator('#settingsNav').isVisible()));assert(!(await embed.locator('#settingsPane>h2').isVisible()));
   assert.equal(await embed.getByLabel('Keep the conversation open',{exact:true}).isChecked(),true);
   assert.equal(await embed.evaluate(()=>document.getElementById('settingsPane').clientWidth<=innerWidth),true);
   await embed.screenshot({path:path.join(output,'embedded-voice-light.png'),fullPage:true});
   await embed.evaluate(()=>localStorage.setItem('motchi-role-drafts',JSON.stringify({codex:{name:'Lead developer',tasks:['coding']}})));
   await embed.goto(`http://127.0.0.1:${server.address().port}/settings.html?section=roles`);
   await embed.getByRole('button',{name:'Open Agents & roles',exact:true}).waitFor();
   assert.equal(await embed.getByLabel('Role name',{exact:true}).count(),0);
   assert.equal(await embed.evaluate(()=>JSON.parse(localStorage.getItem('motchi-role-drafts')).codex.name),'Lead developer');
   await embed.screenshot({path:path.join(output,'embedded-agents-link.png'),fullPage:true});
  }finally{server.close()}
  assert.deepEqual(errors,[]);console.log('PASS: acknowledged toggles, startup cancellation, errors, shared themes/cards, flat settings pages and legacy role draft preservation and unified Agents redirect');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
