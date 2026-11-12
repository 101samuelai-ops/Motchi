import { useEffect, useState } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import type { NativeHUDGeometry } from "./lib/use-hud-geometry";

/** A companion touch target beside the original strip; all agent marks stay upstream. */
export function MotchiDock({ edge, geometry, primary }: { edge: string; geometry: NativeHUDGeometry|null; primary: boolean }) {
  const [rect, setRect] = useState<{x:number;y:number}|null>(null);
  const [issue, setIssue] = useState("");
  const [expanded, setExpanded] = useState(false);
  const [motion,setMotion]=useState("system");
  const [character,setCharacter]=useState("motchi");
  const [microphone,setMicrophone]=useState(false);
  useEffect(() => {
    const update = () => {
      const strip = document.querySelector(".hud-resting-strip");
      if (!strip) { setRect(null); return; }
      const b = strip.getBoundingClientRect(), vertical = edge === "left" || edge === "right";
      const x = Math.max(2, Math.min(innerWidth-48, vertical ? b.x : b.x-48));
      const y = Math.max(2, Math.min(innerHeight-34, vertical ? b.y-36 : b.y-4));
      setRect(previous => previous?.x === x && previous?.y === y ? previous : {x,y});
    };
    update(); const timer = setInterval(update, 250);
    return () => clearInterval(timer);
  }, [edge]);
  useEffect(() => {
    if (!rect || !isTauri() || !primary || !geometry || geometry.coordinateSpace!=="global-logical-top-left") return;
    let cancelled=false, busy=false;
    const heartbeat=async () => {
      if (busy) return; busy=true;
      try {
        const state=await invoke<{expanded?:boolean;character?:string;microphone?:boolean;motion?:string}>("native_request",{method:"extension",params:{method:"motchi.anchor",params:{x:rect.x+geometry.canvas.x,y:rect.y+geometry.canvas.y,edge,window:getCurrentWindow().label}}});
        if(!cancelled) {setExpanded(!!state.expanded);setCharacter(state.character||"motchi");setMicrophone(!!state.microphone);setMotion(state.motion||"system");}
      } catch { /* Expiry automatically restores Motchi's own island. */ }
      finally { busy=false; }
    };
    void heartbeat(); const timer=setInterval(()=>void heartbeat(),750);
    return () => { cancelled=true;clearInterval(timer); };
  }, [rect,edge,geometry,primary]);
  if (!rect || !primary) return null;
  const coat:Record<string,string>={motchi:"#f0d5ab",shiba:"#e7a15c",husky:"#8595a9",cat:"#c6bdde"};
  return <><style>{`@keyframes motchiBreathe{0%,100%{transform:translateY(0) scaleY(1)}50%{transform:translateY(-1px) scaleY(1.035)}}@keyframes motchiTail{0%,100%{transform:rotate(-4deg)}50%{transform:rotate(5deg)}}.motchi-dock-target svg{overflow:visible;animation:motchiBreathe 4.8s ease-in-out infinite;transform-origin:center bottom}.motchi-dock-target:hover .motchi-rest-tail{animation:motchiTail .5s ease-in-out infinite;transform-origin:77px 45px}.motchi-dock-target[data-motion=reduced] *{animation:none!important}@media(prefers-reduced-motion:reduce){.motchi-dock-target *{animation:none!important}}`}</style><button data-motion={motion} className="motchi-dock-target" aria-label="Talk with Motchi" title={issue || (microphone?"Talk with Motchi · microphone enabled":"Talk with Motchi · microphone paused")}
    style={{position:"absolute",left:rect.x,top:rect.y,width:46,height:32,zIndex:20,border:0,borderRadius:16,padding:0,background:"#19191bf5",cursor:"pointer",opacity:expanded?0:1}}
    onClick={() => { if (!isTauri()) { setIssue("Open the native Motchi HUD to talk."); return; } setIssue(""); void invoke("native_request",{method:"extension",params:{method:"motchi.open",params:{}}}).catch(e=>setIssue(String(e))); }}>
    <svg viewBox="0 0 110 65" aria-hidden="true" style={{width:46,height:32}}><g fill={coat[character]||coat.motchi} stroke="#806146" strokeWidth="1.5"><path className="motchi-rest-tail" d="M77 45q30 0 22-20q-4-8-11 0" fill="none" stroke={coat[character]||coat.motchi} strokeWidth="9" strokeLinecap="round"/><ellipse cx="62" cy="43" rx="31" ry="15"/><ellipse cx="33" cy="42" rx="23" ry="17"/><path d="M16 36q-14-20-3-20q14 1 15 12m15 0q14-19 17-6q0 13-10 17"/></g><ellipse cx="32" cy="48" rx="13" ry="9" fill="#fff0da"/><path d="M20 40q5 4 10 0m8 0q5 4 10 0" fill="none" stroke="#806146" strokeWidth="2" strokeLinecap="round"/><ellipse cx="33" cy="46" rx="3" ry="2" fill="#806146"/><ellipse cx="23" cy="57" rx="16" ry="4" fill="#fff0da"/></svg>
    {microphone && <span aria-label="Microphone enabled" style={{position:"absolute",right:5,top:4,width:4,height:4,borderRadius:4,background:"#79cbaa"}}/>}
  </button></>;
}
