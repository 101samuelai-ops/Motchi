const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert/strict');
(async()=>{const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});try{
 const page=await browser.newPage({viewport:{width:480,height:650}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}}});
 await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html'));await page.waitForSelector('.hud-island');await page.evaluate(()=>setHudState(true));
 await page.getByRole('textbox',{name:'Ask Motchi a question',exact:true}).fill('打开 Motchi Hub');await page.getByRole('button',{name:'Ask ↑',exact:true}).click();
 const request=await page.evaluate(()=>sent.find(v=>v.action==='ask'));assert.equal(request.text,'打开 Motchi Hub');assert.equal(request.conversationScope,'open');assert(!request.selection);
 await page.evaluate(r=>receive({type:'answer',...r,scope:'general',text:'正在打开 Motchi Hub。',answerSource:'localUI'}),request);
 assert((await page.locator('#messages').textContent()).includes('正在打开 Motchi Hub。'));assert.deepEqual(errors,[]);
 console.log('PASS: local command submission and answer before project discovery; no live model or task');
 }finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
