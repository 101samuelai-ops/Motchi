/* The provider redirects blocked sessions outside claude.ai. No account or page text is read. */
(()=>{
 if(location.origin!=='https://claude.com'||location.pathname!=='/app-unavailable-in-region')return;
 const observedAt=performance.timeOrigin/1000;let reported=false;
 const report=()=>{const age=Date.now()/1000-observedAt;if(reported||document.visibilityState!=='visible'||age<0||age>30)return;reported=true;chrome.runtime.sendMessage({version:3,status:'region-blocked',observedAt}).catch(()=>{});};
 document.addEventListener('visibilitychange',report);window.addEventListener('focus',report);
 report();
})();
