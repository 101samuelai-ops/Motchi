/* Shipped Motchi page with a synthetic agent; never sends to a live owner. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS,output=process.env.MOTCHI_TEST_OUTPUT||'work/conversation-test';fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
 const page=await browser.newPage({viewport:{width:480,height:650}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
 await page.goto('file://'+path.resolve(assets,'dialog.html'));await page.waitForSelector('.hud-island');
 const item={id:'alpha',threadId:'alpha',title:'Design project',cwd:'/fixture/project',status:'idle',agentName:'Codex',agentSource:'codex',approvals:[],questions:[{id:'hud-question:f:0',hudRequestId:'original',question:'Which theme should we use?',options:['Ocean','Forest'],source:'hud',agentName:'Codex',canReply:true}],progress:{},checklist:{tasks:[]}};
 await page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id});setHudState(true)},item);
 await page.waitForFunction(()=>sent.some(s=>s.conversationReady&&s.requests.includes('original')));
 assert.equal(await page.locator('.shell textarea:visible').count(),1);
 assert((await page.locator('.question-card').innerText()).includes('Codex'));
 await page.getByRole('button',{name:'1. Ocean',exact:true}).click();
 const request=await page.evaluate(()=>sent.filter(s=>s.action==='replyQuestion').at(-1));
 assert.equal(request.questionId,'hud-question:f:0');assert.equal(request.selection,'alpha');
 await page.evaluate(r=>receive({type:'answer',...r,text:'Answer kept for this request. Please answer the remaining question before it is sent.'}),request);
 assert((await page.locator('#requestReceipts').innerText()).includes('remaining'));
 const reply={...item,questions:[],agentReply:{key:'codex:alpha:turn',agentName:'Codex',text:'The requested layout is ready.'}};
 await page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id});receive({type:'snapshot',items:[i],selection:i.id});},reply);
 assert.equal(await page.locator('#openScope').getAttribute('aria-pressed'),'true','Passive results keep the general discussion scope');
 assert.equal(await page.locator('#messages .answer-text').filter({hasText:'The requested layout is ready.'}).count(),0);
 await page.evaluate(i=>receive({type:'showAnswer',selection:i.id}),reply);
 assert.equal(await page.locator('#messages .answer-text').filter({hasText:'The requested layout is ready.'}).count(),1);
 assert.equal(await page.locator('#openScope').getAttribute('aria-pressed'),'false','Explicit result opening selects its exact chat');
 assert((await page.locator('#messages').innerText()).includes('Codex · Design project'));
 await page.evaluate(i=>{setHudState(false);receive({type:'snapshot',items:[i],selection:i.id});},reply);
 assert(await page.locator('body').evaluate(e=>e.classList.contains('hud-resting')),'A later result snapshot never reopens the conversation');
 await page.evaluate(i=>{setHudState(true);receive({type:'showAnswer',selection:i.id});receive({type:'showAnswer',selection:i.id});},reply);
 assert.equal(await page.locator('#messages .answer-text').filter({hasText:'The requested layout is ready.'}).count(),1,'Explicit reopening restores the latest result once');
 await page.screenshot({path:path.join(output,'explicit-result.png')});
 await page.evaluate(()=>openSettings('roles'));await page.evaluate(()=>receive({type:'answer',action:'settings',agentConnections:{codex:{ready:true,method:'configured',notice:'Existing client configuration'}},settings:{agentRoles:{codex:{name:'Developer',responsibilities:'Implement requested changes.',tasks:['coding'],enabled:true}},appearance:{character:'husky'}}}));
 assert.equal(await page.getByLabel('Role name',{exact:true}).count(),0,'Role settings live in the unified Agents page');
 await page.getByRole('button',{name:'Open Agents & roles',exact:true}).click();
 const settings=await page.evaluate(()=>sent.filter(s=>s.action==='openUnifiedSettings').at(-1));
 assert.equal(settings.section,'agents');
 assert(!await page.evaluate(()=>sent.some(s=>['sendTurn','startTask','addWork','decideApproval'].includes(s.action))));
 await page.locator('#settingsPane').evaluate(e=>e.scrollTop=0);await page.screenshot({path:path.join(output,'agent-roles.png')});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),480);
 assert.deepEqual(errors,[]);console.log('PASS: one attributed composer, exact reply, partial receipt, explicit result opens its chat once and restores after collapse without automatic reopening, unified Agents navigation, no work/permission dispatch');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
