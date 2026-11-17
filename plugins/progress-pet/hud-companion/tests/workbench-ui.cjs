const {chromium}=require(process.env.PLAYWRIGHT_PACKAGE||'playwright');
const fs=require('fs'),path=require('path'),http=require('http'),assert=require('assert/strict');
(async()=>{
 const root=path.resolve(process.env.MOTCHI_WORKBENCH_DIST),output=path.resolve(process.env.MOTCHI_TEST_OUTPUT||'test-results');fs.mkdirSync(output,{recursive:true});
 const server=http.createServer((req,res)=>{let name=new URL(req.url,'http://local').pathname;const file=path.resolve(root,'.'+(name==='/'?'/workbench-review.html':name));if(!file.startsWith(root+path.sep)||!fs.existsSync(file)){res.writeHead(404).end();return}res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html');res.end(fs.readFileSync(file))});
 await new Promise(r=>server.listen(0,'127.0.0.1',r));const browser=await chromium.launch({headless:true,executablePath:process.env.MOTCHI_TEST_BROWSER||chromium.executablePath()});
 try{
  const page=await browser.newPage({viewport:{width:1000,height:850}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>{
   window.calls=[];
   window.fixture={routing:{coordinator:'codex',model:'',setupComplete:false,roles:{coding:'copilot',review:'codex'},suggestedRoles:{coding:'copilot',review:'codex'},connectedAgents:['codex','copilot'],notifyMonitoring:true,notifyTaskDone:true},queue:[],enquiries:[],questions:[],nativeQuestions:[{id:'q1',source:'Codex',kind:'question',answersQuestion:true,questions:[{answerKey:'choice',question:'Which color should we use?',options:[{label:'Green'}]}]}],projects:[{id:'p1',name:'Sample project',progress:{scope:'request',completed:2,total:5,percent:40},remaining:[{id:'t1',title:'Verify keyboard controls',status:'in_progress'}]}],targets:{sessions:[{id:'chat-1',client:'codex',title:'Sample project',reachable:true,state:'running'}]},mailboxes:[],planes:[],roles:{},provider:{codex:true},messages:Array.from({length:32},(_,i)=>({id:'old-'+i,at:'2026-01-01T00:00:00Z',source:'agent',message:'Old display message '+i})),notices:[{id:'latest',at:'2026-11-17T12:00:00Z',source:'Codex',message:'New native update'}],replies:{}};
   window.mockRequest=async(method,{action,arguments:a})=>{
    window.calls.push({action,args:a});const d=window.fixture;
    if(action==='snapshot')return structuredClone(d);
    if(action==='configure_routing'){d.routing={...d.routing,...a};return structuredClone(d.routing)}
    if(action==='route_task'){
     await new Promise(r=>setTimeout(r,250));
     if(window.routeOffline)return {status:'unavailable',reason:'Assigned agent is offline. Nothing was sent.'};
     if(window.routeAmbiguous&&!a.target)return {status:'needs_choice',reason:'Choose a chat.',choices:[{kind:'mailbox',id:'mail-1',project:a.project,agent:'copilot',label:'Copilot · task chat'}]};
     const row={id:a.id,revision:1,status:'draft',receipt:{},text:a.text,target:a.target||{kind:'mailbox',id:'mail-1',project:a.project,label:'Copilot task'}};d.queue.unshift(row);return {status:'ready',draft:row,agent:a.agent||'copilot',purpose:a.role||'coding'};
    }
    if(action==='draft'){await new Promise(r=>setTimeout(r,250));const row={...a,revision:1,status:'draft',receipt:{}};d.queue.unshift(row);return structuredClone(row)}
    if(action==='edit'){const r=d.queue.find(x=>x.id===a.id);r.text=a.text;r.revision++;return structuredClone(r)}
    if(action==='send'){await new Promise(r=>setTimeout(r,450));const r=d.queue.find(x=>x.id===a.id);r.status='queued';r.receipt={id:'receipt1',state:'queued'};return structuredClone(r)}
    if(action==='answer'){if(window.preSendReject){d.nativeQuestions[0].questions[0].answerKey='updated';return {accepted:false,delivery:'not_submitted',error:'Question changed; review it again.'};}throw Error('Delivery unconfirmed');}
    if(action==='enquire'){if(window.failEnquiry){await new Promise(r=>setTimeout(r,250));throw Error('Connection ended')};d.enquiries.unshift({id:a.id,thread:a.thread,question:a.text,answer:'The current task continues; two of five steps are recorded complete.',status:'answered'});return d.enquiries[0]}
    return {};
   };
  });
  const url=`http://127.0.0.1:${server.address().port}`;await page.goto(url);
  assert.equal(await page.getByRole('button',{name:'Roles',exact:true}).count(),0, 'Roles belong inside Agents');
  await page.getByRole('button',{name:'Overview',exact:true}).click();
  await page.getByText('2 / 5 recorded steps · Current task',{exact:true}).waitFor();
  await page.getByText('New native update',{exact:false}).waitFor();
  await page.getByLabel('Task for Motchi').fill('Build a keyboard shortcut');
  assert(await page.getByRole('button',{name:'Send task',exact:true}).isDisabled());
  await page.evaluate(()=>{window.fixture.routing.setupComplete=true});
  await page.getByRole('button',{name:'Send task',exact:true}).waitFor();
  await page.waitForFunction(()=>!Array.from(document.querySelectorAll('button')).find(b=>b.textContent==='Send task').disabled);
  await page.evaluate(()=>{window.routeOffline=true});
  await page.getByRole('button',{name:'Send task',exact:true}).click();
  await page.getByText('Assigned agent is offline. Nothing was sent.',{exact:true}).waitFor();
  assert.equal(await page.getByLabel('Task for Motchi').inputValue(),'Build a keyboard shortcut');
  assert.equal(await page.evaluate(()=>window.calls.filter(c=>c.action==='send').length),0);
  await page.evaluate(()=>{window.routeOffline=false;window.routeAmbiguous=true});
  await page.getByRole('button',{name:'Send task',exact:true}).click();
  await page.getByRole('button',{name:'Send to Copilot · task chat',exact:true}).click();
  await page.locator('.is-flying').waitFor();
  await page.getByLabel('Task for Motchi').fill('Keep my next task');
  await page.getByRole('status').filter({hasText:'sent to copilot for coding'}).waitFor();
  assert.equal(await page.getByLabel('Task for Motchi').inputValue(),'Keep my next task');
  assert.equal(await page.evaluate(()=>window.calls.filter(c=>c.action==='send').length),1);
  assert.equal(await page.evaluate(()=>window.calls.filter(c=>c.action==='route_task').at(-1).args.target.id),'mail-1');
  await page.screenshot({path:path.join(output,'task-routing.png')});
  await page.evaluate(()=>{window.fixture.queue=[];window.calls=[]});

  await page.getByRole('button',{name:'Paper planes',exact:true}).click();
  await page.getByLabel('Destination',{exact:true}).selectOption('chat-1');
  await page.getByLabel('Additional instruction',{exact:true}).fill('Add a keyboard shortcut');
  await page.getByRole('button',{name:'Save editable draft'}).click();
  await page.getByLabel('Additional instruction',{exact:true}).fill('Keep this newer draft');
  await page.getByLabel('Edit queued instruction').waitFor();
  assert.equal(await page.getByLabel('Additional instruction',{exact:true}).inputValue(),'Keep this newer draft');
  await page.getByLabel('Edit queued instruction').fill('Add Escape to close');
  assert(await page.getByRole('button',{name:'Send paper plane'}).isDisabled());
  await page.getByRole('button',{name:'Save edit',exact:true}).click();
  await page.getByRole('button',{name:'Send paper plane'}).click();
  await page.locator('.is-flying').waitFor();
  assert.notEqual(await page.locator('.is-flying').evaluate(n=>getComputedStyle(n).animationName),'none');
  await page.screenshot({path:path.join(output,'paper-plane-sending.png')});
  await page.getByRole('status').filter({hasText:'queued'}).waitFor();
  assert.equal(await page.evaluate(()=>window.calls.filter(c=>c.action==='send').length),1);
  await page.getByRole('button',{name:'Enquiries',exact:true}).click();
  await page.getByPlaceholder('What changed? Why is this blocked?').fill('What is the progress?');
  await page.getByRole('button',{name:'Ask Motchi',exact:true}).click();
  await page.getByText('The current task continues; two of five steps are recorded complete.').waitFor();
  assert.equal(await page.evaluate(()=>window.calls.filter(c=>c.action==='send').length),1);
  await page.screenshot({path:path.join(output,'independent-enquiry.png')});
  await page.evaluate(()=>{window.failEnquiry=true});
  await page.getByPlaceholder('What changed? Why is this blocked?').fill('Previous enquiry');
  await page.getByRole('button',{name:'Ask Motchi',exact:true}).click();
  await page.getByPlaceholder('What changed? Why is this blocked?').fill('Keep this next enquiry');
  await page.getByRole('alert').filter({hasText:'Connection ended'}).waitFor();
  assert.equal(await page.getByPlaceholder('What changed? Why is this blocked?').inputValue(),'Keep this next enquiry');
  await page.evaluate(()=>{window.preSendReject=true});
  await page.getByRole('button',{name:/Questions/}).click();
  await page.getByRole('button',{name:'Green',exact:true}).click();
  await page.getByRole('button',{name:'Reply through Motchi'}).click();
  await page.getByText('Question changed; review it again.').waitFor();
  await page.getByRole('button',{name:'Green',exact:true}).click();
  assert(await page.getByRole('button',{name:'Reply through Motchi'}).isEnabled());
  await page.evaluate(()=>{window.preSendReject=false});
  await page.getByRole('button',{name:'Reply through Motchi'}).click();
  await page.getByRole('button',{name:'Delivery unconfirmed'}).waitFor();
  assert.deepEqual(await page.evaluate(()=>Object.keys(window.calls.filter(c=>c.action==='answer').at(-1).args.answers)),['updated']);
  assert(await page.getByRole('button',{name:'Delivery unconfirmed'}).isDisabled());
  await page.reload();await page.getByRole('button',{name:/Questions/}).click();
  assert(await page.getByRole('button',{name:'Delivery unconfirmed'}).isDisabled());
  assert.equal(await page.getByRole('textbox').inputValue(),'Green');
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.evaluate(()=>{const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('class','motchi-plane is-flying');document.body.append(svg)});
  assert.equal(await page.locator('.is-flying').evaluate(n=>getComputedStyle(n).animationName),'none');
  assert.deepEqual(errors,[]);console.log('Workbench UI: edit-before-send, plane animation, enquiry isolation, retained newer drafts, safe rejection recovery, saved uncertain answer, reduced motion pass');
 }finally{await browser.close();await new Promise(r=>server.close(r))}
})().catch(e=>{console.error(e);process.exit(1)});
