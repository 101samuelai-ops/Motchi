/* Shared WebCrypto envelope. Pairing fragments never go to the relay HTTP server. */
(()=>{
 const utf8=new TextEncoder(),text=new TextDecoder();
 const encode=bytes=>{let value='';for(let i=0;i<bytes.length;i+=8192)value+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(value).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')};
 const decode=value=>{if(typeof value!=='string'||value.length>5500000||!/^[A-Za-z0-9_-]*$/.test(value))throw Error('Invalid encrypted data.');return Uint8Array.from(atob(value.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))};
 const origin=value=>{const u=new URL(value);if(u.protocol!=='https:'||u.username||u.password||u.search||u.hash||!['','/'].includes(u.pathname))throw Error('Use the exact HTTPS pairing link from Motchi.');return u.origin};
 function parse(value){
  const link=new URL(value.trim());if(!['motchi:','https:'].includes(link.protocol)||!link.hash)throw Error('Paste the complete pairing link from Motchi.');
  const row=JSON.parse(text.decode(decode(link.hash.slice(1))));
  if(row.version!==1||!/^([a-f0-9]{32})$/.test(row.hostId)||!/^([a-f0-9]{24,64})$/.test(row.channel)||decode(row.key).length!==32||!/^([a-f0-9]{64})$/.test(row.certificateSHA256)||!['status','control'].includes(row.scope))throw Error('Invalid Motchi pairing invitation.');
  row.endpoint=origin(row.endpoint);row.relay=row.relay?origin(row.relay):'';return row;
 }
 async function keys(secret){
  const material=await crypto.subtle.importKey('raw',decode(secret),'HKDF',false,['deriveKey']);
  const derive=info=>crypto.subtle.deriveKey({name:'HKDF',hash:'SHA-256',salt:utf8.encode('motchi-phone-v1'),info:utf8.encode(info)},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt']);
  return {requestKey:await derive('request'),responseKey:await derive('response')};
 }
 async function seal(row,body,nonce=crypto.getRandomValues(new Uint8Array(12))){
  const aad=utf8.encode('motchi-phone-v1|request|'+row.channel);
  const ciphertext=await crypto.subtle.encrypt({name:'AES-GCM',iv:nonce,additionalData:aad,tagLength:128},row.requestKey,utf8.encode(JSON.stringify(body)));
  return {version:1,channel:row.channel,nonce:encode(nonce),ciphertext:encode(new Uint8Array(ciphertext))};
 }
 async function open(row,packet,request){
  if(packet.version!==1||packet.channel!==row.channel||decode(packet.nonce).length!==12)throw Error('The encrypted response identity did not match.');
  const aad=utf8.encode('motchi-phone-v1|response|'+row.channel+'|'+request.nonce);
  const raw=await crypto.subtle.decrypt({name:'AES-GCM',iv:decode(packet.nonce),additionalData:aad,tagLength:128},row.responseKey,decode(packet.ciphertext));
  return JSON.parse(text.decode(raw));
 }
 async function boundedResponse(response){
  const reader=response.body.getReader(),parts=[];let length=0;
  try{while(true){const {done,value}=await reader.read();if(done)break;length+=value.length;if(length>4000000)throw Error('The encrypted response is too large.');parts.push(value)}}
  finally{reader.cancel().catch(()=>{})}
  const bytes=new Uint8Array(length);let at=0;for(const part of parts){bytes.set(part,at);at+=part.length}return text.decode(bytes);
 }
 const audioBytes=async value=>value instanceof ArrayBuffer?new Uint8Array(value):ArrayBuffer.isView(value)?new Uint8Array(value.buffer,value.byteOffset,value.byteLength):new Uint8Array(await value.arrayBuffer());
 globalThis.MotchiPhoneCrypto={encode,decode,parse,keys,seal,open,boundedResponse,audioBytes};
 if(typeof window==='undefined'||!window.indexedDB)return;
 let current=null;
 const database=new Promise((resolve,reject)=>{const r=indexedDB.open('motchi-secure-phone',1);r.onupgradeneeded=()=>r.result.createObjectStore('connection');r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(Error('Secure phone storage is unavailable.'))});
 async function store(value){const db=await database;return new Promise((resolve,reject)=>{const t=db.transaction('connection','readwrite');t.objectStore('connection').put(value,'mac');t.oncomplete=()=>resolve();t.onerror=()=>reject(Error('Could not save this phone connection.'))})}
 const ready=database.then(db=>new Promise((resolve,reject)=>{const r=db.transaction('connection').objectStore('connection').get('mac');r.onsuccess=()=>{current=r.result||null;resolve()};r.onerror=()=>reject(Error('Could not read this phone connection.'))}));
 async function exchange(row,path,body,options={}){
  if(!row){const error=Error('Pair this phone with Motchi first.');error.status=401;throw error}
  if(row.expiresAt&&row.expiresAt<=Date.now()/1000){const error=Error('This phone pairing expired. Review pending receipts before pairing again.');error.status=401;throw error}
  if(row.relay!==location.origin)throw Error('Open the exact web pairing link from Motchi on its configured relay.');
  const id=crypto.randomUUID(),request=await seal(row,{id,at:Date.now()/1000,method:body===undefined?'GET':'POST',path,body:options.audio?{audio:encode(await audioBytes(body))}:body??null});
  const serialized=JSON.stringify(request);if(serialized.length>4000000)throw Error('This recording or message is too large.');
  const controller=new AbortController(),abort=()=>controller.abort();
  if(options.signal?.aborted)abort();else options.signal?.addEventListener('abort',abort,{once:true});
  const timer=setTimeout(abort,95000);let response,raw;
  try{response=await fetch('/v1/request/'+row.hostId,{method:'POST',headers:{'Content-Type':'application/json'},body:serialized,
    credentials:'omit',cache:'no-store',redirect:'error',signal:controller.signal});raw=await boundedResponse(response)}
  finally{clearTimeout(timer);options.signal?.removeEventListener('abort',abort)}
  const packet=JSON.parse(raw);if(!response.ok)throw Error(packet.error||'The Mac is unavailable. Your existing receipt is preserved.');
  const result=await open(row,packet,request);if(result.id!==id)throw Error('The response belongs to a different request.');
  if(result.status!==200){const error=Error(result.body?.error||'The Mac could not finish this action.');error.status=result.status;throw error}
  return result.body;
 }
 globalThis.MotchiSecure={
  ready,
  async request(path,body,options={}){await ready;return exchange(current,path,body,options)},
  async pair(link,name,options={}){
   await ready;const invitation=parse(link);if(invitation.scope!=='control')throw Error('Create a phone conversation invitation on your Mac.');
   const row={...invitation,...await keys(invitation.key)};delete row.key;
   const result=await exchange(row,'/api/pair',{name},options);
   if(result.scope!=='control'||!/^([a-f0-9]{24,64})$/.test(result.channel)||decode(result.key).length!==32)throw Error('The Mac did not grant a valid conversation connection.');
   const saved={...row,...await keys(result.key),channel:result.channel,expiresAt:result.expiresAt};
   await store(saved);current=saved;return result;
  }
 };
 if(location.hash){try{const link=location.href;parse(link);window.addEventListener('DOMContentLoaded',()=>{const input=document.getElementById('code');if(input){input.value=link;input.dispatchEvent(new Event('input',{bubbles:true}))}},{once:true});history.replaceState(null,'',location.pathname)}catch{}}
})();
