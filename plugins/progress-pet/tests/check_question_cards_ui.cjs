/* Exercise the actual native question cards without a live agent or microphone. */
const {chromium}=require('playwright'),path=require('path'),assert=require('assert');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:chromium.executablePath()});
 const page=await browser.newPage({viewport:{width:570,height:700}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
 await page.goto('file://'+path.resolve(__dirname,'../skills/completion-pet/scripts/dialog.html'));
 const item={id:'alpha',title:'Alpha',cwd:'/fixture/alpha',threadId:'alpha',status:'waitingOnInput',
  progress:{total:2,completed:1,percent:50},approvals:[],questions:[
   {id:'first',question:'Which theme?',options:['Forest','Ocean'],canReply:true,source:'mochi'},
   {id:'second',question:'Which language?',options:['English','中文'],canReply:true,source:'mochi'},
   {id:'observed',question:'Built-in question?',options:['Keep','Change'],canReply:false,source:'local'}]};
 await page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id});presentMochi({reduceMotion:true});},item);
 await page.getByRole('tab',{name:/Reply to Codex/}).click();
 const second=page.locator('[data-question-id="second"]');
 await second.getByRole('button',{name:'2. 中文',exact:true}).click();
 let reply=await page.evaluate(()=>sent.filter(x=>x.action==='replyQuestion'));
 assert.equal(reply.length,1);assert.equal(reply[0].questionId,'second');assert.equal(reply[0].selection,'alpha');assert.equal(reply[0].text,'中文');
 await page.evaluate(r=>receive({type:'answer',...r,text:'Answer saved.'}),reply[0]);
 await second.getByRole('button',{name:'Answer by voice',exact:true}).click();
 assert.deepEqual(await page.evaluate(()=>sent.filter(x=>x.action==='desktopVoice').at(-1).questionTarget),{selection:'alpha',questionId:'second'});
 await page.evaluate(()=>receive({type:'desktopVoice',state:{enabled:true,running:true},events:[{turnId:'voice-a',heard:'use both languages',text:'Review your spoken reply.',selection:'alpha',questionReplyDraft:{selection:'alpha',questionId:'second',question:'Which language?',text:'use both languages'}}]}));
 assert.equal(await page.getByLabel('Review spoken reply').inputValue(),'use both languages');
 assert.equal(await page.evaluate(()=>sent.filter(x=>x.action==='replyQuestion').length),1);
 await page.getByLabel('Review spoken reply').fill('English and Chinese');
 await second.getByRole('button',{name:'Send reply',exact:true}).click();
 reply=await page.evaluate(()=>sent.filter(x=>x.action==='replyQuestion').at(-1));
 assert.equal(reply.questionId,'second');assert.equal(reply.text,'English and Chinese');
 assert(await page.locator('[data-question-id="observed"]').getByRole('button',{name:'1. Keep',exact:true}).isDisabled());
 assert.equal(await page.locator('[data-question-id="observed"]').getByRole('button',{name:'Answer by voice'}).count(),0);
 // Main conversation is always Motchi, even with two unanswered agent questions.
 await page.evaluate(r=>receive({type:'answer',...r,text:'Answer saved.'}),reply);
 await page.evaluate(()=>desktopVoiceState.questionTarget={selection:'alpha',questionId:'second'});
 await page.getByRole('tab',{name:'Chat with Motchi',exact:true}).click();
 assert(await page.evaluate(()=>sent.filter(x=>x.action==='desktopVoice').at(-1).dismissConversation),'Switching to Motchi cancels targeted reply recording');
 await page.evaluate(()=>desktopVoiceState.questionTarget=null);
 await page.getByLabel('Ask Motchi a question',{exact:true}).fill('Explain the choices to me');
 await page.getByRole('button',{name:'Ask ↑',exact:true}).click();
 const chat=await page.evaluate(()=>sent.filter(x=>x.action==='ask').at(-1));
 assert.equal(chat.text,'Explain the choices to me');assert(!chat.questionId);
 await page.evaluate(r=>receive({type:'answer',...r,text:'Here is an explanation.'}),chat);
 await page.getByLabel('Ask Motchi a question',{exact:true}).fill('Unsent Motchi draft');
 await page.getByRole('button',{name:'Talk to Motchi',exact:true}).click();
 assert(!await page.evaluate(()=>sent.filter(x=>x.action==='desktopVoice').at(-1).questionTarget));
 await page.getByRole('tab',{name:/Reply to Codex/}).click();
 await second.getByLabel('Reply to Codex',{exact:true}).fill('Only send this to Codex');
 // Refresh must preserve focus and the unsent reply text.
 await page.evaluate(i=>receive({type:'snapshot',items:[i],selection:i.id}),item);
 assert.equal(await second.getByLabel('Reply to Codex',{exact:true}).inputValue(),'Only send this to Codex');
 assert(await second.getByLabel('Reply to Codex',{exact:true}).evaluate(e=>e===document.activeElement),'Snapshot preserves the reply input focus');
 await second.getByRole('button',{name:'Send reply',exact:true}).click();
 reply=await page.evaluate(()=>sent.filter(x=>x.action==='replyQuestion').at(-1));
 assert.equal(reply.questionId,'second');assert.equal(reply.text,'Only send this to Codex');
 await page.evaluate(r=>receive({type:'answer',...r,text:'Sent.'}),reply);
 await page.getByRole('tab',{name:'Chat with Motchi',exact:true}).click();
 assert.equal(await page.getByLabel('Ask Motchi a question',{exact:true}).inputValue(),'Unsent Motchi draft');
 assert(!(await page.locator('#messages').innerText()).includes('Only send this to Codex'));
 assert(!(await page.locator('#messages').innerText()).includes('Review your spoken reply'));
 assert(!(await page.locator('#messages').innerText()).includes('Answer saved'));
 const withPermission={...item,approvals:[{id:'permission-1',reason:'Read the selected project?',canDecide:true,decisions:['allow','deny'],source:'permissionHook'}]};
 await page.evaluate(i=>receive({type:'snapshot',items:[i],selection:i.id}),withPermission);
 await page.getByRole('tab',{name:/Reply to Codex/}).click();
 assert(await page.getByRole('button',{name:'Allow once',exact:true}).isVisible());
 await page.getByRole('button',{name:'Ask about this request',exact:true}).click();
 assert(await page.getByLabel('Ask Motchi a question',{exact:true}).isVisible());
 assert.equal(await page.evaluate(()=>sent.filter(x=>x.action==='decideApproval').length),0);
 await page.getByLabel('Ask Motchi a question',{exact:true}).fill('Why is this access needed?');
 await page.getByRole('button',{name:'Ask ↑',exact:true}).click();
 const explanation=await page.evaluate(()=>sent.filter(x=>x.action==='askApproval').at(-1));
 assert.equal(explanation.approvalId,'permission-1');
 await page.evaluate(r=>receive({type:'answer',...r,text:'To inspect this project.'}),explanation);
 assert.deepEqual(errors,[]);
 if(process.env.MOTCHI_UI_OUTPUT){await page.screenshot({path:path.join(process.env.MOTCHI_UI_OUTPUT,'motchi-chat.png')});await page.getByRole('tab',{name:/Reply to Codex/}).click();await page.evaluate(()=>document.querySelector('#requestPanel').scrollTop=0);await page.screenshot({path:path.join(process.env.MOTCHI_UI_OUTPUT,'codex-replies.png')})};
 await browser.close();console.log('Question cards: multiple targets, choices, voice draft confirmation and observer boundary passed');
})().catch(e=>{console.error(e);process.exit(1)});
