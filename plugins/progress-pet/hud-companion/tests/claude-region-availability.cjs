const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const base=__dirname+'/../claude-free-observer/';
function page(url,visible=true,loadedAt=1700000000000,injectedAt=loadedAt){
 const location=new URL(url),sent=[],listeners={},timers=[];let now=injectedAt;
 const sandbox={URL,Date:{now:()=>now},performance:{timeOrigin:loadedAt},location,document:{visibilityState:visible?'visible':'hidden',addEventListener:(name,fn)=>listeners[name]=fn},chrome:{runtime:{sendMessage:async value=>sent.push(value)}},setInterval:(fn,ms)=>timers.push({fn,ms})};
 sandbox.window=sandbox;sandbox.addEventListener=(name,fn)=>listeners[name]=fn;
 const manifest=JSON.parse(fs.readFileSync(base+'manifest.json','utf8'));
 for(const entry of manifest.content_scripts){
  const matches=entry.matches.some(pattern=>new RegExp('^'+pattern.replace(/[.+?^${}()|[\]\\]/g,'\\$&').replaceAll('*','.*')+'$').test(url));
  if(matches)for(const name of entry.js)vm.runInNewContext(fs.readFileSync(base+name,'utf8'),sandbox);
 }
 return {sent,listeners,timers,sandbox,advance:ms=>now+=ms};
}
const blocked=page('https://claude.com/app-unavailable-in-region#_');
assert.equal(blocked.sent.at(-1)?.status,'region-blocked','The exact provider region page must publish availability even without account API access');
assert.deepEqual(Object.keys(blocked.sent[0]).sort(),['observedAt','status','version']);
const observedAt=blocked.sent[0].observedAt,recoveredAccount={verifiedAt:observedAt+20};
blocked.listeners.focus();blocked.listeners.focus();assert.equal(blocked.sent.length,1,'Repeated focus events must not flood native messaging');
blocked.sandbox.document.visibilityState='hidden';blocked.timers.forEach(timer=>timer.fn());assert.equal(blocked.sent.length,1,'Hidden region pages must not renew the active availability lease');
blocked.advance(31000);
blocked.sandbox.document.visibilityState='visible';blocked.listeners.visibilitychange();blocked.listeners.focus();
blocked.advance(60000);blocked.timers.forEach(timer=>timer.fn());
assert.equal(blocked.sent.length,1,'Refocusing or heartbeating an old error document must not refresh the provider observation');
assert.ok(blocked.sent.every(record=>record.observedAt<recoveredAccount.verifiedAt),'A recovered account must stay newer than the old error document');
const hidden=page('https://claude.com/app-unavailable-in-region#_',false);hidden.advance(10000);hidden.sandbox.document.visibilityState='visible';hidden.listeners.visibilitychange();
assert.equal(hidden.sent[0].observedAt,observedAt,'A fresh delayed report retains document time instead of focus time');
assert.equal(page('https://claude.com/app-unavailable-in-region#_',true,1700000000000,1700000060000).sent.length,0,'Late injection cannot make an old document current');
assert.ok(page('https://claude.com/app-unavailable-in-region#_',true,1700000060000).sent[0].observedAt>recoveredAccount.verifiedAt,'A genuinely new navigation can report a newer restriction');
assert.equal(page('https://claude.com/app-unavailable-in-region#_',false).sent.length,0);
assert.equal(page('https://claude.com/app-unavailable-in-region-lookalike').sent.length,0);
assert.equal(page('https://claude.com/pricing').sent.length,0);

(async()=>{
 let listener;const saved=[];
 vm.runInNewContext(fs.readFileSync(base+'background.js','utf8'),{URL,chrome:{runtime:{onMessage:{addListener:fn=>listener=fn},sendNativeMessage:async(name,value)=>{saved.push({name,value});return {saved:true};}}}});
 const message={version:3,status:'region-blocked',observedAt:Date.now()/1000};
 const send=async(url,data=message)=>{listener(data,{tab:{id:1},url},()=>{});await Promise.resolve();};
 await send('https://claude.com/app-unavailable-in-region#_');assert.equal(saved.length,1);
 for(const url of ['https://claude.com/pricing','https://claude.com/app-unavailable-in-region-lookalike','https://evil.example/app-unavailable-in-region','https://claude.ai/new','bad url'])await send(url);
 await send('https://claude.com/app-unavailable-in-region',{version:2,status:'connected'});
 assert.equal(saved.length,1,'Only the exact provider page may forward a region availability record');
 await send('https://claude.ai/new',{version:2,status:'connected'});assert.equal(saved.length,2,'Existing browser quota records remain compatible');
 console.log('Claude region availability: navigation time, stale-tab recovery, scoped page and background origin/version validation passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
