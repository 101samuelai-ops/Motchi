const fs=require('node:fs');
const path=require('node:path');
const {Arch}=require('builder-util');
const crypto=require('node:crypto');
module.exports=async context=>{
  const root=path.resolve(__dirname,'..');
  const file=path.join(root,'build/service/runtime.json');
  if(!fs.existsSync(file))throw Error('Build the native Python sidecars before packaging.');
  const runtime=JSON.parse(fs.readFileSync(file,'utf8'));
  if(runtime.platform!==context.electronPlatformName||runtime.arch!==Arch[context.arch]||runtime.protocol!==1)
    throw Error('The Python runtime does not match this installer platform/architecture/protocol. Build on its native target.');
  const service=path.join(root,'service');
  const bytes=Buffer.concat(fs.readdirSync(service).filter(n=>n.endsWith('.py')).sort().flatMap(n=>[Buffer.from(n+'\0'),fs.readFileSync(path.join(service,n))]));
  if(runtime.source_sha256!==crypto.createHash('sha256').update(bytes).digest('hex'))
    throw Error('Python sidecars are stale. Rebuild them before packaging this source version.');
};
