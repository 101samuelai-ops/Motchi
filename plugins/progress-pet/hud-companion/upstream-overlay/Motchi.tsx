import { useEffect, useRef, useState } from "react";
import type { AppExtensionPage } from "@agent-hud/app/extension";
import { Footnote } from "@agent-hud/app/extension";

/** Reuse the actual companion settings, including project memory and privacy.
 * The iframe is bundled code. Its narrow local bridge cannot submit agent work.
 */
function Companion({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [error, setError] = useState("");
  const requestRef = useRef(request); requestRef.current=request;
  useEffect(() => {
    let active = true;
    const receive = async (event: MessageEvent) => {
      if (event.source !== frame.current?.contentWindow || event.origin !== location.origin || event.data?.channel !== "motchi-settings") return;
      const body = event.data.body;
      try {
        const result = await requestRef.current("motchi.settings", body);
        if (active) { setError(""); frame.current?.contentWindow?.postMessage({channel:"motchi-settings-result", body:result},location.origin); }
      } catch {
        if (active) {
          setError("Open Motchi to reconnect its settings. Your saved preferences are kept.");
          frame.current?.contentWindow?.postMessage({channel:"motchi-settings-result",body:{type:"answer",action:body?.action,requestId:body?.requestId,error:"Motchi is disconnected. Reopen the companion, then try again."}},location.origin);
        }
      }
    };
    window.addEventListener("message",receive);
    return () => { active=false;window.removeEventListener("message",receive); };
  }, []);
  return <>{error && <Footnote>{error}</Footnote>}<iframe ref={frame} title="Motchi settings" src="/motchi/settings.html" style={{width:"100%",height:"calc(100vh - 150px)",minHeight:430,border:0,borderRadius:12}} /></>;
}
export const motchiPages: AppExtensionPage[] = [{ id:"motchi", title:"Motchi", group:"app", before:"general", description:"Agent roles, voice, character, projects and privacy", render:context=><Companion request={context.request}/> }];
