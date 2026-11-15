/* Isolated notification surface: no agent, native window or microphone IO. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const output=process.env.MOTCHI_TEST_OUTPUT;fs.mkdirSync(output,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
 try{
  const page=await browser.newPage({viewport:{width:350,height:160}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}}});
  await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'notice.html'));
  const notice={id:'exact-notice',selection:'exact-chat',agentSource:'codex',agentName:'Codex',title:'Website refresh',kind:'complete',message:'Updated the mobile layout and verified the navigation. The result is ready to review.'};
  await page.evaluate(n=>showNotice(n),notice);
  assert.equal(await page.getByRole('status').count(),1);assert.equal(await page.getByRole('img',{name:'Codex',exact:true}).count(),1);
  assert.equal(await page.locator('#agent').textContent(),'Motchi · Codex');assert.equal(await page.locator('#kind').textContent(),'Turn finished');
  assert.equal(await page.locator('textarea,input,.dog,.rest-pet').count(),0);
  assert.deepEqual(await page.evaluate(()=>sent.filter(s=>s.action!=='noticeHover')), [{action:'noticeReady'}]);
  await page.waitForTimeout(250);await page.screenshot({path:path.join(output,'codex-completion.png'),omitBackground:true});
  await page.getByRole('button',{name:'Open conversation'}).click();
  assert.deepEqual(await page.evaluate(()=>sent.find(s=>s.action==='noticeOpen')),{action:'noticeOpen',id:'exact-notice'});
  await page.getByRole('button',{name:'Dismiss notification'}).click();assert.equal(await page.evaluate(()=>sent.at(-1).action),'noticeDismiss');
  await page.evaluate(n=>showNotice({...n,id:'monitor',kind:'monitor',agentSource:'claude',agentName:'Claude Code',message:'Motchi is following this agent’s work.'}),notice);
  assert.equal(await page.getByRole('img',{name:'Claude Code',exact:true}).count(),1);
  assert.equal(await page.locator('#kind').textContent(),'Monitoring');
  await page.screenshot({path:path.join(output,'claude-monitoring.png'),omitBackground:true});
  await page.evaluate(()=>showNotice({id:'safe',agentName:'Unknown agent',title:'<img src=x onerror=alert(1)>',message:'<script>alert(1)</script>',kind:'update'}));
  assert.equal(await page.locator('#title img,#message script').count(),0);assert.equal(await page.getByRole('button',{name:'Open conversation'}).count(),0);
  await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('.notice').evaluate(e=>getComputedStyle(e).animationName),'none');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),350);assert.equal(await page.evaluate(()=>document.documentElement.scrollHeight),160);
  assert.deepEqual(errors,[]);console.log('PASS: compact attributed notice, real provider icons, no automatic open/input, explicit exact-notice open/dismiss, safe text and reduced motion');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
