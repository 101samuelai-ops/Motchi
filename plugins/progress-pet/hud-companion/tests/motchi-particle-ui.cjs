/* Actual source pages with isolated owners. No live audio, message or approval. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const path=require('path'),fs=require('fs'),os=require('os'),assert=require('assert/strict');
(async()=>{
 const repo=path.resolve(__dirname,'../..'),source=path.join(repo,'skills/completion-pet/scripts');
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-particle-ui-'));
 for(const file of ['dialog.html','motchi-ui.css','agent-hud-theme.css','agent-hud-settings.css','characters.js','microphone-control.js','hud-surface.js','planning-ui.js'])fs.copyFileSync(path.join(source,file),path.join(temp,file));
 for(const file of ['hud.js','hud.css','hud-agents.js','hud-agent-artwork.js'])fs.copyFileSync(path.join(repo,'hud-companion',file),path.join(temp,file));
 fs.copyFileSync(path.join(repo,'hud-companion/motion/motchi-pet.js'),path.join(temp,'motchi-pet.js'));
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{for(const variant of [{hud:false,theme:'light',width:560,height:700},{hud:true,theme:'dark',width:480,height:650},{hud:true,theme:'light',width:380,height:420}]){
  const page=await browser.newPage({viewport:{width:variant.width,height:variant.height},colorScheme:variant.theme}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(({hud,theme})=>{window.MOTCHI_HUD=hud;window.MOTCHI_HOST_PET=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};localStorage.setItem('motchi-native-appearance',JSON.stringify({theme,motion:'system',character:'husky'}));},variant);
  await page.goto('file://'+path.join(temp,'dialog.html'));
  const item={id:'alpha',title:'Alpha project',cwd:'/fixture/alpha',status:'idle',agentName:'Codex',agentSource:'codex',questions:[],approvals:[],progress:{},checklist:{tasks:[]}};
  await page.evaluate(({item,hud})=>{
   receive({type:'snapshot',items:[item],selection:item.id});
   if(hud)setHudState(true);else document.body.classList.remove('intro');
   workDrafts.set(item.id,{selection:item.id,text:'Preserve this unsent instruction',mode:'startTask',operationId:'saved-draft',status:'draft'});
   conversations.set('motchi:general',[{role:'user',text:'帮我看看正在进行的项目。'},{role:'mochi',text:'可以。你想了解所有项目的进度，还是查看某个项目？'}]);render();
  },{item,hud:variant.hud});
  await page.waitForTimeout(150);
  const canvas=page.locator('#particleSphere');assert(await canvas.isVisible(),'Sphere is visible even when the Hub owns the dock pet');
  assert.equal(await page.locator('body').getAttribute('data-chat-scope'),'open');
  await page.evaluate(()=>{sent.length=0;receive({type:'desktopVoice',state:{enabled:false,running:false,stage:'idle'},events:[]})});
  assert.equal(await page.evaluate(()=>sent.filter(v=>v.conversationOpened).length),0,'Opening never undoes Pause');
  await page.evaluate(()=>{document.body.classList.add('tracking');receive({type:'desktopVoice',state:{enabled:true,running:true,stage:'idle'},events:[]})});
  assert.equal(await page.evaluate(()=>sent.filter(v=>v.conversationOpened).length),0,'A passive tracking notice never starts a conversation');
  await page.evaluate(()=>document.body.classList.remove('tracking'));
  await page.evaluate(()=>{receive({type:'desktopVoice',state:{enabled:true,running:true,stage:'idle'},events:[]});receive({type:'desktopVoice',state:{enabled:true,running:true,stage:'idle'},events:[]})});
  assert.equal(await page.evaluate(()=>sent.filter(v=>v.conversationOpened).length),1,'Visible idle conversation starts listening once');
  await page.locator('#question').focus();
  assert(await page.evaluate(()=>sent.some(v=>v.typing===true)),'Clicking text composition pauses voice');
  await page.locator('#question').blur();
  assert(await page.evaluate(()=>sent.some(v=>v.typing===false)),'Leaving empty text resumes voice');
  assert.equal(await page.getByRole('button',{name:'Answer by voice',exact:true}).count(),0);

  for(const selector of ['#project','.conversation-routing','.chips','#currentProgress','#workDraft','#settingsOpen','#workbenchOpen'])assert.equal(await page.locator(selector+':visible').count(),0,'Secondary controls stay hidden: '+selector);
  assert.equal(await page.locator('.shell>.head button:visible').count(),2,'Only More and Close in the header');
  const align=await page.evaluate(()=>({user:getComputedStyle(document.querySelector('#messages .msg.user')).alignSelf,mochi:getComputedStyle(document.querySelector('#messages .msg.mochi')).alignSelf,pointer:getComputedStyle(document.querySelector('.stage'),'::before').display}));
  const geometry=await page.evaluate(()=>{
   const host=document.querySelector('#messages').getBoundingClientRect(),user=document.querySelector('#messages .msg.user'),mochi=document.querySelector('#messages .msg.mochi');
   const u=user.getBoundingClientRect(),m=mochi.getBoundingClientRect();
   return {rightGap:host.right-u.right,leftGap:m.left-host.left,userInset:u.left-host.left,answerInset:host.right-m.right,text:getComputedStyle(user.querySelector('.answer-text')).textAlign};
  });
  assert(geometry.rightGap<2&&geometry.leftGap<2,'Speakers are anchored to opposite edges');
  assert(geometry.userInset>20&&geometry.answerInset>20,'Both speakers retain an obvious opposite-side gutter');
  assert.equal(geometry.text,'right','User wording itself is right aligned');
  assert.equal(await canvas.getAttribute('aria-label'),'Motchi friendly puppy with sound reactive particles');
  assert.equal(align.user,'flex-end');assert.equal(align.mochi,'flex-start');assert.equal(align.pointer,'none');
  const ink=()=>page.evaluate(()=>{const c=document.getElementById('particleSphere');return c.getContext('2d').getImageData(0,0,c.width,c.height).data.reduce((sum,v)=>sum+v,0)});
  const idleInk=await ink();assert(idleInk>0);
  await page.evaluate(()=>receive({type:'desktopVoice',state:{enabled:true,stage:'listening',rms:1700},events:[{turnId:'voice-fixture',partial:true,transcript:'我想了解 Motchi 的进度',text:'Listening'}]}));
  await page.waitForTimeout(150);assert.equal(await canvas.getAttribute('data-state'),'listening');assert(await ink()>idleInk,'Real meter event changes the sphere drawing');
  assert(await page.locator('#voiceCaption').isVisible());assert.equal(await page.locator('#voiceCaption').evaluate(e=>getComputedStyle(e).alignSelf),'flex-end');
  assert((await page.locator('#voiceCaption').innerText()).includes('Motchi'));
  assert.equal(await page.locator('#voiceCaption').evaluate(e=>getComputedStyle(e).textAlign),'right');
  await page.evaluate(()=>{conversations.get('motchi:general').push({role:'user',text:'请帮我整理这个项目的进度，并列出接下来需要我确认的事项。 '.repeat(4)});redrawMessages()});
  const wrapped=await page.locator('#messages .msg.user').last().boundingBox(),host=await page.locator('#messages').boundingBox();
  assert(wrapped.height>60&&Math.abs(wrapped.x+wrapped.width-host.x-host.width)<2,'Wrapped messages stay on the right');
  await page.evaluate(()=>{conversations.get('motchi:general').pop();redrawMessages()});
  const context=page.getByRole('button',{name:'Projects and records',exact:true});
  await context.click();assert(await page.locator('#project').isVisible());assert(await page.locator('#workDraft').isVisible());
  assert.equal(await page.getByRole('textbox',{name:'Edit work instruction',exact:true}).inputValue(),'Preserve this unsent instruction');
  assert(await context.evaluate(e=>{e.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}));return e.getAnimations().some(a=>a.id==='motchi-press')}),'Pointer feedback');
  assert(await context.evaluate(e=>{e.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));return e.getAnimations().some(a=>a.id==='motchi-press')}),'Keyboard feedback');
  if(variant.hud)await page.getByRole('button',{name:'Close projects and records',exact:true}).click();else await context.click();
  assert.equal(await page.locator('#workDraft:visible').count(),0);assert.equal(await page.evaluate(()=>workDrafts.get('alpha').text),'Preserve this unsent instruction');
  await page.evaluate(()=>{visualSettings.character='cat';applyVisualSettings(false)});assert(await canvas.isVisible(),'Character setting cannot replace conversation sphere');
  await page.emulateMedia({reducedMotion:'reduce'});await page.waitForTimeout(100);
  const still=await canvas.evaluate(e=>e.toDataURL());await page.waitForTimeout(100);assert.equal(await canvas.evaluate(e=>e.toDataURL()),still,'Reduced motion stops idle rotation');
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.evaluate(()=>{receive({type:'desktopVoice',state:{enabled:false,stage:'idle'},events:[]});render()});
  if(process.env.MOTCHI_TEST_OUTPUT){fs.mkdirSync(process.env.MOTCHI_TEST_OUTPUT,{recursive:true});await page.screenshot({path:path.join(process.env.MOTCHI_TEST_OUTPUT,`particle-${variant.hud?'hub':'native'}-${variant.theme}-${variant.width}.png`)});}
  if(variant.hud){await page.evaluate(()=>setHudState(false));await page.waitForTimeout(100);assert.equal(await page.evaluate(()=>particleFrame),0,'Hidden conversation stops drawing');}
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),variant.width);
  assert(!await page.evaluate(()=>sent.some(s=>['replyQuestion','decideApproval','startTask','sendTurn','sendAgentMessage'].includes(s.action))));
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS: native and Hub surfaces, sound-driven sphere, live right caption, left reply, general scope, preserved hidden draft, two header buttons, keyboard/pointer feedback, reduced motion, hidden suspension and narrow layout');
 }finally{await browser.close();fs.rmSync(temp,{recursive:true,force:true})}
})().catch(error=>{console.error(error);process.exitCode=1});
