'use strict';
const crypto=require('node:crypto');
function canonical(value){
  if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
  if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';
  return JSON.stringify(value);
}
function https(value){const u=new URL(value);if(u.protocol!=='https:'||u.username||u.password)throw Error('Updates require an HTTPS address without credentials.');return u;}
function version(v){if(typeof v!=='string'||!/^\d+\.\d+\.\d+$/.test(v))throw Error('Invalid update version.');return v.split('.').map(Number);}
function newer(a,b){const x=version(a),y=version(b);for(let i=0;i<3;i++){if(x[i]!==y[i])return x[i]>y[i];}return false;}
function verify(envelope,{publicKey,platform,protocol,current}){
  const p=envelope.payload;
  if(!p||typeof envelope.signature!=='string'||envelope.signature.length>200)throw Error('Invalid signed update manifest.');
  const key=crypto.createPublicKey(publicKey);
  if(key.asymmetricKeyType!=='ed25519'||!crypto.verify(null,Buffer.from(canonical(p)),key,Buffer.from(envelope.signature,'base64')))throw Error('Update signature verification failed.');
  if(p.platform!==platform||!Number.isInteger(p.protocol_min)||!Number.isInteger(p.protocol_max)||p.protocol_min>protocol||p.protocol_max<protocol)throw Error('This update is incompatible with the local platform/protocol.');
  if(!/^[a-f0-9]{64}$/.test(p.sha256||''))throw Error('Update digest is missing.');
  https(p.url);version(p.version);
  return {available:newer(p.version,current),version:p.version,url:p.url,sha256:p.sha256,
    message:newer(p.version,current)?`Motchi ${p.version} is available. Verify its OS publisher before installing.`:'You have the latest configured version.'};
}
async function check(config,identity){
  if(!config.manifest_url||!config.public_key)return {available:false,message:'Software updates are not configured for this development build.'};
  const response=await fetch(https(config.manifest_url),{redirect:'error',signal:AbortSignal.timeout(10000)});
  if(!response.ok)throw Error('The official update channel is unavailable.');
  let body='';for await(const chunk of response.body){body+=Buffer.from(chunk).toString('utf8');if(body.length>32768)throw Error('Update manifest is too large.');}
  return verify(JSON.parse(body),{...identity,publicKey:config.public_key});
}
module.exports={canonical,verify,check};
