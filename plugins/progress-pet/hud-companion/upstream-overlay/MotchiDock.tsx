import { BotMark } from "@agent-hud/hud/BotMark";
import { useEffect, useLayoutEffect, useState, useRef } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import "./motchi-pet.js";
import type { NativeHUDGeometry } from "./lib/use-hud-geometry";

type Pet = { state:string; setState(s:string):void; setEngaged(v:boolean):void; setHover(v:boolean):void; setReducedMotion(v:boolean):void; setPaused(v:boolean):void; destroy():void };
declare global { interface Window { MotchiPet: { mount(container:HTMLElement,options?:{compact:boolean}):Pet } } }

const DEFAULT_CHARACTER = "husky";

/** A companion touch target beside the physical notch or the resting strip. */
export function MotchiDock({ edge, mode, geometry, primary, look }: { edge: string; mode: string; geometry: NativeHUDGeometry|null; primary: boolean; look: {appearance:string;solidTransparency:number;panelWidth:number;layoutDensity:string} }) {
  const petNode=useRef<HTMLSpanElement>(null),pet=useRef<Pet|null>(null);
  const [rect, setRect] = useState<{x:number;y:number}|null>(null);
  const [issue, setIssue] = useState("");
  const [bubble, setBubble] = useState("");
  const [notice,setNotice]=useState<{id:string;source:string;at:string;title?:string;message?:string;kind?:string}|null>(null);
  const [expanded, setExpanded] = useState(false);
  const [ownsPet,setOwnsPet]=useState(false),[engaged,setEngaged]=useState(false),[leaseLost,setLeaseLost]=useState(false);
  const lastLease=useRef(0),opening=useRef(0);
  const [petState,setPetState]=useState("idle");
  const [motion,setMotion]=useState("system");
  const [character,setCharacter]=useState(DEFAULT_CHARACTER);
  const [microphone,setMicrophone]=useState(false);
  const cameraCutout = mode === "notch" ? geometry?.notchInViewport : null;
  useLayoutEffect(() => {
    let stripEl: Element | null = null;
    let resizeObs: ResizeObserver | null = null;
    let attrObs: MutationObserver | null = null;
    let surfaceObs: MutationObserver | null = null;
    const clearStripObservers = () => {
      stripEl = null;
      resizeObs?.disconnect();
      resizeObs = null;
      attrObs?.disconnect();
      attrObs = null;
    };
    const update = () => {
      if (document.hidden) return;
      if (mode === "notch" && isTauri() && !geometry) { clearStripObservers(); setRect(null); return; }
      const strip = document.querySelector(".hud-resting-strip");
      if (!strip) { clearStripObservers(); setRect(null); return; }
      if (strip !== stripEl) {
        stripEl = strip;
        resizeObs?.disconnect();
        attrObs?.disconnect();
        resizeObs = new ResizeObserver(update);
        resizeObs.observe(strip);
        attrObs = new MutationObserver(update);
        attrObs.observe(strip, { attributes: true, attributeFilter: ["style", "class"] });
      }
      const b = strip.getBoundingClientRect(), vertical = edge === "left" || edge === "right";
      const notch = mode === "notch" ? cameraCutout ?? b : null;
      const left = notch ? notch.x - 58 : vertical ? b.x : b.x - 48;
      const x = Math.max(2, Math.min(innerWidth - 48, left));
      const y = Math.max(2, Math.min(innerHeight - 34, notch
        ? (left < 2 ? notch.y + notch.height + 8 : notch.y + (notch.height - 32) / 2)
        : vertical ? b.y - 36 : b.y - 4));
      setRect(previous => previous?.x === x && previous?.y === y ? previous : {x,y});
    };
    update();
    if (document.body) {
      surfaceObs = new MutationObserver(() => {
        if (stripEl?.isConnected && document.querySelector(".hud-resting-strip") === stripEl) return;
        update();
      });
      surfaceObs.observe(document.body, { childList: true, subtree: true });
    }
    window.addEventListener("resize", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      surfaceObs?.disconnect();
      clearStripObservers();
      window.removeEventListener("resize", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, [edge,mode,cameraCutout,Boolean(geometry)]);
  useEffect(() => {
    if (!rect || !isTauri() || !primary || !geometry || (geometry.coordinateSpace!=="global-logical-top-left"&&/Mac/.test(navigator.platform))) return;
    let cancelled=false, busy=false, timer: ReturnType<typeof setInterval> | null = null;
    const heartbeat=async () => {
      if (document.hidden || busy) return; busy=true;
      try {
        const state=await invoke<{expanded?:boolean;characterOwner?:string;engaged?:boolean;petState?:string;character?:string;microphone?:boolean;motion?:string;notice?:{id:string;source:string;at:string;title?:string;message?:string;kind?:string}}>("native_request",{method:"extension",params:{method:"motchi.anchor",params:{x:rect.x+geometry.canvas.x,y:rect.y+geometry.canvas.y,edge,look,characterOwner:"hud",window:getCurrentWindow().label}}});
        if(!cancelled) {
          lastLease.current=performance.now();setLeaseLost(false);setOwnsPet(state.characterOwner==="hud");setEngaged(!!state.engaged);
          // Opening and dismissal can both happen between heartbeats. Never
          // require an expanded sample before allowing another explicit click.
          if(state.expanded || (opening.current && performance.now()-opening.current>=3000)) {
            opening.current=0;pet.current?.setEngaged(!!state.engaged);
          }
          setExpanded(!!state.expanded);setNotice(state.notice||null);setPetState(state.petState||"idle");setCharacter(state.character||DEFAULT_CHARACTER);setMicrophone(!!state.microphone);setMotion(state.motion||"system");
        }
      } catch { if(!cancelled&&performance.now()-lastLease.current>2000)setLeaseLost(true); /* Hide before the companion restores its fallback. */ }
      finally { busy=false; }
    };
    const syncHeartbeat = () => {
      if (timer) { clearInterval(timer); timer = null; }
      if (!document.hidden) {
        void heartbeat();
        timer = setInterval(() => void heartbeat(), 2500);
      }
    };
    syncHeartbeat();
    document.addEventListener("visibilitychange", syncHeartbeat);
    return () => { cancelled=true;if (timer) clearInterval(timer); document.removeEventListener("visibilitychange", syncHeartbeat); };
  }, [rect,edge,geometry,primary,look.appearance,look.solidTransparency,look.panelWidth,look.layoutDensity]);
  useLayoutEffect(()=>{
    if(character!=="husky"||!petNode.current)return;
    const mounted=window.MotchiPet.mount(petNode.current,{compact:true});pet.current=mounted;
    mounted.setReducedMotion(motion==="reduced");mounted.setPaused(leaseLost||(expanded&&!ownsPet));
    return ()=>{mounted.destroy();pet.current=null;};
  },[character,!!rect,primary]);
  useEffect(()=>{pet.current?.setReducedMotion(motion==="reduced");pet.current?.setPaused(leaseLost||(expanded&&!ownsPet));},[motion,expanded,ownsPet,leaseLost]);
  useEffect(()=>{if(pet.current&&pet.current.state!==petState)pet.current.setState(petState);if(!opening.current)pet.current?.setEngaged(engaged);},[petState,expanded,engaged,character,!!rect]);
  const [friendFlight, setFriendFlight] = useState(0);
  const flightTimerRef = useRef<number | undefined>(undefined);
  useEffect(() => {
    const trigger = () => {
      window.clearTimeout(flightTimerRef.current);
      setFriendFlight(Date.now());
      flightTimerRef.current = window.setTimeout(() => setFriendFlight(0), 1900);
    };
    const onStorage = (ev: StorageEvent) => {
      if (ev.key === "motchi-friend-plane-flight" && ev.newValue) trigger();
    };
    window.addEventListener("storage", onStorage);
    window.addEventListener("motchi-friend-plane-flight", trigger);
    return () => {
      window.clearTimeout(flightTimerRef.current);
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("motchi-friend-plane-flight", trigger);
    };
  }, []);
  if (!rect || !primary) return null;
  const coat:Record<string,string>={motchi:"#f0d5ab",shiba:"#e7a15c",husky:"#8595a9",cat:"#c6bdde"};
  const active = expanded || engaged || petState !== "idle";
  // SVG paper-plane path points NE (-45deg), so rotate(angle + 45deg) aims along flight direction:
  // 45deg = Right (0deg), 135deg = Down (90deg), -45deg = Up (-90deg), -135deg = Left (180deg).
  const flightKeyframes = `@keyframes motchiPlaneLeft{0%{opacity:0;transform:scale(.4) rotate(45deg)}15%{opacity:1;transform:scale(1) translate(16px,0) rotate(45deg)}45%{opacity:1;transform:translate(78px,-6px) rotate(30deg)}100%{opacity:0;transform:translate(110px,-140px) rotate(-20deg)}}@keyframes motchiPlaneRight{0%{opacity:0;transform:scale(.4) rotate(-135deg)}15%{opacity:1;transform:scale(1) translate(-16px,0) rotate(-135deg)}45%{opacity:1;transform:translate(-78px,-6px) rotate(-120deg)}100%{opacity:0;transform:translate(-110px,-140px) rotate(-70deg)}}@keyframes motchiPlaneTop{0%{opacity:0;transform:scale(.4) rotate(135deg)}22%{opacity:1;transform:scale(1) translate(0,54px) rotate(135deg)}52%{opacity:1;transform:translate(44px,72px) rotate(45deg)}78%{opacity:1;transform:translate(64px,28px) rotate(-45deg)}100%{opacity:0;transform:translate(64px,-12px) rotate(-45deg)}}@keyframes motchiPlaneBottom{0%{opacity:0;transform:scale(.4) rotate(-45deg)}18%{opacity:1;transform:scale(1) translate(0,-20px) rotate(-45deg)}100%{opacity:0;transform:translate(0,-160px) rotate(-45deg)}}`;
  const planeAnim = edge === "left" ? "motchiPlaneLeft" : edge === "right" ? "motchiPlaneRight" : edge === "top" ? "motchiPlaneTop" : "motchiPlaneBottom";
  return <><style>{`@keyframes motchiBreathe{0%,100%{transform:translateY(0) scaleY(1)}50%{transform:translateY(-1px) scaleY(1.035)}}@keyframes motchiTail{0%,100%{transform:rotate(-4deg)}50%{transform:rotate(5deg)}}.motchi-dock-target>svg{overflow:visible;transform-origin:center bottom}.motchi-dock-target:hover>svg,.motchi-dock-target[data-active=true]>svg{animation:motchiBreathe 4.8s ease-in-out infinite}.motchi-dock-target:hover .motchi-rest-tail{animation:motchiTail .5s ease-in-out infinite;transform-origin:77px 45px}.motchi-dock-target[data-motion=reduced] *{animation:none!important}@media(prefers-reduced-motion:reduce){.motchi-dock-target *{animation:none!important}}${flightKeyframes}`}</style><button data-motion={motion} data-active={active} className="motchi-dock-target" aria-label="Talk with Motchi" title={issue || (microphone?"Talk with Motchi · microphone enabled":"Talk with Motchi · microphone paused")}
    style={{position:"absolute",left:rect.x,top:rect.y,width:46,height:32,zIndex:20,border:0,borderRadius:16,padding:0,background:"#19191bf5",cursor:"pointer",opacity:leaseLost||(expanded&&!ownsPet)?0:1,pointerEvents:leaseLost||(expanded&&!ownsPet)?"none":"auto"}}
    onPointerEnter={()=>pet.current?.setHover(true)} onPointerLeave={()=>pet.current?.setHover(false)}
    onFocus={()=>pet.current?.setHover(true)} onBlur={()=>pet.current?.setHover(false)}
    onClick={() => {
      if (!isTauri()) { setIssue("Open the native Motchi Hub to talk."); return; }
      if((opening.current && performance.now()-opening.current<3000)||(expanded&&engaged))return;
      const attempt=performance.now();opening.current=attempt;setIssue("");pet.current?.setEngaged(true);
      if(!ownsPet)setExpanded(true);
      void invoke<{bubble?:boolean;workbench?:boolean}>("native_request",{method:"extension",params:{method:"motchi.open",params:{fromDock:true}}}).then(result=>{
        if((result.bubble||result.workbench) && opening.current===attempt){
          opening.current=0;setExpanded(false);setEngaged(false);pet.current?.setEngaged(false);
          setBubble(previous=>result.workbench||previous?"":notice?.message||notice?.title||"No recent Motchi update.");
        }
      }).catch(e=>{
        if(opening.current!==attempt)return;
        opening.current=0;pet.current?.setEngaged(engaged);setExpanded(false);setIssue(String(e));setBubble(String(e));
      });
    }}>
    {character==="husky"?<span ref={petNode} className="motchi-husky" style={{display:"block",width:46,height:32}}/>:<svg viewBox="0 0 110 65" aria-hidden="true" style={{width:46,height:32}}><g fill={coat[character]||coat.motchi} stroke="#806146" strokeWidth="1.5"><path className="motchi-rest-tail" d="M77 45q30 0 22-20q-4-8-11 0" fill="none" stroke={coat[character]||coat.motchi} strokeWidth="9" strokeLinecap="round"/><ellipse cx="62" cy="43" rx="31" ry="15"/><ellipse cx="33" cy="42" rx="23" ry="17"/><path d="M16 36q-14-20-3-20q14 1 15 12m15 0q14-19 17-6q0 13-10 17"/></g><ellipse cx="32" cy="48" rx="13" ry="9" fill="#fff0da"/><path d="M20 40q5 4 10 0m8 0q5 4 10 0" fill="none" stroke="#806146" strokeWidth="2" strokeLinecap="round"/><ellipse cx="33" cy="46" rx="3" ry="2" fill="#806146"/><ellipse cx="23" cy="57" rx="16" ry="4" fill="#fff0da"/></svg>}
    {microphone && <span aria-label="Microphone enabled" style={{position:"absolute",right:5,top:4,width:4,height:4,borderRadius:4,background:"#79cbaa"}}/>}
  </button>{bubble&&<button type="button" className="motchi-dock-target" aria-label="Close Motchi bubble"
    style={{position:"absolute",left:Math.max(4,Math.min(innerWidth-308,rect.x+48)),top:Math.max(4,Math.min(innerHeight-58,rect.y+34)),
      maxWidth:Math.min(300,innerWidth-8),border:"1px solid #ffffff23",borderRadius:14,padding:"8px 12px",
      background:"#19191b",color:"#eee",fontSize:12,textAlign:"left",zIndex:31,cursor:"pointer"}}
    onClick={()=>setBubble("")}>{bubble}</button>}
  {friendFlight > 0 && (
    <span
      key={friendFlight}
      aria-hidden="true"
      style={{
        position: "absolute",
        left: rect.x + 14,
        top: rect.y + 6,
        zIndex: 45,
        pointerEvents: "none",
        color: "#6ee7b7",
        filter: "drop-shadow(0 0 8px rgba(52,211,153,0.75))",
        animation: `${planeAnim} 1.75s cubic-bezier(0.25, 0.46, 0.45, 0.94) forwards`,
      }}
    >
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round">
        <path d="m3 11 18-8-7 18-3-7-8-3Zm8 3L21 3" />
      </svg>
    </span>
  )}
  {!bubble&&notice&&Date.now()-Date.parse(notice.at)>=0&&Date.now()-Date.parse(notice.at)<8000&&<button className="motchi-dock-target" aria-label="Read Motchi update" style={{position:"absolute",left:Math.max(4,Math.min(innerWidth-322,rect.x+50)),top:Math.max(4,Math.min(innerHeight-62,rect.y+38)),width:Math.min(310,innerWidth-8),border:0,borderRadius:14,padding:12,background:"#222225f5",color:"#eee",display:"flex",gap:10,alignItems:"center",textAlign:"left",zIndex:30,cursor:"pointer"}} onClick={()=>setBubble(notice.message||notice.title||"Agent update")}><BotMark source={notice.source} size={24} state="idle"/><span><strong>{notice.source}</strong><br/>{notice.message||notice.title||(notice.kind==="completion"?"Task finished":"Agent update")}</span></button>}</>;
}
