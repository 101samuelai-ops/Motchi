const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS,output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
 try{
 const page=await browser.newPage({viewport:{width:480,height:650}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 page.setDefaultTimeout(10000);
 await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
 await page.goto('file://'+path.resolve(assets,'dialog.html'));await page.waitForSelector('.hud-island');
 const item={id:'alpha',threadId:'alpha',title:'Design project',cwd:'/fixture/project',status:'active',agentName:'Codex',agentSource:'codex',hudMessageTarget:true,approvals:[],questions:[],progress:{},checklist:{tasks:[]}};
 await page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id});setHudState(true);document.querySelector('.project-details').open=true;},item);
 await page.getByRole('button',{name:'Projects and records',exact:true}).click();
 await page.locator('#project').selectOption('alpha');
 await page.getByRole('button',{name:'Projects and records',exact:true}).click();
 if(!await page.locator('#projectDetails').evaluate(e=>e.open))await page.locator('#projectDetails>summary').click();
 await page.getByRole('button',{name:'✈ Message agent',exact:true}).click();
 await page.locator('#question').fill('What information is still missing?');await page.locator('#send').click();
 assert.equal(await page.evaluate(()=>workDrafts.get('alpha').mode),'sendAgentMessage');
 await page.getByRole('button',{name:'Confirm & send',exact:true}).click();
 const send=await page.evaluate(()=>sent.filter(s=>s.action==='sendAgentMessage').at(-1));
 assert.equal(send.selection,'alpha');assert.equal(send.text,'What information is still missing?');assert(send.operationId);
 await page.evaluate(r=>receive({type:'answer',...r,deliveryStatus:'queued',text:'Queued for Codex.'}),send);
 await page.getByRole('button',{name:'Close projects and records',exact:true}).click();
 await page.evaluate(()=>{workDrafts.clear();render();submit('Fix the header.',true)});
 const task=await page.evaluate(()=>sent.filter(s=>s.action==='ask').at(-1));assert(task.operationId);
 await page.evaluate(r=>receive({type:'answer',...r,text:'Which agent chat should handle this task?',taskChoices:[{id:'a',name:'Codex · Build'},{id:'b',name:'Claude · Review'}],agentTaskToken:'task-123'}),task);
 await page.getByRole('button',{name:'2. Claude · Review',exact:true}).click();
 const choice=await page.evaluate(()=>sent.filter(s=>s.agentTaskChoice).at(-1));assert.equal(choice.agentTaskChoice,'b');assert.equal(choice.agentTaskToken,'task-123');
 await page.evaluate(r=>receive({type:'answer',...r,text:'Sent to the selected agent.'}),choice);
 await page.evaluate(()=>openSettings('general'));
 await page.evaluate(()=>receive({type:'answer',action:'settings',settings:{notifyTaskDone:true,notifyMonitoring:true,autoDispatchTasks:true,agentRoles:{},appearance:{character:'motchi'}}}));
 await page.getByLabel('Task finished notifications',{exact:true}).click();
 const setting=await page.evaluate(()=>sent.filter(s=>s.action==='settings'&&s.patch).at(-1));assert.deepEqual(setting.patch,{notifyTaskDone:false});
 await page.evaluate(r=>receive({type:'answer',action:'settings',requestId:r.requestId,settings:{notifyTaskDone:false,notifyMonitoring:true,appearance:{character:'motchi'}}}),setting);
 assert(await page.getByLabel('Monitoring notifications',{exact:true}).isChecked());
 await page.screenshot({path:path.join(output,'conversation-settings.png')});
 assert.deepEqual(errors,[]);console.log('PASS: paper-plane exact-chat draft, queued receipt, task identity, agent clarification, independent notification switches');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
