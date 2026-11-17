/* Actual Windows WebView2 in the packaged native host. No account/model sends. */
const {spawn,spawnSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(path.resolve('prepared/node_modules/@playwright/test'));
(async()=>{
 const directory=path.resolve(process.argv[2]);const installers=fs.readdirSync(directory).filter(n=>n.endsWith('.exe'));assert.equal(installers.length,1);
 const installRoot=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'Motchi native test '));
 const install=spawnSync(path.join(directory,installers[0]),['/S','/D='+installRoot],{timeout:120000,windowsVerbatimArguments:true});assert.equal(install.status,0,'Windows installer failed');
 const executable=path.join(installRoot,'Motchi HUD.exe');assert(fs.existsSync(executable),'Installed native executable missing: '+JSON.stringify(fs.readdirSync(installRoot)));
 const child=spawn(executable,['--demo'],{env:{...process.env,WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS:'--remote-debugging-port=9327'},stdio:'ignore'});
 let browser;
 try {
  for(let n=0;n<50;n++){try{browser=await chromium.connectOverCDP('http://127.0.0.1:9327');break}catch{await new Promise(r=>setTimeout(r,400))}}
  assert(browser,'Native WebView2 did not expose its test session');
  let page;
  for(let n=0;n<30;n++){page=browser.contexts().flatMap(c=>c.pages()).find(p=>!p.url().includes('surface=hud'));if(page)break;await new Promise(r=>setTimeout(r,400))}
  assert(page,'Native settings window missing');
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.getByRole('button',{name:'Motchi',exact:true}).click();
  await page.getByRole('heading',{name:'Talk with Motchi'}).waitFor();
  await page.getByRole('button',{name:'Enquiries',exact:true}).click();
  await page.getByPlaceholder('What changed? Why is this blocked?').fill('Does this remain independent?');
  await page.getByRole('button',{name:'Ask Motchi',exact:true}).click();
  await page.getByText('Install Codex CLI and sign in using its official login, then send a new enquiry. Your question is saved.',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Paper planes',exact:true}).click();
  await page.getByText('No reachable destination.',{exact:false}).waitFor();
  await page.getByPlaceholder('Add this detail to the task…').fill('Persist my unsent instruction');
  await page.reload();
  await page.getByRole('button',{name:'Motchi',exact:true}).click();
  await page.getByRole('button',{name:'Paper planes',exact:true}).click();
  assert.equal(await page.getByPlaceholder('Add this detail to the task…').inputValue(),'Persist my unsent instruction');
  const hud=browser.contexts().flatMap(c=>c.pages()).find(p=>p.url().includes('surface=hud'));
  assert(hud,'Native HUD window missing');
  await hud.locator('.motchi-husky').waitFor();
  for(let n=0;n<2;n++){
   await page.getByRole('button',{name:'Accounts & quotas',exact:true}).click();
   await page.getByRole('heading',{name:'Talk with Motchi'}).waitFor({state:'hidden'});
   await hud.getByRole('button',{name:'Talk with Motchi',exact:true}).click();
   await page.getByRole('heading',{name:'Talk with Motchi'}).waitFor();
  }
  fs.mkdirSync('test-results',{recursive:true});
  await page.screenshot({path:'test-results/windows-native-workbench.png'});
  assert.deepEqual(errors,[]);
  fs.writeFileSync('test-results/windows-native.json',JSON.stringify({nativeWindow:true,webview2:true,repeatHuskyClick:true,savedDraft:true,enquiryFailureRetained:true,errors}));
 }finally{if(browser)await browser.close();child.kill()}
})().catch(e=>{console.error(e);process.exitCode=1});
