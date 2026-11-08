'use strict';
const fs = require('node:fs');
const path = require('node:path');

class Vault {
  constructor(folder, safeStorage) { this.folder = folder; this.safe = safeStorage; fs.mkdirSync(folder,{recursive:true,mode:0o700}); }
  file(name) { if (!/^[a-z0-9-]+$/.test(name)) throw Error('Invalid vault key.'); return path.join(this.folder,name+'.vault'); }
  get(name) {
    try { return JSON.parse(this.safe.decryptString(fs.readFileSync(this.file(name)))); }
    catch { return undefined; }
  }
  set(name,value) {
    if (!this.safe.isEncryptionAvailable()) throw Error('System credential protection is unavailable. Credentials were not saved.');
    const data=this.safe.encryptString(JSON.stringify(value)), file=this.file(name), temp=file+'.tmp';
    fs.writeFileSync(temp,data,{mode:0o600}); fs.renameSync(temp,file);
  }
  delete(name) { fs.rmSync(this.file(name),{force:true}); }
}
module.exports={Vault};
