/* Saved-question recovery uses the original message owner, with no live sends. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:480,height:760}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  const url='file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html');await page.goto(url);
  const receipt={key:'old',kind:'question',status:'uncertain',text:'Delivery was not confirmed. The agent may already have received your answer.',drafts:[{questionId:'hud-question:old:0',question:'Which details should we gather?',text:'Gather the résumé details.'}]};
  const item={id:'alpha',threadId:'alpha',title:'Résumé research',cwd:'/fixture/project',status:'idle',agentName:'Codex',hudMessageTarget:true,approvals:[],questions:[],agentReceipts:[receipt],progress:{},checklist:{tasks:[]}};
  const snapshot=async(row=item)=>page.evaluate(row=>{receive({type:'snapshot',items:[row],selection:row.id});setHudState(true)},row);
  const sent=()=>page.evaluate(()=>sent.filter(s=>['replyQuestion','sendAgentMessage','startTask','decideApproval','openThread'].includes(s.action)));
  await snapshot();await snapshot();assert.deepEqual(await sent(),[]);
  await page.locator('#requestReceipts summary').click();
  assert((await page.locator('#requestReceipts').innerText()).includes(receipt.drafts[0].question));
  assert.equal(await page.getByRole('button',{name:'Open Codex to review',exact:true}).count(),0);
  await page.getByRole('button',{name:'Review follow-up',exact:true}).click();
  assert.deepEqual(await sent(),[]);assert.equal(await page.locator('#workDraft textarea').inputValue(),receipt.drafts[0].text);
  assert((await page.locator('#workDraft').innerText()).includes('Codex · Résumé research'));
  assert((await page.locator('#workDraft').innerText()).includes('new message'));
  await page.locator('#workDraft textarea').fill('Did you receive my résumé details? Please confirm.');
  const original=await page.evaluate(()=>workDrafts.get('alpha').operationId);
  // Opening recovery again cannot overwrite the edited draft or its operation ID.
  await page.getByRole('button',{name:'Review follow-up',exact:true}).click();
  assert.equal(await page.locator('#workDraft textarea').inputValue(),'Did you receive my résumé details? Please confirm.');
  assert.equal(await page.evaluate(()=>workDrafts.get('alpha').operationId),original);
  await page.reload();await snapshot();
  assert.equal(await page.locator('#workDraft textarea').inputValue(),'Did you receive my résumé details? Please confirm.');
  // Disconnected targets and intervening requests cannot send or fall back to another chat.
  await snapshot({...item,hudMessageTarget:false});assert(await page.getByRole('button',{name:'Send follow-up',exact:true}).isDisabled());
  const live={id:'live',source:'hud',canReply:true,question:'What is your budget?',options:[]};
  await snapshot({...item,questions:[live]});assert(await page.getByRole('button',{name:'Send follow-up',exact:true}).isDisabled());
  await page.evaluate(()=>sendWorkDraft(workDrafts.get('alpha')));assert.deepEqual(await sent(),[]);
  await snapshot({...item,approvals:[{id:'permit',canDecide:false,reason:'Access needed'}]});
  assert(await page.getByRole('button',{name:'Send follow-up',exact:true}).isDisabled());
  await snapshot();
  const output=process.env.MOTCHI_TEST_OUTPUT;if(output){fs.mkdirSync(output,{recursive:true});await page.locator('#workDraft').scrollIntoViewIfNeeded();await page.screenshot({path:path.join(output,'inline-follow-up.png')});}
  await page.getByRole('button',{name:'Send follow-up',exact:true}).click();
  await page.evaluate(()=>sendWorkDraft(workDrafts.get('alpha')));
  const messages=await sent();assert.equal(messages.length,1);const request=messages[0];
  assert.equal(request.action,'sendAgentMessage');assert.equal(request.selection,'alpha');assert.equal(request.operationId,original);
  assert.equal(request.text,'Did you receive my résumé details? Please confirm.');assert.equal(request.confirmed,true);
  assert.deepEqual(await page.evaluate(()=>current().agentReceipts[0]),receipt);
  await page.evaluate(r=>receive({type:'answer',...r,deliveryStatus:'queued',text:'Queued for this exact chat.'}),request);
  await snapshot();await page.locator('#requestReceipts summary').click();
  await page.getByRole('button',{name:'Review follow-up',exact:true}).click();
  assert.equal(await page.evaluate(()=>workDrafts.get('alpha').status),'queued');assert.equal((await sent()).length,1);
  // Historical receipts without wording can still start an empty editable follow-up.
  await page.getByRole('button',{name:'Close receipt',exact:true}).click();
  await page.evaluate(()=>questionReplyDrafts.clear());
  await snapshot({...item,agentReceipts:[{...receipt,drafts:[]}]});
  await page.getByRole('button',{name:'Write follow-up',exact:true}).click();
  assert.equal(await page.locator('#workDraft textarea').inputValue(),'');
  await page.getByRole('button',{name:'Send follow-up',exact:true}).click();assert.equal((await sent()).length,1);
  assert.deepEqual(errors,[]);
  // Web preview uses the same /control transport, not only the native handler.
  const web=await browser.newPage();await web.addInitScript(()=>{window.MOTCHI_HUD=true;window.calls=[];window.fetch=async(url,options)=>{calls.push({url,body:options?.body?JSON.parse(options.body):null});return {json:async()=>({items:[]})}};});
  await web.goto(url);await web.evaluate(()=>send({action:'sendAgentMessage',selection:'alpha',text:'Explicit fixture message',operationId:'fixture-message'}));
  assert((await web.evaluate(()=>calls)).some(c=>c.url==='/control'&&c.body?.action==='sendAgentMessage'));
  console.log('PASS: inline saved-answer recovery, explicit new message, exact chat, persistent edited draft, no replay, disconnected/pending guards, original receipt preserved, native and web transports');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
