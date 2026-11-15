/* One acknowledged toggle for the conversation and shared settings. No capture API. */
window.MotchiMicrophone={create(send,changed){
 let pending=null,error='',sequence=0;
 return {
  set(enabled){
   if(pending||typeof enabled!=='boolean')return;
   error='';const requestId='microphone-'+Date.now()+'-'+(++sequence);
   const timer=setTimeout(()=>{if(pending?.requestId===requestId){pending=null;error='Microphone did not respond. Check its status, then try again.';changed();}},10000);
   pending={requestId,enabled,timer};changed();
   send({action:'desktopVoice',enabled,requestId});
  },
  receive(message){
   if(pending&&message.requestId===pending.requestId){clearTimeout(pending.timer);pending=null;error=message.error||'';}
  },
  view(state){
   const issue=error||state.issue||'';
   const status=pending?(pending.enabled?'Starting microphone…':'Pausing microphone…'):issue?issue:state.starting?'Starting microphone…':state.enabled?(state.running?(state.wakeReady?'Microphone on · say Motchi / 莫奇':'Microphone on · preparing name detection…'):'Connecting microphone…'):'Microphone paused';
   return {pending:!!pending,desired:pending?.enabled,issue,status,label:pending?(pending.enabled?'Starting…':'Pausing…'):state.enabled?'Pause microphone':'Enable microphone'};
  }
 };
}};
