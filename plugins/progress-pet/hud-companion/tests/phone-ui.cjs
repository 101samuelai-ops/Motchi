const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert');
(async()=>{
 const root=path.resolve(__dirname,'../../skills/completion-pet/scripts');let paired=false;
 const data={updatedAt:Date.now()/1000,projects:[
  {id:'a',name:'Motchi',active:true,needsInput:true,progress:{known:true,total:5,completed:3,scope:'request'},overall:{tasks:[{title:'Verify caller matching in English and Chinese',done:false},{title:'Connect the Android phone',done:false}]}},
  {id:'b',name:'Garden studio',active:false,progress:{known:false,tasks:[]},overall:{tasks:[]}}]};
 const server=http.createServer((req,res)=>{
  if(req.url==='/api/status'){res.writeHead(paired?200:401,{'Content-Type':'application/json'}).end(JSON.stringify(paired?data:{error:'Pair first'}));return}
  if(req.url==='/api/pair'){let body='';req.on('data',c=>body+=c);req.on('end',()=>{paired=JSON.parse(body).code==='12345678';res.writeHead(paired?200:400,{'Content-Type':'application/json'}).end(JSON.stringify(paired?{paired:true}:{error:'Invalid code'}))});return}
  const name=req.url==='/'?'phone-status.html':req.url.slice(1);
  if(!['phone-status.html','phone-status.js','phone-status.css'].includes(name)){res.writeHead(404).end();return}
  res.setHeader('Content-Type',name.endsWith('js')?'application/javascript':name.endsWith('css')?'text/css':'text/html');res.end(fs.readFileSync(path.join(root,name)));
 });await new Promise(r=>server.listen(0,'127.0.0.1',r));
 const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,deviceScaleFactor:1}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(`http://127.0.0.1:${server.address().port}`);await page.getByLabel('Pairing code').fill('12345678');await page.getByRole('button',{name:'Connect securely'}).click();
  await page.getByText('Mac connected',{exact:true}).waitFor();assert.equal(await page.getByRole('progressbar').getAttribute('aria-valuenow'),'3');
  await page.getByText('Progress unknown · no verified checklist',{exact:true}).waitFor();await page.getByText('2 unfinished tasks',{exact:true}).click();
  assert(await page.getByText('Connect the Android phone',{exact:true}).isVisible());assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:'work/hud-review/phone-status.png',fullPage:true});assert.deepEqual(errors,[]);
  console.log('Phone pairing, task cards, unknown progress and narrow-screen layout pass');
 }finally{await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exit(1)});
