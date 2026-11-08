const {test}=require('node:test');
const assert=require('node:assert/strict');
const crypto=require('node:crypto');
const {canonical,verify,check}=require('../lib/updates.cjs');
test('signed updates reject tampering, wrong platform and incompatible protocol',()=>{
  const {publicKey,privateKey}=crypto.generateKeyPairSync('ed25519');
  const identity={publicKey:publicKey.export({type:'spki',format:'pem'}),platform:'darwin-arm64',protocol:1,current:'0.1.0'};
  const payload={version:'0.2.0',platform:'darwin-arm64',protocol_min:1,protocol_max:1,sha256:'0'.repeat(64),url:'https://downloads.example/motchi.dmg'};
  const envelope={payload,signature:crypto.sign(null,Buffer.from(canonical(payload)),privateKey).toString('base64')};
  assert.ok(verify(envelope,identity).available);
  assert.throws(()=>verify({...envelope,payload:{...payload,version:'9.0.0'}},identity),/signature/);
  assert.throws(()=>verify(envelope,{...identity,platform:'win32-x64'}),/incompatible/);
  assert.throws(()=>verify(envelope,{...identity,protocol:2}),/incompatible/);
  assert.equal(verify(envelope,{...identity,current:'0.3.0'}).available,false);
});
test('unconfigured development build makes no update request',async()=>{
  const result=await check({manifest_url:null,public_key:null},{});
  assert.equal(result.available,false);assert.match(result.message,/not configured/);
});
