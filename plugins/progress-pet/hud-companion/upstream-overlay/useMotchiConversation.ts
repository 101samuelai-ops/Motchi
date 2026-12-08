import {useEffect,useMemo,useState} from "react";
import {invoke,isTauri} from "@tauri-apps/api/core";
import type {Snapshot} from "@agent-hud/protocol";

type Owner={active:boolean;expires?:number;requests:string[];completed:string[];notices?:string[]};
const disconnected:Owner={active:false,requests:[],completed:[]};

/** Only presentation moves. The original snapshot/request owner stays intact. */
export function useMotchiConversation(snapshot:Snapshot|null):Snapshot|null {
  const [owner,setOwner]=useState<Owner>(disconnected);
  const hasApprovals=Boolean(snapshot?.approvals?.length);
  const fast=owner.active||hasApprovals;
  useEffect(()=>{
    if(!isTauri())return;
    let disposed=false,busy=false,timer:ReturnType<typeof setInterval>|null=null;
    const poll=async()=>{
      if(document.hidden)return;
      // An unresponsive host cannot leave the last lease hiding a question.
      setOwner(old=>old.active&&(!old.expires||old.expires*1000<=Date.now())?disconnected:old);
      if(busy)return;
      busy=true;
      try{
        const state=await invoke<Owner>("native_request",{method:"extension",params:{method:"motchi.conversation",params:{}}});
        if(!disposed)setOwner(state.active&&state.expires&&state.expires*1000>Date.now()&&Array.isArray(state.requests)&&Array.isArray(state.completed)?state:disconnected);
      }catch{if(!disposed)setOwner(disconnected)}finally{busy=false}
    };
    const sync=()=>{
      if(timer){clearInterval(timer);timer=null;}
      if(!document.hidden){
        void poll();
        timer=setInterval(()=>void poll(),fast?750:2500);
      }
    };
    sync();
    document.addEventListener("visibilitychange",sync);
    return()=>{disposed=true;if(timer)clearInterval(timer);document.removeEventListener("visibilitychange",sync);};
  },[fast]);
  return useMemo(()=>!snapshot||!owner.active?snapshot:{...snapshot,
    approvals:snapshot.approvals.filter(q=>q.kind!=="question"||!owner.requests.includes(q.id)),
    islandEvents:snapshot.islandEvents?{...snapshot.islandEvents,items:snapshot.islandEvents.items.filter(e=>e.kind==="completion"?!owner.completed.includes(`${e.source}:${e.sessionId}:${e.turnId}`):!(Array.isArray(owner.notices)&&(owner.notices.includes(e.id)||(Date.now()-Date.parse(e.at)>=0&&Date.now()-Date.parse(e.at)<2500))))}:undefined
  },[snapshot,owner]);
}
