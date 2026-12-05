/* Isolated loopback browser fixture for Device Connection settings and /phone/ PWA. */
const {chromium,webkit}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('fs'),path=require('path'),http=require('http'),https=require('https'),crypto=require('crypto'),os=require('os'),assert=require('assert'),{execFileSync}=require('child_process');

(async()=>{
 const scripts=path.resolve(__dirname,'../../skills/completion-pet/scripts');
 const overlay=path.resolve(__dirname,'../upstream-overlay');
 const output=process.env.MOTCHI_TEST_OUTPUT||'work/hud-review/device-connection';
 fs.mkdirSync(output,{recursive:true});

 const tls=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-dc-browser-'));
 const cert=path.join(tls,'certificate.pem'),key=path.join(tls,'key.pem');
 execFileSync('/usr/bin/openssl',['req','-x509','-newkey','rsa:2048','-sha256','-nodes','-days','1','-subj','/CN=localhost','-keyout',key,'-out',cert],{stdio:'ignore'});
 const certificateSHA256=crypto.createHash('sha256').update(new crypto.X509Certificate(fs.readFileSync(cert)).raw).digest('hex');
 const hostId=crypto.randomBytes(16).toString('hex');

 // Compile PhoneCrypto.swift so QR decoding is exercised against a genuine CoreImage QR PNG.
 const phoneCryptoBin=path.join(tls,'PhoneCrypto');
 execFileSync('swiftc',[path.join(scripts,'PhoneCrypto.swift'),'-o',phoneCryptoBin],{stdio:'ignore'});
 const makeQr=value=>'data:image/png;base64,'+execFileSync(phoneCryptoBin,{input:JSON.stringify({action:'qr',value})}).toString('utf8').trim();
 const qrPngBuffer=value=>Buffer.from(execFileSync(phoneCryptoBin,{input:JSON.stringify({action:'qr',value})}).toString('utf8').trim(),'base64');

 // Extract script out of dialog.html like prepare_upstream.py does for CSP-clean embed test.
 const dialogHtml=fs.readFileSync(path.join(scripts,'dialog.html'),'utf8');
 const scriptMatch=dialogHtml.match(/<script>([\s\S]*?)<\/script>/);
 assert(scriptMatch,'dialog.html script missing');
 const settingsRuntime=scriptMatch[1];
 const settingsHtml=dialogHtml
  .replace(scriptMatch[0],'<script src="/motchi/settings-runtime.js"></script>')
  .replace('<head>','<head><script src="/motchi/settings-embed.js"></script>')
  .replace('</head>','<link rel="stylesheet" href="/motchi/motchi-palette.css"><link rel="stylesheet" href="/motchi/settings-embed.css"></head>');

 // Outer shell mimics Agent HUD SettingsWindow (which renders the page title above the iframe
 // while settings-embed.css intentionally hides #settingsPane > h2 inside the iframe).
 const desktopHarness=`<!doctype html><html lang="en" data-theme="dark" class="motchi-hub-palette"><head><meta charset="utf-8"><title>Device Connection Harness</title>
 <style>body{margin:0;background:#090a0d;color:#f2f3f6;font-family:-apple-system,sans-serif}header{padding:18px 24px 10px}h1{margin:0;font-size:20px;font-weight:600}iframe{width:100%;height:1400px;border:0;display:block}</style></head>
 <body><header><h1 id="page-title">Device Connection</h1></header><iframe id="frame" title="Motchi connections settings" src="/motchi/settings.html?section=device-connection&theme=dark"></iframe>
 <script>
  const state={relayUrl:'',androidDownloadUrl:'',devices:[{id:'dev-1',name:'Pixel 9 Pro',scope:'control',expires:Math.floor(Date.now()/1000)+86400*25}],openedUrls:[]};
  const qrPng='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==';
  function phoneInfo(){
   const webUrl=state.relayUrl?state.relayUrl+'/phone/':null;
   return {
    running:true,url:'https://192.168.1.42:47839',devices:state.devices,certificateSHA256:'${certificateSHA256}',
    relayUrl:state.relayUrl,remoteConnected:Boolean(state.relayUrl),remoteIssue:null,
    distribution:{
     android:{configured:Boolean(state.androidDownloadUrl),downloadUrl:state.androidDownloadUrl||null,installQR:state.androidDownloadUrl?qrPng:null,requiresRepoSignIn:state.androidDownloadUrl.includes('github.com'),packageId:'io.motchi.phone'},
     apple:{nativeConfigured:false,webInstallAvailable:Boolean(webUrl),webInstallUrl:webUrl,webInstallQR:webUrl?qrPng:null,sourceUrl:'https://github.com/101samuelai-ops/Motchi'},
     web:{configured:Boolean(webUrl),installUrl:webUrl,installQR:webUrl?qrPng:null}
    }
   };
  }
  window.addEventListener('message',event=>{
   const f=document.getElementById('frame').contentWindow;
   if(event.data?.channel==='motchi-settings-ready'){f.postMessage({channel:'motchi-settings-theme',theme:'dark'},location.origin);return;}
   if(event.data?.channel==='motchi-settings-height'){document.getElementById('frame').style.height=Math.max(800,event.data.height+24)+'px';return;}
   if(event.data?.channel!=='motchi-settings')return;
   const body=event.data.body||{};
   let res={type:'noop'};
   if(body.action==='snapshot')res={type:'snapshot',items:[{id:'proj-1',title:'Motchi',agentConnected:true,threadId:'11111111-1111-1111-1111-111111111111'}]};
   else if(body.action==='settings')res={type:'answer',action:'settings',requestId:body.requestId,settings:{},voiceState:{enabled:true},credit:{visible:true,available:false,notice:'Balance unavailable'},phoneStatus:phoneInfo()};
   else if(body.action==='openDeviceUrl'){state.openedUrls.push(body.url);res={type:'noop',opened:true};}
   else if(body.action==='phoneStatus'){
    if(body.operation==='relay'){state.relayUrl=(body.relayUrl||'').trim().replace(/\\/+$/,'');res={type:'answer',action:'phoneStatus',requestId:body.requestId,phoneStatus:phoneInfo()};}
    else if(body.operation==='distribution'){state.androidDownloadUrl=(body.androidDownloadUrl||'').trim();res={type:'answer',action:'phoneStatus',requestId:body.requestId,phoneStatus:phoneInfo()};}
    else if(body.operation==='revoke'){state.devices=state.devices.filter(d=>d.id!==body.deviceId);res={type:'answer',action:'phoneStatus',requestId:body.requestId,phoneStatus:phoneInfo()};}
    else if(body.operation==='connect'){
     const scope=body.scope==='control'?'control':'status';
     const frag='eyJ2ZXJzaW9uIjoxfQ';
     res={type:'answer',action:'phoneStatus',requestId:body.requestId,phoneStatus:{...phoneInfo(),code:'12345678',expiresIn:300,pairingScope:scope,pairingLink:'motchi://pair#'+frag,webPairingLink:state.relayUrl?state.relayUrl+'/phone/#'+frag:null,pairingQR:qrPng,webPairingQR:state.relayUrl?qrPng:null}};
    }
   }
   f.postMessage({channel:'motchi-settings-result',body:res},location.origin);
  });
 </script></body></html>`;

 const channels=new Map(),wire=[];
 let pwaState={device:'fixture-ipad',chats:[
  {id:'chat-alpha',title:'Device Connection',agent:'Codex',status:'Working',reply:{text:'Ready for verification.'},questions:[{id:'q1',question:'Verify tablet layout?',canReply:true,options:['Approve layout']}]},
  {id:'chat-beta',title:'Relay Security',agent:'Claude',status:'Idle',reply:{text:'WebCrypto keys nonextractable.'},questions:[]}
 ],starts:[{id:'new:gamma',client:'codex',title:'New Task Folder'}],notices:[{agentName:'Motchi',title:'Connected',message:'Encrypted relay active.'}],limits:'Fixture quota unknown',projects:[{name:'Motchi',progress:{known:true,completed:6,total:8},overall:{tasks:[{title:'Verify Device Connection UI',done:false}]}}]};
 function channel(kind){const id=crypto.randomBytes(16).toString('hex'),secret=crypto.randomBytes(32);channels.set(id,{kind,secret,revoked:false});return {channel:id,key:secret.toString('base64url')}}
 const derive=(secret,direction)=>crypto.hkdfSync('sha256',secret,Buffer.from('motchi-phone-v1'),Buffer.from(direction),32);
 function decrypt(packet){const row=channels.get(packet.channel);const nonce=Buffer.from(packet.nonce,'base64url'),enc=Buffer.from(packet.ciphertext,'base64url');const dec=crypto.createDecipheriv('aes-256-gcm',derive(row.secret,'request'),nonce);dec.setAAD(Buffer.from('motchi-phone-v1|request|'+packet.channel));dec.setAuthTag(enc.subarray(-16));return {row,request:JSON.parse(Buffer.concat([dec.update(enc.subarray(0,-16)),dec.final()]).toString())}}
 function encrypt(packet,value){const nonce=crypto.randomBytes(12),c=crypto.createCipheriv('aes-256-gcm',derive(channels.get(packet.channel).secret,'response'),nonce);c.setAAD(Buffer.from('motchi-phone-v1|response|'+packet.channel+'|'+packet.nonce));const ct=Buffer.concat([c.update(JSON.stringify(value)),c.final(),c.getAuthTag()]);return {version:1,channel:packet.channel,nonce:nonce.toString('base64url'),ciphertext:ct.toString('base64url')}}

 const server=https.createServer({key:fs.readFileSync(key),cert:fs.readFileSync(cert)},(req,res)=>{
  const u=new URL(req.url,'https://127.0.0.1');
  if(u.pathname==='/desktop-fixture.html'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'}).end(desktopHarness);return;}
  if(u.pathname==='/motchi/settings.html'){res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'}).end(settingsHtml);return;}
  if(u.pathname==='/motchi/settings-runtime.js'){res.writeHead(200,{'Content-Type':'application/javascript'}).end(settingsRuntime);return;}
  const overlayMap={'/motchi/settings-embed.js':'settings-embed.js','/motchi/settings-embed.css':'settings-embed.css','/motchi/motchi-palette.css':'motchi-palette.css'};
  if(overlayMap[u.pathname]){res.writeHead(200,{'Content-Type':u.pathname.endsWith('.js')?'application/javascript':'text/css'}).end(fs.readFileSync(path.join(overlay,overlayMap[u.pathname])));return;}
  const scriptAssets={'/motchi/characters.js':'characters.js','/motchi/planning-ui.js':'planning-ui.js','/motchi/microphone-control.js':'microphone-control.js','/motchi/hud-surface.js':'hud-surface.js','/motchi/agent-hud-theme.css':'agent-hud-theme.css','/motchi/agent-hud-settings.css':'agent-hud-settings.css','/motchi/motchi-ui.css':'motchi-ui.css','/motchi/motchi-pet.js':'../motion/motchi-pet.js'};
  if(scriptAssets[u.pathname]){const p=u.pathname==='/motchi/motchi-pet.js'?path.resolve(__dirname,'../motion/motchi-pet.js'):path.join(scripts,scriptAssets[u.pathname]);res.writeHead(200,{'Content-Type':u.pathname.endsWith('.js')?'application/javascript':'text/css'}).end(fs.readFileSync(p));return;}
  if(u.pathname==='/motchi/hud.js'){res.writeHead(200,{'Content-Type':'application/javascript'}).end('');return;}
  if(u.pathname==='/v1/request/'+hostId){
   let body=[];req.on('data',c=>body.push(c));req.on('end',()=>{
    const pkt=JSON.parse(Buffer.concat(body)),{row,request}=decrypt(pkt);wire.push(request.path);
    let reply={status:400,body:{error:'Unsupported'}};
    if(request.path==='/api/pair'){row.revoked=true;const d=channel('device');pwaState={...pwaState,device:d.channel};reply={status:200,body:{paired:true,scope:'control',...d,expiresAt:Date.now()/1000+86400}};}
    else if(request.path==='/api/control'&&request.method==='GET')reply={status:200,body:pwaState};
    res.writeHead(200,{'Content-Type':'application/json'}).end(JSON.stringify(encrypt(pkt,{id:request.id,...reply})));
   });return;
  }
  const phoneMap={'/phone/':'phone-index.html','/phone/app.js':'phone-app.js','/phone/secure.js':'phone-secure.js','/phone/qr.js':'phone-qr.js','/phone/style.css':'phone-style.css','/phone/voice.js':'phone-voice.js','/phone/sw.js':'phone-sw.js','/phone/manifest.webmanifest':'phone-manifest.webmanifest','/phone/icon-192.png':'phone-icon-192.png','/phone/icon-180.png':'phone-icon-180.png','/phone/icon-512.png':'phone-icon-512.png'};
  if(phoneMap[u.pathname]){
   const name=phoneMap[u.pathname];
   res.writeHead(200,{
    'Content-Type':name.endsWith('.js')?'application/javascript':name.endsWith('.css')?'text/css':name.endsWith('.png')?'image/png':name.endsWith('.webmanifest')?'application/manifest+json':'text/html; charset=utf-8',
    'Cache-Control':'no-store',
    'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
   }).end(fs.readFileSync(path.join(scripts,name)));return;
  }
  res.writeHead(404).end();
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const origin=`https://127.0.0.1:${server.address().port}`;
 const invitation=()=>`motchi://pair/#${Buffer.from(JSON.stringify({version:1,hostId,...channel('invitation'),certificateSHA256,scope:'control',endpoint:origin,relay:origin})).toString('base64url')}`;
 const qrFile=path.join(tls,'pairing-qr.png');
 const inviteLink=invitation();
 fs.writeFileSync(qrFile,qrPngBuffer(inviteLink));

 const engine=process.env.MOTCHI_TEST_ENGINE==='webkit'?webkit:chromium;
 let browser;
 try{
  browser=await engine.launch({headless:true,...(process.env.MOTCHI_TEST_BROWSER?{executablePath:process.env.MOTCHI_TEST_BROWSER}:engine===chromium?{executablePath:chromium.executablePath()}:{})});
  const page=await browser.newPage({viewport:{width:960,height:900},ignoreHTTPSErrors:true}),errors=[];
  page.setDefaultTimeout(12000);
  page.on('pageerror',e=>errors.push(e.message));

  // 1. Desktop Device Connection checks
  await page.goto(origin+'/desktop-fixture.html');
  await page.getByRole('heading',{name:'Device Connection'}).waitFor();
  const frame=page.frameLocator('#frame');
  await frame.getByRole('button',{name:/Phone connection/}).waitFor();
  await frame.getByRole('button',{name:/Tablet \/ iPad connection/}).waitFor();
  await frame.getByText('No Android APK download URL is configured, so no install QR is shown.').waitFor();
  await frame.getByLabel('Android APK trusted HTTPS URL').fill('https://github.com/101samuelai-ops/Motchi/releases/latest/download/motchi-phone.apk');
  await frame.getByRole('button',{name:'Save APK URL'}).click();
  await frame.getByLabel('Android phone installation link').waitFor();
  await frame.getByRole('button',{name:'Open download'}).click();
  await page.waitForFunction(()=>state.openedUrls.length===1);
  assert.deepEqual(await page.evaluate(()=>state.openedUrls),['https://github.com/101samuelai-ops/Motchi/releases/latest/download/motchi-phone.apk']);
  await frame.getByRole('button',{name:'Create conversation pairing link'}).click();
  await frame.getByLabel('Android app pairing link').waitFor();
  await frame.getByRole('button',{name:/Tablet \/ iPad connection/}).click();
  await frame.getByRole('button',{name:'iPad',exact:true}).click();
  await frame.getByText(/Configure a trusted HTTPS relay below/).waitFor();
  await frame.getByLabel('Remote relay HTTPS address').fill('https://relay.example.com');
  await frame.getByRole('button',{name:'Save remote connection'}).click();
  await frame.getByLabel('iPad Safari installation link').waitFor();
  // Stale pre-relay invitation cleared upon relay save; generating again produces iPad web QR.
  await frame.getByText('Ready to generate').waitFor();
  await frame.getByRole('button',{name:'Create conversation pairing link'}).click();
  await frame.getByLabel('Android/iPhone web pairing link').waitFor();
  await frame.getByRole('button',{name:'Revoke access'}).click();
  await frame.getByText('No phones or tablets are currently paired.').waitFor();
  await page.screenshot({path:path.join(output,`desktop-device-connection-${engine.name()}.png`),fullPage:true,animations:'disabled'});

  // 2. Real mobile/tablet PWA local QR scan -> invitation preview -> explicit pairing
  await page.setViewportSize({width:1024,height:768});
  await page.goto(origin+'/phone/');
  await page.getByRole('button',{name:'Scan pairing QR'}).waitFor();
  await page.locator('#qr-file').setInputFiles(qrFile);
  await page.getByText(/Pairing QR decoded locally/).waitFor();
  await page.getByText(/Invitation preview · Conversation & control/).waitFor();
  assert.equal(await page.getByLabel('Conversation pairing link').inputValue(),inviteLink);
  assert.equal(wire.length,0,'QR scan must stay strictly local with zero network calls before Connect securely');
  await page.getByRole('button',{name:'Connect securely'}).click();
  await page.getByText(/Mac connected/).waitFor();
  assert.equal(wire[0],'/api/pair');
  // Verify iPad wide persistent sidebar visible without drawer button
  assert(await page.locator('#sidebar').isVisible());
  assert(!(await page.locator('#drawer-toggle').isVisible()));
  // Verify per-chat drafts
  await page.locator('#sidebar').getByRole('button',{name:/Device Connection/}).click();
  await page.getByLabel('Talk it through with Motchi').fill('Draft for alpha');
  await page.locator('#sidebar').getByRole('button',{name:/Relay Security/}).click();
  assert.equal(await page.getByLabel('Talk it through with Motchi').inputValue(),'');
  await page.getByLabel('Talk it through with Motchi').fill('Draft for beta');
  await page.locator('#sidebar').getByRole('button',{name:/Device Connection/}).click();
  assert.equal(await page.getByLabel('Talk it through with Motchi').inputValue(),'Draft for alpha');
  await page.screenshot({path:path.join(output,`ipad-wide-pwa-${engine.name()}.png`),animations:'disabled'});

  // 3. Phone drawer & zero overflow at 320px, 390px, 744px, 1024px
  await page.setViewportSize({width:390,height:844});
  assert(await page.locator('#drawer-toggle').isVisible());
  await page.locator('#drawer-toggle').click();
  await page.screenshot({path:path.join(output,`phone-drawer-open-${engine.name()}.png`),animations:'disabled'});
  await page.locator('#drawer-close').click();
  for(const width of [320,390,744,1024]){
   await page.setViewportSize({width,height:844});
   assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Overflow at ${width}`);
  }
  assert.deepEqual(errors,[]);
  console.log(`Device Connection desktop, local QR scan, and responsive mobile/iPad PWA checks pass (${engine.name()}).`);
 }finally{
  if(browser)await browser.close();
  server.closeAllConnections();
  await new Promise(resolve=>server.close(resolve));
  fs.rmSync(tls,{recursive:true,force:true});
 }
})().catch(error=>{console.error(error);process.exit(1)});
