/* Actual Windows WebView2 in the packaged native host. No account/model sends. */
const {spawn,spawnSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(path.resolve('prepared/node_modules/@playwright/test'));
(async()=>{
 const directory=path.resolve(process.argv[2]);const installers=fs.readdirSync(directory).filter(n=>n.endsWith('.exe'));assert.equal(installers.length,1);
 const installRoot=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'Motchi native test '));
 // WebView2 150+ ignores user env/HKCU flags on elevated GitHub runners.
 // Scope the documented machine policy to this test executable on the disposable VM.
 // https://github.com/MicrosoftEdge/WebView2Feedback/issues/5645
 const testPolicy=process.env.GITHUB_ACTIONS==='true'&&process.platform==='win32';
 const policyKey='HKLM\\Software\\Policies\\Microsoft\\Edge\\WebView2\\AdditionalBrowserArguments';
 if(testPolicy){const result=spawnSync('reg',['add',policyKey,'/v','Motchi HUD.exe','/t','REG_SZ','/d','--remote-debugging-port=9327','/f']);assert.equal(result.status,0,'CI WebView test policy unavailable')}
 process.env.WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-debugging-port=9327';
 process.env.WEBVIEW2_USER_DATA_FOLDER=path.join(installRoot,'webview-test-profile');
 const install=spawnSync(path.join(directory,installers[0]),['/S','/D='+installRoot],{timeout:120000,windowsVerbatimArguments:true});assert.equal(install.status,0,'Windows installer failed');
 const executable=path.join(installRoot,'Motchi HUD.exe');assert(fs.existsSync(executable),'Installed native executable missing: '+JSON.stringify(fs.readdirSync(installRoot)));
 const replacement=process.env.MOTCHI_WINDOWS_SMOKE_WORKBENCH;
 if(replacement){
  const destination=path.join(installRoot,'motchi-workbench');
  assert(fs.existsSync(path.join(replacement,'motchi-workbench.exe')),'Replacement workbench missing');
  fs.renameSync(destination,path.join(installRoot,'original-workbench'));
  fs.cpSync(replacement,destination,{recursive:true});
  console.log('Testing the existing installer with a replacement workbench.');
 }
 // The enquiry below exercises a machine without Codex CLI. Keep the
 // runner's tools available to this test process and its fixture peer.
 const hostEnvironment=Object.fromEntries(Object.entries(process.env).filter(([key])=>key.toUpperCase()!=='PATH'));
 const windowsRoot=process.env.SystemRoot||'C:\\Windows';
 hostEnvironment.Path=[path.join(windowsRoot,'System32'),windowsRoot].join(path.delimiter);
 const child=spawn(executable,[],{cwd:installRoot,env:hostEnvironment,stdio:['ignore','pipe','pipe']});
 const binary=path.join(installRoot,'motchi-workbench','motchi-workbench.exe');
 assert(fs.existsSync(binary),'Installed workbench missing');
 const project=path.join(installRoot,'verification-project');
 const peer=action=>{const result=spawnSync('python',['plugins/progress-pet/hud-companion/tests/windows_fixture.py',binary,project,action],{encoding:'utf8',timeout:60000});assert.equal(result.status,0,result.stderr);return JSON.parse(result.stdout)};
 let startupLog='';child.stdout.on('data',data=>startupLog+=data);child.stderr.on('data',data=>startupLog+=data);child.on('error',error=>startupLog+=String(error));
 let browser,page;
 try {
  for(let n=0;n<50;n++){try{browser=await chromium.connectOverCDP('http://127.0.0.1:9327',{timeout:2000});break}catch{await new Promise(r=>setTimeout(r,400))}}
  assert(browser,'Native WebView2 did not expose its test session');
  for(let n=0;n<30;n++){page=browser.contexts().flatMap(c=>c.pages()).find(p=>!p.url().includes('surface=hud'));if(page)break;await new Promise(r=>setTimeout(r,400))}
  assert(page,'Native settings window missing');
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const workspace=page.getByRole('region',{name:'Conversation workspace'});
  const openMode=async name=>{
   const mb=page.getByRole('button',{name:'Motchi Mailbox & Sign-in',exact:true});
   if(await mb.getAttribute('aria-pressed')!=='true'){await mb.click();}
   await page.getByRole('navigation',{name:'Motchi workspace'}).getByRole('button',{name,exact:true}).click();
  };
  await page.waitForLoadState('domcontentloaded');
  const skipLogin=page.getByRole('button',{name:'Skip for now',exact:true});
  await Promise.race([
    workspace.waitFor({state:'visible',timeout:15000}),
    skipLogin.waitFor({state:'visible',timeout:15000}).then(()=>skipLogin.click()),
  ]).catch(()=>{});
  await workspace.waitFor();
  await page.getByRole('textbox',{name:'Message Motchi'}).fill('Does this remain independent?');
  await page.getByRole('button',{name:'Ask Motchi',exact:true}).click();
  const setupMessage='Install Codex CLI and sign in using its official login.';
  try {
   await page.getByText(setupMessage,{exact:true}).waitFor();
  } catch (error) {
   const database=path.join(hostEnvironment.LOCALAPPDATA||process.env.LOCALAPPDATA,'Motchi','agents','conversations.sqlite3');
   const readback=spawnSync('python',['-c',
    'import sqlite3, sys; from pathlib import Path; c = sqlite3.connect(Path(sys.argv[1]).as_uri() + "?mode=ro", uri=True); print(ascii(c.execute("SELECT status, result FROM chat_turns WHERE question = ? ORDER BY seq DESC LIMIT 1", ("Does this remain independent?",)).fetchone()))',
    database],{encoding:'utf8',timeout:5000});
   console.error('Saved test enquiry:',readback.stdout||readback.stderr||'unavailable');
   throw error;
  }
  await page.reload();
  await workspace.locator('.motchi-user-turn').getByText('Does this remain independent?',{exact:true}).waitFor();
  await page.getByText(setupMessage,{exact:true}).waitFor();
  await openMode('Paper planes');
  await page.getByText('No reachable destination.',{exact:false}).waitFor();
  await page.getByPlaceholder('Add this detail to the task…').fill('Persist my unsent instruction');
  await page.reload();
  await openMode('Paper planes');
  assert.equal(await page.getByPlaceholder('Add this detail to the task…').inputValue(),'Persist my unsent instruction');
  const hud=browser.contexts().flatMap(c=>c.pages()).find(p=>p.url().includes('surface=hud'));
  assert(hud,'Native HUD window missing');
  await hud.locator('.motchi-husky').waitFor();
  await openMode('Agents & roles');
  await workspace.waitFor({state:'hidden'});
  const compactOpened=page.context().waitForEvent('page',{timeout:15000});
  await hud.getByRole('button',{name:'Talk with Motchi',exact:true}).click();
  const compact=await compactOpened;
  await compact.waitForURL(url=>url.searchParams.get('window')==='motchi-bubble'
    && url.searchParams.get('thread')==='motchi-general-chat');
  await compact.locator('.motchi-workbench.is-bubble').getByRole('textbox',{name:'Message Motchi'}).waitFor();
  await compact.getByText('Does this remain independent?',{exact:true}).waitFor();
  assert.equal(await workspace.count(),0);
  await compact.close();
  await page.locator('nav[aria-label="Settings"] button').filter({hasText:/^Motchi$/}).click();
  const fixture=peer('seed');
  await page.getByText('codex asks',{exact:false}).waitFor();
  await page.getByRole('button',{name:'Keep working',exact:true}).click();
  await page.getByRole('button',{name:'Reply through Motchi',exact:true}).click();
  await page.getByText('codex asks',{exact:false}).waitFor({state:'hidden'});
  assert(peer('answer').originalQuestionAnswered);
  await openMode('Paper planes');
  await page.getByLabel('Destination',{exact:true}).selectOption(fixture.mailbox);
  await page.getByLabel('Additional instruction',{exact:true}).fill('Add a shortcut');
  await page.getByRole('button',{name:'Save editable draft',exact:true}).click();
  await page.getByLabel('Edit queued instruction').fill('Add keyboard navigation');
  await page.getByRole('button',{name:'Save edit',exact:true}).click();
  await page.getByRole('button',{name:'Send paper plane'}).click();
  await page.locator('.is-flying').waitFor();
  await page.getByRole('status').filter({hasText:'queued'}).waitFor();
  peer('return');
  await page.getByRole('button',{name:'Check reply',exact:true}).click();
  await page.getByText('Windows fixture received the instruction',{exact:true}).first().waitFor();
  await page.getByRole('status').filter({hasText:'replied'}).waitFor();
  await openMode('Overview');
  await page.getByText('Windows fixture received the instruction',{exact:false}).waitFor();
  await page.getByRole('button',{name:'Agents & roles',exact:true}).first().click();
  await page.locator('nav.agents-list button').filter({hasText:'Codex'}).click();
  const rolesToggle=page.getByRole('button',{name:/Agent Roles/});
  if(await rolesToggle.isVisible({timeout:2000}).catch(()=>false)){await rolesToggle.click();}
  await page.getByLabel('Motchi coordinator',{exact:true}).selectOption('codex');
  await page.getByRole('button',{name:'Use suggested roles',exact:true}).click();
  await page.getByRole('button',{name:'Save coordinator & roles',exact:true}).click();
  await page.getByRole('status').filter({hasText:'Coordinator and roles saved.'}).waitFor();
  assert.equal(await page.locator('nav[aria-label="Settings"] button').filter({hasText:/^Agent roles$/}).count(),0);
  await page.locator('nav[aria-label="Settings"] button').filter({hasText:/^Motchi$/}).click();
  await openMode('Overview');
  await page.getByLabel('Task project',{exact:true}).selectOption(fixture.route.project_id);
  await page.getByLabel('Task for Motchi',{exact:true}).fill('Build the sample page');
  await page.getByRole('button',{name:'Send task',exact:true}).click();
  await page.getByRole('status').filter({hasText:'sent to codex for Developer'}).waitFor();
  assert(peer('task').roleTaskReceived);
  await page.getByText('Motchi is monitoring Build the sample page',{exact:false}).waitFor();
  assert(peer('finish').completedPlan);
  await page.getByText('Build the sample page is finished',{exact:false}).waitFor();
  await page.screenshot({path:'test-results/windows-native-routing.png'});
  await openMode('Paper planes');
  fs.mkdirSync('test-results',{recursive:true});
  await page.screenshot({path:'test-results/windows-native-workbench.png'});
  assert.deepEqual(errors,[]);
  fs.writeFileSync('test-results/windows-native.json',JSON.stringify({nativeWindow:true,productionMode:true,webview2:true,dockOpensCompactGeneralChat:true,savedDraft:true,enquiryFailureRetained:true,originalQuestionAnswered:true,editedPaperPlaneRoundTrip:true,replyInCentralUpdates:true,rolesInAgents:true,roleTaskDelivered:true,taskLifecycleAnnouncements:true,errors}));
 }catch(error){fs.mkdirSync('test-results',{recursive:true});fs.writeFileSync('test-results/windows-startup.json',JSON.stringify({exitCode:child.exitCode,signalCode:child.signalCode,output:startupLog}));const processes=spawnSync('powershell',['-NoProfile','-Command',"Get-CimInstance Win32_Process | Where-Object {$_.Name -match 'Motchi|msedgewebview2'} | Select-Object Name,ProcessId,CommandLine | ConvertTo-Json"],{encoding:'utf8'});fs.writeFileSync('test-results/windows-processes.json',processes.stdout||processes.stderr||'');if(page){await page.screenshot({path:'test-results/windows-failure.png'}).catch(()=>{});fs.writeFileSync('test-results/windows-failure.html',await page.content().catch(()=>''));fs.writeFileSync('test-results/windows-accessibility.txt',await page.locator('body').ariaSnapshot().catch(error=>String(error)))}throw error}finally{if(browser)await browser.close();child.kill();if(testPolicy)spawnSync('reg',['delete',policyKey,'/v','Motchi HUD.exe','/f'])}
})().catch(e=>{console.error(e);process.exitCode=1});
