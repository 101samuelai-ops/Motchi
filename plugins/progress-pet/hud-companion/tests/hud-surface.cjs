const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright'),assert=require('assert'),path=require('path'),fs=require('fs');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
 try{
  const page=await browser.newPage({viewport:{width:552,height:620}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{window.MOTCHI_HUD=true;window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:v=>sent.push(v)}}}});
  await page.goto('file://'+path.resolve(process.env.MOTCHI_HUD_ASSETS,'dialog.html'));await page.waitForSelector('.hud-island');
  await page.evaluate(()=>{
   receive({type:'snapshot',items:[{id:'test',title:'Motchi',cwd:'/fixture',status:'idle',questions:[],approvals:[],progress:{},checklist:{tasks:[]}}],selection:'test',uiPreferences:{appearance:'dark',animations:true}});
   conversations.set('test',[{role:'user',text:'What needs my attention?'},{role:'mochi',text:'Codex has finished the interface update. Your project questions and replies stay here with me.'}]);redrawMessages();renderPetSpeech();
   placeHud({expanded:true,externalHost:true,externalPet:true,dock:'right',look:{appearance:'dark',solidTransparency:.28,panelWidth:552}});
  });
  assert.equal(await page.locator('.shell').evaluate(el=>getComputedStyle(el).backgroundColor),'rgba(0, 0, 0, 0.72)');
  assert.equal(await page.locator('.shell').evaluate(el=>getComputedStyle(el).backdropFilter),'none');
  await page.getByLabel('Ask Motchi a question',{exact:true}).fill('Keep my unfinished answer');
  await page.evaluate(()=>{document.getElementById('question').setSelectionRange(5,9);placeHud({expanded:true,externalHost:true,externalPet:true,dock:'right',look:{appearance:'light',solidTransparency:.35,panelWidth:552}})});
  assert.equal(await page.locator('#question').inputValue(),'Keep my unfinished answer');
  assert.equal(await page.locator('#question').evaluate(el=>el.selectionStart),5);
  assert.equal(await page.locator('.shell').evaluate(el=>getComputedStyle(el).backgroundColor),'rgba(245, 245, 247, 0.65)');
  assert.equal(await page.locator('.shell').evaluate(el=>getComputedStyle(el).color),'rgb(28, 28, 30)');
  await page.evaluate(()=>receive({type:'snapshot',items,selection:'test',uiPreferences:{appearance:'dark',animations:true}}));
  assert.equal(await page.locator('body').getAttribute('data-theme'),'light'); // Active screen wins over global settings.
  fs.mkdirSync(process.env.MOTCHI_TEST_OUTPUT,{recursive:true});
  await page.screenshot({path:path.join(process.env.MOTCHI_TEST_OUTPUT,'bubble-light.png'),omitBackground:true});
  await page.evaluate(()=>{MotchiSurface.apply({appearance:'dark',solidTransparency:0});});
  assert.equal(await page.locator('.shell').evaluate(el=>getComputedStyle(el).backgroundColor),'rgb(0, 0, 0)');
  await page.evaluate(()=>{MotchiSurface.apply({appearance:'dark',solidTransparency:1});});
  assert.equal(await page.locator('.shell').evaluate(el=>getComputedStyle(el).backgroundColor),'rgba(0, 0, 0, 0)');
  await page.evaluate(()=>{MotchiSurface.apply({appearance:'dark',solidTransparency:.28});});
  await page.screenshot({path:path.join(process.env.MOTCHI_TEST_OUTPUT,'bubble-dark.png'),omitBackground:true});
  await page.evaluate(()=>openLocalSettings('appearance'));
  await page.getByRole('button',{name:'Open appearance settings',exact:true}).click();
  assert(await page.evaluate(()=>sent.some(s=>s.action==='openUnifiedSettings'&&s.section==='hud-display')));
  assert.deepEqual(errors,[]);console.log('PASS: HUD transparent/light/opaque grounds, no blur, live screen preference, retained composer draft/cursor and Display navigation');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
