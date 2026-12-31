import { Workbench } from "./Workbench";
import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import type { AppExtensionPage } from "@agent-hud/app/extension";
import { Footnote, SmallButton } from "@agent-hud/app/extension";
import { isPreviewMode, mockRequestExtension } from "./motchi-preview-mock";
import "./motchi-tokens.css";

function requestExtension(method: string, params?: unknown): Promise<unknown> {
  if (isPreviewMode()) return mockRequestExtension(method, params);
  return invoke("native_request", { method: "extension", params: { method, params } });
}

export function MotchiBubbleWindow() {
  return <div className="motchi-hub-palette motchi-bubble-shell" data-theme="dark" style={{ display: "flex", flexDirection: "column", height: "100%" }}>
    <div className="bubble-expand-bar">
      <strong>Motchi</strong>
      <SmallButton onClick={() => void requestExtension("motchi.open", { workbench: true }).catch(() => {})}>
        Expand to Hub
      </SmallButton>
    </div>
    <div style={{ flex: 1, minHeight: 0 }}>
      <Workbench request={requestExtension} compactBubble />
    </div>
  </div>;
}

export function MotchiChatWindow() {
  return <div className="motchi-hub-palette" data-theme="dark">
    <Workbench request={requestExtension} compactBubble={false} />
  </div>;
}

const companionTabs = [
  ["brain", "Brain"],
  ["character", "Husky"],
  ["general", "Notifications"],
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

const HARNESS_LABELS: Record<string, string> = {
  codex: "Codex",
  hermes: "Hermes",
  claude: "Claude Code",
  "claude-desktop": "Claude Desktop",
  antigravity: "Antigravity",
  gemini: "Gemini",
  openclaw: "OpenClaw",
  clawcode: "ClawCode",
  deepseek: "DeepSeek",
  cursor: "Cursor",
  opencode: "OpenCode",
  copilot: "Copilot",
  qwen: "Qwen",
};

function BrainSettings({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [brainAgent, setBrainAgent] = useState("codex");
  const [brainProfile, setBrainProfile] = useState("");
  const [executionMode, setExecutionMode] = useState("smart_safety");
  const [thinkingProfile, setThinkingProfile] = useState("concise_senior");
  const [thinkingStyle, setThinkingStyle] = useState("");
  const [replyStyle, setReplyStyle] = useState("");
  const [globalAgentsMd, setGlobalAgentsMd] = useState("");
  const [connectedSet, setConnectedSet] = useState<Set<string>>(new Set());
  const [harnessAgents, setHarnessAgents] = useState<Record<string, string[]>>({
    hermes: ["default", "lauren"],
  });
  const [profileQuery, setProfileQuery] = useState("");
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [brainCandidates, setBrainCandidates] = useState<string[]>([
    "hermes", "claude", "codex", "antigravity", "gemini", "openclaw", "clawcode", "opencode", "deepseek", "cursor", "claude-desktop",
  ]);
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

        const conn = Array.isArray(r.connectedAgents) ? r.connectedAgents.map(String) : [];
        setConnectedSet(new Set(conn.map(s => s.toLowerCase())));

        const nextMap: Record<string, string[]> = {};
        if (r.harnessAgents && typeof r.harnessAgents === "object") {
          for (const [k, v] of Object.entries(r.harnessAgents as Record<string, unknown>)) {
            if (Array.isArray(v) && v.length > 0) {
              nextMap[k.toLowerCase()] = v.map(String);
            }
          }
        }
        if (Array.isArray(r.hermesProfiles) && r.hermesProfiles.length > 0 && !nextMap.hermes) {
          nextMap.hermes = r.hermesProfiles.map(String);
        }
        if (Object.keys(nextMap).length > 0) {
          setHarnessAgents(nextMap);
        }

        const merged = Array.from(new Set([
          ...conn,
          ...Object.keys(nextMap),
          ...(Array.isArray(r.standaloneProviders) ? r.standaloneProviders.map(String) : []),
          "hermes", "claude", "codex", "antigravity", "gemini", "openclaw", "clawcode", "opencode", "deepseek", "cursor", "claude-desktop",
        ].filter(Boolean)));
        // Sort detected harnesses first for quick picking
        const connLower = new Set(conn.map(s => s.toLowerCase()));
        merged.sort((a, b) => Number(connLower.has(b.toLowerCase())) - Number(connLower.has(a.toLowerCase())));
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

  const activeProfiles = harnessAgents[brainAgent.toLowerCase()] || [];
  const filteredProfiles = profileQuery.trim()
    ? activeProfiles.filter(p => p.toLowerCase().includes(profileQuery.trim().toLowerCase()))
    : activeProfiles;
  const showProfileCard =
    activeProfiles.length > 0 ||
    brainAgent === "hermes" ||
    brainAgent === "claude" ||
    brainAgent === "openclaw" ||
    brainAgent === "clawcode";

  const cardStyle = {
    padding: 14,
    borderRadius: 12,
    border: "1px solid rgba(255,255,255,0.09)",
    background: "rgba(255,255,255,0.03)",
    display: "flex",
    flexDirection: "column" as const,
    gap: 10,
  };
  const fieldStyle = {
    width: "100%",
    padding: "8px 10px",
    borderRadius: 8,
    border: "1px solid rgba(148,163,184,0.22)",
    background: "rgba(15,19,28,0.7)",
    color: "inherit",
    font: "inherit",
    fontSize: 12.5,
    boxSizing: "border-box" as const,
    outline: "none",
  };

  return <div style={{ display: "flex", flexDirection: "column", gap: 12, maxWidth: 640 }}>
    {/* 1. Execution Authority */}
    <section style={cardStyle}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
        <strong style={{ fontSize: 12.5 }}>Execution Authority</strong>
        {status && <span style={{ fontSize: 11.5, color: "#6ee7b7" }}>{status}</span>}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(168px, 1fr))", gap: 8 }}>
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
                padding: "10px 12px",
                borderRadius: 10,
                border: active ? "1px solid rgba(52,211,153,0.55)" : "1px solid rgba(255,255,255,0.1)",
                background: active ? "rgba(52,211,153,0.13)" : "rgba(15,17,21,0.45)",
                color: "inherit",
                cursor: "pointer",
                transition: "all 150ms ease",
              }}
            >
              <strong style={{ display: "block", fontSize: 12, color: active ? "#6ee7b7" : "inherit", marginBottom: 2 }}>{m.label}</strong>
              <span style={{ fontSize: 11, opacity: 0.72, lineHeight: 1.35, display: "block" }}>{m.desc}</span>
            </button>
          );
        })}
      </div>
    </section>

    {/* 2. Brain Harness Selector */}
    <section style={cardStyle}>
      <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 8 }}>
        <strong style={{ fontSize: 12.5 }}>Motchi Brain Harness</strong>
        <span style={{ fontSize: 11, opacity: 0.62 }}>{connectedSet.size} detected locally</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(136px, 1fr))", gap: 7 }}>
        {brainCandidates.map(id => {
          const label = HARNESS_LABELS[id] || id;
          const active = brainAgent === id;
          const detected = connectedSet.has(id.toLowerCase()) || Boolean(harnessAgents[id.toLowerCase()]?.length);
          const count = harnessAgents[id.toLowerCase()]?.length || 0;
          return (
            <button
              key={id}
              type="button"
              disabled={saving || !loaded}
              onClick={() => {
                const prev = brainAgent;
                setBrainAgent(id);
                setProfileQuery("");
                void persist({ brainAgent: id }, () => setBrainAgent(prev));
              }}
              style={{
                display: "flex",
                flexDirection: "column",
                alignItems: "flex-start",
                gap: 3,
                padding: "9px 11px",
                borderRadius: 10,
                border: active ? "1px solid rgba(52,211,153,0.55)" : "1px solid rgba(255,255,255,0.1)",
                background: active ? "rgba(52,211,153,0.13)" : "rgba(15,17,21,0.45)",
                color: "inherit",
                cursor: "pointer",
                transition: "all 150ms ease",
              }}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 6, width: "100%" }}>
                <span
                  style={{
                    width: 6,
                    height: 6,
                    borderRadius: 999,
                    background: detected ? "#34d399" : "rgba(255,255,255,0.2)",
                    flexShrink: 0,
                  }}
                />
                <strong style={{ fontSize: 12, color: active ? "#6ee7b7" : "inherit", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {label}
                </strong>
              </span>
              <span style={{ fontSize: 10.5, opacity: 0.62, paddingLeft: 12 }}>
                {count > 0 ? `${count} agents` : detected ? "Detected" : "Not detected"}
              </span>
            </button>
          );
        })}
      </div>
    </section>

    {/* 3. Discovered Agent / Profile Picker */}
    {showProfileCard && (
      <section style={cardStyle}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
          <strong style={{ fontSize: 12.5 }}>
            {HARNESS_LABELS[brainAgent] || brainAgent} Agents &amp; Profiles
          </strong>
          <span style={{ fontSize: 11, opacity: 0.65 }}>
            Active: <strong style={{ color: "#6ee7b7" }}>{brainProfile || "default"}</strong>
          </span>
        </div>

        {activeProfiles.length > 6 && (
          <input
            type="text"
            style={{ ...fieldStyle, padding: "6px 10px" }}
            value={profileQuery}
            onChange={e => setProfileQuery(e.target.value)}
            placeholder="Filter agents or profiles…"
          />
        )}

        {filteredProfiles.length > 0 ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(136px, 1fr))", gap: 7 }}>
            {filteredProfiles.map(p => {
              const active = (brainProfile || "default") === p;
              return (
                <button
                  key={p}
                  type="button"
                  disabled={saving || !loaded}
                  onClick={() => {
                    const prev = brainProfile;
                    setBrainProfile(p);
                    void persist({ brainProfile: p }, () => setBrainProfile(prev));
                  }}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 6,
                    padding: "8px 10px",
                    borderRadius: 9,
                    border: active ? "1px solid rgba(52,211,153,0.55)" : "1px solid rgba(255,255,255,0.1)",
                    background: active ? "rgba(52,211,153,0.14)" : "rgba(15,17,21,0.45)",
                    color: active ? "#6ee7b7" : "inherit",
                    fontSize: 12,
                    fontWeight: active ? 600 : 500,
                    cursor: "pointer",
                    textAlign: "left",
                    transition: "all 140ms ease",
                  }}
                >
                  <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{p}</span>
                  {active && <span aria-hidden="true">✓</span>}
                </button>
              );
            })}
          </div>
        ) : (
          <Footnote>No local agent profiles detected yet for {HARNESS_LABELS[brainAgent] || brainAgent}. Enter a profile name manually below.</Footnote>
        )}

        <input
          id="motchi-brain-profile"
          style={{ ...fieldStyle, padding: "7px 10px" }}
          value={brainProfile}
          onChange={e => setBrainProfile(e.target.value)}
          onBlur={() => {
            if (loaded) void persist({ brainProfile: brainProfile.trim() });
          }}
          placeholder="Custom profile or agent name (e.g. lauren)"
        />
      </section>
    )}

    {/* 4. Collapsible Advanced Instructions */}
    <section style={{ ...cardStyle, padding: 0, overflow: "hidden" }}>
      <button
        type="button"
        onClick={() => setAdvancedOpen(v => !v)}
        aria-expanded={advancedOpen}
        style={{
          width: "100%",
          padding: "12px 14px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          background: "transparent",
          border: 0,
          color: "inherit",
          cursor: "pointer",
          fontSize: 12.5,
          fontWeight: 600,
        }}
      >
        <span>Advanced Instructions &amp; Style</span>
        <span style={{ fontSize: 11, opacity: 0.65 }}>{advancedOpen ? "▾ Hide" : "▸ Expand"}</span>
      </button>
      {advancedOpen && (
        <div style={{ padding: "0 14px 14px", display: "flex", flexDirection: "column", gap: 12, borderTop: "1px solid rgba(255,255,255,0.07)", paddingTop: 12 }}>
          <div>
            <label style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 6 }}>Thinking Profile</label>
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
            <label htmlFor="motchi-reply-style" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 6 }}>Reaction &amp; Reply Style</label>
            <textarea id="motchi-reply-style" rows={2} style={fieldStyle} value={replyStyle} onChange={e => setReplyStyle(e.target.value)} placeholder="e.g. Warm, concise, direct answers with bullet points when helpful…" />
          </div>

          <div>
            <label htmlFor="motchi-global-agents-md" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 4 }}>Global AGENTS.md Instructions</label>
            <Footnote>Combined automatically with the active project folder&apos;s AGENTS.md on every turn.</Footnote>
            <textarea id="motchi-global-agents-md" rows={4} style={{ ...fieldStyle, marginTop: 6, fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace", fontSize: 12 }} value={globalAgentsMd} onChange={e => setGlobalAgentsMd(e.target.value)} placeholder="# Motchi Global Rules&#10;- Be proactive and direct&#10;- Always verify files before claiming done" />
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <SmallButton onClick={() => void persist()} disabled={saving}>{saving ? "Saving…" : "Save Brain Settings"}</SmallButton>
            {status && <Footnote>{status}</Footnote>}
          </div>
        </div>
      )}
    </section>
  </div>;
}

function HuskyCompanionSettings() {
  const [motion, setMotion] = useState<"system" | "reduced">(() =>
    localStorage.getItem("motchi-motion") === "reduced" ? "reduced" : "system"
  );
  const selectMotion = (next: "system" | "reduced") => {
    setMotion(next);
    localStorage.setItem("motchi-motion", next);
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 560 }}>
      <div>
        <strong style={{ display: "block", fontSize: 13 }}>Husky · Silver coat &amp; blue eyes</strong>
        <Footnote>Motchi Hub uses the animated Husky companion across the Notch and Simple HUD.</Footnote>
      </div>
      <div>
        <label style={{ display: "block", fontWeight: 600, marginBottom: 6 }}>Animation Motion</label>
        <div style={{ display: "flex", gap: 8 }}>
          <SmallButton disabled={motion === "system"} onClick={() => selectMotion("system")}>System Default</SmallButton>
          <SmallButton disabled={motion === "reduced"} onClick={() => selectMotion("reduced")}>Reduced Motion</SmallButton>
        </div>
      </div>
    </div>
  );
}

function NotificationsSettings({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [passiveEnabled, setPassiveEnabled] = useState(true);
  const [status, setStatus] = useState("");
  const save = async (next: boolean) => {
    setPassiveEnabled(next);
    try {
      await request("motchi.workbench", { action: "configure_routing", arguments: { passiveNotifications: next } });
      setStatus("Saved");
    } catch (err) {
      setStatus(err instanceof Error ? err.message : String(err));
    }
  };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, maxWidth: 560 }}>
      <label style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600 }}>
        <input type="checkbox" checked={passiveEnabled} onChange={e => void save(e.target.checked)} />
        Show passive completion notices from connected agents
      </label>
      <Footnote>Approval requests stay owned by their native agent clients.</Footnote>
      {status && <Footnote>{status}</Footnote>}
    </div>
  );
}

function PrivacySettings() {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: 560 }}>
      <strong style={{ fontSize: 13 }}>Local-First Rust Runtime</strong>
      <Footnote>All conversations, Paper Planes, Decision Ledgers, and project state stay in local SQLite WAL storage on this machine.</Footnote>
      <Footnote>Local microphone and voice capture are disabled and removed from Motchi Hub.</Footnote>
    </div>
  );
}

function DeviceConnectionSettings() {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, maxWidth: 560 }}>
      <strong style={{ fontSize: 13 }}>Mobile Companion (Task Allocation &amp; Progress)</strong>
      <Footnote>Encrypted phone/tablet pairing uses in-process Rust AES-GCM + X25519 transport. Thin mobile clients connect to allocate tasks and check live progress.</Footnote>
    </div>
  );
}

function CompanionHub({ request }: { request: (method: string, params?: unknown) => Promise<unknown> }) {
  const [section, setSection] = useState<string>("brain");
  return <>
    <div role="tablist" aria-label="Companion settings" style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
      {companionTabs.map(([id, label]) => (
        <SmallButton key={id} onClick={() => setSection(id)} disabled={section === id}>{label}</SmallButton>
      ))}
    </div>
    {section === "brain" && <BrainSettings request={request} />}
    {section === "character" && <HuskyCompanionSettings />}
    {section === "general" && <NotificationsSettings request={request} />}
    {section === "privacy" && <PrivacySettings />}
  </>;
}

const companionPage: AppExtensionPage = {
  id: "motchi",
  title: "Companion",
  description: "Brain, Husky companion, notifications and privacy.",
  group: "app",
  render: context => <CompanionHub request={context.request} />,
};

export function MotchiPreviewApp() {
  const initialView = (() => {
    try {
      return new URLSearchParams(window.location.search).get("view") === "settings" ? "settings" : "workbench";
    } catch {
      return "workbench";
    }
  })();
  const [view, setView] = useState<"workbench" | "settings">(initialView);
  return (
    <div className="motchi-hub-palette" data-theme="dark" style={{ display: "flex", flexDirection: "column", height: "100vh", background: "var(--motchi-bg-canvas)" }}>
      <div
        id="motchiPreviewBar"
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "5px 12px",
          borderBottom: "1px solid var(--motchi-border-subtle)",
          background: "var(--motchi-bg-sidebar)",
          fontSize: 11.5,
        }}
      >
        <span><strong>Motchi Hub Live React Preview</strong> · Mock Rust RPC (`?preview=1`)</span>
        <div style={{ display: "flex", gap: 6 }}>
          <SmallButton onClick={() => setView("workbench")} disabled={view === "workbench"}>Front Desk &amp; Map</SmallButton>
          <SmallButton onClick={() => setView("settings")} disabled={view === "settings"}>Settings</SmallButton>
        </div>
      </div>
      <div style={{ flex: 1, minHeight: 0, overflow: "auto" }}>
        {view === "settings" ? (
          <div id="motchiPreviewSettings" style={{ padding: "22px 28px", maxWidth: 820, margin: "0 auto" }}>
            <h2 style={{ margin: "0 0 12px", fontSize: 17 }}>Motchi Hub Settings</h2>
            <CompanionHub request={mockRequestExtension} />
            <div style={{ marginTop: 22, paddingTop: 16, borderTop: "1px solid var(--motchi-border-subtle)" }}>
              <h3 style={{ margin: "0 0 8px", fontSize: 14 }}>Device Connection</h3>
              <DeviceConnectionSettings />
            </div>
          </div>
        ) : (
          <Workbench request={mockRequestExtension} compactBubble={false} />
        )}
      </div>
    </div>
  );
}

export const motchiPages: AppExtensionPage[] = [
  { id: "motchi-workbench", title: "Motchi", description: "Questions, enquiries, progress and editable paper planes.", group: "app", before: "general", render: context => <Workbench request={context.request} /> },
  companionPage,
  {
    id: "motchi-connections",
    title: "Device Connection",
    description: "Pair phones and tablets to allocate tasks and check progress.",
    group: "devices",
    replaces: "local-network",
    render: () => <DeviceConnectionSettings />,
  },
];
