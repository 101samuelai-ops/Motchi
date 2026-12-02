/* Real native page; provider events are isolated fixtures, never live task sends. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const path=require('path'),assert=require('assert');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:480,height:650}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html'));
  await page.evaluate(()=>{receive({type:'snapshot',items:[],selection:''});setHudState(true);submit('解释这个方案',true)});
  const req=await page.evaluate(()=>sent.find(v=>v.action==='ask'));
  const turn={id:'g1',question:'解释这个方案',answer:'',status:'generating',result:{},regenerable:true};
  await page.evaluate(({req,turn})=>receive({type:'chatEvent',event:'start',thread:'general',generationId:'g1',requestId:req.requestId,sequence:1,chat:{thread:'general',memo:'',turns:[turn]}}),{req,turn});
  await page.evaluate(id=>receive({type:'chatEvent',event:'status',thread:'general',generationId:'g1',requestId:id,sequence:2,phase:'checking_context'}),req.requestId);
  assert((await page.locator('.stream-phase').innerText()).includes('正在查看相关信息'));
  await page.evaluate(id=>receive({type:'chatEvent',event:'delta',thread:'general',generationId:'g1',requestId:id,sequence:3,text:'第一段回答'}),req.requestId);
  assert((await page.locator('#messages').innerText()).includes('第一段回答'));
  assert.equal(await page.locator('.stream-cursor').count(),1);
  await page.getByRole('button',{name:'停止回答',exact:true}).click();
  assert.equal(await page.evaluate(()=>sent.at(-1).action),'stopChat');
  const result={text:'第一段回答',stopped:true,generationId:'g1',chat:{thread:'general',memo:'',turns:[{...turn,answer:'第一段回答',status:'stopped'}]}};
  await page.evaluate(({id,result})=>receive({type:'chatEvent',event:'cancelled',thread:'general',generationId:'g1',requestId:id,sequence:4,result}),{id:req.requestId,result});
  await page.evaluate(()=>receive({type:'chatEvent',event:'delta',thread:'general',generationId:'g1',sequence:5,text:'迟到内容'}));
  assert(!(await page.locator('#messages').innerText()).includes('迟到内容'));
  assert((await page.locator('#messages').innerText()).includes('已停止'));
  assert.equal(await page.locator('.stream-cursor').count(),0);
  await page.getByRole('button',{name:'重新生成',exact:true}).click();
  assert.equal(await page.evaluate(()=>sent.filter(v=>v.action==='ask').at(-1).regenerate),'g1');
  assert(!await page.evaluate(()=>sent.some(v=>['addWork','sendAgentMessage','startTask'].includes(v.action))));
  await page.evaluate(()=>{
   receive({type:'desktopVoice',state:{enabled:true,running:true,stage:'listening',conversationOpen:true},events:[{
     wake:true,partial:true,preview:true,stage:'listening',turnId:'test-voice',transcript:'Spoken words'
   }]});
  });
  assert((await page.locator('#voiceCaption').innerText()).includes('Spoken words'));
  assert.equal(await page.locator('#question').inputValue(),'');
  assert(!((await page.locator('#messages').innerText()).includes('Spoken words')));
  await page.evaluate(()=>{
   const spoken={id:'g2',question:'Spoken words',answer:'',status:'generating',result:{}};
   const voiceFrame={type:'chatEvent',thread:'general',generationId:'g2',requestId:null};
   receive({...voiceFrame,event:'start',sequence:1,voiceTurnId:'test-voice',chat:{thread:'general',turns:[spoken]}});
   receive({...voiceFrame,event:'delta',sequence:2,text:'Your task has a plan.'});
  });
  assert(await page.locator('#voiceCaption').isHidden());
  assert.equal(await page.locator('#messages .msg.user').count(),1);
  assert((await page.locator('#messages').innerText()).includes('Your task has a plan.'));
  await page.evaluate(()=>{
   const taskProgress=[{title:'Review task',agent:'codex',status:'active',completed:1,total:2,percent:50,
     estimate:{minSeconds:60,maxSeconds:180,basis:'One test remains',source:'baseline'},steps:[{title:'Inspect',status:'completed'},{title:'Run check',status:'in_progress'}]},
     {title:'Blocked task',agent:'codex',status:'active',percent:null,estimate:null,etaStatus:'blocked'}];
   const result={text:'Your task has a plan.',taskProgress};
   receive({type:'chatEvent',event:'done',thread:'general',generationId:'g2',requestId:null,sequence:3,
     result:{...result,generationId:'g2',chat:{thread:'general',turns:[{id:'g2',question:'Spoken words',answer:result.text,status:'done',result}]}}});
  });
  assert.equal(await page.getByRole('progressbar',{name:'Checklist steps complete'}).getAttribute('aria-valuenow'),'50');
  const card=page.getByRole('region',{name:'Review task progress'});
  assert((await card.innerText()).includes('ETA · 1 min to 3 min · Low confidence'));
  assert((await page.getByRole('region',{name:'Blocked task progress'}).innerText()).includes('ETA · Waiting on a blocker'));
  await card.getByText('Remaining · 1').click();
  assert(await card.getByText('Run check').isVisible());
  assert.equal(await card.getByText('Inspect',{exact:true}).count(),0);
  await page.reload();
  await page.evaluate(()=>{
   setHudState(true);
   receive({type:'answer',action:'chatHistory',chat:{thread:'motchi-general-chat',memo:'',
    turns:[{id:'saved',question:'Saved question',answer:'Saved answer',status:'done'}]}});
  });
  await page.getByRole('button',{name:'Clear history',exact:true}).click();
  await page.getByRole('dialog',{name:'Clear General Chat history?'}).getByRole('button',{name:'Cancel'}).click();
  assert(!await page.evaluate(()=>sent.some(v=>v.action==='clearChatHistory')));
  await page.getByRole('button',{name:'Clear history',exact:true}).click();
  await page.getByRole('dialog',{name:'Clear General Chat history?'}).getByRole('button',{name:'Clear history'}).click();
  assert.equal(await page.evaluate(()=>sent.find(v=>v.action==='clearChatHistory').thread),'general');
  await page.evaluate(()=>{
   const thread='motchi-general-chat';
   receive({type:'answer',action:'clearChatHistory',chat:{thread,memo:'',turns:[],historyVersion:1}});
   receive({type:'answer',action:'chatHistory',chat:{thread,memo:'',historyVersion:0,
    turns:[{id:'old',question:'Should stay deleted',answer:'Stale',status:'done'}]}});
  });
  assert.equal(await page.locator('#messages .msg').count(),0);
  await page.evaluate(()=>receive({type:'answer',action:'chatHistory',chat:{thread:'motchi-general-chat',memo:'',historyVersion:1,
   turns:[{id:'hub-new',question:'Shared Hub question',answer:'Shared answer',status:'done'}]}}));
  assert((await page.locator('#messages').innerText()).includes('Shared Hub question'));
  assert.deepEqual(errors,[]);console.log('PASS: streaming, Stop, regeneration, live voice, history confirmation, and shared transcript');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
