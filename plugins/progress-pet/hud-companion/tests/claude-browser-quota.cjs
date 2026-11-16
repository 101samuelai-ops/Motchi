const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const org='a'.repeat(32),account='b'.repeat(32),now=Date.now();
const settle=()=>new Promise(r=>setTimeout(r,40));
function observer({usage={},status=200,memberships,accountStatus=200}={}){
 const posts=[],requests=[],listeners={},timers=[];let currentStatus=accountStatus;
 const sandbox={Date,AbortSignal,URL,Headers,Response,Blob,DecompressionStream,TextDecoder,Uint8Array,DataView,setTimeout,clearTimeout,setInterval:(fn,ms)=>timers.push({fn,ms}),location:{origin:'https://claude.ai'},document:{visibilityState:'visible',addEventListener:(name,fn)=>listeners[name]=fn}};
 sandbox.window=sandbox;sandbox.addEventListener=(name,fn)=>listeners[name]=fn;sandbox.postMessage=value=>posts.push(value);
 sandbox.fetch=async(url,options={})=>{
  requests.push({url,options});
  if(String(url).endsWith('/account'))return Response.json({uuid:account,memberships:memberships??[{organization:{uuid:org,capabilities:['chat'],rate_limit_tier:'default_claude_ai'}}]},{status:currentStatus});
  if(String(url).endsWith('/usage'))return Response.json(usage,{status});
  throw Error('Unexpected network request');
 };
 for(const name of ['quota.js','observe.js'])vm.runInNewContext(fs.readFileSync(__dirname+'/../claude-free-observer/'+name,'utf8'),sandbox);
 return {sandbox,posts,requests,listeners,timers,signOut:()=>currentStatus=401};
}
(async()=>{
 const live=observer({usage:{five_hour:{utilization:32,resets_at:new Date(now+3600000).toISOString()}}});await settle();
 assert.equal(live.posts.at(-1)?.windows?.['5h']?.usedPercent,32,'Signed-in page must read usage without a message');
 assert.equal(live.posts.at(-1).account,account);assert.equal(live.posts.at(-1).organization,org);
 assert.equal(live.posts.at(-1).quotaStatus,'reported');assert.equal(live.timers.length,1,'Refresh must not register another polling timer');
 assert.ok(live.requests.every(r=>(r.options.method??'GET')==='GET'&&!r.options.body&&!r.options.headers));
 assert.equal(live.requests.length,2);assert.ok(!JSON.stringify(live.posts).includes('memberships'));
 const absent=observer();await settle();assert.equal(absent.posts.at(-1)?.quotaStatus,'not-reported');assert.equal(Object.keys(absent.posts.at(-1).windows).length,0);
 const failed=observer({status:403});await settle();assert.equal(failed.posts.at(-1)?.quotaStatus,'request-failed');assert.equal(Object.keys(failed.posts.at(-1).windows).length,0);
 const ambiguous=observer({memberships:[{organization:{uuid:org,capabilities:['chat'],rate_limit_tier:'default_claude_ai'}},{organization:{uuid:'c'.repeat(32),capabilities:['chat'],rate_limit_tier:'default_claude_ai'}}]});await settle();assert.equal(ambiguous.requests.length,1);assert.equal(ambiguous.posts.at(-1)?.status,'unavailable','Ambiguous scope must revoke a previous selected account');
 const unauthenticated=observer({accountStatus:401});await settle();assert.equal(unauthenticated.posts.at(-1)?.status,'signed-out');assert.equal(unauthenticated.requests.length,1);
 const challenged=observer({accountStatus:403});await settle();assert.equal(challenged.posts.at(-1)?.status,'unavailable','A browser check does not establish sign-out');
 live.signOut();await live.sandbox.fetch('/api/account');await settle();assert.equal(live.posts.at(-1)?.status,'signed-out');
 console.log('Browser quota: read-only startup, exact identity, empty/refused usage, ambiguous membership and sign-out passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
