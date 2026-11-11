/* Shipped UI at native docking sizes; fixtures only, no microphone or agent work. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),path=require('path'),assert=require('assert'),fs=require('fs');
(async()=>{
 const assets=process.env.MOTCHI_HUD_ASSETS;if(!assets)throw Error('Set MOTCHI_HUD_ASSETS to staged app Resources');
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try {
  const page=await browser.newPage({viewport:{width:292,height:72},colorScheme:'dark'}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}};});
  await page.goto('file://'+path.resolve(assets,'dialog.html'));await page.waitForSelector('.hud-island');
  await page.evaluate(()=>receive({type:'snapshot',selection:'fixture',items:[{id:'fixture',threadId:'fixture',title:'Motchi',status:'active',cwd:'/fixture',questions:[],approvals:[]}]}));
  fs.mkdirSync('work/hud-review',{recursive:true});
  async function onScreen(selector){
   const box=await page.locator(selector).boundingBox(),size=page.viewportSize();
   assert(box&&box.x>=0&&box.y>=0&&box.x+box.width<=size.width&&box.y+box.height<=size.height,`${selector} is on screen: ${JSON.stringify(box)}`);
   return box;
  }
  for(const dock of ['left','right','top','bottom','free']){
   const side=['left','right'].includes(dock);
   await page.setViewportSize(side?{width:72,height:292}:{width:292,height:72});
   await page.evaluate(dock=>placeHud({dock,expanded:false,x:0,y:0}),dock);
   const island=await onScreen('.hud-island');assert.equal(island.width,side?56:276);assert.equal(island.height,side?276:56);
   assert(!await page.locator('.shell').isVisible());
   for(const control of ['.rest-pet','.hud-drag','#hudMic','#hudHide'])await onScreen(control);
   await page.locator('.hud-drag').click();assert.equal(await page.evaluate(()=>sent.at(-1).action),'hudDrag');
   await page.locator('#hudMic').click();assert.equal(await page.evaluate(()=>sent.at(-1).action),'desktopVoice');
   await page.locator('#hudHide').click();assert.equal(await page.evaluate(()=>sent.at(-1).action),'hudHide');
   await page.locator('.rest-pet').click();assert.equal(await page.evaluate(()=>sent.at(-1).action),'hudExpand');
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),page.viewportSize().width,'Resting layout has no horizontal overflow');
   assert.equal(await page.evaluate(()=>document.documentElement.scrollHeight),page.viewportSize().height,'Resting layout has no vertical overflow');
   await page.screenshot({path:`work/hud-review/dock-${dock}-rest.png`,omitBackground:true});
   await page.setViewportSize({width:side?552:480,height:620});
   const state={dock,expanded:true,x:dock==='right'?480:0,y:dock==='bottom'?548:side?160:0,above:dock==='bottom'};
   await page.evaluate(state=>placeHud(state),state);await page.waitForTimeout(350);
   const bar=await onScreen('.hud-island'),shell=await onScreen('.shell');
   if(dock==='left')assert(bar.x+bar.width<shell.x,'Left dock bubble opens inward');
   else if(dock==='right')assert(shell.x+shell.width<bar.x,'Right dock bubble opens inward');
   else if(dock==='bottom')assert(shell.y+shell.height<bar.y,'Bottom dock bubble opens upward');
   else assert(bar.y+bar.height<shell.y,'Horizontal bubble opens below');
   await onScreen('.composer');
   await page.getByLabel('Ask Motchi a question',{exact:true}).fill('项目还有什么要完成？');
   await page.getByRole('button',{name:'Ask ↑',exact:true}).click();
   const request=await page.evaluate(()=>sent.filter(x=>x.action==='ask').at(-1));assert.equal(request.selection,'fixture');
   await page.evaluate(r=>receive({type:'answer',...r,text:'Next, check the docked conversation on your Mac. The wider release checks remain open.'}),request);
   await page.screenshot({path:`work/hud-review/dock-${dock}-chat.png`,omitBackground:true});
  }
  await page.setViewportSize({width:480,height:620});
  await page.evaluate(()=>placeHud({dock:'free',above:true,expanded:true,x:188,y:548}));
  const freeBar=await onScreen('.hud-island'),freeShell=await onScreen('.shell');
  assert(freeShell.y+freeShell.height<freeBar.y,'Low floating bar remains outside the conversation');
  await page.evaluate(()=>placeHud({dock:'right',expanded:true,x:480,y:0}));
  await page.setViewportSize({width:552,height:620});
  await page.getByRole('button',{name:'Motchi settings',exact:true}).click();
  await onScreen('.settings-layer');await page.getByRole('button',{name:'Reset island position',exact:true}).click();
  assert.equal(await page.evaluate(()=>sent.at(-1).action),'hudReset');
  await page.emulateMedia({colorScheme:'light',reducedMotion:'reduce'});
  await page.screenshot({path:'work/hud-review/dock-settings.png',omitBackground:true});
  assert.deepEqual(errors,[]);
  console.log('Four-edge docking, detachment layout, inward bubbles, controls, Chinese typing and Settings passed');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
