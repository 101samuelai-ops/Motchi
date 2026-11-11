/* Agent identity fixtures; neither microphone capture nor agent execution is started. */
const assert=require('assert'),path=require('path'),fs=require('fs');
const {identify,groups}=require('../hud-agents.js');
const codex={id:'c1',threadId:'c1',title:'Claude Code migration',status:'active'};
const claude={id:'a1',agentConnected:true,agentContext:{agent_id:'claude-code'},title:'Motchi',status:'idle'};
const cursor={id:'b1',agentConnected:true,agentContext:{agent_id:'cursor'},status:'idle'};
assert.equal(identify(codex).id,'codex','Project title does not determine the agent');
assert.equal(identify({id:'folder',title:'Codex',status:'folder'}),null,'A folder alone does not imply an agent');
assert.equal(identify({...codex,agentConnected:true,agentContext:{agent_id:'custom-host'}}).id,'custom-host','Supplied MCP identity wins over a thread marker');
assert.equal(identify({...claude,agentContext:{agent_id:'Claude Code'}}).name,'Claude Code');
assert.equal(identify({...claude,agentContext:{agent_id:'__proto__'}}).file,null);
assert.deepEqual(groups([codex,{...codex,id:'c2'},codex,claude,cursor],'b1').map(g=>[g.id,g.count]),[['cursor',1],['codex',2],['claude',1]]);
assert.equal(groups([claude,{...cursor,questions:[{id:'q'}]}],null)[0].id,'cursor','Unselected attention is ordered first');

(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS;if(!assets)throw Error('Set MOTCHI_HUD_ASSETS to staged app Resources');
 const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:128,height:64}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  await page.goto('file://'+path.resolve(assets,'dialog.html'));await page.waitForFunction(()=>window.MOTCHI_HUD_AGENTS&&window.MOTCHI_AGENT_ARTWORK);
  async function snapshot(items,selection){await page.evaluate(data=>receive({type:'snapshot',...data}),{items,selection});}
  await snapshot([codex,{id:'folder',title:'Cursor',status:'folder'}],'c1');
  assert(!await page.locator('#hudAgentLabel').isVisible());assert(!await page.locator('#hudStatus').isVisible());
  assert.equal(await page.locator('#hudAgentLabel').textContent(),'Codex');assert.equal(await page.locator('.hud-agent-icon').count(),1);
  assert.equal(await page.locator('.hud-agent-icon').getAttribute('aria-label'),'Codex');
  assert(await page.locator('.hud-agent-icon').evaluate(e=>e.style.maskImage.startsWith('url("data:image/png;base64,')));
  // Every embedded icon decodes; restricted character sprites are not in the inventory.
  const marks=await page.evaluate(async()=>{
    const keys=Object.keys(MOTCHI_AGENT_ARTWORK);
    const decoded=await Promise.all(keys.map(key=>new Promise(resolve=>{const image=new Image();image.onload=()=>resolve(image.naturalWidth>0);image.onerror=()=>resolve(false);image.src=MOTCHI_AGENT_ARTWORK[key];})));
    return {keys,decoded};
  });assert.equal(marks.keys.length,30);assert(marks.decoded.every(Boolean));assert(!marks.keys.some(k=>k.includes('clawd')));
  fs.mkdirSync('work/hud-review',{recursive:true});
  await page.screenshot({path:'work/hud-review/agent-codex-rest.png',omitBackground:true});
  await page.setViewportSize({width:176,height:64});await snapshot([codex,claude,cursor],'a1');
  assert.equal(await page.locator('#hudAgentLabel').textContent(),'Claude Code');
  assert.equal(await page.locator('.hud-agent-icon').count(),3);assert(!(await page.locator('#hudAgentCount').isVisible()));
  assert((await page.locator('.hud-drag').getAttribute('title')).includes('Codex · 1 tracked chat'));
  await page.screenshot({path:'work/hud-review/agent-multiple-rest.png',omitBackground:true});
  await page.setViewportSize({width:64,height:176});await page.evaluate(()=>placeHud({dock:'left',expanded:false,x:0,y:0}));
  for(const selector of ['.hud-agent-row','#hudAgentMarks']){
    const box=await page.locator(selector).boundingBox();assert(box&&box.x>=0&&box.x+box.width<=64&&box.y>=0&&box.y+box.height<=176,selector+' stays inside vertical island');
  }
  await page.locator('.hud-drag').click();assert.equal(await page.evaluate(()=>sent.at(-1).action),'hudDrag');
  await page.screenshot({path:'work/hud-review/agent-multiple-side.png',omitBackground:true});
  await snapshot([{...claude,agentContext:{agent_id:'<img onerror=alert(1)>'}}],'a1');
  assert.equal(await page.locator('.hud-agent-icon.generic').count(),1);assert.equal(await page.locator('#hudAgentLabel img').count(),0);
  await snapshot([],null);assert.equal(await page.locator('#hudAgentLabel').textContent(),'No agents yet');assert.equal(await page.locator('.hud-agent-icon').count(),0);
  assert.deepEqual(errors,[]);
  console.log('Agent grouping, actual metadata, selected/attention order, all icon decoding, multiple-agent layout and safe fallback passed');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
