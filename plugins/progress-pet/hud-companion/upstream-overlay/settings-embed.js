/* Bundled settings only. No browser microphone, preview URL or agent sender. */
window.MOTCHI_SETTINGS_EMBED=true;
window.webkit={messageHandlers:{dog:{postMessage(body){parent.postMessage({channel:'motchi-settings',body},location.origin)}}}};
addEventListener('message',event=>{
 if(event.source!==parent||event.origin!==location.origin||event.data?.channel!=='motchi-settings-result')return;
 window.receive?.(event.data.body);
});
addEventListener('DOMContentLoaded',()=>{
 openSettings('general');send({action:'snapshot'});
 setInterval(()=>{if(document.querySelector('textarea:focus,input:focus,select:focus'))return;send({action:'settings',requestId:'embed-refresh'});send({action:'snapshot'})},5000);
});
