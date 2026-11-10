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
 assert.deepEqual(errors,[]);
 if(process.env.MOTCHI_UI_OUTPUT)await page.screenshot({path:path.join(process.env.MOTCHI_UI_OUTPUT,'question-choices.png')});
 await browser.close();console.log('Question cards: multiple targets, choices, voice draft confirmation and observer boundary passed');
})().catch(e=>{console.error(e);process.exit(1)});
