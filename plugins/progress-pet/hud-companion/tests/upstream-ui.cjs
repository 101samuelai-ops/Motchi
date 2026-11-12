/* Built upstream frontend against an isolated synthetic bridge, no agent IO. */
const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert');
(async()=>{
 const root=path.resolve(process.env.MOTCHI_UPSTREAM_DIST),fixture=JSON.parse(fs.readFileSync(process.env.MOTCHI_UPSTREAM_FIXTURE));
 assert.equal(fixture.mode,'demo');
 const server=http.createServer((req,res)=>{
  const target=path.resolve(root,'.'+new URL(req.url,'http://local').pathname);
  if(!target.startsWith(root+path.sep)&&target!==root){res.writeHead(403).end();return;}
  const file=target===root?path.join(root,'index.html'):target;
  if(!fs.existsSync(file)){res.writeHead(404).end();return;}
  res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':file.endsWith('.html')?'text/html':'application/octet-stream');
  fs.createReadStream(file).pipe(res);
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:1000,height:740}}),errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  const preferences={appearance:{character:'motchi',theme:'light',motion:'system',textSize:'normal'},followWorkingChat:true,voiceSpeed:1.25,spokenReplies:true};
  await page.route('**/__bridge',async route=>{
   const request=route.request().postDataJSON();let result=fixture;
   if(request.method==='extension'){
    const body=request.params?.params||{};
    if(body.action==='settings'){Object.assign(preferences,body.patch||{});result={type:'answer',action:'settings',requestId:body.requestId,settings:preferences,voiceState:{enabled:true},credit:{visible:true,available:false,notice:'Balance unavailable'}};}
    else if(body.action==='phoneStatus')result={type:'answer',action:'phoneStatus',requestId:body.requestId,phoneStatus:{url:'https://fixture.private.ts.net:8443',code:'12345678',expiresIn:300,devices:[]}};
    else if(body.action==='snapshot')result={type:'snapshot',items:[]};
    else result={type:'noop'};
   }
   if(request.method==='sessions')result={items:fixture.sessions,total:1,nextOffset:null,days:[],sources:['codex'],projects:['/fixture']};
   await route.fulfill({json:{result}});
  });
  const base=`http://127.0.0.1:${server.address().port}`;
  await page.goto(base);await page.getByRole('button',{name:'Motchi',exact:true}).click();
  const settings=page.frameLocator('iframe[title="Motchi settings"]');
  await settings.getByRole('tab',{name:'Voice & conversation',exact:true}).click();
  await settings.getByLabel('Speaking speed',{exact:true}).selectOption('1.5');
  await page.waitForFunction(()=>true);
  await settings.getByRole('tab',{name:'Character',exact:true}).click();
  await settings.getByRole('button',{name:'Shiba',exact:true}).click();
  await settings.getByRole('tab',{name:'Privacy',exact:true}).click();
  assert(await settings.getByLabel('Microphone',{exact:true}).isChecked());
  assert.equal(preferences.voiceSpeed,1.5);assert.equal(preferences.appearance.character,'shiba');
  await settings.getByRole('tab',{name:'Connections',exact:true}).click();
  await settings.getByText('Balance unavailable',{exact:true}).waitFor();
  await settings.getByRole('button',{name:'Create private phone link',exact:true}).click();
  await settings.getByLabel('Private phone link',{exact:true}).waitFor();
  assert.equal(await settings.getByLabel('Private phone link',{exact:true}).inputValue(),'https://fixture.private.ts.net:8443');
  await settings.getByText('Pairing code: 12345678 · expires in five minutes',{exact:true}).waitFor();

  await page.screenshot({path:'work/hud-review/upstream-settings.png'});
  fixture.quotas=[];fixture.accounts=[];fixture.billing=[];
  await page.goto(base+'/?surface=hud&screen=preview');
  await page.locator('.hud-resting-strip').waitFor();
  await page.getByRole('button',{name:'Talk with Motchi',exact:true}).waitFor();
  assert(await page.getByRole('img',{name:'Usage unavailable: this connection supplies no quota or credit limit'}).count()>0);
  const dog=await page.getByRole('button',{name:'Talk with Motchi',exact:true}).boundingBox();
  assert(dog&&dog.x>=0&&dog.y>=0&&dog.x+dog.width<=1000&&dog.y+dog.height<=740);
  await page.screenshot({path:'work/hud-review/upstream-bar.png',omitBackground:true});
  assert.deepEqual(errors,[]);
  console.log('Original settings extension and HUD with Motchi render without runtime errors');
 } finally {await browser.close();await new Promise(resolve=>server.close(resolve));}
})().catch(e=>{console.error(e);process.exit(1)});
