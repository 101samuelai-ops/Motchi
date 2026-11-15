/* Same ground as Agent HUD useHUDLayout/tokens. The native host supplies only
   validated presentation values, never HTML/CSS. Theme updates keep input DOM. */
(()=>{
 let look={appearance:'dark',solidTransparency:.18},owned=false;
 const media=matchMedia('(prefers-color-scheme:light)');
 function paint(updateDialog=true){
  const light=look.appearance==='light'||(look.appearance==='system'&&media.matches),alpha=1-look.solidTransparency;
  const node=document.body;
  node.dataset.surfaceTheme=light?'light':'dark';
  node.style.setProperty('--hud-fill',`rgba(${light?'245,245,247':'0,0,0'},${alpha})`);
  node.style.setProperty('--hud-outline',`rgba(${light?'0,0,0':'255,255,255'},${(light?.106:.075)*alpha})`);
  node.style.setProperty('--hud-shadow',`0 9px 30px rgba(0,0,0,${.133*alpha})`);
  node.style.setProperty('--hud-secondary',light?(alpha===1?'#6e6e73':'rgba(0,0,0,.55)'):(alpha===1?'#98989d':'rgba(255,255,255,.6)'));
  if(updateDialog&&typeof applyVisualSettings==='function')applyVisualSettings(false);
 }
 window.MotchiSurface={get appearance(){return owned?look.appearance:undefined},sync(theme){if(!owned){look.appearance=theme;paint(false)}},apply(value){
  if(!value||!['light','dark','system'].includes(value.appearance))return;
  const n=value.solidTransparency;
  document.body.dataset.surfaceDensity=["normal","compact","comfortable"].includes(value.layoutDensity)?value.layoutDensity:"normal";
  owned=true;look={appearance:value.appearance,solidTransparency:typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1?n:.18};
  paint();
 }};
 media.addEventListener('change',()=>paint());
 // Startup paint does not call the dialog before its lexical bindings exist.
 document.addEventListener('DOMContentLoaded',()=>paint(),{once:true});
})();
