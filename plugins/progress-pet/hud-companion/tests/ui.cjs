/* Real shipped controller + HUD, synthetic projects; never opens a microphone. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS;if(!assets)throw Error('Set MOTCHI_HUD_ASSETS to staged app Resources');
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 const page=await browser.newPage({viewport:{width:480,height:620},colorScheme:'dark'}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
 await page.goto('file://'+path.resolve(assets,'dialog.html'));
 await page.waitForSelector('.hud-island');
 const item={id:'alpha',threadId:'alpha',title:'Motchi · Desktop companion',cwd:'/fixture/alpha',status:'active',questions:[],approvals:[],
  progress:{total:5,completed:3,percent:60},checklist:{tasks:[]}};
 await page.evaluate(i=>{receive({type:'snapshot',items:[i],selection:i.id});setHudState(false);},item);
 assert(await page.getByLabel('Talk with Motchi',{exact:true}).isVisible());
 assert(!await page.locator('.shell').isVisible());
 await page.getByLabel('Talk with Motchi',{exact:true}).click();
 assert(await page.evaluate(()=>sent.some(x=>x.action==='hudExpand')));
 await page.evaluate(()=>setHudState(true));
 assert(await page.locator('.shell').isVisible());
 assert(!await page.locator('#currentProgress').isVisible());
 assert(!await page.locator('#projectDetails').isVisible());
 const count=await page.evaluate(()=>document.querySelector('.dog').getAnimations().length);
 await page.evaluate(()=>setHudState(true));
 assert.equal(await page.evaluate(()=>document.querySelector('.dog').getAnimations().length),count,'No second entrance');
 await page.getByLabel('Ask Motchi a question',{exact:true}).fill('What should we focus on next?');
 await page.getByRole('button',{name:'Ask ↑',exact:true}).click();
 const request=await page.evaluate(()=>sent.filter(x=>x.action==='ask').at(-1));
 await page.evaluate(r=>receive({type:'answer',...r,text:'Focus on the voice response time next. The island is ready for a hands-on check; the remaining release tests still need real-device evidence.'}),request);
 assert.equal(await page.locator('#messages .progress-card').count(),0,'Normal conversation has no progress meter');
 fs.mkdirSync('work/hud-review',{recursive:true});
 await page.waitForTimeout(550);await page.setViewportSize({width:480,height:await page.evaluate(()=>sent.filter(x=>x.action==='hudSize').at(-1)?.height||440)});
 await page.screenshot({path:'work/hud-review/conversation.png',omitBackground:true});
 await page.getByLabel('Ask Motchi a question',{exact:true}).fill('Show the project progress');
 await page.getByRole('button',{name:'Ask ↑',exact:true}).click();
 const progressRequest=await page.evaluate(()=>sent.filter(x=>x.action==='ask').at(-1));
 await page.evaluate(r=>receive({type:'answer',...r,text:'Three of five steps are verified. Next: check the microphone on the device.',progressCards:[{
  name:'Motchi',chatTitle:'Desktop companion',scope:'request',scopeLabel:'Current request',source:'plan',status:'active',completed:3,total:5,percent:60,
  steps:[{title:'Check wake and follow-up on the Mac',status:'in_progress'},{title:'Verify the calendar connection',status:'pending'}]}]}),progressRequest);
 assert.equal(await page.locator('#messages .progress-card').count(),1);
 const message=page.locator('#messages .msg.mochi').last();
 assert(await message.evaluate(n=>n.querySelector('.progress-card').compareDocumentPosition(n.querySelector('.answer-text'))&Node.DOCUMENT_POSITION_FOLLOWING));
 await page.setViewportSize({width:480,height:620});
 await page.screenshot({path:'work/hud-review/progress.png',omitBackground:true});
 await page.evaluate(i=>receive({type:'snapshot',selection:i.id,attentionSelection:i.id,items:[{...i,questions:[
  {id:'q1',question:'Which part should we build next?',options:['Voice speed','Project overview'],canReply:true,source:'mochi'}]}]}),item);
 assert(!await page.locator('.conversation-tabs').isVisible());
 assert(await page.locator('#composer').isVisible());
 assert(await page.locator('#chatScroll #requestPanel').isVisible());
 assert.equal(await page.locator('.shell textarea:visible').count(),1,'One composer for chat and questions');
 await page.screenshot({path:'work/hud-review/question.png',omitBackground:true});
 await page.getByRole('button',{name:'2. Project overview',exact:true}).click();
 const reply=await page.evaluate(()=>sent.filter(x=>x.action==='replyQuestion').at(-1));
 assert.equal(reply.questionId,'q1');assert.equal(reply.selection,'alpha');assert.equal(reply.text,'Project overview');
 await page.getByRole('button',{name:'Answer by voice',exact:true}).click();
 assert.deepEqual(await page.evaluate(()=>sent.filter(x=>x.action==='desktopVoice').at(-1).questionContext),{selection:'alpha',questionId:'q1'});
 assert(!await page.locator('#hudHide').isVisible());
 assert(!await page.locator('#hudMic').isVisible());
 assert.equal(await page.locator('#messages .msg').count(),0,'A new question replaces the previous exchange');
 await page.evaluate(i=>receive({type:'snapshot',selection:i.id,items:[{...i,questions:[
  {id:'q1',question:'Which part should we build next?',options:['Voice speed','Project overview'],canReply:true,source:'mochi'},
  {id:'q2',question:'Which language?',options:['English','Chinese'],canReply:true,source:'mochi'}]}]}),item);
 await page.getByLabel('Question to answer').selectOption('q2');
 assert.equal(await page.locator('.question-card').count(),1);
 await page.getByRole('button',{name:'Answer by voice',exact:true}).click();
 assert.deepEqual(await page.evaluate(()=>sent.filter(x=>x.action==='desktopVoice').at(-1).questionContext),{selection:'alpha',questionId:'q2'});
 await page.evaluate(()=>receiveVoice({questionTarget:{selection:'alpha',questionId:'q2'},questionReplyDraft:{selection:'alpha',questionId:'q2',text:'English, with Chinese examples'},text:'Please review your answer.'}));
 assert.equal(await page.locator('#question').inputValue(),'English, with Chinese examples','Spoken drafts remain editable in the shared composer');
 await page.evaluate(()=>setHudState(false));
 await page.waitForTimeout(250);
 await page.screenshot({path:'work/hud-review/resting.png',clip:{x:0,y:0,width:300,height:80},omitBackground:true});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),480,'No horizontal overflow');
 assert.deepEqual(errors,[]);
 await page.evaluate(()=>placeHud({dock:'top',expanded:true,externalHost:true,x:0,y:0}));
 assert(await page.locator('.shell').isVisible(),'The upstream host keeps the same conversation');
 assert(!await page.locator('#hudAgentMarks').isVisible(),'The companion does not duplicate the host agent strip');
 await page.evaluate(()=>placeHud({dock:'free',expanded:true,externalHost:false,x:0,y:0}));
 assert(await page.locator('#hudAgentMarks').isVisible(),'Standalone presentation recovers after host expiry');
 await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
 await page.evaluate(()=>setHudState(true));
 assert(!await page.locator('.conversation-tabs').isVisible());
 await page.getByRole('button',{name:'Motchi settings',exact:true}).click();
 await page.getByRole('button',{name:'Hide island',exact:true}).click();
 assert(await page.evaluate(()=>sent.at(-1).action==='hudHide'));
 await page.screenshot({path:'work/hud-review/settings.png',omitBackground:true});
 console.log('HUD lifecycle, contextual progress, exact replies, voice targeting, layout and Settings passed');
 await browser.close();
})().catch(e=>{console.error(e);process.exit(1)});
