/* Real shared store + actual native dialog; isolated from microphones and live hosts. */
const {chromium}=require('playwright');
const {spawnSync}=require('node:child_process');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../../..'),fixture=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-agent-ui-'));
function backend(request={}){
 const r=spawnSync(process.env.MOTCHI_TEST_PYTHON||'python3',[path.join(__dirname,'ui_fixture.py'),fixture],{input:JSON.stringify(request),encoding:'utf8'});
 assert.equal(r.status,0,r.stderr);return JSON.parse(r.stdout);
}
(async()=>{
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:chromium.executablePath()});const page=await browser.newPage({viewport:{width:570,height:650}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.exposeFunction('fixtureBackend',backend);
  await page.addInitScript(()=>{
   window.sent=[];window.webkit={messageHandlers:{dog:{postMessage:async v=>{
    sent.push(v);
    if(v.action==='settings'){receive({type:'answer',action:'settings',requestId:v.requestId,settings:{unfinishedOnly:true}});return;}
    if(['agentConfirmWork','agentDiscardWork','agentProposeWork','addChecklist','setChecklistDone','undoChecklistChange'].includes(v.action)){
     try{const r=await fixtureBackend(v);receive({type:'answer',...v,...r.result});receive(r.snapshot)}
     catch(e){receive({type:'answer',...v,error:String(e)})}
    }
   }}}};
  });
  await page.goto('file://'+path.join(root,'skills/completion-pet/scripts/dialog.html'));
  const initial=backend();await page.evaluate(snapshot=>{receive(snapshot);presentMochi({reduceMotion:true});},initial.snapshot);
  assert.match(await page.locator('#messages').innerText(),/Export is built/);
  await page.evaluate(snapshot=>receive(snapshot),initial.snapshot);
  assert.equal(await page.locator('#messages .msg').count(),1);
  assert.match(await page.locator('#currentProgress').innerText(),/50%/);
  assert.equal(backend({action:'fixturePickUp'}).result.length,0);
  await page.getByLabel('Edit work instruction').fill('Add export docs with examples');
  await page.evaluate(snapshot=>receive(snapshot),initial.snapshot);
  assert.equal(await page.getByLabel('Edit work instruction').inputValue(),'Add export docs with examples');
  await page.getByRole('button',{name:'Confirm & send',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#workDraft').textContent.includes('Queued'));
  const offered=backend({action:'fixturePickUp'}).result;
  assert.equal(offered.length,1);assert.equal(offered[0].body,'Add export docs with examples');
  assert.equal(backend({action:'fixturePickUp'}).result.length,0);
  await page.evaluate(snapshot=>receive(snapshot),backend().snapshot);
  assert.match(await page.locator('#workDraft').innerText(),/uncertain/);
  assert.equal(await page.getByRole('button',{name:'Confirm & send',exact:true}).count(),0);
  await page.getByRole('button',{name:'Close receipt',exact:true}).click();
  await page.evaluate(snapshot=>receive(snapshot),backend().snapshot);
  assert(await page.locator('#workDraft').isHidden());
  await page.locator('#settingsOpen').click();assert.equal(await page.locator('#settingsNav button').count(),7);
  await page.getByRole('tab',{name:'Connections',exact:true}).click();assert.match(await page.locator('#settingsPane').innerText(),/exact run/);
  await page.keyboard.press('Escape');
  assert.equal(await page.evaluate(()=>sent.filter(v=>v.action==='agentConfirmWork').length),1);
  assert.equal(await page.evaluate(()=>sent.filter(v=>v.action==='desktopVoice').length),0);
  assert.deepEqual(errors,[]);
  if(process.env.MOTCHI_UI_OUTPUT){fs.mkdirSync(process.env.MOTCHI_UI_OUTPUT,{recursive:true});await page.screenshot({path:path.join(process.env.MOTCHI_UI_OUTPUT,'agent-native.png')});}
  console.log('PASS: native agent answer, recorded progress, editable confirmed draft, one-time pickup, uncertainty and Settings');
 }finally{if(browser)await browser.close();fs.rmSync(fixture,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
