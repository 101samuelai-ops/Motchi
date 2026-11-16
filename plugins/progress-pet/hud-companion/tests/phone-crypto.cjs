const fs=require('fs'),path=require('path'),vm=require('vm'),assert=require('node:assert/strict');
globalThis.crypto=require('node:crypto').webcrypto;
vm.runInThisContext(fs.readFileSync(path.resolve(__dirname,'../../skills/completion-pet/scripts/phone-secure.js'),'utf8'));
(async()=>{
 const api=MotchiPhoneCrypto,rows=JSON.parse(fs.readFileSync(path.join(__dirname,'phone-crypto-vectors.json'),'utf8'));
 for(const vector of rows){
  const row={channel:vector.channel,...await api.keys(vector.key)};
  if(vector.direction==='request'){
   const packet=await api.seal(row,JSON.parse(vector.plaintext),api.decode(vector.nonce));assert.equal(packet.ciphertext,vector.ciphertext);
  }else{
   const packet={version:1,channel:vector.channel,nonce:vector.nonce,ciphertext:vector.ciphertext};
   assert.deepEqual(await api.open(row,packet,{nonce:vector.requestNonce}),JSON.parse(vector.plaintext));
   await assert.rejects(()=>api.open(row,packet,{nonce:'wrong-request'}));
  }
 }
 for(const audio of [new Uint8Array([82,73,70,70]),new Uint8Array([82,73,70,70]).buffer,new Blob([new Uint8Array([82,73,70,70])])])assert.deepEqual([...await api.audioBytes(audio)],[82,73,70,70]);
 let cancelled=false;
 const stream=new ReadableStream({pull(controller){controller.enqueue(new Uint8Array(1000001))},cancel(){cancelled=true}});
 await assert.rejects(()=>api.boundedResponse(new Response(stream)),/too large/);assert.equal(cancelled,true);
 console.log('Android/WebCrypto known vectors, request binding, audio buffer types and bounded response cancellation pass.');
})().catch(error=>{console.error(error);process.exitCode=1});
