/* Actual shared composer, isolated from live chats and microphones. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
 const page=await browser.newPage({viewport:{width:480,height:650}}),errors=[];
 page.setDefaultTimeout(10000);page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
 await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html'));
 const q={id:'hud-question:fixture:0',hudRequestId:'exact-owner-request',question:'Which universities should I compare?',options:[],source:'hud',agentName:'Codex',canReply:true};
 const item={id:'alpha',threadId:'alpha',title:'University research',cwd:'/fixture/project',status:'waitingOnInput',agentName:'Codex',approvals:[],questions:[q],progress:{},checklist:{tasks:[]}};
 const snapshot=async i=>page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id});setHudState(true)},i);
 const requests=action=>page.evaluate(a=>sent.filter(s=>s.action===a),action);
 const reply=async text=>{await page.locator('#question').fill(text);await page.getByRole('button',{name:'Reply ↑',exact:true}).click();return (await requests('replyQuestion')).at(-1)};
 await snapshot(item);
 // A question mark or question word is literal answer wording, never an implicit reroute.
 let request=await reply('Can you compare Oxford and Cambridge? 哪个更适合我？');
 assert.equal(request.selection,'alpha');assert.equal(request.questionId,q.id);
 assert.equal(request.text,'Can you compare Oxford and Cambridge? 哪个更适合我？');
 assert.equal((await requests('ask')).length,0);
 assert(await page.getByRole('button',{name:'Sending…',exact:true}).isDisabled());
 await page.evaluate(t=>submit(t),'Do not duplicate');assert.equal((await requests('replyQuestion')).length,1);
 // Definite errors must be visible and preserve the exact typed answer.
 await page.evaluate(r=>receive({type:'answer',...r,error:'This question changed or its original connection is no longer available.'}),request);
 assert((await page.locator('#requestReceipts').innerText()).includes('connection'));
 assert.equal(await page.locator('#question').inputValue(),request.text);
 // Helping with the question requires the named action and preserves the answer draft.
 await page.getByRole('button',{name:'Ask Motchi about this question',exact:true}).click();
 assert.equal(await page.locator('#question').inputValue(),'');
 await page.locator('#question').fill('Explain ASD eligibility');
 await page.getByRole('button',{name:'Ask Motchi ↑',exact:true}).click();
 const discussion=(await requests('ask')).at(-1);
 assert(discussion.text.includes(q.question));assert(discussion.text.includes('Explain ASD eligibility'));
 assert.equal((await requests('replyQuestion')).length,1);
 await page.evaluate(r=>receive({type:'answer',...r,text:'Eligibility depends on the exchange programme.'}),discussion);
 await page.getByRole('button',{name:'Back to reply',exact:true}).click();
 assert.equal(await page.locator('#question').inputValue(),request.text);
 // An uncertain reply is kept without any automatic retry, even after the card disappears.
 request=await reply('Oxford and Cambridge, please.');
 await page.evaluate(r=>receive({type:'answer',...r,error:'Answer delivery is uncertain. Check the original agent; Motchi will not resend it automatically.'}),request);
 const uncertain={...item,questions:[],agentReceipts:[{key:'fixture',status:'uncertain',text:'Answer delivery is uncertain. Check Codex before trying again.',drafts:[{questionId:q.id,text:request.text}]}]};
 await snapshot(uncertain);await snapshot(uncertain);
 if(!await page.locator('#requestReceipts summary').isVisible())await page.getByRole('button',{name:'Projects and records',exact:true}).click();
 await page.locator('#requestReceipts summary').click();
 assert((await page.locator('#requestReceipts').innerText()).includes(request.text));
 assert.equal(await page.getByRole('button',{name:'Open Codex to review',exact:true}).count(),0);
 assert(await page.getByRole('button',{name:'Review follow-up',exact:true}).isDisabled());
 assert.equal((await requests('replyQuestion')).length,2);
 await page.getByRole('button',{name:'Close projects and records',exact:true}).click();
 // Late input cannot be sent to a different question or to Motchi discussion.
 const changed={...item,questions:[{...q,id:'hud-question:changed:0',question:'What is your budget?'}]};
 await snapshot(changed);await page.locator('#question').press('Enter');
 assert.equal((await requests('replyQuestion')).length,2);assert.equal((await requests('ask')).length,1);
 assert((await page.locator('#requestReceipts').innerText()).includes('changed while you were typing'));
 await page.locator('#question').fill('An answer for the budget');
 const beta={...item,id:'beta',threadId:'beta',title:'Different project',questions:[{...q,id:'hud-question:beta:0'}]};
 await page.evaluate(rows=>receive({type:'snapshot',items:rows,selection:'alpha'}),[changed,beta]);
 await page.getByRole('button',{name:'Projects and records',exact:true}).click();
 await page.locator('#project').selectOption('beta');await page.locator('#question').fill('Beta only');
 await page.getByRole('button',{name:'Projects and records',exact:true}).click();
 await page.locator('#project').selectOption('alpha');
 assert.equal(await page.locator('#question').inputValue(),'An answer for the budget');
 await page.getByRole('button',{name:'Reply ↑',exact:true}).click();
 request=(await requests('replyQuestion')).at(-1);assert.equal(request.questionId,'hud-question:changed:0');assert.equal(request.selection,'alpha');
 await page.evaluate(r=>receive({type:'answer',...r,text:'Answer submitted. Waiting for confirmation.'}),request);
 // Unsupported cards expose the honest original-chat route.
 await snapshot({...item,questions:[{...q,id:'observer',canReply:false}]});
 assert(await page.getByRole('button',{name:'Open Codex to reply ↗',exact:true}).isVisible());
 // A new page can recover a saved uncertain answer from the service; confirmation clears it.
 await page.reload();await snapshot(uncertain);
 if(!await page.locator('#requestReceipts summary').isVisible())await page.getByRole('button',{name:'Projects and records',exact:true}).click();
 await page.locator('#requestReceipts summary').click();
 assert((await page.locator('#requestReceipts').innerText()).includes('Oxford and Cambridge, please.'));
 const output=process.env.MOTCHI_TEST_OUTPUT;if(output){fs.mkdirSync(output,{recursive:true});await page.screenshot({path:path.join(output,'saved-answer.png')});}
 await snapshot({...uncertain,agentReceipts:[{key:'fixture',status:'sent',text:'Codex confirmed receiving your answer.',drafts:[]}]});
 assert.equal(await page.locator('#requestReceipts summary').count(),0);
 assert((await page.locator('#requestReceipts').innerText()).includes('confirmed'));
 assert.deepEqual(errors,[]);
 console.log('PASS: literal replies, explicit discussion, visible failure, saved text, no duplicate/replay, exact question/chat binding, recovery after reload, confirmed cleanup, supported recovery versus unsupported live-card fallback');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
