'use strict';
// Isolated real-Electron fixture; never captures audio or sends work to an agent.
const {_electron:electron}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const http=require('node:http');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');

(async()=>{
  const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-ui-'));
  const python=process.env.MOTCHI_PYTHON||'python3';
  fs.mkdirSync(path.join(root,'test-results'),{recursive:true});
  const code=`import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from store import Store
root=Path(sys.argv[2]);folder=root/'Motchi';folder.mkdir();s=Store(root/'state');s.allow_root(folder)
p=s.register({'project_path':str(folder)})
k=dict(project_id=p['id'],agent_id='codex',conversation_id='demo-chat',run_id='demo-run')
s.event('publish_plan',{**k,'event_id':'plan','sequence':0,'steps':[dict(id='design',title='Build the companion',status='completed'),dict(id='verify',title='Verify voice on both systems',status='in_progress')]})
s.event('record_update',{**k,'event_id':'history','messages':[dict(id='visible-1',role='assistant',text='Built the project dashboard. Human microphone checks remain open.')],'tasks':[dict(title='Project dashboard',acceptance='Dashboard renders',status='completed',evidence=dict(message_id='visible-1',quote='Built the project dashboard.',outcome='implemented')),dict(title='Human voice acceptance',acceptance='Wake and ask a question on both platforms',status='pending',priority='high',evidence=dict(message_id='visible-1',quote='Human microphone checks remain open.'))]})
s.propose_work({**k,'operation_id':'demo-draft','instruction':'Add tablet support'})
print(p['id'])`;
  const project=execFileSync(python,['-c',code,path.join(root,'service'),temp],{encoding:'utf8'}).trim();
  let requests=0;
  const server=http.createServer((req,res)=>{req.resume();req.on('end',()=>{requests++;res.setHeader('content-type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify({text:'The dashboard is built. Voice checks still need a real microphone trial on each platform.',project_id:project,intent:'answer'})}}]}));});});
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  let app;
  try{
    app=await electron.launch({executablePath:require('electron'),args:[root,'--state='+path.join(temp,'state'),'--python='+python,'--dev-skill='+path.resolve(root,'../marketplace/agensi/skill/motchi-project-companion/SKILL.md')]});
    const page=await app.firstWindow();const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.waitForFunction(()=>document.querySelectorAll('#project option').length===2);
    await page.evaluate(async({project,endpoint})=>{
      await window.motchi.invoke('settings',{automatic_checklists:false,reduce_motion:true,spoken_replies:false});
      await window.motchi.invoke('save-provider',{kind:'compatible',endpoint,model:'fixture'});
      await window.motchi.invoke('select',{project_id:project});
    },{project,endpoint:`http://127.0.0.1:${server.address().port}/v1/chat/completions`});
    await page.locator('#project').selectOption(project);
    await page.waitForFunction(()=>document.querySelector('#progress').textContent.includes('50%'));
    assert.equal(await page.locator('#dog').evaluate(n=>n.naturalWidth>0),true);
    await page.locator('#question').fill('What is complete?');await page.locator('#send').click();
    await page.waitForFunction(()=>document.querySelector('#messages').textContent.includes('dashboard is built'));
    assert.equal(requests,1);
    // Draft edits survive multiple 2-second refreshes and remain unsent.
    await page.locator('textarea[aria-label="Editable task draft"]').fill('Edited draft kept for review');
    await page.waitForTimeout(2300);
    assert.equal(await page.locator('textarea[aria-label="Editable task draft"]').inputValue(),'Edited draft kept for review');
    await page.locator('#project-tools > summary').click();
    assert.match(await page.locator('#checklist').innerText(),/Human voice acceptance/);
    assert.doesNotMatch(await page.locator('#checklist').innerText(),/Project dashboard/);
    await page.screenshot({path:path.join(root,'test-results/companion.png'),omitBackground:true});
    await page.locator('#settings-button').click();
    for(const section of ['general','voice','character','projects','connections','appearance','privacy']){
      await page.locator(`[data-section="${section}"]`).click();assert.ok((await page.locator('#settings-content').innerText()).length>0);
    }
    await page.locator('[data-section="voice"]').click();await page.screenshot({path:path.join(root,'test-results/settings.png'),omitBackground:true});
    await page.locator('#settings-close').click();
    const denied=await page.evaluate(async()=>{try{await window.motchi.invoke('arbitrary-shell',{command:'ignored'});return false;}catch{return true;}});
    assert.ok(denied);assert.deepEqual(errors,[]);
    assert.equal(await app.evaluate(({BrowserWindow})=>BrowserWindow.getAllWindows()[0].webContents.getLastWebPreferences().nodeIntegration),false);
    console.log('Real Electron UI passed: visual progress, unified answer, unfinished checklist, durable draft edit, seven Settings sections and IPC restrictions. Microphone stayed off.');
  }finally{
    if(app)await app.close();await new Promise(resolve=>server.close(resolve));fs.rmSync(temp,{recursive:true,force:true});
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
