import { Workbench } from "./Workbench";
import { invoke } from "@tauri-apps/api/core";
import { useEffect, useMemo, useRef, useState } from "react";
import type { AppExtensionPage } from "@agent-hud/app/extension";
import { Footnote, SmallButton, useOpenSettingsPage } from "@agent-hud/app/extension";
import {
  VOICE_LANGUAGES,
  checkVoiceStudio,
  listSystemVoices,
  loadVoiceConfig,
  saveVoiceConfigLocal,
  speakMotchiText,
  stopMotchiSpeech,
  type MotchiVoiceConfig,
} from "./motchi-voice";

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
  ["brain", "Brain"],
  ["voice-studio", "Voice"],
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

const VOICE_AGENTS = [
  { id: "motchi", label: "Motchi" },
  { id: "codex", label: "Codex" },
  { id: "claude", label: "Claude Code" },
  { id: "antigravity", label: "Antigravity" },
  { id: "hermes", label: "Hermes" },
  { id: "deepseek", label: "DeepSeek" },
] as const;

const TONE_PRESETS = [
  { id: "warm", label: "Warm", pitch: 1.06, rate: 1.02, prompt: "Warm, friendly, natural companion voice" },
  { id: "crisp", label: "Crisp", pitch: 1.0, rate: 1.12, prompt: "Clear, crisp, efficient assistant voice" },
  { id: "calm", label: "Calm", pitch: 0.92, rate: 0.92, prompt: "Calm, thoughtful, relaxed low-tempo voice" },
  { id: "energetic", label: "Energetic", pitch: 1.14, rate: 1.15, prompt: "Bright, energetic, enthusiastic voice" },
] as const;

function VoiceStudioSettings({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [cfg, setCfg] = useState<MotchiVoiceConfig>(() => loadVoiceConfig());
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>(() => listSystemVoices(loadVoiceConfig().language));
  const [studioOnline, setStudioOnline] = useState<boolean | null>(null);
  const [testing, setTesting] = useState(false);
  const [recording, setRecording] = useState(false);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState("");
  const [selectedVoiceAgent, setSelectedVoiceAgent] = useState("motchi");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const cfgRef = useRef(cfg);
  cfgRef.current = cfg;
  const requestRef = useRef(request);
  requestRef.current = request;

  useEffect(() => () => {
    stopMotchiSpeech();
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try { recorderRef.current.stop(); } catch { /* ignore */ }
    }
    micStreamRef.current?.getTracks().forEach(tr => tr.stop());
    micStreamRef.current = null;
  }, []);

  useEffect(() => {
    const refreshVoices = () => setVoices(listSystemVoices(cfg.language));
    refreshVoices();
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.addEventListener?.("voiceschanged", refreshVoices);
      return () => window.speechSynthesis.removeEventListener?.("voiceschanged", refreshVoices);
    }
    return undefined;
  }, [cfg.language]);

  useEffect(() => {
    let active = true;
    void (requestRef.current("motchi.workbench", { action: "snapshot", arguments: {} }) as Promise<{ routing?: { voiceConfig?: Partial<MotchiVoiceConfig> } }>)
      .then(snap => {
        if (!active) return;
        const merged = loadVoiceConfig(snap?.routing?.voiceConfig);
        setCfg(merged);
        setVoices(listSystemVoices(merged.language));
        void checkVoiceStudio(merged.studioUrl).then(ok => { if (active) setStudioOnline(ok); });
      })
      .catch(() => {});
    return () => { active = false; };
  }, []);

  const save = async (next: MotchiVoiceConfig) => {
    setCfg(next);
    saveVoiceConfigLocal(next);
    setSaving(true);
    setStatus("");
    try {
      const { cloneSampleDataUrl: _omit, ...payload } = next;
      await requestRef.current("motchi.workbench", { action: "configure_routing", arguments: { voiceConfig: payload } });
      setStatus("Saved");
    } catch {
      setStatus("Saved locally");
    } finally {
      setSaving(false);
    }
  };

  const toggleRecordClone = async () => {
    if (recording && recorderRef.current) {
      recorderRef.current.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      micStreamRef.current = stream;
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (ev) => { if (ev.data.size > 0) chunksRef.current.push(ev.data); };
      rec.onstop = () => {
        stream.getTracks().forEach((tr) => tr.stop());
        if (micStreamRef.current === stream) micStreamRef.current = null;
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        const reader = new FileReader();
        reader.onload = () => {
          const dataUrl = typeof reader.result === "string" ? reader.result : "";
          void save({ ...cfgRef.current, mode: "clone", cloneSampleName: `mic-sample-${new Date().toLocaleTimeString()}.webm`, cloneSampleDataUrl: dataUrl });
        };
        reader.readAsDataURL(blob);
      };
      recorderRef.current = rec;
      rec.start();
      setRecording(true);
      setStatus("Recording voice clone sample… click Stop when done (5–15s recommended).");
    } catch (err) {
      setStatus(`Microphone unavailable: ${err instanceof Error ? err.message : String(err)}`);
    }
  };

  const fieldStyle = { width: "100%", padding: "8px 10px", borderRadius: 8, border: "1px solid rgba(148,163,184,0.22)", background: "rgba(15,19,28,0.7)", color: "inherit", font: "inherit", boxSizing: "border-box" as const };
  const agentPrompt = cfg.agentVoices?.[selectedVoiceAgent] ?? cfg.voiceDesign;

  return <div style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 620 }}>
    <div style={{ padding: "12px 14px", borderRadius: 12, border: "1px solid rgba(167,139,250,0.26)", background: "linear-gradient(135deg, rgba(139,92,246,0.14), rgba(56,189,248,0.08))", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
      <div>
        <strong style={{ display: "block", fontSize: 13 }}>Motchi Voice Studio</strong>
        <span style={{ fontSize: 11, opacity: 0.75 }}>Live Voice Design, Voice Clone &amp; Multi-language paired with Motchi and your agents</span>
      </div>
      <span style={{ fontSize: 11, fontWeight: 600, padding: "3px 10px", borderRadius: 999, background: studioOnline ? "rgba(52,211,153,0.16)" : "rgba(56,189,248,0.16)", color: studioOnline ? "#6ee7b7" : "#7dd3fc" }}>
        {studioOnline ? "Local Voice Studio Live" : "Built-in Neural Voice Ready"}
      </span>
    </div>

    <div>
      <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Voice Engine Mode</label>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 }}>
        {([
          ["design", "Voice Design", "Tune tone, pitch, speed & style"],
          ["clone", "Voice Clone", "Record or upload a voice clip"],
          ["system", "System Voice", "Direct OS neural voice"],
        ] as const).map(([id, title, desc]) => {
          const active = cfg.mode === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => void save({ ...cfg, mode: id })}
              style={{
                textAlign: "left",
                padding: "9px 11px",
                borderRadius: 10,
                border: active ? "1px solid rgba(167,139,250,0.6)" : "1px solid rgba(255,255,255,0.12)",
                background: active ? "rgba(139,92,246,0.18)" : "rgba(255,255,255,0.03)",
                color: "inherit",
                cursor: "pointer",
              }}
            >
              <strong style={{ display: "block", fontSize: 12, color: active ? "#c4b5fd" : "inherit" }}>{title}</strong>
              <span style={{ fontSize: 11, opacity: 0.7 }}>{desc}</span>
            </button>
          );
        })}
      </div>
    </div>

    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
      <div>
        <label htmlFor="motchi-voice-lang" style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Language</label>
        <select
          id="motchi-voice-lang"
          value={cfg.language}
          onChange={e => void save({ ...cfg, language: e.target.value, voiceName: "" })}
          style={fieldStyle}
        >
          {VOICE_LANGUAGES.map(l => <option key={l.code} value={l.code}>{l.label}</option>)}
        </select>
      </div>
      <div>
        <label htmlFor="motchi-voice-name" style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Voice ({voices.length} available)</label>
        <select
          id="motchi-voice-name"
          value={cfg.voiceName || ""}
          onChange={e => void save({ ...cfg, voiceName: e.target.value })}
          style={fieldStyle}
        >
          <option value="">Auto (best for language)</option>
          {voices.map(v => <option key={v.name} value={v.name}>{v.name} ({v.lang})</option>)}
        </select>
      </div>
    </div>

    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, padding: "10px 12px", borderRadius: 10, background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.08)" }}>
      <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
        <span>Speed: <strong>{(cfg.rate ?? 1.03).toFixed(2)}x</strong></span>
        <input
          type="range"
          min="0.7"
          max="1.5"
          step="0.02"
          value={cfg.rate ?? 1.03}
          onChange={e => setCfg(prev => ({ ...prev, rate: parseFloat(e.target.value) }))}
          onPointerUp={() => void save(cfgRef.current)}
          onKeyUp={() => void save(cfgRef.current)}
          onBlur={() => void save(cfgRef.current)}
        />
      </label>
      <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
        <span>Pitch: <strong>{(cfg.pitch ?? 1.04).toFixed(2)}</strong></span>
        <input
          type="range"
          min="0.7"
          max="1.4"
          step="0.02"
          value={cfg.pitch ?? 1.04}
          onChange={e => setCfg(prev => ({ ...prev, pitch: parseFloat(e.target.value) }))}
          onPointerUp={() => void save(cfgRef.current)}
          onKeyUp={() => void save(cfgRef.current)}
          onBlur={() => void save(cfgRef.current)}
        />
      </label>
      <div style={{ gridColumn: "1 / -1", display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
        <span style={{ fontSize: 11, opacity: 0.7 }}>Tone presets:</span>
        {TONE_PRESETS.map(tp => (
          <SmallButton
            key={tp.id}
            disabled={cfg.tonePreset === tp.id}
            onClick={() => void save({ ...cfg, tonePreset: tp.id, pitch: tp.pitch, rate: tp.rate, voiceDesign: tp.prompt })}
          >
            {tp.label}
          </SmallButton>
        ))}
        <label style={{ marginLeft: "auto", display: "inline-flex", alignItems: "center", gap: 6, cursor: "pointer", fontSize: 12 }}>
          <input type="checkbox" checked={cfg.autoSpeak} onChange={e => void save({ ...cfg, autoSpeak: e.target.checked })} />
          <span>Auto-speak replies</span>
        </label>
      </div>
    </div>

    {cfg.mode === "clone" ? (
      <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "10px 12px", borderRadius: 10, background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.08)" }}>
        <strong style={{ fontSize: 12 }}>Voice Clone Reference Sample (5–30s)</strong>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <SmallButton onClick={() => void toggleRecordClone()}>
            {recording ? "■ Stop Recording" : "● Record from Mic"}
          </SmallButton>
          <input
            type="file"
            accept="audio/*"
            onChange={e => {
              const f = e.target.files?.[0];
              if (!f) return;
              const reader = new FileReader();
              reader.onload = () => {
                void save({ ...cfgRef.current, cloneSampleName: f.name, cloneSampleDataUrl: typeof reader.result === "string" ? reader.result : "" });
              };
              reader.readAsDataURL(f);
            }}
            style={{ fontSize: 12 }}
          />
        </div>
        {cfg.cloneSampleName && <Footnote>Active sample: {cfg.cloneSampleName}</Footnote>}
        {cfg.cloneSampleDataUrl && <audio controls src={cfg.cloneSampleDataUrl} style={{ width: "100%", height: 34 }} />}
      </div>
    ) : (
      <div>
        <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Voice Design Prompt &amp; Agent Pairing</label>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 8 }}>
          {VOICE_AGENTS.map(a => (
            <SmallButton key={a.id} disabled={selectedVoiceAgent === a.id} onClick={() => setSelectedVoiceAgent(a.id)}>
              {a.label}
            </SmallButton>
          ))}
        </div>
        <textarea
          rows={2}
          style={fieldStyle}
          value={agentPrompt}
          onChange={e => {
            const val = e.target.value;
            if (selectedVoiceAgent === "motchi") {
              setCfg(prev => ({ ...prev, voiceDesign: val, agentVoices: { ...(prev.agentVoices || {}), motchi: val } }));
            } else {
              setCfg(prev => ({ ...prev, agentVoices: { ...(prev.agentVoices || {}), [selectedVoiceAgent]: val } }));
            }
          }}
          placeholder="Describe the tone, pace, and character for this agent's voice…"
        />
      </div>
    )}

    <div>
      <label htmlFor="motchi-voice-studio-url" style={{ display: "block", fontWeight: 600, marginBottom: 4 }}>Optional Local Voice Studio (msrbuilds/voice-studio · OmniVoice)</label>
      <div style={{ display: "flex", gap: 8, marginTop: 6, flexWrap: "wrap" }}>
        <input
          id="motchi-voice-studio-url"
          style={{ ...fieldStyle, flex: "1 1 200px" }}
          value={cfg.studioUrl}
          onChange={e => setCfg(prev => ({ ...prev, studioUrl: e.target.value }))}
          placeholder="http://127.0.0.1:8000"
        />
        <SmallButton onClick={() => void checkVoiceStudio(cfg.studioUrl).then(ok => { setStudioOnline(ok); setStatus(ok ? "Local Voice Studio connected!" : "Voice Studio offline — built-in neural voice active"); })}>
          Test Connection
        </SmallButton>
        <SmallButton onClick={() => {
          const cmd = "git clone https://github.com/msrbuilds/voice-studio.git && cd voice-studio && python3 studio.py";
          navigator.clipboard?.writeText(cmd).catch(() => {});
          setStatus("Copied Voice Studio setup command to clipboard");
        }}>
          Copy Install Cmd
        </SmallButton>
      </div>
    </div>

    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
      <SmallButton disabled={saving} onClick={() => void save(cfg)}>{saving ? "Saving…" : "Save Voice Settings"}</SmallButton>
      <SmallButton
        disabled={testing}
        onClick={() => {
          setTesting(true);
          void speakMotchiText(
            cfg.language === "zh" ? "你好，我是 Motchi，我已经准备好协助你和你的智能体团队了。"
              : cfg.language === "ja" ? "こんにちは、Motchiです。エージェントチームと一緒にお手伝いします。"
              : "Hi! I am Motchi, ready to work with you and your connected agents.",
            selectedVoiceAgent,
            cfg,
            () => setTesting(false),
          ).then(engine => setStatus(`Preview played via ${engine === "studio" ? "Local Voice Studio" : "Built-in Neural Voice"}`)).catch(() => setTesting(false));
        }}
      >
        {testing ? "Speaking…" : "▶ Preview Voice"}
      </SmallButton>
      <SmallButton onClick={() => { stopMotchiSpeech(); setTesting(false); }}>■ Stop</SmallButton>
      {status && <Footnote>{status}</Footnote>}
    </div>
  </div>;
}

const isMac = /Mac/.test(navigator.platform);

function CompanionHub({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [section, setSection] = useState<string>("brain");
  const tabs = isMac ? companionTabs : ([["brain", "Brain"], ["voice-studio", "Voice"]] as const);
  return <>
    <div role="tablist" aria-label="Companion settings" style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
      {tabs.map(([id, label]) => (
        <SmallButton key={id} onClick={() => setSection(id)} disabled={section === id}>{label}</SmallButton>
      ))}
    </div>
    {section === "brain"
      ? <BrainSettings request={request} />
      : section === "voice-studio"
        ? <VoiceStudioSettings request={request} />
        : <Companion section={section} request={request} />}
  </>;
}

const companionPage: AppExtensionPage = {
  id: "motchi",
  title: "Companion",
  description: isMac ? "Brain, notifications, voice, character and privacy." : "Motchi Brain agent, profile, thinking and reply style.",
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
