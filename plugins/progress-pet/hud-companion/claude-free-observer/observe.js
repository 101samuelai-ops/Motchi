/* Observe existing message responses. Only an account metadata GET may refresh plan identity. */
(()=>{
 if(window.__motchiQuotaObserver)return;window.__motchiQuotaObserver=true;
 const plans=new Map();let checking=null;
 const original=window.fetch,decode=new TextDecoder(),uuid=/^[a-f0-9-]{20,50}$/i;
 async function emit(org,limit){
   if(!uuid.test(org??''))return;
   if(!plans.has(org)||Date.now()-plans.get(org).at>30000){
     if(!checking)checking=(async()=>{try{const response=await original.call(window,'/api/account',{credentials:'same-origin',cache:'no-store',signal:AbortSignal.timeout(8000)});if(response.ok)await account(response);}catch{}finally{checking=null;}})();
     await checking;
   }
   const plan=plans.get(org);if(!plan||!plan.free||Date.now()-plan.at>30000)return;const windows=MotchiQuota.normalize(limit);if(uuid.test(org)&&Object.keys(windows).length)window.postMessage({type:'motchi-quota-v1',organization:org,plan:'free',windows},location.origin);}
 async function boundedBytes(stream){const reader=stream.getReader();let size=0,parts=[];try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>1048576)throw Error('Large body');parts.push(value);}}finally{reader.cancel().catch(()=>{});}const out=new Uint8Array(size);let at=0;for(const part of parts){out.set(part,at);at+=part.length;}return out;}
 async function account(response){try{const data=JSON.parse(decode.decode(await boundedBytes(response.body)));const rows=(data.account??data).memberships;for(const membership of rows??[]){const org=membership.organization;if(!uuid.test(org?.uuid??''))continue;const capabilities=org.capabilities;const tier=org.rate_limit_tier;const paid=org.raven_type||/pro|max|team|enterprise|ultra/.test(tier??'')||capabilities?.some(c=>/^claude_(pro|max|team|enterprise|ultra)/.test(c));plans.set(org.uuid,{free:!paid&&(tier==='claude_free'||tier==='default_claude_free'||(tier==='default_claude_ai'&&Array.isArray(capabilities))),at:Date.now()});}}catch{}}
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
   let url,org,mode,identity=false;
   try{url=new URL(typeof args[0]==='string'?args[0]:args[0].url,location.origin);
     if(url.origin===location.origin){identity=url.pathname==='/api/account'||/^\/api\/bootstrap\/[a-f0-9-]+\/app_start$/.test(url.pathname);const match=url.pathname.match(/^\/api\/organizations\/([a-f0-9-]+)\/chat_conversations\/[^/]+\/(?:retry_)?completion$/i);
       if(match){org=match[1];mode='sse';}
       else if(url.pathname.endsWith('/StreamTimeline')){org=new Headers(args[1]?.headers??args[0]?.headers).get('x-organization-uuid');mode='connect';}
     }
   }catch{}
   const result=original.apply(this,args);
   if(identity)result.then(response=>{if(response.ok)void account(response.clone());}).catch(()=>{});
   if(org&&mode)result.then(response=>{void inspect(response.clone(),org,mode);}).catch(()=>{});
   return result;
 };
})();
