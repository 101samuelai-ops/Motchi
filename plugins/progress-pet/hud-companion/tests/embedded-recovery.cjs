/* Real embedded settings component; only the external native transport is a fixture. */
const assert=require('node:assert/strict'),fs=require('node:fs'),http=require('node:http'),path=require('node:path');
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const esbuild=require(process.env.ESBUILD_PACKAGE||'esbuild');
(async()=>{
 const root=path.resolve(process.env.MOTCHI_UPSTREAM_SOURCE);
 const bundle=await esbuild.build({stdin:{contents:`
  import React from 'react';import {createRoot} from 'react-dom/client';
  import {motchiPages} from './src/Motchi';
  window.calls=[];window.connected=false;window.companionStarted=false;
  async function request(method,body){
   window.calls.push({method,body});
   if(method==='motchi.start'){
    window.connected=window.companionStarted;
    return {requested:false,connected:window.connected};
   }
   if(!window.connected)throw new Error('Companion disconnected');
   if(body?.action==='settings')return {type:'answer',action:'settings',requestId:body.requestId,settings:{appearance:{character:'husky'},voiceSpeed:1.25,spokenReplies:true,agentRoles:{}},voiceState:{enabled:false}};
   return {type:'snapshot',items:[]};
  }
  const page=motchiPages.find(p=>p.id==='motchi-voice');
  createRoot(document.getElementById('root')).render(page.render({request}));
 `,resolveDir:path.join(root,'src/apps/desktop'),loader:'tsx'},bundle:true,write:false,format:'esm',jsx:'automatic',loader:{'.css':'empty'}});
 const javascript=bundle.outputFiles[0].contents;
 const assets=path.join(root,'src/apps/desktop/public');
 const server=http.createServer((req,res)=>{
  const url=new URL(req.url,'http://local');
  if(url.pathname==='/'){res.setHeader('Content-Type','text/html');res.end('<!doctype html><html><body><div id="root"></div><script type="module" src="/fixture.js"></script></body></html>');return;}
  if(url.pathname==='/fixture.js'){res.setHeader('Content-Type','text/javascript');res.end(javascript);return;}
  const file=path.resolve(assets,'.'+url.pathname);
  if(!file.startsWith(assets+path.sep)||!fs.existsSync(file)){res.writeHead(404).end();return;}
  res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html');fs.createReadStream(file).pipe(res);
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 let browser;
 try{
  browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER});
  const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:${server.address().port}`);
  await page.getByText(/The companion is disconnected/).first().waitFor();
  const settings=page.frameLocator('iframe');
  await settings.locator('body').evaluate(()=>window.webkit.messageHandlers.dog.postMessage({action:'settings',patch:{voiceSpeed:1.5},requestId:'failed-write'}));
  await page.waitForFunction(()=>calls.some(c=>c.body?.requestId==='failed-write'));
  await page.evaluate(()=>{window.originalSettingsDocument=document.querySelector('iframe').contentDocument;});
  assert.equal(await page.getByRole('button',{name:'Reconnect Motchi',exact:true}).count(),1,'disconnected settings provide one direct recovery action');
  await page.getByRole('button',{name:'Reconnect Motchi',exact:true}).click();
  await page.getByText('Open the companion separately before reconnecting.').waitFor();
  assert.equal(await page.evaluate(()=>window.connected),false,'reconnect does not start the companion');
  await page.evaluate(()=>{window.companionStarted=true;});
  await page.getByRole('button',{name:'Reconnect Motchi',exact:true}).click();
  await page.waitForFunction(()=>calls.some(c=>c.method==='motchi.start')&&connected);
  await page.waitForFunction(()=>calls.some((c,i)=>i>calls.findLastIndex(v=>v.method==='motchi.start')&&c.body?.action==='settings'));
  assert.equal(await page.getByRole('button',{name:'Reconnect Motchi',exact:true}).count(),0);
  const calls=await page.evaluate(()=>window.calls);
  assert.equal(await page.evaluate(()=>document.querySelector('iframe').contentDocument===window.originalSettingsDocument),true,'reconnect retains the existing settings document and its unfinished edits');
  assert.equal(calls.filter(c=>c.method==='motchi.start').length,2);
  assert.equal(calls.filter(c=>c.body?.patch).length,1,'reconnection never replays the failed settings write');
  assert.equal(calls.some(c=>['send_message','answer'].includes(c.body?.action)),false);
  assert.deepEqual(errors,[]);
  console.log('PASS: settings reconnect to a running companion, preserve unfinished edits, and never replay a failed write');
 }finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(error=>{console.error(error);process.exit(1)});
