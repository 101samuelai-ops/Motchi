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

export function MotchiChatWindow() {
  return <div className="motchi-hub-palette" data-theme="dark">
    <Workbench request={requestExtension} compactBubble={false} />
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
          frame.current?.contentWindow?.postMessage({channel:"motchi-settings-result",body:{type:"answer",action:body?.action,requestId:body?.requestId,error}},location.origin);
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
  ["brain", "Brain"],
  ["general", "Notifications"],
  ["character", "Character"],
  ["privacy", "Privacy"],
] as const;

const EXECUTION_MODES = [
  { id: "full_access", label: "Full Access", desc: "Auto-run edits, commands & agent dispatches" },
  { id: "smart_safety", label: "Smart Safety", desc: "Act directly; confirm only destructive actions" },
  { id: "manual_approval", label: "Manual Approval", desc: "Propose plan first; ask before changes" },
] as const;

const THINKING_PROFILES = [
  { id: "concise_senior", label: "Concise Senior" },
  { id: "deep_planner", label: "Deep Planner" },
  { id: "fast_helper", label: "Fast Helper" },
  { id: "custom", label: "Custom" },
] as const;

function BrainSettings({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [brainAgent, setBrainAgent] = useState("codex");
  const [brainProfile, setBrainProfile] = useState("");
  const [executionMode, setExecutionMode] = useState("smart_safety");
  const [thinkingProfile, setThinkingProfile] = useState("concise_senior");
  const [thinkingStyle, setThinkingStyle] = useState("");
  const [replyStyle, setReplyStyle] = useState("");
  const [globalAgentsMd, setGlobalAgentsMd] = useState("");
  const [hermesProfiles, setHermesProfiles] = useState<string[]>(["default", "lauren"]);
  const [brainCandidates, setBrainCandidates] = useState<string[]>(["codex", "hermes", "claude", "antigravity", "deepseek", "cursor", "opencode", "claude-desktop"]);
  const [loaded, setLoaded] = useState(false);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState("");
  const requestRef = useRef(request);
  requestRef.current = request;

  useEffect(() => {
    let active = true;
    void (requestRef.current("motchi.workbench", { action: "snapshot", arguments: {} }) as Promise<{ routing?: Record<string, unknown> }>)
      .then(snap => {
        if (!active || !snap?.routing) return;
        const r = snap.routing;
        setBrainAgent(String(r.brainAgent || r.coordinator || "codex"));
        setBrainProfile(String(r.brainProfile || ""));
        if (typeof r.executionMode === "string" && r.executionMode) setExecutionMode(r.executionMode);
        if (typeof r.thinkingProfile === "string" && r.thinkingProfile) setThinkingProfile(r.thinkingProfile);
        setThinkingStyle(String(r.thinkingStyle || ""));
        setReplyStyle(String(r.replyStyle || ""));
        setGlobalAgentsMd(String(r.globalAgentsMd || ""));
        if (Array.isArray(r.hermesProfiles) && r.hermesProfiles.length) {
          setHermesProfiles(r.hermesProfiles.map(String));
        }
        const merged = Array.from(new Set([
          ...(Array.isArray(r.connectedAgents) ? r.connectedAgents.map(String) : []),
          ...(Array.isArray(r.standaloneProviders) ? r.standaloneProviders.map(String) : []),
          "codex", "hermes", "claude", "antigravity", "deepseek", "cursor", "opencode", "claude-desktop",
        ].filter(Boolean)));
        setBrainCandidates(merged);
        setLoaded(true);
      })
      .catch(() => { if (active) setLoaded(true); });
    return () => { active = false; };
  }, []);

  const persist = async (patch?: Record<string, unknown>, onError?: () => void) => {
    setSaving(true);
    setStatus("");
    try {
      const payload = patch ?? {
        brainAgent,
        brainProfile: brainProfile.trim(),
        executionMode,
        thinkingProfile,
        thinkingStyle: thinkingStyle.trim(),
        replyStyle: replyStyle.trim(),
        globalAgentsMd: globalAgentsMd.trim(),
      };
      await requestRef.current("motchi.workbench", {
        action: "configure_routing",
        arguments: payload,
      });
      setStatus("Saved");
    } catch (err) {
      onError?.();
      setStatus(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  };

  const fieldStyle = { width: "100%", padding: "8px 10px", borderRadius: 8, border: "1px solid rgba(148,163,184,0.22)", background: "rgba(15,19,28,0.7)", color: "inherit", font: "inherit", boxSizing: "border-box" as const };
  return <div style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 600 }}>
    <div>
      <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Execution Authority Mode</label>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 8 }}>
        {EXECUTION_MODES.map(m => {
          const active = executionMode === m.id;
          return (
            <button
              key={m.id}
              type="button"
              disabled={saving || !loaded}
              onClick={() => {
                const prev = executionMode;
                setExecutionMode(m.id);
                void persist({ executionMode: m.id }, () => setExecutionMode(prev));
              }}
              style={{
                textAlign: "left",
                padding: "9px 11px",
                borderRadius: 10,
                border: active ? "1px solid rgba(52,211,153,0.55)" : "1px solid rgba(255,255,255,0.12)",
                background: active ? "rgba(52,211,153,0.14)" : "rgba(255,255,255,0.03)",
                color: "inherit",
                cursor: "pointer",
              }}
            >
              <strong style={{ display: "block", fontSize: 12, color: active ? "#6ee7b7" : "inherit" }}>{m.label}</strong>
              <span style={{ fontSize: 11, opacity: 0.7 }}>{m.desc}</span>
            </button>
          );
        })}
      </div>
    </div>

    <div>
      <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Motchi Brain Agent (all connected agents)</label>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {brainCandidates.map(id => {
          const label = ({ codex: "Codex", hermes: "Hermes", claude: "Claude Code", "claude-desktop": "Claude Desktop", antigravity: "Antigravity", deepseek: "DeepSeek Harness", cursor: "Cursor", opencode: "OpenCode", copilot: "Copilot", qwen: "Qwen" } as Record<string, string>)[id] || id;
          return <SmallButton key={id} onClick={() => {
            const prev = brainAgent;
            setBrainAgent(id);
            void persist({ brainAgent: id }, () => setBrainAgent(prev));
          }} disabled={brainAgent === id || saving || !loaded}>{label}</SmallButton>;
        })}
      </div>
    </div>

    {brainAgent === "hermes" && (
      <div>
        <label htmlFor="motchi-brain-profile" style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Hermes Agent Profile</label>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
          {hermesProfiles.map(p => (
            <SmallButton key={p} onClick={() => {
              const prev = brainProfile;
              setBrainProfile(p);
              void persist({ brainProfile: p }, () => setBrainProfile(prev));
            }} disabled={brainProfile === p || saving || !loaded}>{p}</SmallButton>
          ))}
        </div>
        <input id="motchi-brain-profile" style={fieldStyle} value={brainProfile} onChange={e => setBrainProfile(e.target.value)} placeholder="e.g. lauren" />
      </div>
    )}

    <div>
      <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Thinking Profile</label>
      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
        {THINKING_PROFILES.map(p => (
          <SmallButton key={p.id} onClick={() => {
            const prev = thinkingProfile;
            setThinkingProfile(p.id);
            void persist({ thinkingProfile: p.id }, () => setThinkingProfile(prev));
          }} disabled={thinkingProfile === p.id || saving || !loaded}>
            {p.label}
          </SmallButton>
        ))}
      </div>
      <textarea id="motchi-thinking-style" rows={2} style={fieldStyle} value={thinkingStyle} onChange={e => setThinkingStyle(e.target.value)} placeholder="Extra thinking instructions (optional)…" />
    </div>

    <div>
      <label htmlFor="motchi-reply-style" style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Reaction &amp; Reply Style</label>
      <textarea id="motchi-reply-style" rows={2} style={fieldStyle} value={replyStyle} onChange={e => setReplyStyle(e.target.value)} placeholder="e.g. Warm, concise, direct answers with bullet points when helpful…" />
    </div>

    <div>
      <label htmlFor="motchi-global-agents-md" style={{ display: "block", fontWeight: 600, marginBottom: 4 }}>Global AGENTS.md Instructions</label>
      <Footnote>Combined automatically with the active project folder&apos;s AGENTS.md on every turn.</Footnote>
      <textarea id="motchi-global-agents-md" rows={4} style={{ ...fieldStyle, marginTop: 6, fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: 12 }} value={globalAgentsMd} onChange={e => setGlobalAgentsMd(e.target.value)} placeholder="# Motchi Global Rules&#10;- Be proactive and direct&#10;- Always verify files before claiming done" />
    </div>

    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
      <SmallButton onClick={() => void persist()} disabled={saving}>{saving ? "Saving…" : "Save Brain Settings"}</SmallButton>
      {status && <Footnote>{status}</Footnote>}
    </div>
  </div>;
}

const isMac = /Mac/.test(navigator.platform);

function CompanionHub({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [section, setSection] = useState<string>("brain");
  const tabs = isMac ? companionTabs : ([["brain", "Brain"]] as const);
  return <>
    <div role="tablist" aria-label="Companion settings" style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
      {tabs.map(([id, label]) => (
        <SmallButton key={id} onClick={() => setSection(id)} disabled={section === id}>{label}</SmallButton>
      ))}
    </div>
    {section === "brain"
      ? <BrainSettings request={request} />
      : <Companion section={section} request={request} />}
  </>;
}

const companionPage: AppExtensionPage = {
  id: "motchi",
  title: "Companion",
  description: isMac ? "Brain, notifications, character and privacy." : "Motchi Brain agent, profile, thinking and reply style.",
  group: "app",
  render: context => <CompanionHub request={context.request} />,
};

const macOnlyPages: AppExtensionPage[] = [
  {
    id: "motchi-connections",
    title: "Device Connection",
    description: "Connect phones and tablets privately, manage install and pairing QR codes, and check project connections.",
    group: "devices",
    replaces: "local-network",
    render: context => <Companion section="connections" request={context.request} />,
  },
];

export const motchiPages: AppExtensionPage[] = [
  { id: "motchi-workbench", title: "Motchi", description: "Questions, enquiries, progress and editable paper planes.", group: "app", before: "general", render: context => <Workbench request={context.request} /> },
  companionPage,
  ...(isMac ? macOnlyPages : []),
];
