/* Read account/usage metadata with the browser session; observe ordinary responses.
 * No prompt is sent and no cookie or conversation text leaves this page. */
(()=>{
 if(window.__motchiQuotaObserver)return;window.__motchiQuotaObserver=true;
 const plans=new Map();let checking=null,lastRefresh=0,generation=0;
 const original=window.fetch,decode=new TextDecoder(),uuid=/^[a-f0-9-]{20,50}$/i;
 const post=value=>window.postMessage({type:'motchi-quota-v1',version:2,...value},location.origin);
 function unavailable(status,at=Date.now()/1000){generation++;plans.clear();post({status,verifiedAt:at});}
 async function boundedBytes(stream){const reader=stream.getReader();let size=0,parts=[];try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>1048576)throw Error('Large body');parts.push(value);}}finally{reader.cancel().catch(()=>{});}const out=new Uint8Array(size);let at=0;for(const part of parts){out.set(part,at);at+=part.length;}return out;}
 async function account(response,at=Date.now()/1000){
   if(!response.ok){if([401,403].includes(response.status))unavailable(response.status===401?'signed-out':'unavailable',at);return false;}
   try{
     const data=JSON.parse(decode.decode(await boundedBytes(response.body))),who=data.account??data,rows=who.memberships;
     if(!uuid.test(who.uuid??'')||!Array.isArray(rows))return false;
     generation++;plans.clear();
     for(const membership of rows){
       const org=membership.organization;if(!uuid.test(org?.uuid??''))continue;
       const capabilities=org.capabilities,tier=org.rate_limit_tier;
       const paid=org.raven_type||/pro|max|team|enterprise|ultra/.test(tier??'')||(Array.isArray(capabilities)&&capabilities.some(c=>/^claude_(pro|max|team|enterprise|ultra)/.test(c)));
       const free=!paid&&(tier==='claude_free'||tier==='default_claude_free'||(tier==='default_claude_ai'&&Array.isArray(capabilities)));
       plans.set(org.uuid,{account:who.uuid,free,at});
     }
     if(plans.size!==1||![...plans.values()].some(p=>p.free))post({status:'unavailable',verifiedAt:at});
     return true;
   }catch{return false;}
 }
 const recent=plan=>plan&&Date.now()/1000-plan.at<=30;
 const fresh=plan=>plan?.free&&recent(plan);
 function emitWindows(org,windows,quotaStatus){
   const plan=plans.get(org);if(!fresh(plan))return;
   post({status:'connected',account:plan.account,organization:org,plan:'free',verifiedAt:plan.at,quotaStatus,windows});
 }
 async function usage(org){
   if(!fresh(plans.get(org)))return;const current=generation;
   try{
     const response=await original.call(window,`/api/organizations/${org}/usage`,{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(8000)});
     let windows=null;
     if(response.ok)windows=MotchiQuota.usage(JSON.parse(decode.decode(await boundedBytes(response.body))));
     if(current===generation)emitWindows(org,windows??{},windows===null?'request-failed':Object.keys(windows).length?'reported':'not-reported');
   }catch{if(current===generation)emitWindows(org,{},'request-failed');}
 }
 async function refresh(){
   if(checking)return checking;
   lastRefresh=Date.now();
   checking=(async()=>{try{
     const at=Date.now()/1000;
     const response=await original.call(window,'/api/account',{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(8000)});
     if(await account(response,at)){
       // Multiple organizations need an actual usage/response URL to select the scope.
       if(plans.size===1){const [org,plan]=plans.entries().next().value;if(plan.free)await usage(org);}
     }
   }catch{}finally{checking=null;}})();return checking;
 }
 async function emit(org,limit){
   if(!uuid.test(org??''))return;
   if(!recent(plans.get(org)))await refresh();
   const windows=MotchiQuota.normalize(limit);if(Object.keys(windows).length)emitWindows(org,windows,'reported');
 }
 async function inspect(response,org,mode){
   if((response.headers.get('content-type')??'').includes('application/json')){try{const data=JSON.parse(decode.decode(await boundedBytes(response.body)));emit(org,data.message_limit??data.error?.message_limit??data.error?.details?.message_limit);}catch{}return;}

   const reader=response.body?.getReader();if(!reader)return;
   let buffer=new Uint8Array(),text='',ended=false;const timer=setTimeout(()=>{ended=true;reader.cancel().catch(()=>{});},120000);
   try{while(!ended){const {done,value}=await reader.read();if(done)break;
     if(mode==='connect'){
       if(buffer.length+value.length>1048581)break;const joined=new Uint8Array(buffer.length+value.length);joined.set(buffer);joined.set(value,buffer.length);buffer=joined;
       while(buffer.length>=5){const size=new DataView(buffer.buffer,buffer.byteOffset+1,4).getUint32(0);if(size>1048576)throw Error('Large frame');if(buffer.length<5+size)break;
         const flag=buffer[0];let payload=buffer.slice(5,5+size);buffer=buffer.slice(5+size);
         if(flag===1&&response.headers.get('connect-content-encoding')==='gzip'){payload=await boundedBytes(new Blob([payload]).stream().pipeThrough(new DecompressionStream('gzip')));}
         if(flag===0||(flag===1&&response.headers.get('connect-content-encoding')==='gzip')){const limit=MotchiQuota.timeline(payload);if(limit)emit(org,limit);}
       }
     }else{
       text+=decode.decode(value,{stream:true});if(text.length>1048576)break;
       let cut;while((cut=text.indexOf('\n\n'))>=0){const part=text.slice(0,cut);text=text.slice(cut+2);
         const json=part.split('\n').filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trim()).join('\n');
         try{const event=JSON.parse(json);if(event.message_limit)emit(org,event.message_limit);}catch{}
       }
     }
   }}catch{}finally{clearTimeout(timer);reader.cancel().catch(()=>{});}
 }
 window.fetch=function(...args){
   let url,org,mode,identity=false,usageOrg,logout=false;const at=Date.now()/1000;
   try{url=new URL(typeof args[0]==='string'?args[0]:args[0].url,location.origin);
     if(url.origin===location.origin){logout=url.pathname==='/api/logout';usageOrg=url.pathname.match(/^\/api\/organizations\/([a-f0-9-]+)\/usage$/i)?.[1];identity=url.pathname==='/api/account'||/^\/api\/bootstrap\/[a-f0-9-]+\/app_start$/.test(url.pathname);const match=url.pathname.match(/^\/api\/organizations\/([a-f0-9-]+)\/chat_conversations\/[^/]+\/(?:retry_)?completion$/i);
       if(match){org=match[1];mode='sse';}
       else if(url.pathname.endsWith('/StreamTimeline')){org=new Headers(args[1]?.headers??args[0]?.headers).get('x-organization-uuid');mode='connect';}
     }
   }catch{}
   const result=original.apply(this,args);
   if(identity)result.then(response=>account(response.clone(),at)).catch(()=>{});
   if(logout)result.then(response=>{if(response.ok)unavailable('signed-out');}).catch(()=>{});
   if(usageOrg)result.then(async response=>{if(!fresh(plans.get(usageOrg)))await refresh();if(response.ok){try{const windows=MotchiQuota.usage(JSON.parse(decode.decode(await boundedBytes(response.clone().body))));if(windows)emitWindows(usageOrg,windows,Object.keys(windows).length?'reported':'not-reported');}catch{}}}).catch(()=>{});
   if(org&&mode)result.then(response=>{void inspect(response.clone(),org,mode);}).catch(()=>{});
   return result;
 };
 const visibleRefresh=()=>{if(document.visibilityState==='visible'&&Date.now()-lastRefresh>=30000)void refresh();};
 if(typeof document!=='undefined'){document.addEventListener('visibilitychange',visibleRefresh);window.addEventListener('focus',visibleRefresh);setInterval(visibleRefresh,60000);visibleRefresh();}
})();
