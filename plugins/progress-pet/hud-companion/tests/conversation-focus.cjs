/* Real bundled page, isolated peers: no live answers, tasks or permissions. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{for(const viewport of [{width:480,height:650},{width:380,height:420}]){
  const page=await browser.newPage({viewport}),errors=[];page.setDefaultTimeout(10000);page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html'));await page.waitForSelector('.hud-island');
  const item={id:'alpha',title:'Alpha project',cwd:'/fixture/alpha',status:'idle',agentName:'Codex',agentSource:'codex',questions:[],approvals:[],progress:{},checklist:{tasks:[]}};
  await page.evaluate(i=>{
   receive({type:'snapshot',items:[i],selection:i.id,hudNotices:[{id:'notice',agentName:'Codex',title:'Earlier task',message:'Earlier completion',at:1}]});
   questionReceipts.set('alpha:latest','Earlier confirmed receipt');
   conversations.set('motchi:general',Array.from({length:40},(_,n)=>({role:n%2?'mochi':'user',text:(n===39?'Newest reply':'Earlier exchange')+' '+('A longer conversation. '.repeat(12))})));
   render();setHudState(true);
  },item);
  await page.waitForTimeout(150);
  assert.equal(await page.locator('#project:visible').count(),0);
  assert.equal(await page.locator('#requestReceipts:visible').count(),0);
  assert.equal(await page.locator('.hud-actions:visible').count(),0);
  assert.equal(await page.locator('.motchi-updates:visible').count(),0);
  const geometry=await page.evaluate(()=>{
   const r=composer.getBoundingClientRect(),s=document.querySelector('.shell'),v=chatScroll;
   return {top:r.top,bottom:r.bottom,shellBottom:s.getBoundingClientRect().bottom,scroll:v.scrollTop,range:v.scrollHeight-v.clientHeight,overflow:s.scrollHeight-s.clientHeight};
  });
  assert(geometry.top>0&&geometry.bottom<=geometry.shellBottom,JSON.stringify(geometry));
  assert(geometry.overflow<=1,'The whole panel must not scroll');
  assert(Math.abs(geometry.scroll-geometry.range)<3,'Newest exchange must be visible on opening');
  await page.locator('#chatScroll').evaluate(e=>e.scrollTop=0);await page.waitForTimeout(100);
  await page.evaluate(()=>renderPetSpeech());
  assert.equal(await page.locator('#chatScroll').evaluate(e=>e.scrollTop),0,'Reading older conversation is respected');
  await page.locator('#latestConversation').click();
  await page.evaluate(()=>{setHudState(false);setHudState(true)});
  assert.equal(await page.locator('#messages .msg').count(),40,'Close/open preserves the conversation');
  await page.getByRole('button',{name:'Projects and records',exact:true}).click();
  assert(await page.locator('#project').isVisible());
  assert((await page.locator('#requestReceipts').innerText()).includes('Earlier confirmed receipt'));
  await page.getByRole('button',{name:'Close projects and records',exact:true}).click();
  await page.evaluate(i=>{i.questions=[{id:'exact-question',hudRequestId:'original-owner',question:'Which test should Codex run?',options:['Unit tests','UI tests'],canReply:true,source:'hud',agentName:'Codex'}];receive({type:'snapshot',items:[i],selection:i.id});},item);
  await page.getByRole('button',{name:'1. Unit tests',exact:true}).click();
  const answer=await page.evaluate(()=>sent.filter(v=>v.action==='replyQuestion').at(-1));
  assert.equal(answer.questionId,'exact-question');assert.equal(answer.selection,'alpha');
  await page.evaluate(r=>receive({type:'answer',...r,error:'The original connection is unavailable. Your answer is retained.'}),answer);
  assert((await page.locator('#activeReplyStatus').innerText()).includes('answer is retained'));
  assert.equal(await page.locator('#question').inputValue(),'Unit tests','Failed exact replies remain editable');
  assert(!await page.evaluate(()=>sent.some(v=>['startTask','sendTurn','addWork','decideApproval'].includes(v.action))));
  await page.screenshot({timeout:60000,path:path.join(output,`question-${viewport.width}.png`)});
  await page.evaluate(i=>{
   i.questions=[];receive({type:'snapshot',items:[i],selection:i.id});
   receive({type:'answer',action:'settings',settings:{appearance:{character:'husky'}}});
   conversations.set('motchi:general',[{role:'user',text:'帮我查看所有项目，再让负责测试的 AI 检查 Alpha。'},
    {role:'mochi',text:'我可以查询已连接项目的记录，并按你设定的角色派工。涉及哪个项目或目标不明确时，我会先向你确认。'}]);
   document.getElementById('question').value='';render();setHudState(false);setHudState(true);
  },item);
  await page.screenshot({timeout:60000,path:path.join(output,`conversation-${viewport.width}.png`)});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),viewport.width);
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS: newest conversation, fixed composer, optional history/tools, reading position, close/reopen continuity, exact question owner at two sizes');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
