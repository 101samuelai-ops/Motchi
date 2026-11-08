'use strict';
const {spawn} = require('node:child_process');
const {EventEmitter} = require('node:events');
const readline = require('node:readline');

class Runtime extends EventEmitter {
  constructor(command, args, options = {}) {
    super(); this.next = 1; this.pending = new Map();
    this.child = spawn(command, args, {stdio:['pipe','pipe','pipe'], windowsHide:true, ...options});
    this.child.stderr.on('data', () => {}); // Never echo private model/provider output.
    readline.createInterface({input:this.child.stdout}).on('line', line => {
      if (line.length > 5000000) return;
      try {
        const value = JSON.parse(line);
        if (value.event) return this.emit('event', value);
        const p = this.pending.get(value.id); if (!p) return;
        this.pending.delete(value.id); clearTimeout(p.timer);
        value.error ? p.reject(new Error(value.error)) : p.resolve(value.result);
      } catch {}
    });
    const failed = () => {
      if(this.dead)return;this.dead=true;
      for (const p of this.pending.values()) { clearTimeout(p.timer); p.reject(new Error('Local companion disconnected.')); }
      this.pending.clear(); this.emit('disconnected');
    };
    this.child.stdin.on('error',failed);
    this.child.on('error', failed); this.child.on('exit', failed);
  }
  call(method, params = {}, timeout = 20000) {
    if(this.dead||this.child.stdin.destroyed)return Promise.reject(new Error('Local companion disconnected.'));
    return new Promise((resolve, reject) => {
      const id = this.next++;
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error('Local operation timed out. Refresh before retrying a write.')); }, timeout);
      this.pending.set(id, {resolve,reject,timer});
      this.child.stdin.write(JSON.stringify({id,method,params})+'\n', error => {
        if (error) { clearTimeout(timer); this.pending.delete(id); reject(new Error('Local companion is unavailable.')); }
      });
    });
  }
  close() { if(!this.child.stdin.destroyed)this.child.stdin.end(); }
}
module.exports = {Runtime};
