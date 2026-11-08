'use strict';
// Launch the actual packaged app with its frozen service, never the source runtime.
// All data is synthetic and microphone access remains off.
const {_electron:electron}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');

(async()=>{
  const executable=process.argv[2];
  assert.ok(executable&&fs.existsSync(executable),'Pass the native packaged executable.');
  const root=path.resolve(__dirname,'..'),temp=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-packaged-'));
  const python=process.env.MOTCHI_PYTHON||'python3';
  const code=`import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from store import Store
root=Path(sys.argv[2]);folder=root/'Fixture';folder.mkdir();s=Store(root/'state');s.allow_root(folder)
print(s.register({'project_path':str(folder)})['id'])`;
  const project=execFileSync(python,['-c',code,path.join(root,'service'),temp],{encoding:'utf8'}).trim();
  let app;
  try{
    // A packaged build must ignore this development-only flag.
    app=await electron.launch({executablePath:path.resolve(executable),
      args:['--state='+path.join(temp,'state'),'--dev-skill='+path.join(temp,'missing-paid-skill.md')],timeout:60000});
    const page=await app.firstWindow();
    await page.waitForFunction(()=>document.querySelectorAll('#project option').length===2,null,{timeout:60000});
    assert.equal(await app.evaluate(({app})=>app.isPackaged),true);
    const settings=await page.evaluate(()=>window.motchi.invoke('ready'));
    assert.equal(settings.development,false);
    assert.equal(settings.microphone,false);
    assert.equal(await page.locator('#dog').evaluate(n=>n.naturalWidth>0),true);
    await page.locator('#project').selectOption(project);
    await page.waitForFunction(()=>/unknown/i.test(document.querySelector('#progress').textContent));
    const paused=await page.evaluate(()=>window.motchi.invoke('microphone',{enabled:false}));
    assert.equal(paused.enabled,false); // Also exercises the frozen dynamic voice import.
    await page.locator('#settings-button').click();
    await page.locator('[data-section="connections"]').click();
    assert.ok((await page.locator('#settings-content').innerText()).length>0);
    fs.mkdirSync(path.join(root,'test-results'),{recursive:true});
    await page.screenshot({path:path.join(root,'test-results','packaged-'+process.platform+'.png'),omitBackground:true});
    console.log('Native packaged app passed: frozen project service, unknown progress, dog artwork, Settings, microphone Pause and disabled development skill.');
  }finally{
    if(app)await app.close();
    fs.rmSync(temp,{recursive:true,force:true});
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
