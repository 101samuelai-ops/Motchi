import { Workbench } from "./Workbench";
import { invoke } from "@tauri-apps/api/core";
import { useEffect, useMemo, useRef, useState } from "react";
import type { AppExtensionPage } from "@agent-hud/app/extension";
import { Footnote, SmallButton, useOpenSettingsPage } from "@agent-hud/app/extension";

function requestExtension(method: string, params?: unknown): Promise<unknown> {
  return invoke("native_request", { method: "extension", params: { method, params } });
}

export function MotchiBubbleWindow() {
  return <div className="motchi-hub-palette motchi-bubble-shell" data-theme="dark">
    <Workbench request={requestExtension} compactBubble />
  </div>;
}

/** One Settings sidebar and one authoritative companion store. The bundled
 * page reuses Agent HUD's tokens and row/card CSS inside its narrow bridge. */
function Companion({ request, section }: { request: (method: string, params?: unknown) => Promise<unknown>; section: string }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [error, setError] = useState("");
  const [reconnecting,setReconnecting]=useState(false);
  const [height, setHeight] = useState(430);
  const openPage = useOpenSettingsPage();
  const source = useMemo(()=>`/motchi/settings.html?section=${section}&theme=${document.documentElement.dataset.theme || "dark"}`,[section]);
  const requestRef = useRef(request); requestRef.current = request;
  useEffect(() => {
    let active = true;
    const theme = () => frame.current?.contentWindow?.postMessage({channel:"motchi-settings-theme",theme:document.documentElement.dataset.theme || "dark"},location.origin);
    const observer = new MutationObserver(theme);
    observer.observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
    const receive = async (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow || event.origin !== location.origin) return;
      if (event.data?.channel === "motchi-settings-ready") { theme(); return; }
      if (event.data?.channel === "motchi-settings-height") {
        if (Number.isFinite(event.data.height)) setHeight(Math.min(20000,Math.max(160,event.data.height)));
        return;
      }
      if (event.data?.channel === "motchi-settings-page") {
        if (["general","display","agents"].includes(event.data.page)) openPage?.(event.data.page);
        return;
      }
      if (event.data?.channel !== "motchi-settings") return;
      const body = event.data.body;
      try {
        const result = await requestRef.current("motchi.settings", body);
        if (active) { setError(""); frame.current?.contentWindow?.postMessage({channel:"motchi-settings-result", body:result},location.origin); }
      } catch (cause) {
        if (active) {
          const error=cause instanceof Error ? cause.message : String(cause);
          setError(error);
          frame.current?.contentWindow?.postMessage({channel:"motchi-settings-result",body:{type:body?.action === "desktopVoice" ? "desktopVoice":"answer",action:body?.action,requestId:body?.requestId,error}},location.origin);
        }
      }
    };
    window.addEventListener("message",receive);
    return () => { active=false;observer.disconnect();window.removeEventListener("message",receive); };
  }, [openPage]);
  const reconnect=async()=>{
    if(reconnecting)return;
    setReconnecting(true);
    try {
      const state=await requestRef.current("motchi.start") as {connected?:boolean};
      if(!state.connected)throw new Error("Motchi is still starting. Try again.");
      setError("");
      frame.current?.contentWindow?.postMessage({channel:"motchi-settings-reload"},location.origin);
    } catch(error) {setError(error instanceof Error?error.message:String(error));}
    finally {setReconnecting(false);}
  };
  return <>{error && <><Footnote>{error}</Footnote><SmallButton onClick={()=>void reconnect()} disabled={reconnecting}>{reconnecting?"Connecting…":"Reconnect Motchi"}</SmallButton></>}<iframe key={section} ref={frame} title={`Motchi ${section} settings`} src={source} style={{display:"block",width:"100%",height,border:0}} /></>;
}
const companionTabs = [
  ["general", "Notifications"],
  ["voice", "Voice & conversation"],
  ["character", "Character"],
  ["privacy", "Privacy"],
] as const;

function CompanionHub({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [section, setSection] = useState<string>("general");
  return <>
    <div role="tablist" aria-label="Companion settings" style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
      {companionTabs.map(([id, label]) => (
        <SmallButton key={id} onClick={() => setSection(id)} disabled={section === id}>{label}</SmallButton>
      ))}
    </div>
    <Companion section={section} request={request} />
  </>;
}

const companionPages: AppExtensionPage[] = [
  {
    id: "motchi",
    title: "Companion",
    description: "Notifications, voice, character and privacy.",
    group: "app",
    render: context => <CompanionHub request={context.request} />,
  },
  {
    id: "motchi-connections",
    title: "Device Connection",
    description: "Connect phones and tablets privately, manage install and pairing QR codes, and check project connections.",
    group: "devices",
    replaces: "local-network",
    render: context => <Companion section="connections" request={context.request} />,
  },
];

const isMac = /Mac/.test(navigator.platform);
export const motchiPages: AppExtensionPage[] = [{id:"motchi-workbench",title:"Motchi",description:"Questions, enquiries, progress and editable paper planes.",group:"app",before:"general",render:context=><Workbench request={context.request}/>} , ...(isMac ? companionPages : [])];
