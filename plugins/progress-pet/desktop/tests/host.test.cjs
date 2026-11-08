'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const http=require('node:http');
const provider=require('../lib/provider.cjs');
const {Vault}=require('../lib/vault.cjs');
const {Agensi,validAuthorization,validCallback,skillInstructions}=require('../lib/agensi.cjs');
const {Runtime}=require('../lib/rpc.cjs');

test('literal routing, ambiguity and exact project lock',()=>{
  const projects=[{id:'one',name:'Motchi'},{id:'two',name:'Other'}];
  assert.equal(provider.chooseProject('How is Motchi doing?',projects,null).projectId,'one');
  assert.equal(provider.chooseProject('all projects',projects,'one').projectId,null);
  assert.equal(provider.chooseProject('all projects including Motchi',projects,'one').projectId,null);
  assert.equal(provider.chooseProject('Motchi, how is Other doing?',projects,'one').projectId,'two');
  assert.equal(provider.chooseProject('what next?',projects,'one').projectId,'one');
  assert.equal(provider.chooseProject('Motchi and Other',projects,null).choices.length,2);
  assert.throws(()=>provider.decodeAnswer('{"text":"Answer","project_id":"two"}',projects,'one'));
});
test('provider transport rejects unsafe endpoints',()=>{
  for(const url of ['http://example.com/v1','https://user:secret@example.com','file:///tmp/a'])assert.throws(()=>provider.endpoint(url));
  assert.equal(provider.endpoint('http://127.0.0.1:9999/v1').hostname,'127.0.0.1');
});
test('Windows provider resolves a native executable and does not execute cmd shims',async()=>{
  const folder=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-cli-'));
  try{
    fs.writeFileSync(path.join(folder,'codex.cmd'),'unused fixture');
    await assert.rejects(provider.codexCommand({},'win32',{PATH:folder}),/native Codex/);
    fs.writeFileSync(path.join(folder,'codex.exe'),'unused fixture');
    assert.equal(await provider.codexCommand({},'win32',{PATH:folder}),path.join(folder,'codex.exe'));
  }finally{fs.rmSync(folder,{recursive:true,force:true});}
});
test('encrypted vault refuses unavailable credential protection',()=>{
  const folder=fs.mkdtempSync(path.join(os.tmpdir(),'motchi-vault-'));
  try{
    const safe={isEncryptionAvailable:()=>false};const vault=new Vault(folder,safe);
    assert.throws(()=>vault.set('provider',{key:'secret'}));assert.equal(fs.readdirSync(folder).length,0);
    assert.throws(()=>vault.file('../escape'));
  }finally{fs.rmSync(folder,{recursive:true,force:true});}
});
test('OAuth accepts only expected state, loopback host and official authorization',()=>{
  const redirect='http://127.0.0.1:1234/oauth/callback';
  const request={method:'GET',headers:{host:'127.0.0.1:1234'},url:'/oauth/callback?state=random&code=x'};
  assert.ok(validCallback(request,redirect,'random'));
  assert.ok(!validCallback({...request,headers:{host:'evil.example'}},redirect,'random'));
  assert.ok(!validCallback(request,redirect,'wrong'));
  assert.ok(validAuthorization('https://www.agensi.io/oauth/authorize'));
  assert.ok(!validAuthorization('https://agensi.io.attacker.example/oauth'));
  assert.ok(!validAuthorization('http://agensi.io/oauth'));
});
test('purchased skill stays in invocation memory',async()=>{
  const writes=[];const agensi=new Agensi({vault:{set:(...a)=>writes.push(a)},openExternal:()=>{}});
  const skill='---\nname: motchi-project-companion\n---\n## Connect and establish context\nOwn test fixture.';
  agensi.client={callTool:async()=>({content:[{type:'text',text:skill}]})};
  assert.equal((await agensi.loadSkill('motchi-project-companion')).text,skill);
  assert.equal(writes.length,0);
  assert.throws(()=>skillInstructions({content:[{type:'text',text:'Motchi listing — buy it to use.'}]}),/owned/);
  assert.throws(()=>skillInstructions({content:[{type:'text',text:JSON.stringify({requires_credits:true,content:skill})}]}),/owned/);
});
test('answers include supplied evidence and work stays a draft intent',async()=>{
  let sent;
  const server=http.createServer((req,res)=>{let data='';req.on('data',x=>data+=x);req.on('end',()=>{
    sent=JSON.parse(data);res.setHeader('content-type','application/json');res.end(JSON.stringify({choices:[{message:{content:JSON.stringify({text:'Tablet support is a draft.',intent:'propose_work',project_id:'one',instruction:'Add tablet support'})}}]}));
  });});
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  try{
    const result=await provider.answer({config:{kind:'compatible',endpoint:`http://127.0.0.1:${server.address().port}/v1`,model:'fixture'},skill:'own test skill',question:'Add tablet support',projects:[{id:'one',name:'Motchi',remaining:[]}],projectId:'one',contexts:[{project_id:'one',messages:[{role:'assistant',body:'Verified input rendering'}]}]});
    assert.equal(result.intent,'propose_work');assert.match(sent.messages[0].content,/Verified input rendering/);
    assert.match(sent.messages[0].content,/user-confirmed draft/);
  }finally{await new Promise(resolve=>server.close(resolve));}
});
test('sidecar disconnect rejects pending calls instead of hanging',async()=>{
  const runtime=new Runtime(process.execPath,['-e','process.stdin.resume();setTimeout(()=>process.exit(0),30)']);
  await assert.rejects(runtime.call('anything',{},1000),/disconnected/);
});
