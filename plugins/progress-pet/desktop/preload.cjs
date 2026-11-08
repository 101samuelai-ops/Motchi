'use strict';
const {contextBridge,ipcRenderer}=require('electron');
const allowed=new Set(['ready','settings','select','add-project','ask','confirm-work','manual-task','undo','reply',
  'microphone','talk','finish','audio','playback','end','hide','clear-chat','import-models','save-provider',
  'connect-agensi','disconnect-agensi','open-docs','export-mcp','check-updates','open-update']);
contextBridge.exposeInMainWorld('motchi',{
  invoke:async(action,args={})=>{
    if(!allowed.has(action))throw Error('Unsupported action.');
    const result=await ipcRenderer.invoke('motchi:action',{action,args});
    if(!result.ok)throw Error(result.error);return result.result;
  },
  subscribe:callback=>{const listener=(_event,value)=>callback(value);ipcRenderer.on('motchi:event',listener);return()=>ipcRenderer.removeListener('motchi:event',listener);}
});
