/* Shipped HUD controls with synthetic destinations; no real agent work or permissions. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS;if(!assets)throw Error('Set MOTCHI_HUD_ASSETS to staged app Resources');
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:480,height:620},colorScheme:'dark'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  await page.goto('file://'+path.resolve(assets,'dialog.html'));await page.waitForSelector('.hud-island');
  const alpha={id:'alpha',threadId:'alpha',title:'Alpha project',cwd:'/fixture/alpha',managedCodex:true,status:'active',activity:{turnId:'turn-alpha'},questions:[],approvals:[],progress:{total:3,completed:1,percent:33},checklist:{tasks:[]}};
  async function snapshot(item){
   await page.evaluate(item=>{
    workDrafts.clear();pending.clear();controlBusy.clear();conversations.clear();approvalFocus.clear();composeMode='ask';
    receive({type:'snapshot',items:[item],selection:item.id,attentionSelection:item.id});setHudState(true);sent.length=0;
   },item);
   await page.waitForTimeout(550);
  }
  const sends=action=>page.evaluate(action=>sent.filter(x=>x.action===action),action);
  await snapshot(alpha);
  assert(!await page.locator('#projectDetails').isVisible());
  assert(await page.getByRole('button',{name:'Run task',exact:true}).isVisible(),'Execution is available without hidden project tools');
  await page.locator('#question').fill('Add the requested control');
  await page.getByRole('button',{name:'Run task',exact:true}).click();
  assert.equal(await page.getByLabel('Edit work instruction').inputValue(),'Add the requested control');
  assert.equal((await sends('addWork')).length,0,'Review precedes delivery');
  await page.getByLabel('Edit work instruction').fill('Add and verify the requested control');
  await page.getByRole('button',{name:'Confirm & send',exact:true}).click();
  const work=(await sends('addWork')).at(-1);
  assert.equal(work.selection,'alpha');assert.equal(work.text,'Add and verify the requested control');
  assert.equal(work.confirmed,true);assert.deepEqual(work.expectedDestination,{status:'active',turnId:'turn-alpha'});
  await page.evaluate(()=>sendWorkDraft(workDrafts.get('alpha')));
  assert.equal((await sends('addWork')).length,1,'Repeated clicks cannot resend');
  await page.evaluate(work=>receive({type:'answer',requestId:work.requestId,routedSelection:'alpha',error:'Connection interrupted',deliveryStatus:'uncertain'}),work);
  await page.waitForTimeout(550);
  await page.getByRole('button',{name:'Task receipt',exact:true}).click();
  assert.equal((await sends('addWork')).length,1,'Opening an uncertain receipt never retries work');
  assert(!await page.getByRole('button',{name:'Confirm & send',exact:true}).count());

  await snapshot({...alpha,id:'tracked',threadId:'tracked',managedCodex:false,status:'idle'});
  await page.getByRole('button',{name:'Run task',exact:true}).click();
  assert(await page.getByRole('button',{name:'Ask Motchi',exact:true}).isVisible(),'An empty task can return to discussion');
  await page.getByRole('button',{name:'Ask Motchi',exact:true}).click();
  assert.equal(await page.locator('#send').textContent(),'Ask ↑');
  await page.locator('#question').fill('Implement the change in this project');
  await page.getByRole('button',{name:'Run task',exact:true}).click();
  assert.equal((await sends('startTask')).length,0);
  await page.getByRole('button',{name:'Confirm & start chat',exact:true}).click();
  assert.equal((await sends('startTask')).at(-1).selection,'tracked','Tracked chats use the existing confirmed new-chat route');

  await snapshot({...alpha,agentConnected:true,managedCodex:false});
  await page.locator('#question').fill('Add this task to the agent');
  await page.getByRole('button',{name:'Run task',exact:true}).click();
  assert.equal((await sends('agentProposeWork')).at(-1).selection,'alpha');
  assert.equal((await sends('startTask')).length,0,'MCP agents retain their own draft route');
  assert.equal((await sends('addWork')).length,0);

  const approval={id:'hook:first',source:'permissionHook',kind:'command',canDecide:true,reason:'Run the requested verification?',details:'verify --target '+ 'long-argument/'.repeat(100),decisions:['allow','deny']};
  await snapshot({...alpha,approvals:[approval]});
  assert(await page.getByRole('button',{name:'Run task',exact:true}).isDisabled());
  assert.match(await page.locator('#attentionTitle').textContent(),/Approval needed/);
  await page.getByRole('button',{name:'Review approval · 1',exact:true}).click();
  assert.equal((await sends('decideApproval')).length,0,'Review alone makes no decision');
  await page.locator('#question').fill('approve');
  await page.locator('#send').click();
  assert.equal((await sends('decideApproval')).length,0,'Conversation text is not a permission decision');
  await snapshot({...alpha,approvals:[{...approval,id:'hook:replacement'}]});
  await page.getByRole('button',{name:'Allow once',exact:true}).click();
  const decision=(await sends('decideApproval')).at(-1);
  assert.equal(decision.selection,'alpha');assert.equal(decision.approvalId,'hook:replacement');assert.equal(decision.decision,'allow');
  await snapshot({...alpha,approvals:[approval]});
  await page.getByRole('button',{name:'Deny',exact:true}).click();
  assert.equal((await sends('decideApproval')).at(-1).decision,'deny');

  await snapshot({...alpha,approvals:[{...approval,canDecide:false}]});
  assert.equal(await page.getByRole('button',{name:'Allow once',exact:true}).count(),0,'Observed native requests cannot acquire synthetic approvals');
  assert(await page.getByRole('button',{name:'Review in Codex ↗',exact:true}).isVisible());
  assert.match(await page.locator('#attentionTitle').textContent(),/Review in Codex/);
  await snapshot({...alpha,approvals:[approval]});
  fs.mkdirSync('work/hud-review',{recursive:true});
  for(const colorScheme of ['dark','light']){
   await page.emulateMedia({colorScheme});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),480,'Long commands do not overflow the bubble');
   const box=await page.locator('#composer').boundingBox();assert(box&&box.y+box.height<=620,'Composer remains on screen');
   await page.screenshot({path:`work/hud-review/actions-${colorScheme}.png`,omitBackground:true});
  }
  assert.deepEqual(errors,[]);
  console.log('HUD task review, exact delivery, uncertain receipts, MCP routing, explicit approvals and native fallback passed');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
