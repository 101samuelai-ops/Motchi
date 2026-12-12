// Exercise the actual dock component; the native bridge never touches a live app.
const fs=require('fs'),path=require('path'),os=require('os'),assert=require('assert/strict');
const {createRequire}=require('module');
(async()=>{
 const build=path.resolve(process.env.MOTCHI_PREPARED_SOURCE);
 const requireBuild=createRequire(path.join(build,'src/apps/desktop/package.json'));
 const {createServer}=await import(requireBuild.resolve('vite'));
 const {chromium}=requireBuild(path.join(build,'node_modules/@playwright/test'));
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-dock-open-'));
 const here=path.resolve(__dirname,'..');
 for(const [from,to] of [['upstream-overlay/MotchiDock.tsx','MotchiDock.tsx'],['motion/motchi-pet.js','motchi-pet.js']])fs.copyFileSync(path.join(here,from),path.join(root,to));
 fs.writeFileSync(path.join(root,'tauri.ts'),`export const isTauri=()=>true;export const getCurrentWindow=()=>({label:'hud-test'});export const invoke=async(_command:any,body:any)=>{const m=body.params.method;if(m==='motchi.anchor'){if(!window.receivedAnchor)await new Promise(resolve=>window.releaseAnchor=resolve);return {...window.fixture};}if(m!=='motchi.open')throw Error('Unexpected window request: '+m);if(body.params.params.fromDock!==true)throw Error('Missing dock origin');window.opens++;if(window.mode==='hang')return new Promise((resolve,reject)=>window.pending.push({resolve,reject}));if(window.mode==='reject')throw Error('Connection unavailable');if(window.mode==='workbench')return {workbench:true};return window.mode==='windows'?{bubble:true}:{requested:true};};`);
 fs.writeFileSync(path.join(root,'bot.tsx'),'export const BotMark=()=>null;');
 fs.writeFileSync(path.join(root,'index.html'),'<body style="margin:0"><div class="hud-resting-strip" style="position:absolute;top:90px;left:160px;width:48px;height:250px"></div><div id="root"></div><script type="module" src="/main.tsx"></script></body>');
 fs.writeFileSync(path.join(root,'main.tsx'),`import React from 'react';import {createRoot} from 'react-dom/client';import {MotchiDock} from './MotchiDock';window.opens=0;window.receivedAnchor=false;window.pending=[];window.mode='mac';window.fixture={expanded:false,characterOwner:'hud',engaged:false,character:'husky',microphone:false,motion:'reduced',petState:'idle'};createRoot(document.getElementById('root')!).render(<MotchiDock edge="right" mode={location.search ? "notch" : "simple"} primary={true} geometry={{coordinateSpace:'global-logical-top-left',canvas:{x:0,y:0},notchInViewport:{x:110,y:0,width:100,height:32}} as any} look={{appearance:'dark',solidTransparency:0,panelWidth:540,layoutDensity:'normal'}}/>);`);
 const server=await createServer({root,configFile:false,server:{host:'127.0.0.1',port:0},resolve:{alias:[{find:/^@tauri-apps\/api\/(core|window)$/,replacement:path.join(root,'tauri.ts')},{find:'@agent-hud/hud/BotMark',replacement:path.join(root,'bot.tsx')},{find:'react-dom/client',replacement:requireBuild.resolve('react-dom/client')},{find:/^react$/,replacement:requireBuild.resolve('react')},{find:'react/jsx-runtime',replacement:requireBuild.resolve('react/jsx-runtime')},{find:'react/jsx-dev-runtime',replacement:requireBuild.resolve('react/jsx-dev-runtime')}]},esbuild:{jsx:'automatic'}});
 let browser;
 try{
  await server.listen();browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
  const page=await browser.newPage({viewport:{width:240,height:400}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port);
  await page.waitForFunction(()=>typeof window.releaseAnchor==='function');
  assert.equal(await page.locator('.motchi-husky svg').count(),1,'The first HUD frame shows the husky while the native reply is pending');
  assert.equal(await page.locator('.motchi-dock-target > svg').count(),0,'The legacy dog does not flash before the native reply');
  await page.evaluate(()=>{window.receivedAnchor=true;delete fixture.character;window.releaseAnchor();});
  await page.waitForTimeout(800);
  assert.equal(await page.locator('.motchi-husky svg').count(),1,'A reply without a character keeps the husky');
  const dog=page.getByRole('button',{name:'Talk with Motchi',exact:true}),count=()=>page.evaluate(()=>window.opens);
  await page.evaluate(()=>{
    window.testStrip = document.querySelector('.hud-resting-strip').cloneNode(true);
    document.querySelector('.hud-resting-strip').remove();
  });
  await dog.waitFor({state:'hidden',timeout:1500});
  await page.evaluate(()=>{
    window.testStrip.style.left = '88px';
    document.body.prepend(window.testStrip);
  });
  await dog.waitFor({state:'visible',timeout:1500});
  assert.equal((await dog.boundingBox()).x,88,'Reinserted resting strip must rearm dock tracking at new coordinates');
  await dog.click();await dog.click();assert.equal(await count(),1,'Suppress rapid duplicate opens');
  // The conversation opens and closes between native heartbeats. Every sampled
  // state is collapsed, so waiting forever for expanded=true loses all clicks.
  await page.waitForTimeout(3900);await dog.click();assert.equal(await count(),2,'A missed open heartbeat must not lock the button');
  await page.evaluate(()=>{fixture.expanded=true;fixture.engaged=true});await page.waitForTimeout(850);await dog.click();assert.equal(await count(),2,'Keep an already open conversation engaged');
  assert.equal(await dog.evaluate(n=>getComputedStyle(n).opacity),'1','Keep the single front character visible');
  await page.evaluate(()=>{fixture.expanded=false;fixture.engaged=false});await page.waitForTimeout(850);
  assert.equal(await page.locator('.motchi-husky').getAttribute('data-posture'),'lying');
  await page.evaluate(()=>mode='hang');await dog.click();assert.equal(await count(),3);
  await page.waitForTimeout(3900);await dog.click();assert.equal(await count(),4,'A lost bridge response cannot permanently disable opening');
  await page.evaluate(()=>pending[0].reject(Error('Old failure')));await dog.click();assert.equal(await count(),4,'Late failure cannot release a newer open attempt');
  await page.evaluate(()=>{fixture.expanded=true;fixture.engaged=true});await page.waitForTimeout(850);
  await page.evaluate(()=>{fixture.expanded=false;fixture.engaged=false;mode='reject'});await page.waitForTimeout(850);await dog.click();await page.waitForTimeout(100);await dog.click();assert.equal(await count(),6,'An explicit failure is immediately retryable');
  await page.evaluate(()=>mode='windows');
  await page.getByRole('button',{name:'Close Motchi bubble'}).click();
  await dog.click();await page.getByText('No recent Motchi update.').waitFor();
  await dog.click();await page.getByRole('button',{name:'Close Motchi bubble'}).waitFor({state:'hidden'});
  assert.equal(await count(),8,'Windows toggles a bubble with the same open request');
  await page.evaluate(()=>mode='workbench');
  await dog.click();
  await dog.click();
  assert.equal(await count(),10,'Opening the Hub releases the dock click guard without a Companion heartbeat');
  await page.goto('http://127.0.0.1:'+server.httpServer.address().port+'/?notch');
  await dog.waitFor();
  const notchPet=await dog.boundingBox();
  assert.equal(notchPet.x+notchPet.width,98,'The saved side edge cannot cover the dog with the camera cutout');
  assert.equal(notchPet.y,2,'Notch mode positions the dog from the top of the physical notch');
  assert.deepEqual(errors,[]);console.log('PASS: dock open recovery, rapid-click suppression, single character, stale replies, bubble route and physical notch placement');
 }finally{if(browser)await browser.close();await server.close();fs.rmSync(root,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
