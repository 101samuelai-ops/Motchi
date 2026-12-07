/* Bundled settings only. No browser microphone, preview URL or agent sender. */
window.MOTCHI_SETTINGS_EMBED=true;
document.documentElement.classList.add('motchi-hub-palette');
const initialTheme=new URLSearchParams(location.search).get('theme');
if(['light','dark'].includes(initialTheme)){window.MOTCHI_EMBED_THEME=initialTheme;document.documentElement.dataset.theme=initialTheme;}
const motchiSections=['general','voice','character','projects','planning','attention','connections','device-connection','roles','appearance','privacy'];
const requestedSection=new URLSearchParams(location.search).get('section');
const normalizedSection=requestedSection==='device-connection'?'connections':requestedSection;
window.webkit={messageHandlers:{dog:{postMessage(body){parent.postMessage({channel:'motchi-settings',body},location.origin)}}}};
addEventListener('message',event=>{
 if(event.source!==parent||event.origin!==location.origin)return;
 if(event.data?.channel==='motchi-settings-theme'){
  if(['dark','light'].includes(event.data.theme)){window.MOTCHI_EMBED_THEME=event.data.theme;document.body.dataset.theme=event.data.theme;document.documentElement.dataset.theme=event.data.theme;}
 }else if(event.data?.channel==='motchi-settings-result')window.receive?.(event.data.body);
 else if(event.data?.channel==='motchi-settings-reload')location.reload();
});
addEventListener('DOMContentLoaded',()=>{
 document.body.classList.add('motchi-hub-palette');
 document.getElementById('settingsLayer').removeAttribute('aria-modal');document.getElementById('settingsLayer').setAttribute('role','region');
 openSettings(motchiSections.includes(normalizedSection)?normalizedSection:'general');send({action:'snapshot'});
 // Measure the page, not the viewport, so the HUD has one continuous scroll area.
 const pane=document.getElementById('settingsPane');let height=0;
 new ResizeObserver(()=>{const next=Math.ceil(pane.getBoundingClientRect().height);if(next!==height){height=next;parent.postMessage({channel:'motchi-settings-height',height},location.origin);}}).observe(pane);
 parent.postMessage({channel:'motchi-settings-ready'},location.origin);
 let timer;
 const refresh=()=>{
  if(document.hidden||document.querySelector('textarea:focus,input:focus,select:focus'))return;
  send({action:'settings',requestId:'embed-refresh'});send({action:'snapshot'});
 };
 const syncVisibility=()=>{
  clearInterval(timer);
  if(!document.hidden)timer=setInterval(refresh,5000);
 };
 document.addEventListener('visibilitychange',()=>{syncVisibility();refresh()});
 syncVisibility();
});
