/* Synthetic project clarifications in the actual Motchi page; no live owner. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
 try{
  const page=await browser.newPage({viewport:{width:480,height:650}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html'));
  await page.waitForSelector('.hud-island');
  const items=['alpha','beta'].map(id=>({id,title:id==='alpha'?'Continue Motchi setup':'Motchi development',cwd:'/fixture/'+id,status:'idle',questions:[],approvals:[],progress:{},checklist:{tasks:[]}}));
  await page.evaluate(items=>{receive({type:'snapshot',items,selection:'alpha'});setHudState(true);submit('Agent HUD');},items);
  const first=await page.evaluate(()=>sent.filter(s=>s.action==='ask').at(-1));
  const choice={scope:'choice',text:'Which project do you mean? Choose one below, or say its name or number.',clarificationId:'fixture-choice',choices:[{id:'p-alpha',name:'Continue Motchi setup'},{id:'p-beta',name:'Motchi development'}]};
  await page.evaluate(({first,choice})=>receive({type:'answer',...first,...choice}),{first,choice});
  await page.getByRole('button',{name:'2. Motchi development',exact:true}).click();
  const second=await page.evaluate(()=>sent.filter(s=>s.action==='ask').at(-1));
  assert.equal(second.projectChoice,'p-beta');assert.equal(second.clarificationId,'fixture-choice');assert.equal(second.selection,'alpha');
  await page.evaluate(r=>receive({type:'answer',...r,routedSelection:'beta',scope:'project',text:'Agent HUD keeps the conversation beside Motchi.'}),second);
  assert((await page.locator('#messages').innerText()).includes('Agent HUD keeps'));
  await page.evaluate(choice=>receiveVoice({turnId:'voice-fixture',heard:'Agent HUD',selection:'beta',...choice}),choice);
  assert.equal(await page.getByRole('button',{name:'1. Continue Motchi setup',exact:true}).count(),1);
  await page.screenshot({path:path.join(output,'project-choice.png')});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),480);
  assert(!await page.evaluate(()=>sent.some(s=>['replyQuestion','decideApproval','startTask','sendTurn'].includes(s.action))));
  assert.deepEqual(errors,[]);console.log('PASS: typed and voice project choices render; click binds exact question/project; no work, agent reply or approval is sent.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
