/* Exercise the real native picker without microphone or task side effects. */
const {chromium}=require('playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:chromium.executablePath()});
 const page=await browser.newPage({viewport:{width:570,height:590}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
 await page.goto('file://'+path.resolve(__dirname,'../skills/completion-pet/scripts/dialog.html'));
 const item={id:'a',title:'Project Alpha',cwd:'/fixture/alpha',status:'active',questions:[],approvals:[{id:'approval-a',reason:'Permission awaiting user',canReply:false}],progress:{total:2,completed:1,percent:50,tasks:[]},checklist:{tasks:[]}};
 await page.evaluate(item=>{
  receive({type:'snapshot',items:[item],selection:'a'});presentMochi({reduceMotion:true});
  conversations.set('a',[{role:'user',text:'Keep this conversation'}]);drafts.set('a','Keep this draft');
  pending.set('pending-a',{selection:'a',text:'Question in flight'});
  offerWorkDraft({text:'Keep this unconfirmed work',selection:'a'});
 },item);
 const before=await page.evaluate(()=>JSON.stringify({selected,drafts:[...drafts],conversations:[...conversations],pending:[...pending],work:[...workDrafts],voice:desktopVoiceState,approval:items[0].approvals}));
 assert.equal(await page.locator('.dog').getAttribute('data-character'),'motchi');
 await page.evaluate(()=>openSettings('character'));
 const out=process.env.MOTCHI_UI_OUTPUT;if(out)fs.mkdirSync(out,{recursive:true});
 for(const [id,name] of [['motchi','Motchi'],['shiba','Shiba'],['husky','Husky'],['cat','Cat']]){
  await page.getByRole('button',{name,exact:true}).click();
  assert.equal(await page.locator('.dog').getAttribute('data-character'),id);
  assert.equal(await page.getByRole('button',{name,exact:true}).getAttribute('aria-pressed'),'true');
  for(const cls of ['pet-head','pet-eyes','pet-mouth','tail','pet-shadow'])assert.equal(await page.locator('.dog .'+cls).count(),1);
  await page.evaluate(()=>{presentMochi()});
  assert(await page.evaluate(()=>document.querySelector('.dog').getAnimations().length>0));
  await page.evaluate(()=>departMochi());assert(await page.evaluate(()=>document.querySelector('.dog').getAnimations().length>0));
  await page.evaluate(()=>{presentMochi({reduceMotion:true});celebrateCharacter()});assert(await page.evaluate(()=>document.querySelector('.dog svg').getAnimations().length>0));
  for(const state of ['idle','listening','thinking','speaking']){
   const animation=await page.evaluate(state=>{document.body.dataset.petState=state;return getComputedStyle(document.querySelector('.dog .pet-head')).animationName;},state);
   assert.notEqual(animation,'none');
  }
  await page.evaluate(()=>document.body.dataset.petState='idle');
  if(out)await page.screenshot({path:path.join(out,'character-'+id+'.png')});
 }
 await page.evaluate(()=>presentMochi({mode:'tracking',celebration:true,projectTitle:'Alpha',reduceMotion:true}));
 assert.equal(await page.locator('.dog').getAttribute('data-character'),'cat');
 assert((await page.locator('#trackingText').innerText()).includes('completed its recorded checklist'));
 assert.equal(await page.locator('.tracking-note b').innerText(),'DONE · MOTCHI');
 await page.evaluate(()=>presentMochi({reduceMotion:true}));
 const after=await page.evaluate(()=>JSON.stringify({selected,drafts:[...drafts],conversations:[...conversations],pending:[...pending],work:[...workDrafts],voice:desktopVoiceState,approval:items[0].approvals}));
 assert.equal(before,after,'Switching artwork preserves conversation, drafts, project, permissions and microphone');
 assert.equal(await page.evaluate(()=>sent.some(v=>['addWork','decideApproval','desktopVoice'].includes(v.action))),false);
 await page.getByLabel('Character motion',{exact:true}).selectOption('reduced');
 await page.evaluate(()=>{presentMochi();departMochi()});
 assert.equal(await page.evaluate(()=>document.querySelector('.dog').getAnimations().length),0);
 assert.equal(await page.evaluate(()=>getComputedStyle(document.querySelector('.dog .pet-head')).animationName),'none');
 await page.reload();assert.equal(await page.locator('.dog').getAttribute('data-character'),'cat');
 assert.equal(await page.locator('body').getAttribute('data-motion'),'reduced');
 await page.evaluate(()=>{visualSettings.character='missing';applyVisualSettings()});
 assert.equal(await page.locator('.dog').getAttribute('data-character'),'motchi');
 await page.setViewportSize({width:430,height:500});await page.evaluate(()=>{presentMochi();openSettings('character')});
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 if(out)await page.screenshot({path:path.join(out,'characters-compact.png')});
 assert.deepStrictEqual(errors,[]);await browser.close();
 console.log('Four characters passed: picker, persistent selection/fallback, state animations, Reduce Motion, compact layout and preserved conversation/draft/approval/microphone state.');
})().catch(e=>{console.error(e);process.exit(1)});
