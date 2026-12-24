import { TaskComposer, type ComposerRouting } from "./TaskComposer";
import { useEffect, useRef, useState } from "react";
import { ArrowUp, AudioLines, Check, ChevronRight, Copy, ExternalLink, FileText, FolderInput, Mail, Mic, PanelRight, Plus, RefreshCw, RotateCcw, Send, ShieldCheck, Sparkles, Square, Users, Volume2, VolumeX, X } from "lucide-react";
import { Card, Footnote, SmallButton, useOpenSettingsPage } from "@agent-hud/app/extension";
import { isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWebviewWindow } from "@tauri-apps/api/webviewWindow";
import { ContextRing, WorkbenchNavigation, type NavChat, type PinnedSidebarQuestion, type SidebarChatAction } from "./WorkbenchNavigation";
import { TaskProgressCard, taskState, type TaskProgress } from "./TaskProgressCard";
import { Orchestra, type OrchestraRun, type OrchestraTeam } from "./Orchestra";
import { MrtAgentMap, type OrchMapSnapshot } from "./MrtAgentMap";
import { MotchiLoginGate } from "./MotchiLoginGate";
import { loadVoiceConfig, speakMotchiText, stopMotchiSpeech, type MotchiVoiceConfig } from "./motchi-voice";
import {
  GalleryDialog,
  ProjectChecklistsContent,
  SkillLibraryContent,
  bundledSkillCount,
  validSkillNames,
  type GitHubSkillLibrary,
  type WorkbenchProject,
} from "./WorkbenchGalleries";
import "./motchi-palette.css";
import "./antigravity-chat.css";
import "./workbench.css";

function currentWindowLabel(): string | undefined {
  if (!isTauri()) return undefined;
  try {
    const label = (window as unknown as { __TAURI_INTERNALS__?: { metadata?: { currentWebview?: { label?: string } } } })
      .__TAURI_INTERNALS__?.metadata?.currentWebview?.label;
    return label || getCurrentWebviewWindow().label || undefined;
  } catch {
    return undefined;
  }
}

function listenCurrentWindow<T>(eventName: string, handler: (event: { payload: T }) => void) {
  if (isTauri()) {
    try {
      const label = (window as unknown as { __TAURI_INTERNALS__?: { metadata?: { currentWebview?: { label?: string } } } })
        .__TAURI_INTERNALS__?.metadata?.currentWebview?.label;
      if (label) return getCurrentWebviewWindow().listen<T>(eventName, handler);
    } catch {
      // Fallback for Playwright test harnesses that stub only plugin:event|listen.
    }
  }
  return listen<T>(eventName, handler);
}

const GENERAL_THREAD_ID = "motchi-general-chat";
const chatClock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
function messageTime(created?: number) {
  return created && Number.isFinite(created) ? chatClock.format(new Date(created * 1000)) : "";
}

type Request = (method:string,params?:unknown)=>Promise<unknown>;
type Target = {kind:"native"|"mailbox";id:string;label:string;project?:string};
type Draft = {id:string;target:Target;text:string;revision:number;status:string;receipt:Record<string,unknown>};
type DraftAttachment = { id: string; name: string; mime: string; kind: "image" | "document"; size: number; data: string; previewDataUrl?: string };
type TurnAttachment = { id?: string; name: string; mime?: string; kind?: string; size?: number; sha256?: string; previewDataUrl?: string };
type ChatHandoff = {
  project?: string;
  agent?: string;
  messageId?: string;
  replyId?: string;
  wakeStatus?: string;
  wakeFailure?: string;
  wakeReason?: string;
  wakeAction?: string;
  wakeAdapter?: string;
};
type AgentRouteStatus = {
  agent: string;
  discovered: boolean;
  reachable: boolean;
  authorized: boolean;
  sourceCapable: boolean;
  routeKind?: string;
  nativeWakeSupported?: boolean;
  qualificationStatus?: string | null;
  blocker?: string | null;
};
type TraceStep = {
  step: string;
  agent?: string;
  status?: string;
  detail?: string;
  evidence?: string[];
};
type CoordinationInfo = {
  mode?: string;
  agent?: string;
  confidence?: number;
  sourceKey?: string;
  sourceLabel?: string;
  readSourceMode?: string;
  routeKind?: string;
  routeStatus?: AgentRouteStatus;
  workflowId?: string;
  workflowStatus?: string;
  teamName?: string;
  phase?: string;
  name?: string;
  rootPath?: string;
  targetPath?: string;
  trace?: TraceStep[];
  traceCollapsed?: boolean;
};
type PendingFolder = {
  token: string;
  name: string;
  rootPath: string;
  targetPath: string;
  reused?: boolean;
  followupTask?: string;
};
type PendingRoute = {
  token: string;
  kind?: string;
  agent?: string;
  question?: string;
  confidence?: number;
  choices?: { label: string; action?: string; agent?: string; qualifier?: string; projectId?: string; kind?: string; destinationId?: string; mailboxId?: string }[];
};
type NativeHandoff = {
  operationId: string;
  sessionId: string;
  agent: string;
  label?: string;
  status?: string;
  messageId?: string;
  turnId?: string;
  replyKey?: string;
  directAgentTab?: boolean;
};
type LinkedProject = {
  projectId: string;
  projectName: string;
  projectPath?: string;
  threadId: string;
  turnId?: string;
};
type ProjectTransition = {
  operationId: string;
  projectId: string;
  projectName: string;
  projectPath?: string;
  targetThread: string;
  targetAgent?: string;
  targetTurnId?: string;
  status?: string;
  autoOpen?: boolean;
};
type SourceTransition = {
  sourceThread: string;
  sourceTurnId?: string;
  operationId?: string;
};
type UndoAction = {
  kind: string;
  projectId: string;
  revision: number;
  label?: string;
};
type PendingAction = {
  kind: string;
  projectId?: string;
  projectPath?: string;
  sessionId?: string;
  label?: string;
  resumableSessions?: { id: string; title?: string; cwd?: string }[];
};
type BoundDestination = {
  kind: "native" | "mailbox";
  id: string;
  agent: string;
  project?: string;
  projectName?: string;
  conversation?: string;
  label: string;
};
type HermesGatewayInfo = {
  installed?: boolean;
  gatewayRunning?: boolean;
  gatewayPid?: number | null;
  mcpConfigured?: boolean;
  mcpCoversProject?: boolean;
  readyForPickup?: boolean;
  reason?: string;
  recommendedAction?: string;
  resumableSessions?: { id: string; title?: string; cwd?: string }[];
};
type ChatWorkflowMeta = {
  workflowId: string;
  project: string;
  teamId?: string | null;
  teamName?: string | null;
  phase?: string;
  status?: string;
  agent?: string;
};
type WakeState = {
  planeId: string;
  operation: string;
  agent: string;
  conversation: string;
  run: string;
  status: string;
  failureKind?: string | null;
  reason?: string;
  recommendedAction?: string;
  wakeMessageId?: string | null;
  replyPlaneId?: string | null;
  replyBody?: string | null;
};
type WakeCapability = {
  agent: string;
  name: string;
  wakeSupported: boolean;
  wakeMechanism: string;
  qualificationStatus: string;
  liveVerified?: boolean;
  verificationLevel?: string;
  needsSeparateAdapter: boolean;
  sessionCount?: number;
  reachableCount?: number;
  mailboxCount?: number;
  disabled?: boolean;
  accountLimitIssue?: string;
  notes: string;
};
type SlashResult = {
  command: string;
  ephemeral?: boolean;
  passes?: number;
  mode?: string;
  targetAgent?: string | null;
  projectId?: string | null;
  steps?: string[];
  canSaveChecklist?: boolean;
  skillName?: string;
  description?: string;
  content?: string;
  canSaveSkill?: boolean;
  dispatches?: { agent: string; task: string; reachable?: boolean; routeKind?: string }[];
};
type Enquiry = {
  id:string;thread:string;question:string;answer:string;status:string;regenerable?:boolean;generationId?:string;created?:number;attachments?:TurnAttachment[];chatHandoff?:ChatHandoff;nativeHandoff?:NativeHandoff;deliveryStatus?:string;awaitingAnswer?:boolean;coordination?:CoordinationInfo;pendingFolder?:PendingFolder;pendingRoute?:PendingRoute;chatWorkflow?:ChatWorkflowMeta;projectId?:string;projectName?:string;projectPath?:string;linkedProject?:LinkedProject;projectTransition?:ProjectTransition;sourceTransition?:SourceTransition;undoAction?:UndoAction;pendingAction?:PendingAction;workbenchDraft?:Draft;slashResult?:SlashResult;
};

function wakeLabel(status?: string): string {
  switch (status) {
    case "queued": return "Queued";
    case "waiting_idle": return "Waiting for idle";
    case "claiming": return "Waking…";
    case "wake_requested": return "Wake requested";
    case "agent_acknowledged": return "Agent acknowledged";
    case "result": return "Result";
    case "failure": return "Wake blocked";
    default: return status || "Queued";
  }
}

const MAX_WB_ATTACHMENTS = 4;
const MAX_WB_FILE_BYTES = 2_000_000;
const MAX_WB_TOTAL_BYTES = 4_000_000;
const WB_IMAGE_EXTS = new Set([".png", ".jpg", ".jpeg", ".webp", ".gif"]);
const WB_DOC_EXTS = new Set([
  ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml",
  ".toml", ".ini", ".cfg", ".conf", ".xml", ".html", ".htm", ".css", ".js", ".mjs",
  ".cjs", ".ts", ".tsx", ".jsx", ".py", ".rs", ".swift", ".java", ".kt", ".go",
  ".c", ".h", ".cpp", ".hpp", ".sh", ".zsh", ".sql", ".log", ".svg",
  ".docx", ".xlsx", ".pptx", ".odt", ".rtf", ".doc", ".pdf",
]);
const WB_ATTACHMENT_ACCEPT = [
  "image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf",
  ".docx", ".xlsx", ".pptx", ".odt", ".rtf", ".doc",
  ".txt", ".md", ".csv", ".tsv", ".json", ".yaml", ".yml", ".xml", ".html",
  ".css", ".js", ".ts", ".tsx", ".jsx", ".py", ".rs", ".swift", ".java", ".go", ".c", ".h", ".sql", ".log", ".svg",
].join(",");

function fileExt(name: string): string {
  const idx = name.lastIndexOf(".");
  return idx >= 0 ? name.slice(idx).toLowerCase() : "";
}

function formatByteSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function bufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  const chunks: string[] = [];
  for (let i = 0; i < bytes.length; i += 0x8000) {
    chunks.push(String.fromCharCode(...bytes.subarray(i, i + 0x8000)));
  }
  return btoa(chunks.join(""));
}
type EnquiryEvent = {
  event: "start" | "delta" | "status" | "done" | "cancelled" | "error";
  requestId: string;
  generationId: string;
  thread: string;
  sequence: number;
  row?: Enquiry;
  text?: string;
  phase?: string;
};
type EnquiryRun = {
  request: string;
  thread: string;
  sequence: number;
  replaces?: string;
  row?: Enquiry;
  statusText?: string;
};
type Question = {id:string;source?:string;title?:string;question?:string;cwd?:string;project?:string;answersQuestion?:boolean;questions?:{answerKey:string;question?:string;header?:string;multiSelect?:boolean;options?:{label:string;description?:string}[]}[]};
type Session = {id:string;source?:string;client?:string;title?:string;state?:string;reachable?:boolean;project?:string;cwd?:string;parentId?:string;browser?:boolean;surface?:string;transport?:string;kind?:string};
type Project = WorkbenchProject;
type Proposal={id:string;body:string;digest:string;status:string;project:string;agent:string;conversation:string};
type LocalChatMeta = { id: string; title: string; projectId?: string; created: number };
type ChatMeta = { title?: string; pinned?: boolean; unread?: boolean; archived?: boolean; projectId?: string | null; updated?: number };
type ChatView = {memo:string;compressionIssue?:string;historyVersion?:number;meta?:ChatMeta;turns?:Enquiry[]};
type WakeSession = {mailbox_id:string;project:string;agent:string;conversation:string;run:string};
type FriendMessage = {
  id: string;
  kind: "chat" | "handoff" | "share_folder";
  from?: string;
  fromOs?: string;
  text?: string;
  agent?: string;
  folderName?: string;
  files?: { name: string; content: string }[];
  at?: number;
  direction?: "incoming" | "outgoing";
  status?: string;
};
type HubFriend = {
  id: string;
  name: string;
  githubLogin?: string;
  gistId?: string;
  os?: string;
  trusted?: boolean;
  agents?: { id: string; status: string }[];
  messages?: FriendMessage[];
  lastSynced?: number;
};
type HubAccount = {
  signedIn?: boolean;
  handle?: string;
  email?: string;
  githubLogin?: string;
  avatarUrl?: string;
  os?: string;
  ghCliAvailable?: boolean;
  provider?: string;
  mailboxId?: string;
  syncGistId?: string;
  shareCode?: string;
  inviteCode?: string;
  friends?: HubFriend[];
  contacts?: { name: string; mailboxId: string; status?: string }[];
};
type State = {taskProgress?:TaskProgress[];chatViews?:Record<string,ChatView>;projectThreads?:Record<string,string>;workflows?:OrchestraRun[];orchestraTeams?:OrchestraTeam[];routing?:ComposerRouting & {model:string;notifyMonitoring:boolean;notifyTaskDone:boolean};hubAccount?:HubAccount;projectGroups?:Record<string,{id:string;name:string;agents?:string[]}[]>;proposals?:Proposal[];queue:Draft[];enquiries:Enquiry[];nativeQuestions:Question[];questions:Question[];projects:Project[];targets?:{sessions?:Session[];reason?:string;error?:string};mailboxes:{id:string;agent:string;conversation:string;project:string}[];planes:{id:string;project?:string;from_agent:string;to_agent:string;body:string;status:string}[];wakes?:WakeState[];wakeCapabilities?:WakeCapability[];wakeSessions?:WakeSession[];hermesGateway?:HermesGatewayInfo;agentRoutes?:Record<string,AgentRouteStatus>;roles:Record<string,string>;provider:{codex:boolean};messages?:{id:string;at?:string;source?:string;message?:string;text?:string;title?:string}[];notices?:{id:string;at?:string;text?:string;title?:string;message?:string;source?:string}[];replies?:Record<string,{text:string;source:string}>};
const empty:State={queue:[],enquiries:[],nativeQuestions:[],questions:[],projects:[],mailboxes:[],planes:[],roles:{},provider:{codex:false}};
const uid=():string=>crypto.randomUUID();
const enquiryPhases: Record<string, string> = {
  checking_context: "Checking context…",
  preparing_memory: "Preparing conversation memory…",
};
function StreamingReplyBody({
  text,
  thinking,
  animateFresh,
  onRevealed,
}: {
  text: string;
  thinking: boolean;
  animateFresh: boolean;
  onRevealed?: () => void;
}) {
  const [shown, setShown] = useState<number>(() => (animateFresh ? 0 : text.length));
  const textRef = useRef(text);
  textRef.current = text;
  const onRevealedRef = useRef(onRevealed);
  onRevealedRef.current = onRevealed;

  useEffect(() => {
    if (!animateFresh) {
      setShown(text.length);
      return;
    }
    setShown(prev => (prev > text.length ? text.length : prev));
  }, [text, animateFresh]);

  useEffect(() => {
    if (!animateFresh) return;
    const timer = window.setInterval(() => {
      const targetLen = textRef.current.length;
      setShown(prev => {
        if (prev >= targetLen) return prev;
        const step = Math.max(4, Math.ceil((targetLen - prev) / 14));
        const next = Math.min(targetLen, prev + step);
        if (next >= targetLen && !thinking) {
          window.setTimeout(() => onRevealedRef.current?.(), 0);
        }
        return next;
      });
    }, 18);
    return () => window.clearInterval(timer);
  }, [animateFresh, thinking]);

  useEffect(() => {
    if (animateFresh && !thinking && shown >= text.length) {
      onRevealedRef.current?.();
    }
  }, [animateFresh, thinking, shown, text.length]);

  const visible = text.slice(0, Math.min(shown, text.length));
  const stillTalking = thinking || shown < text.length;
  return (
    <>
      {visible}
      {stillTalking && <span aria-hidden="true" className="motchi-stream-cursor" />}
    </>
  );
}

const finishedThinkingDurations = new Map<string, number>();

function ThinkingBlock({
  turnId,
  thinking,
  startedAt,
  statusText,
  author,
  hasAnswer,
}: {
  turnId: string;
  thinking: boolean;
  startedAt?: number;
  statusText?: string;
  author: string;
  hasAnswer: boolean;
}) {
  const [elapsed, setElapsed] = useState<number>(() => {
    const savedSec = finishedThinkingDurations.get(turnId);
    if (!thinking && savedSec !== undefined) return savedSec;
    return startedAt ? Math.max(1, Math.round((Date.now() - startedAt) / 1000)) : 1;
  });
  const [open, setOpen] = useState<boolean>(() => thinking && !hasAnswer);
  const wasThinkingRef = useRef(thinking);

  useEffect(() => {
    if (!thinking) {
      if (wasThinkingRef.current) {
        const finalSec = startedAt ? Math.max(1, Math.round((Date.now() - startedAt) / 1000)) : elapsed;
        finishedThinkingDurations.set(turnId, finalSec);
        setElapsed(finalSec);
        setOpen(false);
      } else {
        const savedSec = finishedThinkingDurations.get(turnId);
        if (savedSec !== undefined) setElapsed(savedSec);
      }
      wasThinkingRef.current = false;
      return;
    }
    wasThinkingRef.current = true;
    const id = window.setInterval(() => {
      setElapsed(prev => (startedAt ? Math.max(1, Math.round((Date.now() - startedAt) / 1000)) : prev + 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [turnId, thinking, startedAt]);

  if (!thinking && !hasAnswer) return null;

  const livePhases = [
    "Understanding request & active workspace context",
    "Checking project AGENTS.md & connected agents",
    statusText || `Reasoning with ${author}…`,
  ];

  return (
    <details
      className="wb-thinking-box"
      open={open}
      onToggle={e => setOpen(e.currentTarget.open)}
      style={{
        marginBottom: 8,
        borderRadius: 10,
        border: "1px solid rgba(167, 139, 250, 0.22)",
        background: thinking ? "rgba(139, 92, 246, 0.09)" : "rgba(255, 255, 255, 0.03)",
        padding: "6px 10px",
        fontSize: 12,
      }}
    >
      <summary
        style={{
          cursor: "pointer",
          display: "flex",
          alignItems: "center",
          gap: 7,
          color: thinking ? "#c4b5fd" : "rgba(203, 213, 225, 0.72)",
          fontWeight: 600,
          userSelect: "none",
        }}
      >
        <span
          aria-hidden="true"
          style={{
            width: 7,
            height: 7,
            borderRadius: "50%",
            background: thinking ? "#38bdf8" : "#34d399",
            boxShadow: thinking ? "0 0 8px #38bdf8" : "none",
          }}
        />
        <span>{thinking ? `Thinking · ${elapsed}s` : `Thought for ${elapsed}s`}</span>
        {thinking && statusText && (
          <span style={{ fontWeight: 400, opacity: 0.75 }}>· {statusText}</span>
        )}
      </summary>
      <ul style={{ margin: "6px 0 2px 16px", padding: 0, opacity: 0.78, lineHeight: 1.5 }}>
        {livePhases.map((step, idx) => (
          <li key={idx}>{step}</li>
        ))}
      </ul>
    </details>
  );
}

function Plane({flying=false}:{flying?:boolean}){return <svg className={`motchi-plane ${flying?"is-flying":""}`} viewBox="0 0 24 24" aria-hidden="true"><path d="m3 11 18-8-7 18-3-7-8-3Zm8 3L21 3" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round"/></svg>}
function saved<T>(key:string,fallback:T):T{try{return JSON.parse(localStorage.getItem(key)||"null")??fallback}catch{return fallback}}
const enquiryDraftKey = (thread: string) => `motchi-enquiry-draft:${thread}`;
const railMonograms: Record<string, string> = {
  codex: "CX",
  claude: "CL",
  "claude-desktop": "CL",
  gemini: "GM",
  antigravity: "AG",
  copilot: "CP",
  cursor: "CR",
  opencode: "OC",
  qwen: "QW",
  hermes: "HM",
  deepseek: "DS",
};
const railAgentColors: Record<string, string> = {
  codex: "#60a5fa",
  claude: "#34d399",
  "claude-desktop": "#34d399",
  gemini: "#a78bfa",
  antigravity: "#a78bfa",
  copilot: "#38bdf8",
  cursor: "#22d3ee",
  opencode: "#fbbf24",
  qwen: "#fb923c",
  hermes: "#f472b6",
  deepseek: "#38bdf8",
};
const fallbackDesktopAgents = ["hermes", "codex", "claude", "antigravity", "deepseek", "cursor"];
const AGENT_BINDINGS_KEY = "motchi-agent-bindings";
const selectedAgentKey = (baseThread: string) => `motchi-selected-agent:${baseThread}`;
const agentDisplayName = (agent: string) => ({
  motchi: "Motchi",
  hermes: "Hermes",
  codex: "Codex",
  claude: "Claude Code",
  "claude-desktop": "Claude Desktop",
  antigravity: "Antigravity",
  cursor: "Cursor",
  copilot: "Copilot",
  opencode: "OpenCode",
  qwen: "Qwen",
  deepseek: "DeepSeek",
}[agent.toLowerCase()] || agent.replace(/^./, c => c.toUpperCase()));

function buildAgentThreadKey(scopeKey: string, agent: string, binding?: BoundDestination): string {
  const clean = (value: string) => value.replace(/[^a-zA-Z0-9:._-]/g, "_").slice(0, 72);
  const raw = binding
    ? `agent:${clean(scopeKey)}:${clean(agent)}:${binding.kind}:${clean(binding.id)}`
    : `agent:${clean(scopeKey)}:${clean(agent)}`;
  return raw.slice(0, 196);
}

type SlashAction = {
  name: string;
  label: string;
};
type SlashFeedback = {
  tone: "info" | "warning" | "error";
  text: string;
};
type SlashTarget = { kind: "native"; agent: "antigravity"; id: string; project: string; label: string };

function slashCandidates(sessions: Session[], projects: WorkbenchProject[], showProject: boolean): SlashTarget[] {
  const folder = (path?: string) => (path ?? "").trim().replace(/\/+$/, "");
  const nativeId = (id: string) => id.replace(/^antigravity:/, "");
  const identities = new Map<string, number>();
  const live = sessions.filter(session =>
    (session.client || session.source) === "antigravity" && session.reachable !== false &&
    !["offline", "disconnected", "retired", "closed", "unavailable"].includes(session.state?.trim().toLowerCase() ?? ""),
  );
  for (const { id } of live) {
    const key = nativeId(id);
    identities.set(key, (identities.get(key) ?? 0) + 1);
  }
  return live.flatMap(session => {
    if (!session.id || identities.get(nativeId(session.id)) !== 1 || session.parentId || session.browser ||
        [session.surface, session.transport, session.kind].some(value => value?.trim().toLowerCase() === "browser")) return [];
    const sessionFolder = folder(session.cwd || session.project);
    if (!sessionFolder || (session.cwd && session.project && folder(session.project) !== sessionFolder)) return [];
    const matching = projects.filter(entry => folder(entry.path) === sessionFolder);
    if (matching.length !== 1) return [];
    const project = matching[0];
    const title = session.title || session.id;
    return [{kind:"native", agent:"antigravity", id:session.id, project:project.id,
      label:showProject ? `${project.name}: ${title}` : title}];
  });
}

const ANTIGRAVITY_SLASH_ACTIONS: readonly SlashAction[] = [
  { name: "btw", label: "Side question (keeps main context clean)" },
  { name: "compact", label: "Compact conversation context" },
  { name: "plan", label: "Plan step by step + save to Checklist" },
  { name: "grill-me", label: "Clarify decisions one question at a time" },
  { name: "goal", label: "Break into verifiable milestones" },
  { name: "teamwork", label: "Split across reachable agents via Paper Plane" },
  { name: "learn", label: "Save a reusable skill to Skill Library" },
  { name: "boost", label: "2-pass deep critique and verification" },
];
const ANTIGRAVITY_SLASH_SET = new Set(ANTIGRAVITY_SLASH_ACTIONS.map(action => action.name));
const SLASH_LISTBOX_ID = "wb-slash-listbox";

function leadingSlashQuery(draft: string): string | null {
  const match = /^\/([a-z0-9-]*)$/i.exec(draft);
  return match ? match[1].toLowerCase() : null;
}

function parseRecognizedSlashCommand(text: string): string | null {
  const match = /^\/([a-z0-9-]+)(?:$|\s)/i.exec(text.trim());
  if (!match) return null;
  const name = match[1].toLowerCase();
  return ANTIGRAVITY_SLASH_SET.has(name) ? name : null;
}

const AGENT_CONTEXT_WINDOWS: Record<string, number> = {
  claude: 200_000,
  "claude-desktop": 200_000,
  codex: 272_000,
  antigravity: 1_000_000,
  gemini: 1_000_000,
  hermes: 200_000,
  cursor: 200_000,
  opencode: 200_000,
  deepseek: 128_000,
};

function formatTokenCount(tokens: number): string {
  if (tokens >= 1_000_000) return `${(tokens / 1_000_000).toFixed(tokens % 1_000_000 === 0 ? 0 : 1)}M`;
  if (tokens >= 1_000) return `${(tokens / 1_000).toFixed(tokens >= 100_000 ? 0 : 1)}K`;
  return `${tokens}`;
}

function estimateContextUsage(
  threadTurns: Enquiry[],
  hasMemo: boolean,
  agentKey = "codex",
): { pct: number | null; usedTokens: number; maxTokens: number; detail: string } {
  const key = (agentKey || "codex").toLowerCase();
  const maxTokens = AGENT_CONTEXT_WINDOWS[key] ?? 200_000;
  if (!threadTurns.length && !hasMemo) {
    return { pct: null, usedTokens: 0, maxTokens, detail: `0 / ${formatTokenCount(maxTokens)} tokens (${key})` };
  }
  const chars = threadTurns.reduce((sum, turn) => {
    const attChars = (turn.attachments ?? []).reduce((aSum, att) => aSum + Math.min(att.size || 0, 8000), 0);
    return sum + (turn.question?.length || 0) + (turn.answer?.length || 0) + attChars;
  }, 0);
  const usedTokens = Math.round(chars / 4) + (hasMemo ? 600 : 0) + 1200;
  const pct = Math.max(1, Math.min(100, Math.round((usedTokens / maxTokens) * 100)));
  return {
    pct,
    usedTokens,
    maxTokens,
    detail: `${formatTokenCount(usedTokens)} / ${formatTokenCount(maxTokens)} tokens · ${pct}% (${key})`,
  };
}

function estimateContextPct(threadTurns: Enquiry[], hasMemo: boolean, agentKey = "codex"): number | null {
  return estimateContextUsage(threadTurns, hasMemo, agentKey).pct;
}

function QuestionCard({card,native,call,refresh,onAnswered}:{card:Question;native:boolean;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>;onAnswered?:()=>void}){
  const [answers,setAnswers]=useState<Record<string,string>>(()=>saved(`motchi-answer-${card.id}`,{}));
  const [error,setError]=useState("");const [sending,setSending]=useState(false);
  const [uncertain,setUncertain]=useState(()=>saved(`motchi-answer-uncertain-${card.id}`,false));
  const fields=card.questions??[{answerKey:"answer",question:card.question}];
  const change=(key:string,value:string)=>{const next={...answers,[key]:value};setAnswers(next);localStorage.setItem(`motchi-answer-${card.id}`,JSON.stringify(next));};
  const submit=async()=>{
    setSending(true);setError("");
    localStorage.setItem(`motchi-answer-uncertain-${card.id}`,"true");setUncertain(true);
    try{
      const nativeAnswers = Object.fromEntries(fields.map(field => {
        const raw = (answers[field.answerKey] || "").trim();
        const matched = field.options?.find(o => o.label === raw);
        return [field.answerKey, matched ? { selected: [matched.label] } : { selected: [], custom: raw }];
      }));
      const result=await call(native?"answer":"reply",native?{expected:card,answers:nativeAnswers}:{id:card.id,text:answers.answer}) as {accepted?:boolean;delivery?:string;error?:string};
      if(result.accepted===false){
        if(result.delivery==="not_submitted"){localStorage.removeItem(`motchi-answer-uncertain-${card.id}`);setUncertain(false);}
        setError(result.error||"Your answer was not confirmed.");await refresh();return;
      }
      localStorage.removeItem(`motchi-answer-${card.id}`);localStorage.removeItem(`motchi-answer-uncertain-${card.id}`);setUncertain(false);onAnswered?.();await refresh();
    }catch(e){localStorage.removeItem(`motchi-answer-uncertain-${card.id}`);setUncertain(false);setError(String(e))}finally{setSending(false)}
  };
  return <Card><div className="motchi-question"><strong>{card.source||"Connected agent"} asks {card.title&&`· ${card.title}`}</strong>{fields.map(q=><label key={q.answerKey}>{q.question||q.header||"Your answer"}<textarea value={answers[q.answerKey]||""} onChange={e=>change(q.answerKey,e.target.value)}/>{q.options?.map(o=><button type="button" className={`motchi-choice${answers[q.answerKey]===o.label?" is-selected":""}`} aria-pressed={answers[q.answerKey]===o.label} key={o.label} onClick={()=>change(q.answerKey,o.label)} title={o.description}>{o.label}</button>)}</label>)}{native&&!card.answersQuestion?<Footnote>This request has no reply connection. Your draft is saved; its original agent must reconnect.</Footnote>:<SmallButton disabled={sending||uncertain||fields.some(q=>!answers[q.answerKey]?.trim())} onClick={()=>void submit()}>{sending?"Sending…":uncertain?"Delivery unconfirmed":"Reply through Motchi"}</SmallButton>}{error&&<p role="alert">{error}</p>}{uncertain&&!sending&&<Footnote>Your answer is retained. Refresh the original request before any new send.</Footnote>}</div></Card>
}

function QueueCard({row,wake,call,refresh,onSend}:{row:Draft;wake?:WakeState;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>;onSend?:(origin:HTMLElement|null,targetLabel:string)=>void}){
  const [text,setText]=useState(row.text),[busy,setBusy]=useState(false),[issue,setIssue]=useState("");
  const cardRef=useRef<HTMLDivElement>(null);
  const action=async(name:string)=>{
    setBusy(true);setIssue("");
    if(name==="send")onSend?.(cardRef.current,row.target.label);
    try{await call(name,{id:row.id,revision:row.revision,text});await refresh()}catch(e){setIssue(String(e));await refresh()}finally{setBusy(false)}
  };
  const wakeInfo = wake || (row.receipt.wake as {status?:string;reason?:string;recommended_action?:string}|undefined);
  const wakeStatus = wakeInfo?.status;
  const wakeCleared = wakeStatus === "result" || wakeStatus === "agent_acknowledged";
  return <Card><div ref={cardRef} className="motchi-queue-card"><div className="motchi-line"><Plane flying={busy||row.status==="dispatching"}/><strong>{row.target.label}</strong><span role="status">{busy?"Sending…":row.status==="dispatching"?"Delivery unconfirmed":row.status}</span>{wakeStatus&&<span className={`wb-wake-pill is-${wakeStatus}`}>{wakeLabel(wakeStatus)}</span>}</div>{row.status==="draft"?<textarea aria-label="Edit queued instruction" value={text} onChange={e=>setText(e.target.value)}/>:<p className="motchi-body">{row.text}</p>}<div className="motchi-actions">{row.status==="draft"?<><SmallButton disabled={busy||text===row.text||!text.trim()} onClick={()=>void action("edit")}>Save edit</SmallButton><SmallButton disabled={busy||text!==row.text} onClick={()=>void action("send")}><Plane/> Send paper plane</SmallButton><SmallButton disabled={busy} onClick={()=>void action("cancel")}>Discard</SmallButton></>:row.status!=="cancelled"&&(row.target.kind==="mailbox"||typeof row.receipt.id==="string")?<SmallButton disabled={busy} onClick={()=>void action("refresh_receipt")}>Check reply</SmallButton>:null}</div>{typeof row.receipt.reason==="string"&&<Footnote>{row.receipt.reason}</Footnote>}{wakeInfo?.reason&&!wakeCleared&&<p className="wb-wake-note">{wakeInfo.reason}</p>}{((wake as WakeState|undefined)?.recommendedAction||(wakeInfo as {recommended_action?:string}|undefined)?.recommended_action)&&wakeStatus==="failure"&&<Footnote>{(wake as WakeState|undefined)?.recommendedAction||(wakeInfo as {recommended_action?:string}).recommended_action}</Footnote>}{typeof row.receipt.answer==="string"&&<p className="motchi-body">{row.receipt.answer}</p>}{issue&&<p role="alert">{issue}</p>}</div></Card>
}

function ProposalCard({row,call,refresh}:{row:Proposal;call:(a:string,b:unknown)=>Promise<unknown>;refresh:()=>Promise<void>}){
  const [text,setText]=useState(row.body),[busy,setBusy]=useState(false),[issue,setIssue]=useState("");
  const act=async(action:string)=>{setBusy(true);try{await call(action,{id:row.id,project:row.project,digest:row.digest,text});await refresh()}catch(e){setIssue(String(e))}finally{setBusy(false)}};
  return <Card><div className="motchi-queue-card"><div className="motchi-line"><Plane flying={busy}/><strong>{row.agent} · {row.conversation}</strong><span>{row.status}</span></div>{row.status==="draft"?<><textarea aria-label="Edit agent proposal" value={text} onChange={e=>setText(e.target.value)}/><div className="motchi-actions"><SmallButton disabled={busy||!text.trim()} onClick={()=>void act("confirm_work")}><Plane/> Queue instruction</SmallButton><SmallButton disabled={busy} onClick={()=>void act("discard_work")}>Discard</SmallButton></div></>:<p className="motchi-body">{row.body}</p>}{issue&&<p role="alert">{issue}</p>}</div></Card>;
}

export function Workbench({request, compactBubble = false}:{request:Request; compactBubble?:boolean}){
  const [data,setData]=useState<State>(empty),[issue,setIssue]=useState("");
  const [snapshotIssue,setSnapshotIssue]=useState("");
  const [draftsByChat,setDraftsByChat]=useState<Record<string,string[]>>(()=>saved("motchi-chat-paper-planes",{}));
  const [localChats,setLocalChats]=useState<LocalChatMeta[]>(()=>saved("motchi-folder-chats",[]));
  const [tab,setTab]=useState("Enquiries"),[text,setText]=useState(()=>saved("motchi-workbench-composer",""));
  const [target,setTarget]=useState(""),[busy,setBusy]=useState(false);
  const windowThread = useRef(
    typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("thread") || "" : ""
  ).current;
  const resolvedWindowProject = useRef(false);
  const [thread,setThread]=useState(()=>windowThread||saved("motchi-enquiry-thread",GENERAL_THREAD_ID));
  const [projectId,setProjectId]=useState(()=>thread===GENERAL_THREAD_ID?"":saved(`motchi-chat-project:${thread}`,""));
  const [selectedAgent,setSelectedAgent]=useState<string>(()=>compactBubble ? "motchi" : saved(selectedAgentKey(thread),"motchi"));
  const [boundDestinations,setBoundDestinations]=useState<Record<string,BoundDestination>>(()=>saved(AGENT_BINDINGS_KEY,{}));
  const [sidebarCollapsed,setSidebarCollapsed]=useState(()=>saved("motchi-chat-sidebar-collapsed",false));
  const [rightRailCollapsed,setRightRailCollapsed]=useState(()=>saved("motchi-chat-right-rail-collapsed",false));
  const [rightRailMode,setRightRailMode]=useState<"agents"|"map">(()=>saved("motchi-chat-right-rail-mode","map"));
  const [railWide,setRailWide]=useState(()=>saved("motchi-chat-rail-wide",false));
  const [orchSnapshot,setOrchSnapshot]=useState<OrchMapSnapshot|null>(null);
  const shellRef=useRef<HTMLDivElement>(null);
  const flightLayerRef=useRef<HTMLDivElement>(null);
  const topIslandRef=useRef<HTMLDivElement>(null);
  const [voiceAvailable,setVoiceAvailable]=useState(false);
  const [overlay,setOverlay]=useState<"Attach"|"Task"|null>(null);
  const [checklistProject,setChecklistProject]=useState<string>();
  const [askingByThread,setAskingByThread]=useState<Record<string,boolean>>({});
  const [hermesActionBusy,setHermesActionBusy]=useState(false);
  const [folder,setFolder]=useState("");
  const composerRevision=useRef(0),enquiryRevisionByThread=useRef<Record<string,number>>({});
  const activeRunsByThread=useRef<Record<string,EnquiryRun>>({});
  const enquiryListener=useRef<Promise<() => void>|null>(null);
  const [liveByThread,setLiveByThread]=useState<Record<string,EnquiryRun>>({});
  const [stopping,setStopping]=useState("");
  const clearDialog=useRef<HTMLDialogElement>(null);
  const renameDialog=useRef<HTMLDialogElement>(null);
  const fileInputRef=useRef<HTMLInputElement>(null);
  const composerInputRef=useRef<HTMLTextAreaElement>(null);
  const slashListboxRef=useRef<HTMLDivElement>(null);
  const slashPendingByThread=useRef<Record<string,boolean>>({});
  const slashDraftRevisionByThread=useRef<Record<string,number>>({});
  const dragDepth=useRef(0);
  const [dragActive,setDragActive]=useState(false);
  const [attachmentError,setAttachmentError]=useState("");
  const [draftAttachmentsByThread,setDraftAttachmentsByThread]=useState<Record<string,DraftAttachment[]>>({});
  const [clearing,setClearing]=useState(false),[clearError,setClearError]=useState("");
  const [slashMenuOpen,setSlashMenuOpen]=useState(false);
  const [slashIndex,setSlashIndex]=useState(0);
  const [slashBusyByThread,_setSlashBusyByThread]=useState<Record<string,boolean>>({});
  const [slashFeedbackByThread,setSlashFeedbackByThread]=useState<Record<string,SlashFeedback>>({});
  const [btwCardByThread,setBtwCardByThread]=useState<Record<string,{question:string;answer:string;status:string}>>({});
  const [slashApplyStatus,setSlashApplyStatus]=useState<Record<string,{state:"pending"|"done"|"error";label:string}>>({});
  const [slashSelectionByThread,setSlashSelectionByThread]=useState<Record<string, Pick<SlashTarget, "id" | "project">>>({});
  const [uncertainSlashByThread,setUncertainSlashByThread]=useState<Record<string,string>>({});
  const [deleteTarget,setDeleteTarget]=useState<{id:string;title:string;projectId?:string}|null>(null);
  const [renameTarget,setRenameTarget]=useState<{id:string;title:string}|null>(null);
  const [renameDraft,setRenameDraft]=useState(""),[renameError,setRenameError]=useState("");
  const [renaming,setRenaming]=useState(false);
  const [compactingThread,setCompactingThread]=useState("");
  const [compactStatusByThread,setCompactStatusByThread]=useState<Record<string,{status:string;text:string}>>({});

  useEffect(()=>{
    if(!isTauri())return;
    let active=true;
    const subscription=listenCurrentWindow<EnquiryEvent>("motchi:enquiry",({payload})=>{
      const run=activeRunsByThread.current[payload.thread];
      if(!active||!run||payload.requestId!==run.request||payload.thread!==run.thread||
         payload.sequence<=run.sequence)return;
      if(payload.event==="start"){
        if(run.row||payload.row?.id!==payload.generationId||payload.row.thread!==run.thread)return;
        run.row=payload.row;
      }else{
        if(!run.row||run.row.id!==payload.generationId||
           !["thinking","stopping"].includes(run.row.status))return;
        if(payload.event==="delta"&&run.row.status==="thinking"&&typeof payload.text==="string"){
          run.row={...run.row,answer:run.row.answer+payload.text};
        }else if(payload.event==="status"&&payload.phase){
          run.statusText=enquiryPhases[payload.phase];
        }else if(payload.row?.id===run.row.id&&payload.row.thread===run.thread){
          run.row=payload.row;
        }
      }
      run.sequence=payload.sequence;
      setLiveByThread(prev=>({...prev,[run.thread]:{...run}}));
    });
    enquiryListener.current=subscription;
    void subscription.catch(()=>{});
    return()=>{active=false;enquiryListener.current=null;void subscription.then(unlisten=>unlisten(),()=>{});};
  },[]);

  const seenQuestions=useRef(new Set<string>());
  const mailboxBtnRef=useRef<HTMLButtonElement>(null);
  const questionDropdownRef=useRef<HTMLDivElement>(null);
  const questionPulloutRef=useRef<HTMLDivElement>(null);
  const [dropdownQuestionId,setDropdownQuestionId]=useState<string|null>(null);
  const [pinnedQuestionIds,setPinnedQuestionIds]=useState<string[]>([]);
  const [pulloutQuestion,setPulloutQuestion]=useState<{id:string;top:number;left:number}|null>(null);
  const [flyingOrbs,setFlyingOrbs]=useState<{id:string;color:string;fromX:number;fromY:number;toX:number;toY:number}[]>([]);
  const dropdownInteractingRef=useRef(false);

  const resolveQuestionSlot = (card: Question): string => {
    if (card.project && data.projects.some(p => p.id === card.project)) return card.project;
    if (card.cwd) {
      const normCwd = card.cwd.replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
      const matched = data.projects.find(p => {
        const normP = (p.path || "").replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
        return normP && (normCwd === normP || normCwd.startsWith(`${normP}/`));
      });
      if (matched) return matched.id;
    }
    return "general";
  };

  const pinQuestionWithOrb = (card: Question) => {
    const slotId = resolveQuestionSlot(card);
    const agentKey = (card.source || "motchi").toLowerCase();
    const color = railAgentColors[agentKey] || "#a78bfa";
    const originRect = mailboxBtnRef.current?.getBoundingClientRect();
    const targetEl = document.querySelector(`[data-question-slot="${slotId}"]`) || document.querySelector('[data-question-slot="general"]');
    const targetRect = targetEl?.getBoundingClientRect();
    if (originRect && targetRect) {
      const orbId = `${card.id}-${Date.now()}`;
      setFlyingOrbs(prev => [...prev, {
        id: orbId,
        color,
        fromX: originRect.left + originRect.width / 2,
        fromY: originRect.top + originRect.height / 2,
        toX: targetRect.left + Math.min(28, targetRect.width / 2),
        toY: targetRect.top + targetRect.height / 2,
      }]);
      window.setTimeout(() => {
        setFlyingOrbs(prev => prev.filter(o => o.id !== orbId));
      }, 680);
    }
    setDropdownQuestionId(cur => (cur === card.id ? null : cur));
    setPinnedQuestionIds(prev => (prev.includes(card.id) ? prev : [...prev, card.id]));
  };

  useEffect(() => {
    const allCards = [...data.nativeQuestions, ...data.questions];
    const activeIds = new Set(allCards.map(q => q.id));
    setPinnedQuestionIds(prev => prev.filter(id => activeIds.has(id)));
    setDropdownQuestionId(cur => (cur && activeIds.has(cur) ? cur : null));
    setPulloutQuestion(cur => (cur && activeIds.has(cur.id) ? cur : null));
    if (!compactBubble) {
      const fresh = allCards.find(q => !seenQuestions.current.has(q.id));
      if (fresh) {
        dropdownInteractingRef.current = false;
        setDropdownQuestionId(fresh.id);
      }
    }
    allCards.forEach(q => seenQuestions.current.add(q.id));
  }, [compactBubble, data.nativeQuestions, data.questions]);

  useEffect(() => {
    if (!dropdownQuestionId) return;
    const card = [...data.nativeQuestions, ...data.questions].find(q => q.id === dropdownQuestionId);
    if (!card) return;
    const timer = window.setTimeout(() => {
      if (!dropdownInteractingRef.current) pinQuestionWithOrb(card);
    }, 14000);
    const onPointerDown = (e: MouseEvent) => {
      const targetNode = e.target as Node;
      if (questionDropdownRef.current?.contains(targetNode) || mailboxBtnRef.current?.contains(targetNode)) return;
      pinQuestionWithOrb(card);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") pinQuestionWithOrb(card);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [dropdownQuestionId, data.nativeQuestions, data.questions, data.projects]);

  useEffect(() => {
    if (!pulloutQuestion) return;
    const onPointerDown = (e: MouseEvent) => {
      const targetNode = e.target as Node;
      if (questionPulloutRef.current?.contains(targetNode)) return;
      if ((targetNode as HTMLElement)?.closest?.(".nav-pinned-question")) return;
      setPulloutQuestion(null);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPulloutQuestion(null);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [pulloutQuestion]);
  const requestRef=useRef(request);requestRef.current=request;
  const openPage=useOpenSettingsPage();

  useEffect(() => {
    if (!isTauri() || !/Mac/.test(navigator.platform)) return;
    let mounted = true;
    void requestRef.current("motchi.status", {}).then(status => {
      if (mounted) setVoiceAvailable((status as { installed?: boolean }).installed === true);
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);

  const call=(action:string,args:unknown)=>requestRef.current("motchi.workbench",{action,arguments:args});
  const hasActiveWaitRef = useRef(false);
  const pollIntervalMs = useRef(10000);
  function acceptSnapshot(snapshot: unknown) {
    const next={...empty,...snapshot as Partial<State>};
    setData(previous=>Object.entries(previous.chatViews ?? {}).some(([id,view])=>
      next.chatViews?.[id] !== undefined && (view.historyVersion ?? 0)>(next.chatViews[id].historyVersion ?? 0))?previous:next);
  }
  const refresh=async()=>{try{acceptSnapshot(await call("snapshot",{}));setSnapshotIssue("")}catch(e){setSnapshotIssue(String(e))}};

  useEffect(() => {
    let mounted = true, pending = false;
    let timer: number | undefined;
    const schedulePoll = () => {
      window.clearInterval(timer);
      if (!mounted || document.hidden) return;
      const desired = hasActiveWaitRef.current ? 2000 : 10000;
      pollIntervalMs.current = desired;
      timer = window.setInterval(() => void poll(), desired);
    };
    const poll = async () => {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const state = await call("snapshot", {});
        if (mounted) {
          acceptSnapshot(state);
          setSnapshotIssue("");
        }
      } catch (error) {
        if (mounted) setSnapshotIssue(String(error));
      } finally {
        pending = false;
        const desired = hasActiveWaitRef.current ? 2000 : 10000;
        if (mounted && desired !== pollIntervalMs.current) schedulePoll();
      }
    };
    const syncVisibility = () => {
      window.clearInterval(timer);
      if (document.hidden) return;
      void poll();
      schedulePoll();
    };
    const onWaitSignal = () => schedulePoll();
    document.addEventListener("visibilitychange", syncVisibility);
    window.addEventListener("motchi:wait-poll-sync", onWaitSignal);
    syncVisibility();
    let refreshUnsub: Promise<() => void> | null = null;
    let pushTimer: number | undefined;
    if (isTauri()) {
      refreshUnsub = listen("motchi:refresh", () => {
        if (!mounted || document.hidden) return;
        window.clearTimeout(pushTimer);
        pushTimer = window.setTimeout(() => void poll(), 200);
      });
      void refreshUnsub.catch(() => {});
    }
    return () => {
      mounted = false;
      window.clearInterval(timer);
      window.clearTimeout(pushTimer);
      document.removeEventListener("visibilitychange", syncVisibility);
      window.removeEventListener("motchi:wait-poll-sync", onWaitSignal);
      if (refreshUnsub) void refreshUnsub.then(unlisten => unlisten(), () => {});
    };
  }, []);

  const mailboxIds = new Set(data.mailboxes.map(m => m.id));
  const targets:Target[]=[...(data.targets?.sessions||[]).filter(s=>s.reachable!==false).map(s=>({kind:"native" as const,id:s.id,label:`${s.client||s.source} · ${s.title||s.id}`})),...data.mailboxes.filter(m=>m.agent!=="motchi").map(m=>({kind:"mailbox" as const,id:m.id,project:m.project,label:`${m.agent} · ${m.conversation}`})),...(data.wakeSessions||[]).filter(w=>w.agent!=="motchi"&&!mailboxIds.has(w.mailbox_id)).map(w=>({kind:"mailbox" as const,id:w.mailbox_id,project:w.project,label:`${w.agent} · ${w.conversation}`}))];
  const wakeByPlane = new Map((data.wakes || []).map(w => [w.planeId, w]));
  const wakeByOp = new Map((data.wakes || []).map(w => [w.operation, w]));
  const add=async()=>{const destination=targets.find(t=>t.id===target);if(!destination)return;setBusy(true);const revision=composerRevision.current;try{await call("draft",{id:uid(),target:destination,text});if(composerRevision.current===revision){setText("");localStorage.removeItem("motchi-workbench-composer");}await refresh();setTab("Paper planes")}catch(e){setIssue(String(e))}finally{setBusy(false)}};

  const project = data.projects.find(p => p.id === projectId);
  const scopeKey = project ? `project:${project.id}` : (thread === GENERAL_THREAD_ID ? "general" : `chat:${thread}`);
  const generalTasksProject = data.projects.find(p => p.name.toLowerCase() === "general tasks");
  const eligibleDestinationsFor = (agentKey: string): BoundDestination[] => {
    const key = agentKey.toLowerCase();
    if (!key || key === "motchi") return [];
    const seen = new Set<string>();
    const boxes: BoundDestination[] = [];
    const addBox = (id: string, proj: string, conv: string) => {
      if (project) {
        if (proj !== project.id) return;
      } else {
        if (!generalTasksProject || proj !== generalTasksProject.id) return;
      }
      if (seen.has(`mailbox:${id}`)) return;
      seen.add(`mailbox:${id}`);
      const pName = data.projects.find(p => p.id === proj)?.name;
      boxes.push({ kind: "mailbox", id, agent: key, project: proj, projectName: pName, conversation: conv, label: `${agentDisplayName(key)} · ${conv}` });
    };
    for (const m of data.mailboxes) {
      if (m.agent.toLowerCase() === key) addBox(m.id, m.project, m.conversation);
    }
    for (const w of data.wakeSessions || []) {
      if (w.agent.toLowerCase() === key) addBox(w.mailbox_id, w.project, w.conversation);
    }
    const scopedBoxes = boxes;
    const nativeList: BoundDestination[] = [];
    const boxConvs = new Set(scopedBoxes.map(b => b.conversation));
    const otherProjectPaths = project
      ? []
      : data.projects
        .filter(p => p.id !== generalTasksProject?.id && Boolean(p.path))
        .map(p => (p.path || "").replace(/\/+$/, "").toLowerCase());
    for (const s of data.targets?.sessions || []) {
      const client = (s.client || s.source || "").toLowerCase();
      if (client !== key || s.reachable === false || ["offline", "disconnected", "retired"].includes((s.state || "").toLowerCase())) continue;
      const sessionFolder = (s.project || s.cwd || "").trim().replace(/\/+$/, "").toLowerCase();
      if (project) {
        const projPath = (project.path || "").replace(/\/+$/, "").toLowerCase();
        if (!sessionFolder || !projPath || sessionFolder !== projPath) continue;
      } else if (sessionFolder) {
        if (otherProjectPaths.some(other => sessionFolder === other || sessionFolder.startsWith(`${other}/`))) continue;
      }
      if (boxConvs.has(s.id) || seen.has(`native:${s.id}`)) continue;
      seen.add(`native:${s.id}`);
      nativeList.push({ kind: "native", id: s.id, agent: key, project: project?.id, conversation: s.id, label: `${agentDisplayName(key)} · ${s.title || s.id}` });
    }
    return [...scopedBoxes, ...nativeList];
  };
  const activeAgentKey = (selectedAgent || "motchi").toLowerCase();
  const eligibleDestinations = activeAgentKey === "motchi" ? [] : eligibleDestinationsFor(activeAgentKey);
  const bindingStorageKey = `${scopeKey}:${activeAgentKey}`;
  const savedBinding = activeAgentKey === "motchi" ? undefined : boundDestinations[bindingStorageKey];
  const liveBinding = savedBinding
    ? eligibleDestinations.find(d => d.kind === savedBinding.kind && d.id === savedBinding.id)
    : undefined;
  const effectiveDestination = liveBinding ?? (savedBinding ? undefined : (eligibleDestinations.length === 1 ? eligibleDestinations[0] : undefined));
  // Key agent threads by explicit saved binding when chosen, or stable per-(scope, agent) thread until bound,
  // preventing history/draft jumps if a second session opens while unbound.
  const threadBinding = liveBinding ?? savedBinding;
  const activeThread = activeAgentKey === "motchi"
    ? thread
    : buildAgentThreadKey(scopeKey, activeAgentKey, threadBinding);

  const [questionByThread,setQuestionByThread]=useState<Record<string,string>>(()=>({
    [activeThread]: saved(enquiryDraftKey(activeThread),saved("motchi-enquiry-draft","")),
  }));
  const question = activeThread in questionByThread
    ? questionByThread[activeThread]
    : saved(enquiryDraftKey(activeThread),"");
  const setQuestionFor = (targetThread: string, value: string) => {
    setQuestionByThread(prev => ({ ...prev, [targetThread]: value }));
  };
  const [skillsByThread,setSkillsByThread]=useState<Record<string,string[]>>(()=>({
    [activeThread]: validSkillNames(saved(`motchi-draft-skills:${activeThread}`,[])),
  }));
  const selectedSkills = activeThread in skillsByThread
    ? skillsByThread[activeThread]
    : validSkillNames(saved(`motchi-draft-skills:${activeThread}`,[]));

  const asking = Boolean(askingByThread[activeThread]);
  const slashBusy = Boolean(slashBusyByThread[activeThread]);
  const slashFeedback = slashFeedbackByThread[activeThread];
  const slashAttemptKey = `motchi-slash-attempt:${activeThread}`;
  const uncertainSlash = uncertainSlashByThread[activeThread] ?? saved(slashAttemptKey, "");
  const uncertainSlashLocked = Boolean(question.trim() && uncertainSlash === question.trim());
  const draftSlashCommand = parseRecognizedSlashCommand(question);
  const slashTargets = draftSlashCommand
    ? slashCandidates(data.targets?.sessions ?? [], projectId ? (project ? [project] : []) : data.projects, !projectId)
    : [];
  const slashSelection = slashSelectionByThread[activeThread];
  const preferredSlashProject = project?.id ?? generalTasksProject?.id;
  const preferredSlashTargets = slashTargets.filter(target => target.project === preferredSlashProject);
  const slashDestination = slashSelection
    ? slashTargets.find(target => target.id === slashSelection.id && target.project === slashSelection.project)
    : (preferredSlashTargets.length === 1 ? preferredSlashTargets[0] : undefined);
  const currentAttachments=draftAttachmentsByThread[activeThread] ?? [];
  const slashQuery = leadingSlashQuery(question);
  const filteredSlashActions = slashMenuOpen && slashQuery !== null
    ? ANTIGRAVITY_SLASH_ACTIONS.filter(action => action.name.startsWith(slashQuery))
    : [];
  const slashMenuVisible = tab === "Enquiries" && filteredSlashActions.length > 0;
  const safeSlashIndex = slashMenuVisible ? Math.min(slashIndex, filteredSlashActions.length - 1) : 0;
  const activeSlashAction = slashMenuVisible ? filteredSlashActions[safeSlashIndex] : undefined;

  useEffect(() => {
    setSlashMenuOpen(false);
    setSlashIndex(0);
  }, [activeThread, tab]);

  useEffect(() => {
    if (!slashMenuVisible) return;
    const opt = slashListboxRef.current?.querySelector<HTMLElement>('[aria-selected="true"]');
    opt?.scrollIntoView?.({ block: "nearest" });
  }, [slashMenuVisible, safeSlashIndex]);

  const navEpochRef = useRef(0);
  function bindDestination(agentKey: string, destination?: BoundDestination) {
    navEpochRef.current++;
    const key = `${scopeKey}:${agentKey.toLowerCase()}`;
    setSlashFeedbackByThread(prev => {
      if (!(activeThread in prev)) return prev;
      const next = { ...prev };
      delete next[activeThread];
      return next;
    });
    setBoundDestinations(prev => {
      const next = { ...prev };
      if (destination) next[key] = destination;
      else delete next[key];
      localStorage.setItem(AGENT_BINDINGS_KEY, JSON.stringify(next));
      return next;
    });
  }

  function setThreadAttachments(targetThread:string, updater:(prev:DraftAttachment[])=>DraftAttachment[]) {
    setDraftAttachmentsByThread(prev=>({
      ...prev,
      [targetThread]: updater(prev[targetThread] ?? []),
    }));
  }

  function removeAttachment(attId:string) {
    setAttachmentError("");
    setThreadAttachments(activeThread, list=>list.filter(item=>item.id!==attId));
  }

  async function addFileList(files:FileList | File[], targetThread:string = activeThread) {
    const incoming=Array.from(files);
    if(!incoming.length)return;
    const errors:string[]=[];
    const existing=draftAttachmentsByThread[targetThread] ?? [];
    let count=existing.length;
    let total=existing.reduce((sum,item)=>sum+item.size,0);
    const additions:DraftAttachment[]=[];
    for(const file of incoming){
      if(count>=MAX_WB_ATTACHMENTS){
        errors.push(`Attach up to ${MAX_WB_ATTACHMENTS} files per message.`);
        break;
      }
      const ext=fileExt(file.name);
      const isImage=WB_IMAGE_EXTS.has(ext) || (file.type.startsWith("image/") && file.type!=="image/svg+xml" && ["image/png","image/jpeg","image/webp","image/gif"].includes(file.type));
      const isDoc=WB_DOC_EXTS.has(ext) || file.type==="application/pdf" || file.type==="image/svg+xml" || file.type.startsWith("text/");
      if(!isImage && !isDoc){
        errors.push(`Unsupported format: ${file.name}`);
        continue;
      }
      if(file.size<=0){
        errors.push(`${file.name} is empty.`);
        continue;
      }
      if(file.size>MAX_WB_FILE_BYTES){
        errors.push(`${file.name} exceeds the 2 MB file limit.`);
        continue;
      }
      if(total+file.size>MAX_WB_TOTAL_BYTES){
        errors.push("Total attachments exceed the 4 MB limit.");
        break;
      }
      const buffer=await file.arrayBuffer();
      const b64=bufferToBase64(buffer);
      const mime=file.type || (isImage ? `image/${ext.slice(1)==="jpg"?"jpeg":ext.slice(1)}` : ext===".pdf"?"application/pdf":"text/plain");
      const previewDataUrl=isImage && b64.length<=24_000 ? `data:${mime};base64,${b64}` : undefined;
      additions.push({
        id:uid(),
        name:file.name,
        mime,
        kind:isImage?"image":"document",
        size:file.size,
        data:b64,
        previewDataUrl,
      });
      count++;
      total+=file.size;
    }
    if(additions.length){
      setThreadAttachments(targetThread, prev=>[...prev, ...additions].slice(0,MAX_WB_ATTACHMENTS));
    }
    setAttachmentError(errors.join(" "));
  }

  function addBridgeAttachments(items:{name:string;mime:string;size:number;data:string}[], errors:string[] = [], targetThread:string = activeThread) {
    const existing=draftAttachmentsByThread[targetThread] ?? [];
    let count=existing.length;
    let total=existing.reduce((sum,item)=>sum+item.size,0);
    const additions:DraftAttachment[]=[];
    const nextErrors=[...errors];
    for(const item of items){
      if(count>=MAX_WB_ATTACHMENTS){nextErrors.push(`Attach up to ${MAX_WB_ATTACHMENTS} files per message.`);break;}
      if(item.size<=0 || item.size>MAX_WB_FILE_BYTES){nextErrors.push(`${item.name} exceeds the 2 MB file limit.`);continue;}
      if(total+item.size>MAX_WB_TOTAL_BYTES){nextErrors.push("Total attachments exceed the 4 MB limit.");break;}
      const isImage=item.mime.startsWith("image/") && item.mime!=="image/svg+xml";
      const previewDataUrl=isImage && item.data.length<=24_000 ? `data:${item.mime};base64,${item.data}` : undefined;
      additions.push({id:uid(),name:item.name,mime:item.mime,kind:isImage?"image":"document",size:item.size,data:item.data,previewDataUrl});
      count++;
      total+=item.size;
    }
    if(additions.length){
      setThreadAttachments(targetThread, prev=>[...prev, ...additions].slice(0,MAX_WB_ATTACHMENTS));
    }
    setAttachmentError(nextErrors.join(" "));
  }

  const ask=async(retry?:Enquiry, extraParams?:{text?:string;confirmFolder?:{token:string;action:"confirm"|"cancel"};routeChoice?:{token:string;action?:string;agent?:string;qualifier?:string;projectId?:string;kind?:string;destinationId?:string;mailboxId?:string}})=>{
    const submitThread=activeThread;
    const submitAgent=activeAgentKey;
    const submitDest=effectiveDestination ?? (submitAgent==="claude" && data.agentRoutes?.claude?.routeKind==="claude_cli" ? undefined : savedBinding);
    const submitted=extraParams?.text||retry?.question||question;
    const isActionTurn=Boolean(extraParams?.confirmFolder || extraParams?.routeChoice);
    const submittedAttachments=(retry || isActionTurn) ? [] : (draftAttachmentsByThread[submitThread] ?? []);
    if(activeRunsByThread.current[submitThread]||(!submitted.trim()&&submittedAttachments.length===0))return;
    setIssue("");
    setAttachmentError("");
    setAskingByThread(prev=>({...prev,[submitThread]:true}));
    const run:EnquiryRun={request:uid(),thread:submitThread,sequence:0,replaces:retry?.id};
    activeRunsByThread.current[submitThread]=run;
    const revision = enquiryRevisionByThread.current[submitThread] ?? 0;
    const submitNavEpoch=navEpochRef.current;
    const apiAttachments=submittedAttachments.map(a=>({id:a.id,name:a.name,mime:a.mime,data:a.data,previewDataUrl:a.previewDataUrl}));
    if(!retry && !isActionTurn){setQuestionFor(submitThread,"");localStorage.removeItem(enquiryDraftKey(submitThread));localStorage.removeItem("motchi-enquiry-draft");}
    if(!windowThread)localStorage.setItem("motchi-enquiry-thread",JSON.stringify(thread));
    const projectThreadsMap:Record<string,string>={...(data.projectThreads||{})};
    for(const chat of navChats){if(chat.projectId && !projectThreadsMap[chat.projectId])projectThreadsMap[chat.projectId]=chat.id;}
    try{
      await enquiryListener.current;
      const windowLabel=currentWindowLabel();
      const row=await call("enquire",{
        id:run.request,
        thread:submitThread,
        text:submitted,
        project:project?.id,
        ...(submitAgent!=="motchi"?{targetAgent:submitAgent}:{}),
        ...(submitAgent!=="motchi"&&submitDest?{targetDestination:submitDest}:{}),
        ...(Object.keys(projectThreadsMap).length?{projectThreads:projectThreadsMap}:{}),
        ...(windowLabel?{windowLabel}:{}),
        ...(extraParams?.confirmFolder?{confirmFolder:extraParams.confirmFolder}:{}),
        ...(extraParams?.routeChoice?{routeChoice:extraParams.routeChoice}:{}),
        ...(apiAttachments.length?{attachments:apiAttachments}:{}),
        ...(selectedSkills.length?{skills:selectedSkills}:{}),
        ...(retry?{regenerate:retry.id}:{}),
      }) as Enquiry;
      run.row=row;
      setLiveByThread(prev=>({...prev,[submitThread]:{...run}}));
      if(!retry && !isActionTurn && submittedAttachments.length){
        setThreadAttachments(run.thread, prev=>prev.filter(item=>!submittedAttachments.some(sent=>sent.id===item.id)));
      }
      await refresh();
      if (!["thinking", "stopping"].includes(row.status)) {
        setLiveByThread(prev => {
          if (!(submitThread in prev)) return prev;
          const next = { ...prev };
          delete next[submitThread];
          return next;
        });
      }
      // Guard against late navigation: never hijack if the user already switched chats while waiting.
      if(navEpochRef.current===submitNavEpoch && row.projectTransition?.autoOpen && row.projectTransition.targetThread && row.projectTransition.projectId){
        openLinkedProject({
          projectId: row.projectTransition.projectId,
          projectName: row.projectTransition.projectName,
          projectPath: row.projectTransition.projectPath,
          threadId: row.projectTransition.targetThread,
          turnId: row.projectTransition.targetTurnId,
        }, row.projectTransition.targetAgent || "motchi");
      }
    }catch(e){
      setIssue(String(e));
      if(!run.row&&!retry&&!isActionTurn){
        const draftKey=enquiryDraftKey(run.thread);
        if(localStorage.getItem(draftKey)===null && submitted)localStorage.setItem(draftKey,JSON.stringify(submitted));
        if((enquiryRevisionByThread.current[run.thread] ?? 0)===revision)setQuestionFor(run.thread,submitted);
      }else if(run.row?.status==="thinking"||run.row?.status==="stopping"){
        run.row={...run.row,status:"interrupted"};
        setLiveByThread(prev=>({...prev,[run.thread]:{...run}}));
      }
    }finally{
      delete activeRunsByThread.current[submitThread];
      setAskingByThread(prev=>{const next={...prev};delete next[submitThread];return next;});
    }
  };

  const questions=[...data.nativeQuestions.map(card=>({card,native:true})),...data.questions.map(card=>({card,native:false}))];
  const live=liveByThread[activeThread]?.row?.thread===activeThread?liveByThread[activeThread]:null;
  const savedTurn=live?.row&&data.enquiries.find(e=>e.id===live.row?.id);
  const streamTurn=!savedTurn||["thinking","stopping"].includes(savedTurn.status)?live?.row:undefined;
  const turns=data.enquiries.filter(e=>e.thread===activeThread&&e.id!==live?.replaces&&e.id!==streamTurn?.id);
  if(streamTurn)turns.push(streamTurn);
  turns.sort((a,b)=>(a.created||0)-(b.created||0));
  if(turns.length>4)turns.splice(0,turns.length-4);
  const active=turns.find(e=>["thinking","stopping"].includes(e.status));
  const hasWaitingTurn = turns.some(e =>
    e.status === "thinking" ||
    Boolean(e.awaitingAnswer) ||
    (Boolean(e.chatHandoff) &&
      e.deliveryStatus !== "replied" &&
      !["result", "failure", "blocked", "timeout", "cancelled"].includes(e.chatHandoff?.wakeStatus || "") &&
      (!e.answer || e.answer.startsWith("Waiting for "))) ||
    (Boolean(e.nativeHandoff) && !["replied", "blocked", "uncertain"].includes(e.deliveryStatus || "")) ||
    (Boolean(e.chatWorkflow) && !["replied", "blocked"].includes(e.deliveryStatus || "")),
  );
  useEffect(() => {
    const prev = hasActiveWaitRef.current;
    hasActiveWaitRef.current = hasWaitingTurn;
    if (prev !== hasWaitingTurn) window.dispatchEvent(new Event("motchi:wait-poll-sync"));
  }, [hasWaitingTurn]);

  const stop=async()=>{
    if(!active||stopping===active.id||active.status==="stopping")return;
    setStopping(active.id);
    try{
      const row=await call("cancel_enquiry",{id:active.generationId||active.id,thread:active.thread}) as Enquiry;
      const run=activeRunsByThread.current[active.thread];
      if(run?.row?.id===row.id&&["thinking","stopping"].includes(run.row.status)){
        run.row=row;
        setLiveByThread(prev=>({...prev,[active.thread]:{...run}}));
      }
      await refresh();
    }catch(e){setIssue(String(e))}
    finally{setStopping("");}
  };

  const [archive,setArchive]=useState<Record<string,{version:number;rows:Enquiry[]}>>({});
  const historyVersion=data.chatViews?.[activeThread]?.historyVersion ?? 0;
  const transcript=useRef<HTMLDivElement>(null);
  const followTranscript=useRef(true);
  useEffect(() => {
    followTranscript.current=true;
    const area=transcript.current;
    if(area)area.scrollTop=tab==="Enquiries"?area.scrollHeight:0;
  },[activeThread,tab]);
  const lastTurn=turns.at(-1);
  useEffect(()=>{
    const area=transcript.current;
    if(area&&tab==="Enquiries"&&followTranscript.current)area.scrollTop=area.scrollHeight;
  },[tab,lastTurn?.id,lastTurn?.answer]);

  // Build chat directory (General Chat pinned separately; Project Folder chats scoped; Recent Chats non-project only)
  const turnsByThread = new Map<string, Enquiry[]>();
  for (const turn of data.enquiries) {
    const list = turnsByThread.get(turn.thread);
    if (list) list.push(turn);
    else turnsByThread.set(turn.thread, [turn]);
  }
  const projectByBackendThread = new Map<string, string>();
  for (const [pid, tid] of Object.entries(data.projectThreads || {})) {
    if (tid && tid !== GENERAL_THREAD_ID) projectByBackendThread.set(tid, pid);
  }
  const activeBrainContextKey = String(((data.routing as Record<string, unknown> | undefined)?.brainAgent) || ((data.routing as Record<string, unknown> | undefined)?.coordinator) || "codex").toLowerCase();
  const chatThreads = new Map<string, { id: string; title: string; projectId?: string; pinned?: boolean; unread?: boolean; archived?: boolean; first: number; last: number }>();
  for (const meta of localChats) {
    if (meta.id === GENERAL_THREAD_ID || meta.id.startsWith("agent:") || meta.id.startsWith("group:")) continue;
    chatThreads.set(meta.id, { id: meta.id, title: meta.title, projectId: meta.projectId || undefined, first: meta.created, last: meta.created });
  }
  for (const [viewThread, view] of Object.entries(data.chatViews ?? {})) {
    if (viewThread === GENERAL_THREAD_ID || viewThread.startsWith("agent:") || viewThread.startsWith("group:")) continue;
    const m = view.meta;
    const hasExplicitProj = typeof m?.projectId === "string";
    const hasTurns = (turnsByThread.get(viewThread)?.length ?? view.turns?.length ?? 0) > 0;
    const hasMeta = Boolean(m && (m.title || m.pinned || m.unread || m.archived || (hasExplicitProj && m.projectId)));
    if (!hasTurns && !hasMeta) continue;
    const existing = chatThreads.get(viewThread);
    const firstTurn = turnsByThread.get(viewThread)?.[0];
    const lastTurnStamp = turnsByThread.get(viewThread)?.at(-1)?.created ?? 0;
    const stamp = Math.max(m?.updated ?? 0, lastTurnStamp, existing?.last ?? 0);
    chatThreads.set(viewThread, {
      id: viewThread,
      title: m?.title || existing?.title || firstTurn?.question || "New Chat",
      projectId: hasExplicitProj ? (m.projectId || undefined) : (existing?.projectId || saved(`motchi-chat-project:${viewThread}`, "") || undefined),
      pinned: Boolean(m?.pinned),
      unread: Boolean(m?.unread),
      archived: Boolean(m?.archived),
      first: existing?.first ?? (firstTurn?.created ?? stamp),
      last: stamp,
    });
  }
  for (const turn of data.enquiries) {
    if (turn.thread === GENERAL_THREAD_ID || turn.thread.startsWith("agent:") || turn.thread.startsWith("group:")) continue;
    const stamp = turn.created ?? 0;
    const viewMeta = data.chatViews?.[turn.thread]?.meta;
    const hasExplicitProj = typeof viewMeta?.projectId === "string";
    const savedProj = hasExplicitProj ? (viewMeta?.projectId ?? "") : (saved(`motchi-chat-project:${turn.thread}`, "") || projectByBackendThread.get(turn.thread) || "");
    const existing = chatThreads.get(turn.thread);
    if (!existing) {
      chatThreads.set(turn.thread, { id: turn.thread, title: viewMeta?.title || turn.question, projectId: savedProj || undefined, first: stamp, last: stamp });
    } else {
      existing.last = Math.max(existing.last, stamp);
      if (!viewMeta?.title && (stamp < existing.first || existing.title === "New project chat")) {
        existing.title = turn.question;
        existing.first = Math.min(existing.first, stamp);
      }
      if (hasExplicitProj) existing.projectId = savedProj || undefined;
      else if (savedProj && !existing.projectId) existing.projectId = savedProj;
    }
  }
  const navChats: NavChat[] = [...chatThreads.values()]
    .sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)) || b.last - a.last)
    .map(item => ({
      id: item.id,
      title: item.title,
      projectId: item.projectId && data.projects.some(p => p.id === item.projectId) ? item.projectId : undefined,
      contextPct: estimateContextPct(
        turnsByThread.get(item.id) ?? [],
        Boolean(data.chatViews?.[item.id]?.memo),
        activeBrainContextKey,
      ),
      pinned: Boolean(item.pinned),
      unread: Boolean(item.unread),
      archived: Boolean(item.archived),
    }));
  const activeContextAgent = activeAgentKey === "motchi" ? activeBrainContextKey : activeAgentKey;
  const generalContextPct = estimateContextPct(turnsByThread.get(GENERAL_THREAD_ID) ?? [], Boolean(data.chatViews?.[GENERAL_THREAD_ID]?.memo), activeBrainContextKey);
  const activeContextUsage = activeThread === GENERAL_THREAD_ID
    ? estimateContextUsage(turnsByThread.get(GENERAL_THREAD_ID) ?? [], Boolean(data.chatViews?.[GENERAL_THREAD_ID]?.memo), activeContextAgent)
    : estimateContextUsage(turnsByThread.get(activeThread) ?? turns, Boolean(data.chatViews?.[activeThread]?.memo), activeContextAgent);
  const activeContextPct = activeContextUsage.pct;
  const claudeMode = String(((data.routing as Record<string, unknown> | undefined)?.claudeMode) || (data.agentRoutes?.claude?.routeKind === "claude_cli" ? "cli" : "desktop")).toLowerCase() === "desktop" ? "desktop" : "cli";
  const [claudeModeBusy, setClaudeModeBusy] = useState(false);
  async function toggleClaudeMode(nextMode: "cli" | "desktop") {
    if (claudeModeBusy || nextMode === claudeMode) return;
    setClaudeModeBusy(true);
    try {
      await call("configure_routing", { claudeMode: nextMode });
      await refresh();
    } catch (err) {
      setIssue(String(err));
    } finally {
      setClaudeModeBusy(false);
    }
  }

  const railProject = project ?? data.projects[0];
  const railTasks = (data.taskProgress ?? []).filter(task => !railProject || task.projectId === railProject.id);
  const assignments = [...new Map(railTasks.slice().reverse().map(task => [task.agent.toLowerCase(), task])).values()].reverse();
  const [inspectedTask, setInspectedTask] = useState<TaskProgress>();

  function selectChat(id: string, scopedProjectId?: string, nextAgent?: string) {
    navEpochRef.current++;
    if (question) localStorage.setItem(enquiryDraftKey(activeThread), JSON.stringify(question));
    localStorage.removeItem("motchi-enquiry-draft");
    if (id !== thread) {
      enquiryRevisionByThread.current[id] = (enquiryRevisionByThread.current[id] ?? 0) + 1;
      setThread(id);
      const nextProj = id === GENERAL_THREAD_ID
        ? ""
        : scopedProjectId !== undefined
          ? scopedProjectId
          : (saved(`motchi-chat-project:${id}`, "") || projectByBackendThread.get(id) || "");
      setProjectId(nextProj);
      if (id !== GENERAL_THREAD_ID && nextProj) {
        localStorage.setItem(`motchi-chat-project:${id}`, JSON.stringify(nextProj));
      }
      if (!windowThread) localStorage.setItem("motchi-enquiry-thread", JSON.stringify(id));
    } else if (scopedProjectId !== undefined && id !== GENERAL_THREAD_ID) {
      setProjectId(scopedProjectId);
      localStorage.setItem(`motchi-chat-project:${id}`, JSON.stringify(scopedProjectId));
    }
    const targetAgentVal = (nextAgent ?? saved(selectedAgentKey(id), "motchi")).toLowerCase();
    setSelectedAgent(targetAgentVal);
    localStorage.setItem(selectedAgentKey(id), JSON.stringify(targetAgentVal));
    if (id !== thread && data.chatViews?.[id]?.meta?.unread) {
      void call("chat_meta", { thread: id, unread: false }).then(refresh).catch(() => {});
    }
    setIssue("");
    setAttachmentError("");
    setTab("Enquiries");
  }

  const lastWakeClickRef = useRef<Record<string, number>>({});
  const agentDotStatus = (agentName: string): { color: string; state: "reachable" | "idle" | "unreachable" | "disconnected"; label: string } => {
    const key = agentName.toLowerCase();
    const route = data.agentRoutes?.[key];
    const dests = eligibleDestinationsFor(key);
    if (key === "hermes") {
      if (hermesActionBusy) {
        return { color: "#eab308", state: "idle", label: "Hermes · Waking…" };
      }
      if (dests.length > 0) {
        return { color: "#22c55e", state: "reachable", label: "Hermes · Reachable now" };
      }
      if (data.hermesGateway?.readyForPickup || route?.discovered || route?.reachable) {
        return { color: "#eab308", state: "idle", label: "Hermes · Idle (click to wake)" };
      }
      if (route?.blocker) {
        return { color: "#ef4444", state: "unreachable", label: `Hermes · Not reachable (${route.blocker})` };
      }
      return { color: "#6b7280", state: "disconnected", label: "Hermes · Disconnected" };
    }
    if (dests.length > 0 || (route?.reachable && (route?.authorized || route?.routeKind === "claude_cli"))) {
      return {
        color: "#22c55e",
        state: "reachable",
        label: route?.routeKind === "claude_cli" && dests.length === 0 ? `${agentDisplayName(key)} · Reachable via CLI` : `${agentName} · Reachable now`,
      };
    }
    if (route?.discovered || route?.reachable) {
      return { color: "#eab308", state: "idle", label: `${agentName} · Idle (click to wake)` };
    }
    if (route?.blocker) {
      return { color: "#ef4444", state: "unreachable", label: `${agentName} · Not reachable (${route.blocker})` };
    }
    return { color: "#6b7280", state: "disconnected", label: `${agentName} · Disconnected` };
  };

  function selectAgentConversation(agentName: string, { toggleToMotchi = false } = {}) {
    navEpochRef.current++;
    const raw = (agentName || "motchi").toLowerCase();
    const normalized = toggleToMotchi && tab === "Enquiries" && activeAgentKey === raw && raw !== "motchi" ? "motchi" : raw;
    if (question) localStorage.setItem(enquiryDraftKey(activeThread), JSON.stringify(question));
    localStorage.removeItem("motchi-enquiry-draft");
    setSelectedAgent(normalized);
    localStorage.setItem(selectedAgentKey(thread), JSON.stringify(normalized));
    setIssue("");
    setAttachmentError("");
    setTab("Enquiries");
    if (normalized !== "motchi") {
      const dot = agentDotStatus(normalized);
      const now = Date.now();
      if (normalized === "hermes") {
        const hermesDests = eligibleDestinationsFor("hermes");
        const savedHermes = boundDestinations[`${scopeKey}:hermes`];
        const savedLive = savedHermes ? hermesDests.some(d => d.kind === savedHermes.kind && d.id === savedHermes.id) : false;
        const needsWake = hermesDests.length === 0 || (Boolean(savedHermes) && !savedLive);
        if (needsWake && !hermesActionBusy && now - (lastWakeClickRef.current.hermes || 0) > 15_000) {
          lastWakeClickRef.current.hermes = now;
          const targetProject = project ?? generalTasksProject;
          const targetPath = (targetProject?.path || "").replace(/\/+$/, "").toLowerCase();
          const resumable = data.hermesGateway?.resumableSessions || [];
          const canReuseSaved = Boolean(
            savedHermes?.conversation &&
            (!targetProject?.id || !savedHermes.project || savedHermes.project === targetProject.id) &&
            (resumable.some(s => s.id === savedHermes.conversation) || (Boolean(targetProject?.id) && targetProject?.id !== generalTasksProject?.id))
          );
          const resumeId = canReuseSaved
            ? savedHermes?.conversation
            : (targetPath ? resumable.find(s => (s.cwd || "").replace(/\/+$/, "").toLowerCase() === targetPath)?.id : undefined);
          void bootstrapHermes({
            kind: "hermes_bootstrap",
            projectId: targetProject?.id,
            sessionId: resumeId || undefined,
          });
        }
      } else if (dot.state === "idle" && now - (lastWakeClickRef.current[normalized] || 0) > 15_000) {
        lastWakeClickRef.current[normalized] = now;
        void refresh();
      }
    }
    window.requestAnimationFrame(() => {
      const pill = topIslandRef.current?.querySelector<HTMLElement>(`[data-island-agent="${CSS.escape(normalized)}"]`);
      pill?.scrollIntoView({ block: "nearest", inline: "nearest" });
    });
  }

  function openLinkedProject(link: LinkedProject, targetAgent?: string) {
    // Navigation/link click alone NEVER submits a message; stale links fail truthfully without switching.
    const registered = data.projects.find(p => p.id === link.projectId);
    if (!registered) {
      setIssue(`Linked project “${link.projectName || link.projectId}” is no longer registered in Motchi Hub.`);
      return;
    }
    const targetId = link.threadId || data.projectThreads?.[link.projectId] || navChats.find(c => c.projectId === link.projectId)?.id;
    if (targetId) {
      if (!localChats.some(c => c.id === targetId)) {
        const meta: LocalChatMeta = { id: targetId, title: `${registered.name} chat`, projectId: link.projectId, created: Date.now() / 1000 };
        setLocalChats(prev => {
          if (prev.some(c => c.id === targetId)) return prev;
          const next = [meta, ...prev];
          localStorage.setItem("motchi-folder-chats", JSON.stringify(next));
          return next;
        });
      }
      localStorage.setItem(`motchi-chat-project:${targetId}`, JSON.stringify(link.projectId));
      selectChat(targetId, link.projectId, targetAgent || "motchi");
      return;
    }
    activateProject(link.projectId);
  }

  async function undoChecklist(action: UndoAction) {
    setIssue("");
    try {
      await call("undo_checklist_change", { project_id: action.projectId, revision: action.revision });
      await refresh();
    } catch (e) {
      setIssue(String(e));
    }
  }

  async function bootstrapHermes(action?: PendingAction) {
    if (hermesActionBusy) return;
    setHermesActionBusy(true);
    setIssue("");
    try {
      const res = await call("bootstrap_hermes_session", {
        id: `hermes-boot-${uid().slice(0, 16)}`,
        project: action?.projectId || project?.id || generalTasksProject?.id,
        sessionId: action?.sessionId || undefined,
      }) as {
        status?: string;
        verified?: boolean;
        reason?: string;
        recommendedAction?: string;
        mailbox?: { id: string; project: string; conversation: string } | null;
      };
      if (res?.status === "ok" && res?.verified && res?.mailbox?.id) {
        const pName = data.projects.find(p => p.id === res.mailbox?.project)?.name;
        bindDestination("hermes", {
          kind: "mailbox",
          id: res.mailbox.id,
          agent: "hermes",
          project: res.mailbox.project,
          projectName: pName,
          conversation: res.mailbox.conversation,
          label: `Hermes · ${res.mailbox.conversation}`,
        });
      } else if (res?.status && res.status !== "ok") {
        setIssue([res.reason, res.recommendedAction].filter(Boolean).join(" ") || "Hermes check-in did not complete.");
      }
      await refresh();
    } catch (e) {
      setIssue(String(e));
    } finally {
      setHermesActionBusy(false);
    }
  }

  function openRenameDialog(targetChat: NavChat) {
    setRenameError("");
    setRenameTarget({ id: targetChat.id, title: targetChat.title });
    setRenameDraft(targetChat.title);
    renameDialog.current?.showModal();
  }

  async function submitRename() {
    if (!renameTarget || renaming) return;
    const cleaned = renameDraft.trim();
    if (!cleaned) {
      setRenameError("Enter a chat name.");
      return;
    }
    setRenaming(true);
    setRenameError("");
    try {
      const updatedView = await call("chat_meta", { thread: renameTarget.id, title: cleaned }) as ChatView;
      setData(previous => ({ ...previous, chatViews: { ...previous.chatViews, [renameTarget.id]: updatedView } }));
      setLocalChats(prev => {
        const next = prev.map(item => (item.id === renameTarget.id ? { ...item, title: cleaned } : item));
        localStorage.setItem("motchi-folder-chats", JSON.stringify(next));
        return next;
      });
      renameDialog.current?.close();
      setRenameTarget(null);
      await refresh();
    } catch (error) {
      setRenameError(String(error));
    } finally {
      setRenaming(false);
    }
  }

  async function handleSidebarAction(action: SidebarChatAction) {
    const targetChat = action.chat;
    setIssue("");
    try {
      if (action.type === "delete") {
        openDeleteDialog({ id: targetChat.id, title: targetChat.title, projectId: targetChat.projectId });
        return;
      }
      if (action.type === "rename") {
        openRenameDialog(targetChat);
        return;
      }
      if (action.type === "toggle_pin") {
        const updatedView = await call("chat_meta", { thread: targetChat.id, pinned: !targetChat.pinned }) as ChatView;
        setData(previous => ({ ...previous, chatViews: { ...previous.chatViews, [targetChat.id]: updatedView } }));
        await refresh();
        return;
      }
      if (action.type === "toggle_unread") {
        const updatedView = await call("chat_meta", { thread: targetChat.id, unread: !targetChat.unread }) as ChatView;
        setData(previous => ({ ...previous, chatViews: { ...previous.chatViews, [targetChat.id]: updatedView } }));
        await refresh();
        return;
      }
      if (action.type === "move_project") {
        const nextProj = action.projectId || "";
        const updatedView = await call("chat_meta", { thread: targetChat.id, projectId: nextProj }) as ChatView;
        setData(previous => ({ ...previous, chatViews: { ...previous.chatViews, [targetChat.id]: updatedView } }));
        localStorage.setItem(`motchi-chat-project:${targetChat.id}`, JSON.stringify(nextProj));
        setLocalChats(prev => {
          const next = prev.map(item => (item.id === targetChat.id ? { ...item, projectId: nextProj || undefined } : item));
          localStorage.setItem("motchi-folder-chats", JSON.stringify(next));
          return next;
        });
        if (targetChat.id === thread) {
          setProjectId(nextProj);
        }
        await refresh();
        return;
      }
      if (action.type === "branch") {
        const branchedView = await call("chat_branch", {
          thread: targetChat.id,
          ...(targetChat.projectId ? { projectId: targetChat.projectId } : {}),
        }) as ChatView & { thread?: string };
        const newThread = branchedView.thread;
        if (!newThread) throw new Error("Branching did not return a conversation.");
        const proj = branchedView.meta?.projectId ?? targetChat.projectId ?? "";
        const meta: LocalChatMeta = {
          id: newThread,
          title: branchedView.meta?.title || `${targetChat.title} (branch)`,
          projectId: proj || undefined,
          created: Date.now() / 1000,
        };
        setLocalChats(prev => {
          const next = [meta, ...prev.filter(c => c.id !== newThread)];
          localStorage.setItem("motchi-folder-chats", JSON.stringify(next));
          return next;
        });
        if (proj) {
          localStorage.setItem(`motchi-chat-project:${newThread}`, JSON.stringify(proj));
        }
        selectChat(newThread, proj);
        await refresh();
        return;
      }
      if (action.type === "copy") {
        const threadTurns = turnsByThread.get(targetChat.id) ?? data.chatViews?.[targetChat.id]?.turns ?? [];
        const memo = data.chatViews?.[targetChat.id]?.memo;
        const lines: string[] = [`# ${targetChat.title}`];
        if (memo) lines.push(`Memo: ${memo}`);
        for (const t of threadTurns) {
          lines.push(`You: ${t.question}`);
          if (t.answer) lines.push(`Motchi: ${t.answer}`);
        }
        const transcriptText = lines.join("\n\n");
        if (!navigator.clipboard?.writeText) {
          throw new Error("Clipboard access is unavailable in this host.");
        }
        await navigator.clipboard.writeText(transcriptText);
        const copiedThread = activeThread;
        setCompactStatusByThread(prev => ({
          ...prev,
          [copiedThread]: { status: "compacted", text: `Copied “${targetChat.title}” to clipboard.` },
        }));
        window.setTimeout(() => {
          setCompactStatusByThread(prev => {
            if (prev[copiedThread]?.text !== `Copied “${targetChat.title}” to clipboard.`) return prev;
            const next = { ...prev };
            delete next[copiedThread];
            return next;
          });
        }, 2500);
        return;
      }
      if (action.type === "open_new_window") {
        addChatTab({ id: targetChat.id, title: targetChat.title, projectId: targetChat.projectId });
        return;
      }
      if (action.type === "toggle_archive") {
        const nextArchived = !targetChat.archived;
        if (nextArchived && !dontRemind.archive_chat) {
          setArchiveTarget(targetChat);
          setArchiveDontRemind(false);
          archiveDialog.current?.showModal();
          return;
        }
        await performArchiveChat(targetChat, nextArchived);
      }
    } catch (error) {
      setIssue(String(error));
    }
  }

  async function performArchiveChat(targetChat: NavChat, nextArchived: boolean) {
    const updatedView = await call("chat_meta", { thread: targetChat.id, archived: nextArchived }) as ChatView;
    setData(previous => ({ ...previous, chatViews: { ...previous.chatViews, [targetChat.id]: updatedView } }));
    if (nextArchived && targetChat.id === thread) {
      const sibling = navChats.find(c => !c.archived && c.id !== targetChat.id && (!targetChat.projectId || c.projectId === targetChat.projectId));
      selectChat(sibling?.id ?? GENERAL_THREAD_ID, sibling?.projectId ?? "");
    }
    await refresh();
  }

  function openDeleteDialog(targetChat: { id: string; title: string; projectId?: string }) {
    const key = targetChat.id === GENERAL_THREAD_ID || targetChat.id.startsWith("agent:") ? "clear_history" : "delete_chat";
    if (dontRemind[key]) {
      void clearChat(targetChat);
      return;
    }
    setClearError("");
    setClearDontRemind(false);
    setDeleteTarget(targetChat);
    clearDialog.current?.showModal();
  }

  async function clearChat(overrideTarget?: { id: string; title: string; projectId?: string }) {
    const targetChat = overrideTarget ?? deleteTarget ?? { id: activeThread, title: activeThread.startsWith("agent:") ? activeAgentLabel : chatThreads.get(thread)?.title || "New Chat", projectId };
    const id = targetChat.id;
    const targetBusy = Boolean(slashPendingByThread.current[id]) || compactingThread === id || data.enquiries.some(e => e.thread === id && ["thinking", "stopping"].includes(e.status))
      || Boolean(activeRunsByThread.current[id]);
    if (clearing || targetBusy) {
      if (targetBusy) setClearError("Wait for the current answer to finish or stop it before clearing history.");
      return;
    }
    setClearing(true);
    setClearError("");
    try {
      const view=await call("chat_clear",{thread:id}) as ChatView;
      setData(previous=>({...previous,chatViews:{...previous.chatViews,[id]:view},
        enquiries:previous.enquiries.filter(row=>row.thread!==id)}));
      setLiveByThread(prev => {
        if (!(id in prev)) return prev;
        const next = { ...prev };
        delete next[id];
        return next;
      });
      setOpenTabs(prev => prev.filter(tItem => tItem.id !== id));
      setArchive(previous=>({...previous,[id]:{version:view.historyVersion ?? 0,rows:[]}}));
      setCompactStatusByThread(previous=>{const next={...previous};delete next[id];return next;});
      if(id!==GENERAL_THREAD_ID && !id.startsWith("agent:")){
        setLocalChats(prev => {
          const remaining = prev.filter(chat => chat.id !== id);
          localStorage.setItem("motchi-folder-chats", JSON.stringify(remaining));
          return remaining;
        });
        localStorage.removeItem(`motchi-chat-project:${id}`);
        localStorage.removeItem(`motchi-draft-skills:${id}`);
        setDraftsByChat(prev => {
          const remainingLinks = { ...prev };
          delete remainingLinks[id];
          localStorage.setItem("motchi-chat-paper-planes", JSON.stringify(remainingLinks));
          return remainingLinks;
        });
        if(thread===id) {
          const sibling=navChats.find(c=>!c.archived&&c.id!==id&&targetChat.projectId&&c.projectId===targetChat.projectId);
          const nextId=sibling?.id ?? GENERAL_THREAD_ID;
          setThread(nextId);
          setProjectId(sibling?.projectId ?? "");
          setSelectedAgent("motchi");
          if(!windowThread)localStorage.setItem("motchi-enquiry-thread",JSON.stringify(nextId));
        }
      }
      setQuestionFor(id,"");
      localStorage.removeItem(enquiryDraftKey(id));
      if(id===thread)localStorage.removeItem("motchi-enquiry-draft");
      setDraftAttachmentsByThread(prev=>{const next={...prev};delete next[id];return next;});
      setSlashFeedbackByThread(prev=>{const next={...prev};delete next[id];return next;});
      setUncertainSlashByThread(prev=>{const next={...prev};delete next[id];return next;});
      localStorage.removeItem(`motchi-slash-attempt:${id}`);
      if (id === activeThread) {
        setSlashMenuOpen(false);
        setSlashIndex(0);
        setAttachmentError("");
      }
      clearDialog.current?.close();
      setDeleteTarget(null);
      await refresh();
    } catch(error) { setClearError(String(error)); }
    finally { setClearing(false); }
  }

  function startProjectChat(targetProjectId: string) {
    const id = uid();
    const projName = data.projects.find(p => p.id === targetProjectId)?.name ?? "Project";
    const meta: LocalChatMeta = { id, title: `${projName} chat`, projectId: targetProjectId, created: Date.now() / 1000 };
    setLocalChats(prev => {
      const next = [meta, ...prev];
      localStorage.setItem("motchi-folder-chats", JSON.stringify(next));
      return next;
    });
    localStorage.setItem(`motchi-chat-project:${id}`, JSON.stringify(targetProjectId));
    selectChat(id, targetProjectId, "motchi");
  }

  function toggleSkill(name: string) {
    const next = selectedSkills.includes(name) ? selectedSkills.filter(skill => skill !== name) : [...selectedSkills, name];
    setSkillsByThread(prev => ({ ...prev, [activeThread]: next }));
    localStorage.setItem(`motchi-draft-skills:${activeThread}`, JSON.stringify(next));
  }

  function updateQuestion(value: string) {
    enquiryRevisionByThread.current[activeThread] = (enquiryRevisionByThread.current[activeThread] ?? 0) + 1;
    slashDraftRevisionByThread.current[activeThread] = (slashDraftRevisionByThread.current[activeThread] ?? 0) + 1;
    setQuestionFor(activeThread, value);
    localStorage.removeItem("motchi-enquiry-draft");
    localStorage.setItem(enquiryDraftKey(activeThread), JSON.stringify(value));
    setSlashMenuOpen(leadingSlashQuery(value) !== null);
    setSlashIndex(0);
    setSlashFeedbackByThread(prev => {
      if (!(activeThread in prev)) return prev;
      const next = { ...prev };
      delete next[activeThread];
      return next;
    });
    setUncertainSlashByThread(prev => {
      if (!(activeThread in prev)) return prev;
      const next = { ...prev };
      delete next[activeThread];
      return next;
    });
    if (!slashPendingByThread.current[activeThread]) localStorage.removeItem(slashAttemptKey);
  }

  function selectSlashAction(name: string) {
    const nextValue = `/${name} `;
    updateQuestion(nextValue);
    setSlashMenuOpen(false);
    setSlashIndex(0);
    const input = composerInputRef.current;
    if (input) {
      input.focus();
      window.requestAnimationFrame(() => {
        if (document.activeElement === input) {
          input.setSelectionRange(nextValue.length, nextValue.length);
        }
      });
    }
  }

  async function copySlashDraft() {
    const draftThread = activeThread;
    try {
      await navigator.clipboard.writeText(question.trim());
      setSlashFeedbackByThread(prev => ({ ...prev, [draftThread]: { tone: "info", text: "Copied action." } }));
    } catch {
      composerInputRef.current?.select();
    }
  }

  function showChecklistView(id?: string) {
    setChecklistProject(id);
    setTab("Checklist");
  }

  function activateProject(id: string) {
    const backendThread = data.projectThreads?.[id];
    const existing = navChats.find(c => c.projectId === id);
    if (existing) {
      selectChat(existing.id, id, "motchi");
    } else if (backendThread) {
      const proj = data.projects.find(p => p.id === id);
      openLinkedProject({ projectId: id, projectName: proj?.name ?? "Project", projectPath: proj?.path, threadId: backendThread }, "motchi");
    } else {
      startProjectChat(id);
    }
  }

  async function submitMessage() {
    const submitThread = activeThread;
    const rawDraft = question;
    const submitted = rawDraft.trim();
    const submittedAttachments = draftAttachmentsByThread[submitThread] ?? [];
    if ((!submitted && submittedAttachments.length === 0) || active || asking || clearing || compactingThread === submitThread || slashPendingByThread.current[submitThread]) return;

    if (submitted.toLowerCase() === "/compact" && submittedAttachments.length === 0) {
      const targetThread = submitThread;
      const revision = enquiryRevisionByThread.current[targetThread] ?? 0;
      setIssue("");
      setAttachmentError("");
      setCompactingThread(targetThread);
      setCompactStatusByThread(prev => ({ ...prev, [targetThread]: { status: "running", text: "Compacting conversation…" } }));
      if (revision === (enquiryRevisionByThread.current[targetThread] ?? 0)) setQuestionFor(targetThread, "");
      localStorage.removeItem(enquiryDraftKey(targetThread));
      localStorage.removeItem("motchi-enquiry-draft");
      try {
        const res = await call("chat_compact", { thread: targetThread }) as { status: string; text?: string; error?: string };
        setCompactStatusByThread(prev => ({
          ...prev,
          [targetThread]: { status: res.status || "compacted", text: res.text || res.error || "Compacted conversation." },
        }));
        await refresh();
      } catch (error) {
        setCompactStatusByThread(prev => ({
          ...prev,
          [targetThread]: { status: "failed", text: String(error) },
        }));
      } finally {
        setCompactingThread("");
      }
      return;
    }

    const slashCommand = parseRecognizedSlashCommand(submitted);
    if (slashCommand === "btw") {
      setSlashMenuOpen(false);
      setSlashIndex(0);
      setQuestionFor(submitThread, "");
      localStorage.removeItem(enquiryDraftKey(submitThread));
      localStorage.removeItem("motchi-enquiry-draft");
      setBtwCardByThread(prev => ({
        ...prev,
        [submitThread]: { question: submitted, answer: "Thinking…", status: "thinking" },
      }));
      try {
        const res = await call("enquire", {
          id: uid(),
          thread: submitThread,
          text: submitted,
          project: project?.id,
        }) as { answer?: string; status?: string };
        setBtwCardByThread(prev => ({
          ...prev,
          [submitThread]: {
            question: submitted,
            answer: res?.answer || "No reply returned.",
            status: res?.status || "answered",
          },
        }));
      } catch (error) {
        setBtwCardByThread(prev => ({
          ...prev,
          [submitThread]: { question: submitted, answer: String(error), status: "failed" },
        }));
      }
      return;
    }
    if (slashCommand) {
      setSlashMenuOpen(false);
      setSlashIndex(0);
      setQuestionFor(submitThread, "");
      localStorage.removeItem(enquiryDraftKey(submitThread));
      localStorage.removeItem("motchi-enquiry-draft");
      await ask(undefined, { text: submitted });
      return;
    }
    await ask();
  };

  async function runSlashApply(key: string, payload: Record<string, unknown>) {
    setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "pending", label: "Working…" } }));
    try {
      const res = await call("apply_slash_action", payload) as {
        status?: string;
        addedCount?: number;
        projectName?: string;
        skillName?: string;
        agent?: string;
        reason?: string;
      };
      if (res?.status === "unsent") {
        setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "error", label: res.reason || "Unsent (mailbox unavailable) — click to retry" } }));
      } else if (payload.action === "save_checklist") {
        setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "done", label: `Saved ${res?.addedCount ?? 0} step(s) to ${res?.projectName || "Checklist"}` } }));
        await refresh();
      } else if (payload.action === "save_skill") {
        setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "done", label: `Saved skill "${res?.skillName || ""}" to Skill Library` } }));
      } else if (payload.action === "dispatch_paper_plane") {
        setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "done", label: `Paper Plane sent to ${res?.agent || "agent"}` } }));
        await refresh();
      } else {
        setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "done", label: "Done" } }));
      }
    } catch (err) {
      setSlashApplyStatus(prev => ({ ...prev, [key]: { state: "error", label: `Failed: ${String(err)}` } }));
    }
  }

  function toggleSidebar() {
    localStorage.setItem("motchi-chat-sidebar-collapsed", JSON.stringify(!sidebarCollapsed));
    setSidebarCollapsed(!sidebarCollapsed);
  }
  useEffect(() => {
    if (!windowThread) return;
    const activeName = windowThread === GENERAL_THREAD_ID
      ? "General Chat"
      : (chatThreads.get(windowThread)?.title || "Conversation");
    document.title = `${activeName} — Motchi Hub`;
    if (resolvedWindowProject.current || windowThread === GENERAL_THREAD_ID || thread !== windowThread) return;
    const viewMetaProj = data.chatViews?.[windowThread]?.meta?.projectId;
    const fallbackProj = localChats.find(c => c.id === windowThread)?.projectId || saved(`motchi-chat-project:${windowThread}`, "");
    const nextProj = typeof viewMetaProj === "string" ? viewMetaProj : fallbackProj;
    if (typeof viewMetaProj === "string" || fallbackProj) {
      if (nextProj !== projectId) setProjectId(nextProj);
      if (data.chatViews?.[windowThread]) resolvedWindowProject.current = true;
    }
  }, [windowThread, thread, data.chatViews, localChats, data.enquiries, projectId]);
  function toggleRightRail() {
    localStorage.setItem("motchi-chat-right-rail-collapsed", JSON.stringify(!rightRailCollapsed));
    setRightRailCollapsed(!rightRailCollapsed);
  }

  function launchPaperPlaneFlight(origin: HTMLElement | null, targetLabel: string) {
    const shell = shellRef.current, layer = flightLayerRef.current;
    if (!shell || !layer || !origin || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const agentKey = targetLabel.split(/[·\s]/)[0]?.toLowerCase() || "";
    const targetSelector = rightRailCollapsed
      ? `[data-island-agent="${CSS.escape(agentKey)}"]`
      : `[data-rail-agent="${CSS.escape(agentKey)}"]`;
    const destination = (agentKey && shell.querySelector<HTMLElement>(targetSelector))
      || shell.querySelector<HTMLElement>(rightRailCollapsed ? "[data-island-agent]" : "#motchi-agents-rail .agent-item, #motchi-agents-rail .rail-avail-card")
      || shell.querySelector<HTMLElement>("#motchi-agents-rail");
    if (!destination) return;
    const sr = shell.getBoundingClientRect(), or = origin.getBoundingClientRect(), dr = destination.getBoundingClientRect();
    if (dr.width < 20 || dr.height < 16) return;
    const x0 = or.left - sr.left + or.width * 0.64, y0 = or.top - sr.top + or.height * 0.36;
    const x2 = dr.left - sr.left + Math.min(28, dr.width * 0.35), y2 = dr.top - sr.top + Math.min(24, dr.height * 0.5);
    const cx = (x0 + x2) / 2, cy = Math.max(18, Math.min(y0, y2) - 96);
    const accent = railAgentColors[agentKey] || "#60a5fa";
    const ns = "http://www.w3.org/2000/svg";
    const gradId = `wb-arc-${Date.now()}-${Math.floor(Math.random() * 9999)}`;
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("width", String(sr.width));
    svg.setAttribute("height", String(sr.height));
    svg.style.cssText = "position:absolute;inset:0;overflow:visible;pointer-events:none;";
    const defs = document.createElementNS(ns, "defs");
    const grad = document.createElementNS(ns, "linearGradient");
    grad.setAttribute("id", gradId); grad.setAttribute("gradientUnits", "userSpaceOnUse");
    grad.setAttribute("x1", String(x0)); grad.setAttribute("y1", String(y0));
    grad.setAttribute("x2", String(x2)); grad.setAttribute("y2", String(y2));
    for (const [off, col, op] of [["0%", accent, "0.08"], ["52%", accent, "0.85"], ["100%", "#f2f3f6", "0.96"]]) {
      const st = document.createElementNS(ns, "stop");
      st.setAttribute("offset", off); st.setAttribute("stop-color", col); st.setAttribute("stop-opacity", op);
      grad.appendChild(st);
    }
    defs.appendChild(grad); svg.appendChild(defs);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", `M ${x0} ${y0} Q ${cx} ${cy} ${x2} ${y2}`);
    path.setAttribute("fill", "none"); path.setAttribute("stroke", `url(#${gradId})`);
    path.setAttribute("stroke-width", "1.9"); path.setAttribute("stroke-linecap", "round");
    svg.appendChild(path); layer.appendChild(svg);
    const len = path.getTotalLength();
    path.style.strokeDasharray = String(len); path.style.strokeDashoffset = String(len);
    const plane = document.createElement("div");
    plane.className = "wb-flying-plane";
    plane.innerHTML = `<svg viewBox="0 0 28 28" width="26" height="26" fill="none"><path d="M25.5 3.5L10.8 14.4L3 11.4L25.5 3.5Z" fill="#f2f3f6"/><path d="M25.5 3.5L15.4 24.5L10.8 14.4L25.5 3.5Z" fill="${accent}"/><path d="M10.8 14.4L15.4 24.5L12.6 17.6L10.8 14.4Z" fill="#0e1015" opacity="0.45"/></svg>`;
    layer.appendChild(plane);
    const start = performance.now(), duration = 780;
    const frame = (now: number) => {
      const raw = Math.min(1, (now - start) / duration);
      const t = 1 - Math.pow(1 - raw, 2.8);
      const mt = 1 - t;
      const x = mt * mt * x0 + 2 * mt * t * cx + t * t * x2, y = mt * mt * y0 + 2 * mt * t * cy + t * t * y2;
      const dx = 2 * mt * (cx - x0) + 2 * t * (x2 - cx), dy = 2 * mt * (cy - y0) + 2 * t * (y2 - cy);
      const angle = (Math.atan2(dy, dx) * 180) / Math.PI + 45;
      path.style.strokeDashoffset = String(len * (1 - t));
      plane.style.transform = `translate3d(${x}px,${y}px,0) rotate(${angle}deg) scale(${0.86 + Math.sin(raw * Math.PI) * 0.22})`;
      plane.style.opacity = raw > 0.84 ? String(Math.max(0, (1 - raw) / 0.16)) : "1";
      if (raw < 1) { requestAnimationFrame(frame); } else {
        destination.classList.add("is-receiving");
        window.setTimeout(() => destination.classList.remove("is-receiving"), 1000);
        svg.style.transition = "opacity 300ms ease"; svg.style.opacity = "0";
        window.setTimeout(() => { svg.remove(); plane.remove(); }, 320);
      }
    };
    requestAnimationFrame(frame);
  }

  useEffect(() => {
    const keydown = (event: KeyboardEvent) => {
      const typing = event.target instanceof Element && event.target.closest("textarea,input,[contenteditable]");
      if (event.key === "Escape" && overlay === "Attach") {
        event.preventDefault();
        setOverlay(null);
      } else if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k" && tabRef.current === "Enquiries" && (!overlay || overlay === "Attach")) {
        event.preventDefault();
        setOverlay(o => o === "Attach" ? null : "Attach");
      } else if (event.key === "[" && !typing && !overlay) {
        event.preventDefault();
        toggleSidebar();
      } else if (event.key === "]" && !typing && !overlay) {
        event.preventDefault();
        toggleRightRail();
      }
    };
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  }, [overlay, sidebarCollapsed, rightRailCollapsed]);

  const activeThreadRef = useRef(activeThread);
  activeThreadRef.current = activeThread;
  const tabRef = useRef(tab);
  tabRef.current = tab;

  useEffect(() => {
    const prevent = (e: DragEvent) => { e.preventDefault(); };
    window.addEventListener("dragover", prevent);
    window.addEventListener("drop", prevent);
    return () => {
      window.removeEventListener("dragover", prevent);
      window.removeEventListener("drop", prevent);
    };
  }, []);

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === "motchi-folder-chats") {
        setLocalChats(saved("motchi-folder-chats", []));
      }
    };
    window.addEventListener("storage", onStorage);
    if (!isTauri()) {
      return () => { window.removeEventListener("storage", onStorage); };
    }
    let activeListener = true;
    const unlisteners: Promise<() => void>[] = [];
    unlisteners.push(listenCurrentWindow("tauri://drag-enter", () => {
      if (activeListener && tabRef.current === "Enquiries") setDragActive(true);
    }));
    unlisteners.push(listenCurrentWindow("tauri://drag-leave", () => {
      if (activeListener) setDragActive(false);
    }));
    unlisteners.push(listenCurrentWindow<{ attachments?: {name:string;mime:string;size:number;data:string}[]; errors?:string[] }>("motchi:attachments-dropped", event => {
      if (!activeListener) return;
      setDragActive(false);
      if (tabRef.current !== "Enquiries") return;
      addBridgeAttachments(event.payload.attachments ?? [], event.payload.errors ?? [], activeThreadRef.current);
    }));
    return () => {
      activeListener = false;
      window.removeEventListener("storage", onStorage);
      for (const p of unlisteners) void p.then(fn => fn(), () => {});
    };
  }, []);

  const orchestraAgents = [...new Set([
    ...(data.routing?.connectedAgents ?? []),
    ...(data.targets?.sessions ?? []).filter(s => s.reachable === true).map(s => s.client || s.source || ""),
    ...data.mailboxes.map(m => m.agent),
  ])].filter(a => a && a !== "motchi").sort();

  const projectTeam = (data.orchestraTeams ?? []).find(t => t.project === railProject?.id && t.default)
    || (data.orchestraTeams ?? []).find(t => t.project === railProject?.id);
  const teamAgentList = projectTeam ? [...new Set(Object.values(projectTeam.roles).filter(a => a && a !== "motchi"))] : [];
  const assignedKeys = new Set([
    ...assignments.map(a => a.agent.toLowerCase()),
    ...teamAgentList.map(a => a.toLowerCase()),
  ]);
  const availableDesktopAgents = [...new Set([...orchestraAgents, ...fallbackDesktopAgents])]
    .filter(a => a && a !== "motchi" && !assignedKeys.has(a.toLowerCase()));
  const teamRolesByAgent = (agentName: string) => {
    if (!projectTeam) return "";
    const roleLabels: Record<string, string> = { planning: "Planner", coding: "Main · Developer", review: "Sub · Reviewer", testing: "Sub · Verifier" };
    return Object.entries(projectTeam.roles).filter(([, v]) => v.toLowerCase() === agentName.toLowerCase()).map(([k]) => roleLabels[k] || k).join(" · ");
  };

  const islandAgents = [...new Set([...orchestraAgents, ...teamAgentList, ...fallbackDesktopAgents])].filter(a => a && a !== "motchi");
  const agentRouteStatusBadge = (agentName: string) => {
    const key = agentName.toLowerCase();
    const route = data.agentRoutes?.[key];
    if (route) {
      if (route.reachable && route.routeKind === "claude_cli") {
        return {
          label: "Claude CLI",
          good: true,
          detail: `${agentDisplayName(key)} · reachable via Claude Code CLI`,
        };
      }
      if (route.reachable && route.authorized) {
        return {
          label: route.routeKind === "native" ? "Native" : "Mailbox",
          good: true,
          detail: `${agentName} · discovered, reachable (${route.routeKind || "mailbox"}), authorized`,
        };
      }
      if (route.reachable) {
        return {
          label: "Reachable",
          good: false,
          detail: `${agentName} · reachable (${route.routeKind || "route"}), not authorized for personal sources`,
        };
      }
      if (route.discovered) {
        return {
          label: "Discovered",
          good: false,
          detail: route.blocker || `${agentName} discovered locally, but not reachable right now`,
        };
      }
      return { label: "Offline", good: false, detail: route.blocker || `${agentName} is not reachable` };
    }
    const connected = orchestraAgents.includes(agentName);
    return {
      label: connected ? "Reachable" : "—",
      good: connected,
      detail: connected ? `Configure ${agentName} route in Orchestra` : `${agentName} status unverified`,
    };
  };

  const activeAgentLabel = agentDisplayName(activeAgentKey);
  const activeAgentBadge = activeAgentKey === "motchi" ? null : agentRouteStatusBadge(activeAgentKey);
  const activeDestState = activeAgentKey === "motchi"
    ? null
    : effectiveDestination
      ? { kind: "ready", label: effectiveDestination.kind === "native" ? "Native" : "Mailbox", detail: effectiveDestination.label, good: true }
      : activeAgentKey === "hermes" && hermesActionBusy
        ? { kind: "setup", label: "Waking Hermes…", detail: "Checking in Hermes via gateway", good: false }
        : activeAgentKey === "claude" && data.agentRoutes?.claude?.routeKind === "claude_cli"
          ? { kind: "ready", label: "Claude CLI", detail: "Connected via Claude Code CLI", good: true }
          : savedBinding && !liveBinding
            ? { kind: "offline", label: "Offline", detail: `${savedBinding.label} (offline/expired)`, good: false }
            : eligibleDestinations.length > 1
              ? { kind: "ambiguous", label: "Choose session", detail: `${eligibleDestinations.length} active sessions`, good: false }
              : activeAgentKey === "hermes" && data.hermesGateway?.readyForPickup
                ? { kind: "setup", label: "Gateway ready", detail: "Check in Hermes to open mailbox", good: false }
                : { kind: "offline", label: activeAgentBadge?.label || "Offline", detail: activeAgentBadge?.detail || `${activeAgentLabel} is offline`, good: false };

  const [copiedTurnId, setCopiedTurnId] = useState("");
  const [speakingTurnId, setSpeakingTurnId] = useState("");
  const [autoSpeakOn, setAutoSpeakOn] = useState(false);
  const freshTurnsRef = useRef<Set<string>>(new Set());
  const spokenTurnsRef = useRef<Set<string>>(new Set());

  const githubSkillsApi: GitHubSkillLibrary = {
    search: query => call("search_github_skills", { query }) as ReturnType<GitHubSkillLibrary["search"]>,
    searchRepos: query => call("search_github_repos", { query }) as ReturnType<NonNullable<GitHubSkillLibrary["searchRepos"]>>,
    download: url => call("download_github_skill", { url }) as ReturnType<GitHubSkillLibrary["download"]>,
    downloadRepo: repository => call("download_github_repo", { repository }) as ReturnType<NonNullable<GitHubSkillLibrary["downloadRepo"]>>,
    list: () => call("list_downloaded_skills", {}) as ReturnType<GitHubSkillLibrary["list"]>,
    preview: url => call("preview_downloaded_skill", { url }) as ReturnType<GitHubSkillLibrary["preview"]>,
  };

  useEffect(() => () => {
    stopMotchiSpeech();
  }, []);

  useEffect(() => {
    if (!autoSpeakOn || tab !== "Enquiries") return;
    for (const e of turns) {
      const stillWorking =
        e.status === "thinking" ||
        Boolean(e.awaitingAnswer) ||
        (Boolean(e.chatHandoff) &&
          e.deliveryStatus !== "replied" &&
          !["result", "failure", "blocked", "timeout", "cancelled"].includes(e.chatHandoff?.wakeStatus || "") &&
          (!e.answer || e.answer.startsWith("Waiting for ")));
      if (!stillWorking && (e.status === "answered" || e.status === "done") && e.answer && freshTurnsRef.current.has(e.id) && !spokenTurnsRef.current.has(e.id)) {
        const vc = loadVoiceConfig((data.routing as { voiceConfig?: Partial<MotchiVoiceConfig> } | undefined)?.voiceConfig);
        spokenTurnsRef.current.add(e.id);
        setSpeakingTurnId(e.id);
        void speakMotchiText(e.answer, activeAgentKey, vc, () => {
          setSpeakingTurnId(cur => cur === e.id ? "" : cur);
        });
      }
    }
  }, [autoSpeakOn, tab, turns, activeAgentKey, data.routing]);

  const [openTabs, setOpenTabs] = useState<{ id: string; title: string; projectId?: string }[]>([]);
  const [renameFolderTarget, setRenameFolderTarget] = useState<{ id: string; name: string } | null>(null);
  const [renameFolderDraft, setRenameFolderDraft] = useState("");
  const [deleteFolderTarget, setDeleteFolderTarget] = useState<{ id: string; name: string } | null>(null);
  const renameFolderDialog = useRef<HTMLDialogElement>(null);
  const deleteFolderDialog = useRef<HTMLDialogElement>(null);

  async function popOutChatWindow(targetChat: { id: string; title: string }) {
    if (isTauri()) {
      const opened = await requestRef.current("motchi.workbench.open_window", {
        thread: targetChat.id,
        title: targetChat.title,
      }) as { opened?: boolean } | null;
      if (!opened || opened.opened !== true) {
        throw new Error("Could not open chat window.");
      }
    } else {
      const nextUrl = new URL(window.location.href);
      nextUrl.searchParams.set("window", "motchi-chat");
      nextUrl.searchParams.set("thread", targetChat.id);
      const win = window.open(nextUrl.toString(), `motchi-chat-${targetChat.id}`, "noopener");
      if (!win) throw new Error("Allow pop-ups or open from desktop to view this chat in a new window.");
    }
  }

  function addChatTab(chat: { id: string; title: string; projectId?: string }) {
    setOpenTabs(prev => {
      if (prev.some(t => t.id === chat.id)) return prev;
      return [...prev, chat].slice(-8);
    });
    selectChat(chat.id, chat.projectId ?? "");
  }

  function closeChatTab(tabId: string) {
    const next = openTabs.filter(t => t.id !== tabId);
    setOpenTabs(next);
    if (thread === tabId) {
      const fallback = next[next.length - 1];
      if (fallback) selectChat(fallback.id, fallback.projectId ?? "");
      else selectChat(GENERAL_THREAD_ID, "");
    }
  }

  const [addFolderOpen, setAddFolderOpen] = useState(false);
  const [addFolderName, setAddFolderName] = useState("");
  const [addFolderBusy, setAddFolderBusy] = useState(false);
  const [addTeamOpen, setAddTeamOpen] = useState(false);
  const [addTeamName, setAddTeamName] = useState("");
  const [addTeamAgents, setAddTeamAgents] = useState<string[]>([]);
  const [addTeamBusy, setAddTeamBusy] = useState(false);
  const accountBusyRef = useRef(false);
  const [mailboxTab, setMailboxTab] = useState<"connections" | "friends">("friends");
  const [selectedFriendId, setSelectedFriendId] = useState("");
  const [githubTokenInput, setGithubTokenInput] = useState("");
  const [showTokenInput, setShowTokenInput] = useState(false);
  const [contactName, setContactName] = useState("");
  const [contactMailbox, setContactMailbox] = useState("");
  const [friendDraft, setFriendDraft] = useState("");
  const [friendActionKind, setFriendActionKind] = useState<"chat" | "handoff" | "share_folder">("chat");
  const [friendTargetAgent, setFriendTargetAgent] = useState("");
  const [friendShareProjectId, setFriendShareProjectId] = useState("");
  const [accountStatus, setAccountStatus] = useState("");
  const [dontRemind, setDontRemind] = useState<Record<string, boolean>>(() => saved("motchi-dont-remind", {}));
  const [clearDontRemind, setClearDontRemind] = useState(false);
  const [archiveTarget, setArchiveTarget] = useState<NavChat | null>(null);
  const [archiveDontRemind, setArchiveDontRemind] = useState(false);
  const archiveDialog = useRef<HTMLDialogElement>(null);

  function rememberSkipNotice(key: string) {
    setDontRemind(prev => {
      const next = { ...prev, [key]: true };
      localStorage.setItem("motchi-dont-remind", JSON.stringify(next));
      return next;
    });
  }

  const groupMatch = /^group:project:([^:]+):([^:]+)$/.exec(thread);
  const isProjectGroup = Boolean(groupMatch);
  const groupProjectId = groupMatch ? groupMatch[1] : "";
  const groupTeamId = groupMatch ? groupMatch[2] : "general";
  const currentProjectGroups = groupProjectId
    ? (data.projectGroups?.[groupProjectId] ?? [
        { id: "general", name: "General", agents: [] },
        { id: "coding", name: "Coding", agents: [] },
        { id: "design", name: "Design", agents: [] },
      ])
    : [];

  function openProjectGroup(pid: string, teamId = "general") {
    const groupThreadId = `group:project:${pid}:${teamId}`;
    navEpochRef.current++;
    enquiryRevisionByThread.current[groupThreadId] = (enquiryRevisionByThread.current[groupThreadId] ?? 0) + 1;
    setProjectId(pid);
    setThread(groupThreadId);
    setSelectedAgent("motchi");
    setTab("Enquiries");
  }

  async function submitAddFolder() {
    const name = addFolderName.trim();
    if (!name || addFolderBusy) return;
    setAddFolderBusy(true);
    try {
      const created = await call("register", { name }) as { id?: string };
      setAddFolderOpen(false);
      setAddFolderName("");
      await refresh();
      if (created?.id) openProjectGroup(created.id, "general");
    } catch (err) {
      setIssue(String(err));
    } finally {
      setAddFolderBusy(false);
    }
  }

  async function submitAddTeam() {
    const name = addTeamName.trim();
    if (!name || !groupProjectId || addTeamBusy) return;
    setAddTeamBusy(true);
    try {
      await call("project_groups", { op: "create", projectId: groupProjectId, name, agents: addTeamAgents });
      const slug = name.slice(0, 40).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "team";
      setAddTeamName("");
      setAddTeamAgents([]);
      setAddTeamOpen(false);
      await refresh();
      openProjectGroup(groupProjectId, slug);
    } catch (err) {
      setIssue(String(err));
    } finally {
      setAddTeamBusy(false);
    }
  }

  async function runHubAccount(op: string, extra: Record<string, unknown> = {}) {
    if (accountBusyRef.current) return;
    accountBusyRef.current = true;
    setAccountStatus("");
    try {
      await call("hub_account", { op, ...extra });
      if (op === "add_friend" || op === "add_contact") {
        setContactName("");
        setContactMailbox("");
      }
      if (op === "github_sign_in") {
        setGithubTokenInput("");
        setShowTokenInput(false);
      }
      if (op === "send_friend_message") {
        setFriendDraft("");
        try {
          localStorage.setItem("motchi-friend-plane-flight", String(Date.now()));
          window.dispatchEvent(new CustomEvent("motchi-friend-plane-flight"));
        } catch {
          /* ignore */
        }
      }
      setAccountStatus(
        op === "github_detect" || op === "github_sign_in" ? "Signed in with GitHub"
          : op === "sign_out" ? "Signed out"
          : op === "sync_friends" ? "Synced with GitHub"
          : op === "send_friend_message" ? "Sent"
          : "Updated"
      );
      await refresh();
    } catch (err) {
      setAccountStatus(String(err));
    } finally {
      accountBusyRef.current = false;
    }
  }

  const baseChatTitle = isProjectGroup
    ? `${data.projects.find(p => p.id === groupProjectId)?.name || "Project"} · ${currentProjectGroups.find(g => g.id === groupTeamId)?.name || groupTeamId} Group`
    : thread === GENERAL_THREAD_ID ? "General Chat" : chatThreads.get(thread)?.title || "New Chat";
  const activeTitle = tab === "Mailbox"
    ? "Sign-in & Mailbox"
    : tab === "Enquiries"
    ? (activeAgentKey === "motchi" ? baseChatTitle : `${activeAgentLabel} · ${baseChatTitle}`)
    : tab === "Skills" ? "Skill Gallery"
    : tab === "Checklist" ? (checklistProject ? `${data.projects.find(p => p.id === checklistProject)?.name ?? "Project"} Checklist` : "Project Checklists")
    : tab === "Orchestra" ? "Orchestra Center"
    : tab === "Overview" ? "Projects & tasks"
    : tab;

  const _activeSub = tab === "Enquiries"
    ? `${project ? `${project.name}/` : "General"} · ${activeAgentKey === "motchi" ? "Motchi" : `${activeAgentLabel} (${activeDestState?.label || "Offline"})`} · ${activeContextPct !== null ? `Context ${activeContextPct}%` : "Context unknown"}`
    : tab === "Skills" ? `${bundledSkillCount} skills & packages`
    : tab === "Checklist" ? `${data.projects.length} running projects`
    : tab === "Orchestra" ? `${(data.orchestraTeams ?? []).length} configured teams`
    : "Motchi Desktop Hub";

  const islandOrder = ["motchi", ...islandAgents.map(a => a.toLowerCase())];
  function handleIslandKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    const buttons = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>("[data-island-agent]"));
    if (!buttons.length) return;
    const idx = buttons.indexOf(document.activeElement as HTMLButtonElement);
    let nextIdx = idx < 0 ? 0 : idx;
    if (event.key === "ArrowRight") nextIdx = (idx + 1) % buttons.length;
    else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + buttons.length) % buttons.length;
    else if (event.key === "Home") nextIdx = 0;
    else if (event.key === "End") nextIdx = buttons.length - 1;
    event.preventDefault();
    const nextBtn = buttons[nextIdx];
    nextBtn.focus();
    nextBtn.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  void [_setSlashBusyByThread, setInspectedTask, _activeSub];
  const totalAssignedCount = assignments.length + teamAgentList.filter(a => !assignments.some(t => t.agent.toLowerCase() === a.toLowerCase())).length;

  const [loginEntered, setLoginEntered] = useState<boolean>(() => {
    if (compactBubble) return true;
    try {
      return sessionStorage.getItem("motchi-login-skipped") === "1";
    } catch {
      return false;
    }
  });

  if (!loginEntered && !compactBubble) {
    return (
      <MotchiLoginGate
        account={data.hubAccount}
        loaded={Boolean(data.hubAccount)}
        call={call}
        onEnter={() => {
          setLoginEntered(true);
          void refresh();
        }}
      />
    );
  }

  return (
    <div
      ref={shellRef}
      className={`motchi-workbench app-shell ${compactBubble ? "is-bubble" : ""} ${sidebarCollapsed ? "sidebar-collapsed" : ""} ${rightRailCollapsed ? "right-rail-collapsed" : ""} ${railWide && rightRailMode === "map" ? "mrt-rail-wide" : ""}`}
      data-sidebar-collapsed={sidebarCollapsed}
      data-right-rail-collapsed={rightRailCollapsed}
    >
      <WorkbenchNavigation
        collapsed={sidebarCollapsed}
        toggle={toggleSidebar}
        newChat={() => selectChat(uid(), "")}
        openGeneralChat={() => selectChat(GENERAL_THREAD_ID, "")}
        generalSelected={tab === "Enquiries" && thread === GENERAL_THREAD_ID}
        generalContextPct={generalContextPct}
        projects={data.projects}
        newProjectChat={startProjectChat}
        onOpenProjectGroup={pid => openProjectGroup(pid, "general")}
        onAddProjectFolder={() => setAddFolderOpen(true)}
        onRenameProjectFolder={proj => {
          setRenameFolderTarget(proj);
          setRenameFolderDraft(proj.name);
          renameFolderDialog.current?.showModal();
        }}
        onDeleteProjectFolder={proj => {
          setDeleteFolderTarget(proj);
          deleteFolderDialog.current?.showModal();
        }}
        activeView={tab}
        showChecklist={() => showChecklistView(undefined)}
        showSkills={() => setTab("Skills")}
        showOrchestra={() => setTab("Orchestra")}
        orchestraCount={(data.orchestraTeams ?? []).length}
        skillCount={bundledSkillCount}
        chats={navChats}
        thread={tab === "Enquiries" ? thread : ""}
        selectChat={selectChat}
        deleteChat={chat => openDeleteDialog({ id: chat.id, title: chat.title, projectId: chat.projectId })}
        chatAction={action => void handleSidebarAction(action)}
        settings={openPage ? () => openPage("general") : undefined}
        pinnedQuestions={questions
          .filter(q => pinnedQuestionIds.includes(q.card.id))
          .map(({ card }) => {
            const agentKey = (card.source || "motchi").toLowerCase();
            return {
              id: card.id,
              slotId: resolveQuestionSlot(card),
              agentKey,
              agentLabel: agentDisplayName(agentKey),
              color: railAgentColors[agentKey] || "#a78bfa",
              title: card.title || card.question || "Question waiting",
            } satisfies PinnedSidebarQuestion;
          })}
        activePinnedQuestionId={pulloutQuestion?.id ?? null}
        onSelectPinnedQuestion={(id, rect) => {
          setPulloutQuestion(cur => cur?.id === id ? null : {
            id,
            left: Math.min(rect.right + 10, Math.max(12, window.innerWidth - 412)),
            top: Math.max(12, Math.min(rect.top - 10, Math.max(12, window.innerHeight - 440))),
          });
        }}
      />

      <section
        className={`main-pane${dragActive ? " is-drag-active" : ""}`}
        aria-label="Conversation workspace"
        data-drop-active={dragActive ? "true" : undefined}
        onDragEnter={e => {
          if (tab !== "Enquiries") return;
          if (!e.dataTransfer?.types?.includes("Files")) return;
          e.preventDefault();
          dragDepth.current++;
          setDragActive(true);
        }}
        onDragOver={e => {
          if (tab !== "Enquiries") return;
          e.preventDefault();
          if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
        }}
        onDragLeave={e => {
          if (tab !== "Enquiries") return;
          e.preventDefault();
          dragDepth.current = Math.max(0, dragDepth.current - 1);
          if (dragDepth.current === 0) setDragActive(false);
        }}
        onDrop={e => {
          e.preventDefault();
          e.stopPropagation();
          dragDepth.current = 0;
          setDragActive(false);
          if (tab !== "Enquiries") return;
          if (e.dataTransfer?.files?.length) {
            void addFileList(e.dataTransfer.files, activeThread);
          }
        }}
      >
        {tab === "Enquiries" && dragActive && (
          <div className="wb-drop-overlay" role="status" aria-live="polite">
            <div>
              <strong>Drop files or images to attach to this chat</strong>
              <span>Up to 4 files · images (PNG, JPEG, WebP, GIF) &amp; documents (PDF, DOCX, XLSX, PPTX, ODT, RTF, text/code)</span>
            </div>
          </div>
        )}
        <header className="main-header" data-tauri-drag-region="deep">
          <div className="header-left" style={{ minWidth: 0, flex: 1 }}>
            {openTabs.length > 0 && tab === "Enquiries" ? (
              <div role="tablist" aria-label="Open chat tabs" style={{ display: "flex", alignItems: "center", gap: 6, overflowX: "auto", maxWidth: "100%", padding: "2px 0" }}>
                {openTabs.map(tItem => {
                  const activeTab = thread === tItem.id;
                  const liveTabTitle = chatThreads.get(tItem.id)?.title || tItem.title;
                  return (
                    <div
                      key={tItem.id}
                      role="tab"
                      tabIndex={0}
                      aria-selected={activeTab}
                      onClick={() => selectChat(tItem.id, tItem.projectId ?? "")}
                      onKeyDown={ev => {
                        if (ev.key === "Enter" || ev.key === " ") {
                          ev.preventDefault();
                          selectChat(tItem.id, tItem.projectId ?? "");
                        }
                      }}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: 8,
                        padding: "6px 12px",
                        borderRadius: 9,
                        background: activeTab ? "rgba(255,255,255,0.11)" : "rgba(255,255,255,0.04)",
                        border: activeTab ? "1px solid rgba(255,255,255,0.14)" : "1px solid transparent",
                        color: activeTab ? "#f8fafc" : "rgba(226,232,240,0.68)",
                        fontSize: 13,
                        fontWeight: activeTab ? 600 : 500,
                        cursor: "pointer",
                        maxWidth: 190,
                        flexShrink: 0,
                      }}
                    >
                      <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{liveTabTitle}</span>
                      <button
                        type="button"
                        title={`Pop out ${liveTabTitle}`}
                        aria-label={`Pop out ${liveTabTitle}`}
                        onClick={e => { e.stopPropagation(); void popOutChatWindow({ ...tItem, title: liveTabTitle }).catch(err => setIssue(String(err))); }}
                        style={{ background: "transparent", border: "none", color: "inherit", opacity: 0.55, cursor: "pointer", padding: 0, display: "inline-flex" }}
                      >
                        <ExternalLink size={11} aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        aria-label={`Close ${liveTabTitle}`}
                        onClick={e => { e.stopPropagation(); closeChatTab(tItem.id); }}
                        style={{ background: "transparent", border: "none", color: "inherit", opacity: 0.65, cursor: "pointer", padding: 0, display: "inline-flex" }}
                      >
                        <X size={12} aria-hidden="true" />
                      </button>
                    </div>
                  );
                })}
                <button
                  type="button"
                  title="Open new chat tab"
                  aria-label="Open new chat tab"
                  onClick={() => addChatTab({ id: uid(), title: "New Chat" })}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    width: 28,
                    height: 28,
                    borderRadius: 8,
                    border: "1px solid rgba(255,255,255,0.1)",
                    background: "rgba(255,255,255,0.04)",
                    color: "rgba(226,232,240,0.78)",
                    cursor: "pointer",
                    flexShrink: 0,
                  }}
                >
                  <Plus size={13} aria-hidden="true" />
                </button>
              </div>
            ) : (
              <div className="header-title-stack" style={{ display: "flex", flexDirection: "row", alignItems: "center", gap: 8, minWidth: 0 }}>
                <h1 className="thread-title" style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", margin: 0 }}>{activeTitle}</h1>
                {tab === "Enquiries" && !compactBubble && (
                  <button
                    type="button"
                    title="Open current chat as tab"
                    aria-label="Open current chat as tab"
                    onClick={() => addChatTab({ id: thread, title: baseChatTitle, projectId })}
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      width: 24,
                      height: 24,
                      borderRadius: 7,
                      border: "1px solid rgba(255,255,255,0.1)",
                      background: "rgba(255,255,255,0.04)",
                      color: "rgba(226,232,240,0.7)",
                      cursor: "pointer",
                      flexShrink: 0,
                    }}
                  >
                    <Plus size={12} aria-hidden="true" />
                  </button>
                )}
              </div>
            )}
          </div>
          <div className="header-right">
            {tab === "Enquiries" && activeAgentKey === "claude" && (
              <div
                role="group"
                aria-label="Claude Code connection mode"
                style={{ display: "inline-flex", alignItems: "center", gap: 2, padding: 2, borderRadius: 999, background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.12)" }}
              >
                <button
                  type="button"
                  disabled={claudeModeBusy}
                  aria-pressed={claudeMode === "cli"}
                  onClick={() => void toggleClaudeMode("cli")}
                  style={{ padding: "3px 9px", borderRadius: 999, border: "none", fontSize: 11, fontWeight: 600, cursor: "pointer", background: claudeMode === "cli" ? "rgba(52,211,153,0.22)" : "transparent", color: claudeMode === "cli" ? "#6ee7b7" : "rgba(255,255,255,0.65)" }}
                >
                  CLI
                </button>
                <button
                  type="button"
                  disabled={claudeModeBusy}
                  aria-pressed={claudeMode === "desktop"}
                  onClick={() => void toggleClaudeMode("desktop")}
                  style={{ padding: "3px 9px", borderRadius: 999, border: "none", fontSize: 11, fontWeight: 600, cursor: "pointer", background: claudeMode === "desktop" ? "rgba(129,140,248,0.25)" : "transparent", color: claudeMode === "desktop" ? "#c7d2fe" : "rgba(255,255,255,0.65)" }}
                >
                  Desktop
                </button>
              </div>
            )}
            {tab === "Enquiries" && (
              <button
                type="button"
                className="rail-toggle right-rail-toggle"
                title={autoSpeakOn ? "Auto-speak ON (click to mute)" : "Auto-speak OFF (click to enable)"}
                aria-label={autoSpeakOn ? "Turn auto-speak off" : "Turn auto-speak on"}
                aria-pressed={autoSpeakOn}
                onClick={() => {
                  if (autoSpeakOn) {
                    stopMotchiSpeech();
                    setSpeakingTurnId("");
                    setAutoSpeakOn(false);
                  } else {
                    setAutoSpeakOn(true);
                  }
                }}
                style={{ color: autoSpeakOn ? "#6ee7b7" : "rgba(226,232,240,0.48)" }}
              >
                {autoSpeakOn ? <Volume2 size={15} aria-hidden="true" /> : <VolumeX size={15} aria-hidden="true" />}
              </button>
            )}
            {tab === "Enquiries" && <ContextRing pct={activeContextPct} showNumber={false} detail={activeContextUsage.detail} />}
            <button
              type="button"
              className="rail-toggle right-rail-toggle"
              title={rightRailCollapsed ? "Show assigned agents" : "Hide assigned agents"}
              aria-label={rightRailCollapsed ? "Show assigned agents" : "Hide assigned agents"}
              aria-expanded={!rightRailCollapsed}
              aria-controls="motchi-agents-rail"
              onClick={toggleRightRail}
            >
              <PanelRight size={16} aria-hidden="true" />
            </button>
            <button
              ref={mailboxBtnRef}
              type="button"
              className="rail-toggle right-rail-toggle wb-mailbox-btn"
              title="Motchi Mailbox & Sign-in"
              aria-label="Motchi Mailbox & Sign-in"
              aria-pressed={tab === "Mailbox"}
              onClick={() => {
                if (dropdownQuestionId) {
                  const activeQ = questions.find(q => q.card.id === dropdownQuestionId);
                  if (activeQ) pinQuestionWithOrb(activeQ.card);
                }
                setTab(prev => prev === "Mailbox" ? "Enquiries" : "Mailbox");
              }}
            >
              <Mail size={16} aria-hidden="true" />
              {questions.length > 0 && <span className="wb-mailbox-q-dot" aria-hidden="true" />}
            </button>
          </div>
          {dropdownQuestionId && (() => {
            const entry = questions.find(q => q.card.id === dropdownQuestionId);
            if (!entry) return null;
            const agentKey = (entry.card.source || "motchi").toLowerCase();
            const dotColor = railAgentColors[agentKey] || "#a78bfa";
            return (
              <div
                ref={questionDropdownRef}
                className="wb-mailbox-question-dropdown"
                role="dialog"
                aria-label="Pending agent question"
                onFocus={() => { dropdownInteractingRef.current = true; }}
                onPointerDown={() => { dropdownInteractingRef.current = true; }}
              >
                <div className="wb-question-popover-head">
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                    <span className="nav-pinned-q-orb" style={{ background: dotColor, boxShadow: `0 0 8px ${dotColor}` }} aria-hidden="true" />
                    <strong>{agentDisplayName(agentKey)} has a question</strong>
                  </span>
                  <button
                    type="button"
                    className="wb-question-later-btn"
                    title="Pin to sidebar"
                    onClick={() => pinQuestionWithOrb(entry.card)}
                  >
                    Pin to sidebar
                  </button>
                </div>
                <QuestionCard
                  card={entry.card}
                  native={entry.native}
                  call={call}
                  refresh={refresh}
                  onAnswered={() => setDropdownQuestionId(null)}
                />
              </div>
            );
          })()}
        </header>
        {pulloutQuestion && (() => {
          const entry = questions.find(q => q.card.id === pulloutQuestion.id);
          if (!entry) return null;
          const agentKey = (entry.card.source || "motchi").toLowerCase();
          const dotColor = railAgentColors[agentKey] || "#a78bfa";
          return (
            <div
              ref={questionPulloutRef}
              className="wb-question-pullout"
              role="dialog"
              aria-label={`Answer question from ${agentDisplayName(agentKey)}`}
              style={{ top: pulloutQuestion.top, left: pulloutQuestion.left }}
            >
              <div className="wb-question-popover-head">
                <span style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
                  <span className="nav-pinned-q-orb" style={{ background: dotColor, boxShadow: `0 0 8px ${dotColor}` }} aria-hidden="true" />
                  <strong>{agentDisplayName(agentKey)}</strong>
                </span>
                <button
                  type="button"
                  className="wb-question-later-btn"
                  aria-label="Close question panel"
                  onClick={() => setPulloutQuestion(null)}
                >
                  <X size={13} aria-hidden="true" />
                </button>
              </div>
              <QuestionCard
                card={entry.card}
                native={entry.native}
                call={call}
                refresh={refresh}
                onAnswered={() => setPulloutQuestion(null)}
              />
            </div>
          );
        })()}
        {flyingOrbs.map(orb => (
          <span
            key={orb.id}
            className="wb-question-fly-orb"
            aria-hidden="true"
            style={{
              "--orb-color": orb.color,
              "--from-x": `${orb.fromX}px`,
              "--from-y": `${orb.fromY}px`,
              "--to-x": `${orb.toX}px`,
              "--to-y": `${orb.toY}px`,
            } as React.CSSProperties}
          />
        ))}

        {addFolderOpen && (
          <div className="wb-coord-card" style={{ margin: "10px 18px 0" }}>
            <div className="wb-coord-meta"><strong>New Project Folder</strong> <span style={{ opacity: 0.65, fontSize: 11 }}>· Saved under ~/Documents/Motchi Hub/</span></div>
            <form
              onSubmit={e => { e.preventDefault(); void submitAddFolder(); }}
              style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}
            >
              <input
                type="text"
                placeholder="Display name (e.g. Marketing Site)"
                autoFocus
                value={addFolderName}
                onChange={e => setAddFolderName(e.target.value)}
                style={{ flex: "1 1 200px", padding: "6px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.14)", background: "rgba(0,0,0,0.28)", color: "inherit" }}
              />
              <SmallButton disabled={addFolderBusy || !addFolderName.trim()}>
                {addFolderBusy ? "Creating…" : "Create Folder"}
              </SmallButton>
              <button type="button" className="settings-button" disabled={addFolderBusy} onClick={() => setAddFolderOpen(false)}>Cancel</button>
            </form>
          </div>
        )}

        <dialog ref={clearDialog} className="motchi-history-dialog" aria-labelledby="motchi-clear-title"
          onCancel={event=>{if(clearing)event.preventDefault();else setDeleteTarget(null)}}>
          <strong id="motchi-clear-title">
            {(deleteTarget?.id ?? activeThread)===GENERAL_THREAD_ID
              ?"Clear General Chat history?"
              :(deleteTarget?.id ?? activeThread).startsWith("agent:") ? `Clear ${deleteTarget?.title ?? activeAgentLabel} conversation history?` :`Delete “${deleteTarget?.title ?? (chatThreads.get(thread)?.title || "this chat")}”?`}
          </strong>
          <p>
            {(deleteTarget?.id ?? activeThread)===GENERAL_THREAD_ID
              ?"Saved General Chat messages will be removed from Hub and the text bubble. Agent messages and task receipts are kept."
              :(deleteTarget?.id ?? activeThread).startsWith("agent:") ? "Saved messages for this agent conversation will be removed. Agent messages and task receipts are kept." : `Saved messages, draft text, and this chat’s sidebar entry for “${deleteTarget?.title ?? (chatThreads.get(thread)?.title || "this chat")}” will be removed. The project folder, other chats, agent messages, and task receipts are kept.`}
          </p>
          <label className="wb-confirm-dont-remind">
            <input type="checkbox" checked={clearDontRemind} onChange={e => setClearDontRemind(e.target.checked)} />
            <span>Do not remind me again</span>
          </label>
          {clearError&&<p role="alert">{clearError}</p>}
          <div className="motchi-actions">
            <button type="button" autoFocus disabled={clearing} onClick={()=>{clearDialog.current?.close();setDeleteTarget(null);}}>Cancel</button>
            <button type="button" className="is-danger" disabled={clearing} onClick={()=>{
              if (clearDontRemind) {
                const tid = deleteTarget?.id ?? activeThread;
                rememberSkipNotice(tid === GENERAL_THREAD_ID || tid.startsWith("agent:") ? "clear_history" : "delete_chat");
              }
              void clearChat();
            }}>{clearing?"Removing…":(deleteTarget?.id ?? activeThread)===GENERAL_THREAD_ID?"Clear history":(deleteTarget?.id ?? activeThread).startsWith("agent:") ? "Clear history" : "Delete chat"}</button>
          </div>
        </dialog>

        <dialog ref={archiveDialog} className="motchi-history-dialog" aria-labelledby="motchi-archive-title"
          onCancel={() => setArchiveTarget(null)}>
          <strong id="motchi-archive-title">Archive “{archiveTarget?.title || "this chat"}”?</strong>
          <p>You can restore archived chats anytime from the Archived section in the sidebar.</p>
          <label className="wb-confirm-dont-remind">
            <input type="checkbox" checked={archiveDontRemind} onChange={e => setArchiveDontRemind(e.target.checked)} />
            <span>Do not remind me again</span>
          </label>
          <div className="motchi-actions">
            <button type="button" autoFocus onClick={() => { archiveDialog.current?.close(); setArchiveTarget(null); }}>Cancel</button>
            <button type="button" onClick={() => {
              const t = archiveTarget;
              if (archiveDontRemind) rememberSkipNotice("archive_chat");
              archiveDialog.current?.close();
              setArchiveTarget(null);
              if (t) void performArchiveChat(t, true);
            }}>Archive chat</button>
          </div>
        </dialog>

        <dialog ref={renameFolderDialog} className="motchi-history-dialog" aria-labelledby="motchi-rename-folder-title"
          onCancel={() => setRenameFolderTarget(null)}>
          <strong id="motchi-rename-folder-title">Rename project folder</strong>
          <form onSubmit={e => {
            e.preventDefault();
            const target = renameFolderTarget;
            const nextName = renameFolderDraft.trim();
            if (!target || !nextName) return;
            renameFolderDialog.current?.close();
            setRenameFolderTarget(null);
            void call("project_groups", { op: "rename_project", projectId: target.id, name: nextName }).then(refresh).catch(err => setIssue(String(err)));
          }}>
            <input
              type="text"
              className="wb-rename-input"
              aria-label="Project folder name"
              maxLength={80}
              autoFocus
              value={renameFolderDraft}
              onChange={e => setRenameFolderDraft(e.target.value)}
            />
            <div className="motchi-actions">
              <button type="button" onClick={() => { renameFolderDialog.current?.close(); setRenameFolderTarget(null); }}>Cancel</button>
              <button type="submit" disabled={!renameFolderDraft.trim()}>Save</button>
            </div>
          </form>
        </dialog>

        <dialog ref={deleteFolderDialog} className="motchi-history-dialog" aria-labelledby="motchi-delete-folder-title"
          onCancel={() => setDeleteFolderTarget(null)}>
          <strong id="motchi-delete-folder-title">Remove “{deleteFolderTarget?.name || "this folder"}”?</strong>
          <p>Removes this project folder from Motchi Hub&apos;s sidebar. Your files on disk under ~/Documents/Motchi Hub/ stay untouched.</p>
          <div className="motchi-actions">
            <button type="button" autoFocus onClick={() => { deleteFolderDialog.current?.close(); setDeleteFolderTarget(null); }}>Cancel</button>
            <button type="button" className="is-danger" onClick={() => {
              const target = deleteFolderTarget;
              deleteFolderDialog.current?.close();
              setDeleteFolderTarget(null);
              if (!target) return;
              if (projectId === target.id) selectChat(GENERAL_THREAD_ID, "");
              void call("project_groups", { op: "delete_project", projectId: target.id }).then(refresh).catch(err => setIssue(String(err)));
            }}>Remove folder</button>
          </div>
        </dialog>

        <dialog ref={renameDialog} className="motchi-history-dialog" aria-labelledby="motchi-rename-title"
          onCancel={event=>{if(renaming)event.preventDefault();else setRenameTarget(null)}}>
          <strong id="motchi-rename-title">Rename chat</strong>
          <form onSubmit={e=>{e.preventDefault();void submitRename();}}>
            <input
              type="text"
              className="wb-rename-input"
              aria-label="Chat title"
              maxLength={120}
              autoFocus
              disabled={renaming}
              value={renameDraft}
              onChange={e=>setRenameDraft(e.target.value)}
            />
            {renameError&&<p role="alert">{renameError}</p>}
            <div className="motchi-actions">
              <button type="button" disabled={renaming} onClick={()=>{renameDialog.current?.close();setRenameTarget(null);}}>Cancel</button>
              <button type="submit" disabled={renaming || !renameDraft.trim()}>{renaming?"Saving…":"Save"}</button>
            </div>
          </form>
        </dialog>

        {(compactBubble || tab === "Enquiries" || rightRailCollapsed) && isProjectGroup && (
          <div className="wb-top-island-wrap" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <div className="wb-agent-top-island" role="tablist" aria-label="Project team group chats">
              {currentProjectGroups.map((team, idx) => {
                const selected = groupTeamId === team.id;
                const palette = ["#a78bfa", "#38bdf8", "#f472b6", "#34d399", "#fbbf24", "#fb923c"];
                const tint = palette[idx % palette.length];
                return (
                  <button
                    key={team.id}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    className={`wb-island-pill ${selected ? "is-active" : ""}`}
                    style={{ ["--agent-color" as string]: tint }}
                    onClick={() => openProjectGroup(groupProjectId, team.id)}
                    title={team.agents?.length ? `${team.name} · Agents: ${team.agents.map(agentDisplayName).join(", ")}` : `${team.name} group chat`}
                  >
                    <Users size={12} aria-hidden="true" />
                    <span>{team.name}</span>
                    {team.agents && team.agents.length > 0 && (
                      <span style={{ fontSize: 10, opacity: 0.78 }}>({team.agents.length})</span>
                    )}
                  </button>
                );
              })}
              <button
                type="button"
                className={`wb-island-pill ${addTeamOpen ? "is-active" : ""}`}
                style={{ ["--agent-color" as string]: "#60a5fa" }}
                title="Create team group chat and sync to Orchestra"
                onClick={() => setAddTeamOpen(v => !v)}
              >
                <Plus size={12} aria-hidden="true" />
                <span>Team</span>
              </button>
            </div>
            {(() => {
              const activeGroupObj = currentProjectGroups.find(g => g.id === groupTeamId);
              const members = Array.from(new Set(["motchi", ...((activeGroupObj?.agents?.length ? activeGroupObj.agents : orchestraAgents) ?? [])]));
              return (
                <div
                  aria-label="Group chat members"
                  style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap", padding: "0 18px", fontSize: 11, color: "rgba(226,232,240,0.75)" }}
                >
                  {members.map((m, idx) => {
                    const key = m.toLowerCase();
                    const color = key === "motchi" ? "#a78bfa" : (railAgentColors[key] || "#38bdf8");
                    return (
                      <span key={key} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                        {idx > 0 && <span style={{ opacity: 0.4 }}>·</span>}
                        <span style={{ width: 6, height: 6, borderRadius: "50%", background: color, display: "inline-block" }} />
                        <span>{key === "motchi" ? "Motchi" : agentDisplayName(key)}</span>
                      </span>
                    );
                  })}
                </div>
              );
            })()}
            {addTeamOpen && (
              <form
                className="wb-coord-card"
                onSubmit={e => { e.preventDefault(); void submitAddTeam(); }}
                style={{ margin: "0 18px", padding: "10px 12px", display: "flex", flexDirection: "column", gap: 8 }}
              >
                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <input
                    type="text"
                    placeholder="New team name (syncs with Orchestra)"
                    maxLength={40}
                    value={addTeamName}
                    autoFocus
                    onChange={e => setAddTeamName(e.target.value)}
                    style={{ flex: "1 1 180px", padding: "5px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.18)", background: "rgba(0,0,0,0.35)", color: "inherit", fontSize: 12 }}
                  />
                  <SmallButton disabled={addTeamBusy || !addTeamName.trim()}>{addTeamBusy ? "Creating…" : "Create & Sync"}</SmallButton>
                  <button type="button" className="settings-button" onClick={() => { setAddTeamOpen(false); setAddTeamAgents([]); }}>Cancel</button>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  <span style={{ fontSize: 11, opacity: 0.7 }}>Select agents:</span>
                  {Array.from(new Set([...orchestraAgents, "codex", "claude", "antigravity", "hermes", "cursor", "deepseek", "opencode"])).map(agentId => {
                    const key = agentId.toLowerCase();
                    const picked = addTeamAgents.includes(key);
                    const color = railAgentColors[key] || "#60a5fa";
                    return (
                      <button
                        key={key}
                        type="button"
                        className={`wb-island-pill ${picked ? "is-active" : ""}`}
                        style={{ ["--agent-color" as string]: color, padding: "2px 9px", fontSize: 11 }}
                        onClick={() => setAddTeamAgents(prev => prev.includes(key) ? prev.filter(a => a !== key) : [...prev, key])}
                      >
                        <span>{picked ? "✓ " : ""}{agentDisplayName(key)}</span>
                      </button>
                    );
                  })}
                </div>
              </form>
            )}
          </div>
        )}
        {(compactBubble || tab === "Enquiries" || rightRailCollapsed) && !isProjectGroup && (
          <div className="wb-top-island-wrap">
            <div ref={topIslandRef} className="wb-agent-top-island" role="tablist" aria-label="Conversation agents" onKeyDown={handleIslandKeyDown}>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "Enquiries" && activeAgentKey === "motchi"}
                tabIndex={activeAgentKey === "motchi" ? 0 : -1}
                className={`wb-island-pill ${tab === "Enquiries" && activeAgentKey === "motchi" ? "is-active" : ""}`}
                style={{ ["--agent-color" as string]: "#a78bfa" }}
                data-island-agent="motchi"
                onClick={() => selectAgentConversation("motchi")}
                title="Motchi · Reachable now"
              >
                <span className="wb-island-dot" style={{ background: "#22c55e" }} aria-hidden="true" />
                <span>Motchi</span>
              </button>
              {islandAgents.map(agentName => {
                const key = agentName.toLowerCase();
                const color = railAgentColors[key] || "#60a5fa";
                const dot = agentDotStatus(agentName);
                const selected = tab === "Enquiries" && activeAgentKey === key;
                return (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    tabIndex={selected || !islandOrder.includes(activeAgentKey) ? 0 : -1}
                    className={`wb-island-pill ${selected ? "is-active" : ""}`}
                    style={{ ["--agent-color" as string]: color }}
                    data-island-agent={key}
                    key={agentName}
                    onClick={() => selectAgentConversation(key)}
                    title={dot.label}
                  >
                    <span className="wb-island-dot" style={{ background: dot.color }} aria-hidden="true" />
                    <span>{agentDisplayName(agentName)}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div
          ref={transcript}
          className="transcript-scroll"
          onScroll={e => {
            const area = e.currentTarget;
            followTranscript.current = area.scrollHeight - area.scrollTop - area.clientHeight < 48;
          }}
        >
          <div className={`transcript-inner ${tab === "Skills" || tab === "Checklist" || tab === "Orchestra" ? "is-full-gallery" : ""}`}>
            {(issue || snapshotIssue) && <p role="alert" className="motchi-issue">{issue || snapshotIssue}</p>}

            {tab === "Skills" && (
              <div className="inline-gallery-wrap">
                <SkillLibraryContent
                  packages={false}
                  attachment={{ selected: selectedSkills, toggle: toggleSkill }}
                  returnToChat={() => setTab("Enquiries")}
                  github={githubSkillsApi}
                />
              </div>
            )}

            {tab === "Checklist" && (
              <div className="inline-gallery-wrap">
                <ProjectChecklistsContent
                  projects={data.projects}
                  activeId={project?.id}
                  initialId={checklistProject}
                  activate={activateProject}
                  manage={() => setTab("Overview")}
                  returnToChat={() => setTab("Enquiries")}
                />
              </div>
            )}

            {tab === "Overview" && (
              <>
                <TaskComposer projects={data.projects} routing={data.routing} call={call} refresh={refresh} openAgents={() => openPage?.("agents")} showMessages={() => setTab("Paper planes")} />
                <h3>Team workflow</h3>
                {(data.workflows || []).map(w => (
                  <Card key={w.id}>
                    <div className="motchi-project">
                      <strong>{w.text}</strong>
                      <p>Development → Review → Fix → Verify</p>
                      <p role="status">{w.phase} · {w.target.agent} · {w.status}</p>
                      {w.issue && <p>{w.issue}</p>}
                      {w.history.slice(-2).map((h, i) => <p key={i}>{h.phase}: {h.summary}</p>)}
                      {!["completed", "cancelled"].includes(w.status) && <SmallButton onClick={() => void call("cancel_workflow", { id: w.id }).then(refresh)}>Stop next handoffs</SmallButton>}
                    </div>
                  </Card>
                ))}
                <h3>Project progress</h3>
                {!data.projects.length && <Footnote>Add a project folder, then connect its agents with the bundled Motchi skill/MCP settings.</Footnote>}
                {(project ? [project] : data.projects).map(p => (
                  <Card key={p.id}>
                    <div className="motchi-project">
                      <strong>{p.name}</strong>
                      <p>{p.progress.total === null ? "Current progress unavailable" : `${p.progress.completed} / ${p.progress.total} recorded steps`} · {p.progress.scope === "request" ? "Current task" : "Overall project"}</p>
                      {p.progress.percent !== null && <progress max={100} value={p.progress.percent} />}
                      <ul>{p.remaining.slice(0, 6).map(t => <li key={t.id}>{t.title} <small>· {t.status}</small></li>)}</ul>
                    </div>
                  </Card>
                ))}
                <div className="motchi-actions">
                  <input aria-label="Project folder" placeholder="Full project folder path" value={folder} onChange={e => setFolder(e.target.value)} />
                  <SmallButton disabled={!folder.trim()} onClick={() => void call("register", { path: folder }).then(() => { setFolder(""); return refresh(); }).catch(e => setIssue(String(e)))}>Add project</SmallButton>
                </div>
                <h3>Latest agent replies</h3>
                {Object.entries(data.replies || {}).map(([id, r]) => <Card key={id}><div className="motchi-project"><strong>{r.source}</strong><p className="motchi-body">{r.text}</p></div></Card>)}
                <div className="motchi-updates">
                  <h3>Agent updates</h3>
                  {[...(data.messages || []), ...(data.notices || [])].sort((a, b) => (Date.parse(b.at || "") || 0) - (Date.parse(a.at || "") || 0)).slice(0, 30).map(n => <p key={n.id}><strong>{n.source}</strong> {n.text || n.message || n.title || "Agent activity updated"}</p>)}
                </div>
                <Footnote>Recorded progress is evidence supplied by agents, not a release certification. Voice is available only in the qualified Mac companion.</Footnote>
              </>
            )}

            {tab === "Orchestra" && (
              <Orchestra
                teams={data.orchestraTeams ?? []}
                runs={data.workflows ?? []}
                projects={data.projects}
                project={railProject?.id}
                agents={orchestraAgents}
                planes={data.planes}
                tasks={data.taskProgress ?? []}
                call={call}
                refresh={refresh}
                openOverview={() => setTab("Overview")}
              />
            )}

            {tab === "Mailbox" && (() => {
              const friends = data.hubAccount?.friends ?? [];
              const activeFriend = friends.find(f => f.id === selectedFriendId) ?? null;
              return (
                <div style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: 720 }}>
                  <Card>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        {data.hubAccount?.avatarUrl && (
                          <img src={data.hubAccount.avatarUrl} alt="" style={{ width: 32, height: 32, borderRadius: "50%" }} />
                        )}
                        <div>
                          <strong style={{ display: "block" }}>
                            {data.hubAccount?.signedIn
                              ? `${data.hubAccount.handle || data.hubAccount.githubLogin} (@${data.hubAccount.githubLogin})`
                              : "GitHub Account Sign-in"}
                          </strong>
                          <span style={{ fontSize: 11, opacity: 0.72 }}>
                            {data.hubAccount?.signedIn
                              ? `${data.hubAccount.os || "Desktop"} · Cross-OS GitHub Sync ready`
                              : "Sign in with GitHub to connect friends across macOS, Windows, and Linux"}
                          </span>
                        </div>
                      </div>
                      {data.hubAccount?.signedIn ? (
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <SmallButton onClick={() => void runHubAccount("sync_friends")}>
                            <RefreshCw size={12} aria-hidden="true" /> Sync
                          </SmallButton>
                          <SmallButton onClick={() => void runHubAccount("sign_out")}>Sign out</SmallButton>
                        </div>
                      ) : (
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <SmallButton onClick={() => void runHubAccount("github_detect")}>
                            Sign in with GitHub
                          </SmallButton>
                          <SmallButton onClick={() => {
                            setShowTokenInput(true);
                            window.open("https://github.com/settings/tokens/new?description=Motchi%20Hub%20Friends&scopes=gist,read:user", "_blank", "noopener,noreferrer");
                          }}>
                            Open GitHub ↗
                          </SmallButton>
                          <SmallButton onClick={() => setShowTokenInput(v => !v)}>
                            Paste Token
                          </SmallButton>
                        </div>
                      )}
                    </div>
                    {!data.hubAccount?.signedIn && showTokenInput && (
                      <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
                        <input
                          type="password"
                          placeholder="Paste GitHub token (with gist scope)"
                          value={githubTokenInput}
                          onChange={e => setGithubTokenInput(e.target.value)}
                          style={{ flex: "1 1 220px", padding: "6px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.15)", background: "rgba(0,0,0,0.28)", color: "inherit" }}
                        />
                        <SmallButton disabled={!githubTokenInput.trim()} onClick={() => void runHubAccount("github_sign_in", { token: githubTokenInput })}>
                          Connect
                        </SmallButton>
                      </div>
                    )}
                    {accountStatus && <Footnote>{accountStatus}</Footnote>}
                  </Card>

                  <div className="wb-agent-top-island" role="tablist" aria-label="Mailbox tabs" style={{ alignSelf: "flex-start" }}>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={mailboxTab === "friends"}
                      className={`wb-island-pill ${mailboxTab === "friends" ? "is-active" : ""}`}
                      style={{ ["--agent-color" as string]: "#34d399" }}
                      onClick={() => setMailboxTab("friends")}
                    >
                      <Users size={12} aria-hidden="true" />
                      <span>Friends ({friends.length})</span>
                    </button>
                    <button
                      type="button"
                      role="tab"
                      aria-selected={mailboxTab === "connections"}
                      className={`wb-island-pill ${mailboxTab === "connections" ? "is-active" : ""}`}
                      style={{ ["--agent-color" as string]: "#38bdf8" }}
                      onClick={() => setMailboxTab("connections")}
                    >
                      <Plus size={12} aria-hidden="true" />
                      <span>Connections</span>
                    </button>
                  </div>

                  {mailboxTab === "connections" && (
                    <>
                      <Card>
                        <strong style={{ display: "block", marginBottom: 4 }}>Your Cross-OS Friend Invite Code</strong>
                        <Footnote>Share this code with friends on macOS, Windows, or Linux so they can check your AI agent status, chat, hand off work, or share folders.</Footnote>
                        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginTop: 8 }}>
                          <code style={{ padding: "5px 10px", borderRadius: 8, background: "rgba(255,255,255,0.08)", fontSize: 12, wordBreak: "break-all" }}>
                            {data.hubAccount?.shareCode || data.hubAccount?.mailboxId || "Sign in with GitHub first"}
                          </code>
                          <SmallButton onClick={() => { navigator.clipboard?.writeText(data.hubAccount?.shareCode || data.hubAccount?.mailboxId || "").catch(() => {}); setAccountStatus("Invite code copied"); }}>
                            <Copy size={12} aria-hidden="true" /> Copy
                          </SmallButton>
                        </div>
                      </Card>

                      <Card>
                        <strong style={{ display: "block", marginBottom: 6 }}>Add a Friend</strong>
                        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                          <input
                            type="text"
                            placeholder="Friend name (optional)"
                            value={contactName}
                            onChange={e => setContactName(e.target.value)}
                            style={{ flex: "1 1 140px", padding: "7px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.15)", background: "rgba(0,0,0,0.28)", color: "inherit" }}
                          />
                          <input
                            type="text"
                            placeholder="Friend invite code (motchi-gh:user:gist) or @github"
                            value={contactMailbox}
                            onChange={e => setContactMailbox(e.target.value)}
                            style={{ flex: "2 1 220px", padding: "7px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.15)", background: "rgba(0,0,0,0.28)", color: "inherit" }}
                          />
                          <SmallButton
                            disabled={!contactMailbox.trim()}
                            onClick={() => void runHubAccount("add_friend", { name: contactName, inviteCode: contactMailbox })}
                          >
                            Add Friend
                          </SmallButton>
                        </div>
                        {!!friends.length && (
                          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 12 }}>
                            {friends.map(f => (
                              <div key={f.id} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, padding: "8px 10px", borderRadius: 10, background: "rgba(255,255,255,0.04)", flexWrap: "wrap" }}>
                                <div>
                                  <strong>{f.name}</strong>
                                  {f.githubLogin && <span style={{ opacity: 0.7, fontSize: 12 }}> @{f.githubLogin}</span>}
                                  <span style={{ marginLeft: 8, fontSize: 11, opacity: 0.65 }}>{f.os || "Cross-OS"}</span>
                                </div>
                                <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                                  <SmallButton onClick={() => void runHubAccount("toggle_trusted", { friendId: f.id })}>
                                    <ShieldCheck size={12} aria-hidden="true" /> {f.trusted ? "Trusted" : "Approval only"}
                                  </SmallButton>
                                  <SmallButton onClick={() => { setSelectedFriendId(f.id); setMailboxTab("friends"); }}>Chat</SmallButton>
                                  <SmallButton onClick={() => void runHubAccount("remove_friend", { friendId: f.id })}>Remove</SmallButton>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}
                      </Card>
                    </>
                  )}

                  {mailboxTab === "friends" && (
                    activeFriend ? (
                      <Card>
                        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, marginBottom: 10, flexWrap: "wrap" }}>
                          <div>
                            <strong>{activeFriend.name}</strong>
                            {activeFriend.githubLogin && <span style={{ opacity: 0.7, fontSize: 12 }}> @{activeFriend.githubLogin}</span>}
                            <span style={{ marginLeft: 8, fontSize: 11, opacity: 0.7 }}>{activeFriend.os || "Cross-OS"}</span>
                          </div>
                          <div style={{ display: "flex", gap: 6 }}>
                            <SmallButton onClick={() => void runHubAccount("sync_friends")}><RefreshCw size={12} aria-hidden="true" /> Refresh</SmallButton>
                            <SmallButton onClick={() => setSelectedFriendId("")}>Back to Friends</SmallButton>
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
                          <span style={{ fontSize: 11, opacity: 0.7 }}>Friend&apos;s AI Agents:</span>
                          {(activeFriend.agents?.length ?? 0) > 0 ? activeFriend.agents!.map(a => (
                            <span key={a.id} className="wb-island-pill" style={{ ["--agent-color" as string]: a.status === "online" ? "#22c55e" : "#fbbf24", padding: "1px 8px", fontSize: 11 }}>
                              <span className="wb-island-dot" style={{ background: a.status === "online" ? "#22c55e" : "#fbbf24" }} />
                              <span>{agentDisplayName(a.id)} · {a.status}</span>
                            </span>
                          )) : <span style={{ fontSize: 11, opacity: 0.55 }}>No agent status synced yet</span>}
                        </div>

                        <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 280, overflowY: "auto", padding: "8px 0", borderTop: "1px solid rgba(255,255,255,0.08)", borderBottom: "1px solid rgba(255,255,255,0.08)" }}>
                          {(activeFriend.messages ?? []).length === 0 && (
                            <Footnote>No messages yet. Say hi, hand off work to one of their agents, or share a project folder.</Footnote>
                          )}
                          {(activeFriend.messages ?? []).map(m => (
                            <div
                              key={m.id}
                              style={{
                                alignSelf: m.direction === "outgoing" ? "flex-end" : "flex-start",
                                maxWidth: "85%",
                                padding: "8px 11px",
                                borderRadius: 10,
                                background: m.direction === "outgoing" ? "rgba(139, 92, 246, 0.22)" : "rgba(255,255,255,0.06)",
                              }}
                            >
                              <div style={{ fontSize: 11, opacity: 0.72, marginBottom: 3 }}>
                                <strong>{m.from || "Friend"}</strong>
                                {m.kind === "handoff" && ` · Work Handoff${m.agent ? ` → ${agentDisplayName(m.agent)}` : ""}`}
                                {m.kind === "share_folder" && ` · Shared Folder: ${m.folderName || "Project"}`}
                              </div>
                              <div style={{ fontSize: 13, whiteSpace: "pre-wrap" }}>{m.text}</div>
                              {m.direction !== "outgoing" && m.kind !== "chat" && m.status === "pending" && (
                                <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
                                  <SmallButton onClick={() => void runHubAccount("respond_handoff", { friendId: activeFriend.id, messageId: m.id, decision: "accept" })}>
                                    Accept{m.kind === "share_folder" ? " & Save Folder" : ""}
                                  </SmallButton>
                                  <SmallButton onClick={() => void runHubAccount("respond_handoff", { friendId: activeFriend.id, messageId: m.id, decision: "decline" })}>
                                    Decline
                                  </SmallButton>
                                </div>
                              )}
                              {m.status && m.status !== "sent" && m.status !== "pending" && (
                                <div style={{ fontSize: 10, opacity: 0.65, marginTop: 3 }}>Status: {m.status}</div>
                              )}
                            </div>
                          ))}
                        </div>

                        <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 10 }}>
                          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                            {(["chat", "handoff", "share_folder"] as const).map(k => (
                              <button
                                key={k}
                                type="button"
                                className={`wb-island-pill ${friendActionKind === k ? "is-active" : ""}`}
                                style={{ ["--agent-color" as string]: k === "chat" ? "#a78bfa" : k === "handoff" ? "#38bdf8" : "#34d399", fontSize: 11 }}
                                onClick={() => setFriendActionKind(k)}
                              >
                                {k === "chat" ? "Message" : k === "handoff" ? "Hand off Work" : <><FolderInput size={11} aria-hidden="true" /> Share Folder</>}
                              </button>
                            ))}
                            {friendActionKind === "handoff" && (
                              <select
                                value={friendTargetAgent}
                                onChange={e => setFriendTargetAgent(e.target.value)}
                                style={{ padding: "3px 8px", borderRadius: 8, background: "rgba(0,0,0,0.35)", color: "inherit", border: "1px solid rgba(255,255,255,0.16)", fontSize: 11 }}
                              >
                                <option value="">Any agent</option>
                                {(activeFriend.agents?.length ? activeFriend.agents.map(a => a.id) : ["codex", "claude", "antigravity", "hermes"]).map(a => (
                                  <option key={a} value={a}>{agentDisplayName(a)}</option>
                                ))}
                              </select>
                            )}
                            {friendActionKind === "share_folder" && (
                              <select
                                value={friendShareProjectId}
                                onChange={e => setFriendShareProjectId(e.target.value)}
                                style={{ padding: "3px 8px", borderRadius: 8, background: "rgba(0,0,0,0.35)", color: "inherit", border: "1px solid rgba(255,255,255,0.16)", fontSize: 11 }}
                              >
                                <option value="">Choose project folder…</option>
                                {data.projects.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                              </select>
                            )}
                          </div>
                          <div style={{ display: "flex", gap: 8 }}>
                            <input
                              type="text"
                              placeholder={friendActionKind === "chat" ? `Message ${activeFriend.name}…` : friendActionKind === "handoff" ? "Describe the work to hand off…" : "Optional note for shared folder…"}
                              value={friendDraft}
                              onChange={e => setFriendDraft(e.target.value)}
                              onKeyDown={e => {
                                if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                                  const canSendFriend = friendActionKind === "share_folder" ? Boolean(friendShareProjectId) : Boolean(friendDraft.trim());
                                  if (!canSendFriend) return;
                                  e.preventDefault();
                                  void runHubAccount("send_friend_message", {
                                    friendId: activeFriend.id,
                                    kind: friendActionKind,
                                    text: friendDraft,
                                    agent: friendTargetAgent,
                                    projectId: friendShareProjectId,
                                  });
                                }
                              }}
                              style={{ flex: 1, padding: "7px 10px", borderRadius: 8, border: "1px solid rgba(255,255,255,0.15)", background: "rgba(0,0,0,0.28)", color: "inherit" }}
                            />
                            <SmallButton
                              disabled={friendActionKind === "share_folder" ? !friendShareProjectId : !friendDraft.trim()}
                              onClick={() => void runHubAccount("send_friend_message", {
                                friendId: activeFriend.id,
                                kind: friendActionKind,
                                text: friendDraft,
                                agent: friendTargetAgent,
                                projectId: friendShareProjectId,
                              })}
                            >
                              <Send size={12} aria-hidden="true" /> Send
                            </SmallButton>
                          </div>
                        </div>
                      </Card>
                    ) : (
                      <Card>
                        <strong style={{ display: "block", marginBottom: 6 }}>Friends List</strong>
                        {friends.length === 0 ? (
                          <Footnote>No friends connected yet. Open the Connections tab to copy your invite code or add a friend.</Footnote>
                        ) : (
                          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                            {friends.map(f => (
                              <button
                                key={f.id}
                                type="button"
                                onClick={() => setSelectedFriendId(f.id)}
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  justifyContent: "space-between",
                                  gap: 10,
                                  padding: "10px 12px",
                                  borderRadius: 10,
                                  border: "1px solid rgba(255,255,255,0.1)",
                                  background: "rgba(255,255,255,0.04)",
                                  color: "inherit",
                                  cursor: "pointer",
                                  textAlign: "left",
                                }}
                              >
                                <div>
                                  <strong>{f.name}</strong>
                                  {f.githubLogin && <span style={{ opacity: 0.7, fontSize: 12 }}> @{f.githubLogin}</span>}
                                  <div style={{ fontSize: 11, opacity: 0.68, marginTop: 2 }}>
                                    {f.os || "Cross-OS"} · {f.agents?.length ? f.agents.map(a => `${agentDisplayName(a.id)} (${a.status})`).join(", ") : "Click to chat or sync status"}
                                  </div>
                                </div>
                                <ChevronRight size={14} aria-hidden="true" />
                              </button>
                            ))}
                          </div>
                        )}
                      </Card>
                    )
                  )}

                  <Card>
                    <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                      <nav aria-label="Motchi workspace" style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <SmallButton onClick={() => setTab("Paper planes")}>Paper planes</SmallButton>
                        <SmallButton onClick={() => setTab("Overview")}>Overview</SmallButton>
                        {openPage && <SmallButton onClick={() => openPage("agents")}>Agents &amp; roles</SmallButton>}
                      </nav>
                      {Object.keys(dontRemind).length > 0 && (
                        <SmallButton onClick={() => { setDontRemind({}); localStorage.removeItem("motchi-dont-remind"); setAccountStatus("Confirmation reminders reset"); }}>
                          Reset reminders
                        </SmallButton>
                      )}
                    </div>
                  </Card>
                </div>
              );
            })()}

            {tab === "Enquiries" && (
              <>
                {activeAgentKey === "motchi" && !data.provider.codex && !(data.routing as Record<string, unknown> | undefined)?.brainAgent && <p className="motchi-muted">Connect Codex or select a Motchi Brain in Settings → Companion.</p>}
                {data.chatViews?.[activeThread]?.memo && <details><summary>Conversation memo</summary><p className="motchi-body">{data.chatViews[activeThread].memo}</p></details>}
                {data.chatViews?.[activeThread]?.compressionIssue && <Footnote>{data.chatViews[activeThread].compressionIssue}</Footnote>}
                {compactStatusByThread[activeThread] && <p role="status" className={`wb-compact-status is-${compactStatusByThread[activeThread].status}`}>{compactStatusByThread[activeThread].text}</p>}
                <div className="transcript-lanes" role="log" aria-label="Conversation transcript">
                  {isProjectGroup && (() => {
                    const currentGroupTeam = currentProjectGroups.find(g => g.id === groupTeamId);
                    const memberSet = new Set((currentGroupTeam?.agents ?? []).map(a => a.toLowerCase()));
                    const teamPlanes = memberSet.size > 0
                      ? data.planes.filter(p => p.project === groupProjectId && (memberSet.has((p.from_agent || "").toLowerCase()) || memberSet.has((p.to_agent || "").toLowerCase()))).slice(0, 12).reverse()
                      : [];
                    if (teamPlanes.length === 0 && turns.length === 0) {
                      return (
                        <div className="wb-group-empty">
                          <strong>{currentGroupTeam?.name || "Group"} Chat</strong>
                          <p>
                            {currentGroupTeam?.agents?.length
                              ? `Members: ${currentGroupTeam.agents.map(a => agentDisplayName(a)).join(" · ")}`
                              : "No messages yet in this group chat."}
                          </p>
                          <span>Start a separate conversation for this team below.</span>
                        </div>
                      );
                    }
                    if (teamPlanes.length === 0) return null;
                    return (
                      <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 10 }}>
                        {teamPlanes.map(p => {
                          const sender = agentDisplayName(p.from_agent || "Agent");
                          const recipient = agentDisplayName(p.to_agent || "team");
                          const dot = railAgentColors[(p.from_agent || "").toLowerCase()] || "#38bdf8";
                          const compactBody = (p.body || "").replace(/\s+/g, " ").trim();
                          const summary = compactBody.length > 180 ? `${compactBody.slice(0, 177)}…` : compactBody;
                          return (
                            <div className="msg-row side-left" key={`group-plane-${p.id}`}>
                              <div className="msg-head">
                                <strong className="msg-author is-motchi">
                                  <span className="motchi-lane-dot" style={{ background: dot }} />
                                  {sender}
                                </strong>
                              </div>
                              <p className="msg-content motchi-body" style={{ fontSize: 13 }}>
                                <strong style={{ opacity: 0.85 }}>{recipient}, </strong>
                                {summary}
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    );
                  })()}
                  {turns.map((e) => {
                    const isTurnWorking =
                      e.status === "thinking" ||
                      Boolean(e.awaitingAnswer) ||
                      (Boolean(e.chatHandoff) &&
                        e.deliveryStatus !== "replied" &&
                        !["result", "failure", "blocked", "timeout", "cancelled"].includes(e.chatHandoff?.wakeStatus || "") &&
                        (!e.answer || e.answer.startsWith("Waiting for ")));
                    const replyAuthor = activeAgentKey !== "motchi"
                      ? activeAgentLabel
                      : (e.chatHandoff?.agent && e.deliveryStatus === "replied" ? `Motchi · ${e.chatHandoff.agent}` : "Motchi");
                    const replyDotColor = activeAgentKey !== "motchi"
                      ? (railAgentColors[activeAgentKey] || "#60a5fa")
                      : undefined;
                    const inlineNativeDraft = e.nativeHandoff?.operationId
                      ? data.queue.find(row => row.id === e.nativeHandoff!.operationId && row.status === "draft")
                      : undefined;
                    return (
                    <article className="motchi-transcript-turn" key={e.id}>
                      <div className="msg-row side-right motchi-user-turn">
                        <div className="msg-head">
                          <time className="msg-time">{messageTime(e.created)}</time>
                          {parseRecognizedSlashCommand(e.question) && <span className="wb-wake-pill is-result">/{parseRecognizedSlashCommand(e.question)}</span>}
                          <strong className="msg-author">You</strong>
                        </div>
                        <p className="msg-content motchi-body">{e.question}</p>
                        {!!e.attachments?.length && (
                          <div className="wb-turn-attachments" aria-label="Message attachments">
                            {e.attachments.map((att, idx) => (
                              <div className="wb-turn-att-card" key={att.id || `${att.name}-${idx}`}>
                                {att.previewDataUrl ? <img className="wb-turn-att-img" src={att.previewDataUrl} alt={att.name} /> : <FileText size={14} aria-hidden="true" />}
                                <span>{att.name}</span>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                      <div className="msg-row side-left">
                        <div className="msg-head"><strong className="msg-author is-motchi"><span className="motchi-lane-dot" style={replyDotColor ? { background: replyDotColor } : undefined} />{replyAuthor}</strong><time className="msg-time">{messageTime(e.created)}</time></div>
                        {(isTurnWorking || freshTurnsRef.current.has(e.id)) && (
                          <ThinkingBlock
                            turnId={e.id}
                            thinking={isTurnWorking}
                            startedAt={e.created ? e.created * 1000 : undefined}
                            statusText={(e.id === live?.row?.id ? live.statusText : undefined) || (isTurnWorking ? e.chatHandoff?.wakeReason : undefined)}
                            author={replyAuthor}
                            hasAnswer={Boolean(e.answer) && !isTurnWorking}
                          />
                        )}
                        {(() => {
                          if (isTurnWorking) freshTurnsRef.current.add(e.id);
                          const isFresh = freshTurnsRef.current.has(e.id);
                          return (
                            <p className="msg-content motchi-body" aria-busy={isTurnWorking}>
                              {e.answer ? (
                                <StreamingReplyBody
                                  text={e.answer}
                                  thinking={isTurnWorking}
                                  animateFresh={isFresh}
                                  onRevealed={() => {
                                    if (!isTurnWorking) freshTurnsRef.current.delete(e.id);
                                  }}
                                />
                              ) : isTurnWorking ? (
                                <span style={{ opacity: 0.72 }}>
                                  {(e.id === live?.row?.id ? live.statusText : undefined) || "Thinking…"}
                                  <span aria-hidden="true" className="motchi-stream-cursor" />
                                </span>
                              ) : (
                                e.status
                              )}
                              {e.status === "cancelled" && <small> (Stopped)</small>}
                            </p>
                          );
                        })()}
                        {e.chatHandoff && (
                          <div className="wb-handoff-status">
                            <span className={`wb-wake-pill is-${e.chatHandoff.wakeStatus || "queued"}`}>
                              {wakeLabel(e.chatHandoff.wakeStatus)}
                            </span>
                            {e.coordination?.readSourceMode && (
                              <span className="wb-coord-meta">
                                {e.coordination.readSourceMode === "fixture" ? "Fixture source" : "Live source"}
                                {typeof e.coordination.confidence === "number" ? ` · ${Math.round(e.coordination.confidence * 100)}% confidence` : ""}
                              </span>
                            )}
                            {e.chatHandoff.wakeReason && e.deliveryStatus !== "replied" && e.chatHandoff.wakeStatus !== "result" && e.chatHandoff.wakeStatus !== "agent_acknowledged" && (
                              <span className="wb-wake-note">{e.chatHandoff.wakeReason}</span>
                            )}
                            {e.chatHandoff.wakeAction && e.chatHandoff.wakeStatus === "failure" && (
                              <Footnote>{e.chatHandoff.wakeAction}</Footnote>
                            )}
                          </div>
                        )}
                        {!e.chatHandoff && e.nativeHandoff && (
                          <div className="wb-handoff-status">
                            <span className={`wb-wake-pill ${e.deliveryStatus === "replied" ? "is-result" : e.deliveryStatus === "blocked" || e.deliveryStatus === "uncertain" ? "is-failure" : "is-waiting_idle"}`}>
                              {e.nativeHandoff.label || e.nativeHandoff.agent} · {e.nativeHandoff.status || e.deliveryStatus || "queued"}
                            </span>
                          </div>
                        )}
                        {inlineNativeDraft && (
                          <div className="wb-coord-card">
                            <QueueCard row={inlineNativeDraft} wake={wakeByOp.get(inlineNativeDraft.id)} call={call} refresh={refresh} onSend={launchPaperPlaneFlight} />
                          </div>
                        )}
                        {!e.chatHandoff && e.chatWorkflow && (
                          <div className="wb-handoff-status">
                            <span className={`wb-wake-pill ${e.deliveryStatus === "replied" ? "is-result" : e.deliveryStatus === "blocked" ? "is-failure" : "is-waiting_idle"}`}>
                              {e.deliveryStatus === "replied" ? "Completed" : e.deliveryStatus === "blocked" ? "Blocked" : `${e.chatWorkflow.phase || "Running"} · ${e.chatWorkflow.agent || "team"}`}
                            </span>
                          </div>
                        )}
                        {e.slashResult && (
                          <div className="wb-coord-card">
                            <div className="wb-coord-meta">
                              <span className="wb-wake-pill is-result">/{e.slashResult.command}</span>
                              {e.slashResult.passes === 2 && <span> · 2-pass verified</span>}
                              {e.slashResult.mode === "interview" && <span> · Q&amp;A interview</span>}
                            </div>
                            {e.slashResult.canSaveChecklist && !!e.slashResult.steps?.length && (() => {
                              const st = slashApplyStatus[`${e.id}:checklist`];
                              return (
                                <div className="wb-coord-actions">
                                  <SmallButton
                                    disabled={st?.state === "pending" || st?.state === "done"}
                                    onClick={() => void runSlashApply(`${e.id}:checklist`, {
                                      action: "save_checklist",
                                      command: e.slashResult!.command,
                                      projectId: e.slashResult!.projectId || projectId || undefined,
                                      steps: e.slashResult!.steps,
                                    })}
                                  >
                                    {st?.label || `Save ${e.slashResult.steps.length} step${e.slashResult.steps.length === 1 ? "" : "s"} to Checklist`}
                                  </SmallButton>
                                </div>
                              );
                            })()}
                            {e.slashResult.canSaveSkill && e.slashResult.skillName && (() => {
                              const st = slashApplyStatus[`${e.id}:skill`];
                              return (
                                <div className="wb-coord-actions">
                                  <SmallButton
                                    disabled={st?.state === "pending" || st?.state === "done"}
                                    onClick={() => void runSlashApply(`${e.id}:skill`, {
                                      action: "save_skill",
                                      skillName: e.slashResult!.skillName,
                                      description: e.slashResult!.description,
                                      content: e.slashResult!.content,
                                    })}
                                  >
                                    {st?.label || `Save "${e.slashResult.skillName}" to Skill Library`}
                                  </SmallButton>
                                </div>
                              );
                            })()}
                            {e.slashResult.command === "teamwork" && !!e.slashResult.dispatches?.length && (
                              <div className="wb-coord-actions">
                                {e.slashResult.dispatches.map((d, di) => {
                                  const dk = `${e.id}:plane:${d.agent}:${di}`;
                                  const st = slashApplyStatus[dk];
                                  return (
                                    <SmallButton
                                      key={dk}
                                      disabled={!d.reachable || st?.state === "pending" || st?.state === "done"}
                                      onClick={() => void runSlashApply(dk, {
                                        action: "dispatch_paper_plane",
                                        agent: d.agent,
                                        text: d.task,
                                        projectId: e.slashResult!.projectId || projectId || undefined,
                                      })}
                                    >
                                      {st?.label || (d.reachable ? `Send Paper Plane → ${agentDisplayName(d.agent)}` : `${agentDisplayName(d.agent)} (offline)`)}
                                    </SmallButton>
                                  );
                                })}
                              </div>
                            )}
                          </div>
                        )}
                        {e.pendingFolder && e.deliveryStatus === "awaiting_confirmation" && (
                          <div className="wb-coord-card">
                            <div className="wb-coord-meta">
                              Subfolder: <strong>{e.pendingFolder.name}</strong> · Root: <code className="wb-coord-path">{e.pendingFolder.rootPath}</code>
                            </div>
                            <div className="wb-coord-actions">
                              <SmallButton disabled={asking} onClick={() => void ask(undefined, { text: `Confirm folder ${e.pendingFolder!.name}`, confirmFolder: { token: e.pendingFolder!.token, action: "confirm" } })}>
                                Confirm &amp; create folder
                              </SmallButton>
                              <SmallButton disabled={asking} onClick={() => void ask(undefined, { text: `Cancel folder ${e.pendingFolder!.name}`, confirmFolder: { token: e.pendingFolder!.token, action: "cancel" } })}>
                                Cancel
                              </SmallButton>
                            </div>
                          </div>
                        )}
                        {e.pendingRoute?.choices?.length && (e.deliveryStatus === "needs_choice" || e.deliveryStatus === "awaiting_confirmation") && (
                          <div className="wb-coord-card">
                            {typeof e.pendingRoute.confidence === "number" && (
                              <div className="wb-coord-meta">Calibrated routing confidence: {Math.round(e.pendingRoute.confidence * 100)}%</div>
                            )}
                            <div className="wb-coord-actions">
                              {e.pendingRoute.choices.map((choice, idx) => (
                                <SmallButton
                                  key={`${choice.label}-${idx}`}
                                  disabled={asking}
                                  onClick={() => void ask(undefined, {
                                    text: choice.label,
                                    routeChoice: {
                                      token: e.pendingRoute!.token,
                                      action: choice.action || "confirm",
                                      agent: choice.agent,
                                      qualifier: choice.qualifier,
                                      projectId: choice.projectId,
                                      kind: choice.kind,
                                      destinationId: choice.destinationId,
                                      mailboxId: choice.mailboxId,
                                    },
                                  })}
                                >
                                  {choice.label}
                                </SmallButton>
                              ))}
                            </div>
                          </div>
                        )}
                        {e.pendingAction?.kind === "hermes_bootstrap" && (
                          <div className="wb-coord-actions">
                            <SmallButton disabled={hermesActionBusy} onClick={() => void bootstrapHermes(e.pendingAction)}>
                              {hermesActionBusy ? "Checking in Hermes…" : (e.pendingAction.label || "Check in Hermes via gateway")}
                            </SmallButton>
                          </div>
                        )}
                        {e.undoAction?.kind === "checklist" && (
                          <div className="wb-coord-actions">
                            <SmallButton onClick={() => void undoChecklist(e.undoAction!)}>
                              {e.undoAction.label || "Undo"}
                            </SmallButton>
                          </div>
                        )}
                        {e.projectTransition && (
                          <div className="wb-coord-actions">
                            <SmallButton onClick={() => openLinkedProject({
                              projectId: e.projectTransition!.projectId,
                              projectName: e.projectTransition!.projectName,
                              projectPath: e.projectTransition!.projectPath,
                              threadId: e.projectTransition!.targetThread,
                              turnId: e.projectTransition!.targetTurnId,
                            }, e.projectTransition!.targetAgent)}>
                              Open {e.projectTransition.projectName} turn
                            </SmallButton>
                          </div>
                        )}
                        {!e.projectTransition && e.linkedProject && (
                          <div className="wb-coord-actions">
                            <SmallButton onClick={() => openLinkedProject(e.linkedProject!, "motchi")}>
                              Open {e.linkedProject.projectName} conversation
                            </SmallButton>
                          </div>
                        )}
                        {e.sourceTransition && (
                          <div className="wb-coord-actions">
                            <SmallButton onClick={() => selectChat(e.sourceTransition!.sourceThread, "", "motchi")}>
                              Back to General Chat
                            </SmallButton>
                          </div>
                        )}
                        {e.coordination?.mode === "folder_created" && e.projectId && e.projectName && (
                          <div className="wb-coord-actions">
                            <SmallButton onClick={() => activateProject(e.projectId!)}>
                              Open {e.projectName} chat
                            </SmallButton>
                          </div>
                        )}
                        {!!e.coordination?.trace?.length && (
                          <details className="wb-trace-details" open={!e.coordination.traceCollapsed}>
                            <summary>Coordination steps ({e.coordination.trace.length})</summary>
                            <ul className="wb-trace-list">
                              {e.coordination.trace.map((item, idx) => (
                                <li className="wb-trace-item" key={`${item.step}-${idx}`}>
                                  <strong>{item.step}</strong>
                                  {item.agent ? ` · ${item.agent}` : ""}
                                  {item.status ? ` (${item.status})` : ""}
                                  {item.detail ? `: ${item.detail}` : ""}
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                        {!isTurnWorking && e.answer && (
                          <div className="wb-turn-actions" style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>
                            <button
                              type="button"
                              className="wb-turn-action-btn"
                              style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
                              onClick={() => {
                                if (!navigator.clipboard?.writeText) {
                                  setIssue("Clipboard access is unavailable in this host.");
                                  return;
                                }
                                void navigator.clipboard.writeText(e.answer).then(() => {
                                  setCopiedTurnId(e.id);
                                  window.setTimeout(() => setCopiedTurnId(cur => cur === e.id ? "" : cur), 1800);
                                }, () => {
                                  setIssue("Could not copy answer to clipboard.");
                                });
                              }}
                            >
                              {copiedTurnId === e.id ? <Check size={12} aria-hidden="true" /> : <Copy size={12} aria-hidden="true" />}
                              <span>{copiedTurnId === e.id ? "Copied" : "Copy"}</span>
                            </button>
                            {e.regenerable && (
                              <button
                                type="button"
                                className="wb-turn-action-btn"
                                style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
                                disabled={asking || Boolean(active)}
                                onClick={() => {
                                  void ask(e);
                                }}
                              >
                                <RotateCcw size={12} aria-hidden="true" />
                                <span>Regenerate</span>
                              </button>
                            )}
                            <button
                              type="button"
                              className="wb-turn-action-btn"
                              style={{ display: "inline-flex", alignItems: "center", gap: 4 }}
                              onClick={() => {
                                if (speakingTurnId === e.id) {
                                  stopMotchiSpeech();
                                  setSpeakingTurnId("");
                                } else {
                                  setSpeakingTurnId(e.id);
                                  const vc = loadVoiceConfig((data.routing as { voiceConfig?: Partial<MotchiVoiceConfig> } | undefined)?.voiceConfig);
                                  void speakMotchiText(e.answer, activeAgentKey, vc, () => {
                                    setSpeakingTurnId(cur => cur === e.id ? "" : cur);
                                  });
                                }
                              }}
                            >
                              {speakingTurnId === e.id ? <VolumeX size={12} aria-hidden="true" /> : <Volume2 size={12} aria-hidden="true" />}
                              <span>{speakingTurnId === e.id ? "Stop" : "Speak"}</span>
                            </button>
                          </div>
                        )}
                      </div>
                    </article>
                  );})}
                  {data.queue.filter(row => (draftsByChat[activeThread] ?? []).includes(row.id)).map(row => (
                    <div className="msg-row side-left" key={`${row.id}:${row.revision}`}>
                      <strong className="msg-author is-motchi">Motchi</strong>
                      {row.status === "draft" && <p>Send this task to {row.target.label}?</p>}
                      <QueueCard row={row} wake={wakeByOp.get(row.id)} call={call} refresh={refresh} onSend={launchPaperPlaneFlight} />
                    </div>
                  ))}
                </div>
                {turns.length > 0 && (
                  <details key={`${activeThread}:${historyVersion}`} onToggle={e => {
                    if (e.currentTarget.open) void call("chat_archive", { thread: activeThread }).then(v => setArchive(prev => ({ ...prev, [activeThread]: {version:historyVersion,rows:v as Enquiry[]} }))).catch(x => setIssue(String(x)));
                  }}>
                    <summary>Local history</summary>
                    {(archive[activeThread]?.version===historyVersion ? archive[activeThread].rows : []).map(e => <p className="motchi-body" key={e.id}>{e.question}{"\n"}{e.answer}</p>)}
                  </details>
                )}
              </>
            )}

            {tab === "Paper planes" && (
              <>
                <Footnote>Draft and edit instructions here. Sending to a native chat queues the next turn; a cooperative mailbox is picked up at the agent’s next safe check. Neither interrupts its current task.</Footnote>
                <label>Destination<select aria-label="Destination" value={target} onChange={e => setTarget(e.target.value)}><option value="">Choose a connected agent/chat</option>{targets.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}</select></label>
                {!targets.length && <p>No reachable destination. Connect the agent’s native Motchi Hub plugin or open its Motchi MCP mailbox. Browser sign-in alone does not enable messaging.</p>}
                <label>Additional instruction<textarea aria-label="Additional instruction" value={text} onChange={e => { composerRevision.current++; setText(e.target.value); localStorage.setItem("motchi-workbench-composer", JSON.stringify(e.target.value)); }} placeholder="Add this detail to the task…" /></label>
                <SmallButton disabled={busy || !text.trim() || !targets.some(t => t.id === target)} onClick={() => void add()}>Save editable draft</SmallButton>
                {data.queue.map(r => <QueueCard key={`${r.id}:${r.revision}`} row={r} wake={wakeByOp.get(r.id)} call={call} refresh={refresh} onSend={launchPaperPlaneFlight} />)}
                <h3>Agent task proposals</h3>
                {(data.proposals || []).map(p => <ProposalCard key={p.id + ":" + p.status} row={p} call={call} refresh={refresh} />)}
                <h3>Agent-to-agent paper planes</h3>
                {data.planes.map(p => {
                  const wake = wakeByPlane.get(p.id);
                  const cap = data.wakeCapabilities?.find(c => c.agent === p.to_agent);
                  const cleared = wake?.status === "result" || wake?.status === "agent_acknowledged";
                  return (
                    <Card key={p.id}>
                      <div className="motchi-queue-card">
                        <div className="motchi-line">
                          <Plane /><strong>{p.from_agent} → {p.to_agent}</strong>
                          <span>{p.status}</span>
                          {wake && <span className={`wb-wake-pill is-${wake.status}`}>{wakeLabel(wake.status)}</span>}
                        </div>
                        <p className="motchi-body">{p.body}</p>
                        {!wake && p.status === "queued" && cap?.wakeSupported && (
                          <div className="motchi-actions">
                            <SmallButton disabled={busy} onClick={() => void call("enroll_wake", { plane_id: p.id }).then(refresh)}>Enable idle wake</SmallButton>
                          </div>
                        )}
                        {wake?.reason && !cleared && <p className="wb-wake-note">{wake.reason}</p>}
                        {wake?.recommendedAction && wake.status === "failure" && <Footnote>{wake.recommendedAction}</Footnote>}
                        {wake?.replyBody && <p className="motchi-body">{wake.replyBody}</p>}
                      </div>
                    </Card>
                  );
                })}
                {!!data.wakeCapabilities?.length && (
                  <details className="wb-capabilities-panel">
                    <summary>Idle wake capabilities by agent ({data.wakeCapabilities.filter(c => c.liveVerified).length} live verified / {data.wakeCapabilities.filter(c => c.wakeSupported).length} route-capable / {data.wakeCapabilities.length} total)</summary>
                    <div className="wb-cap-list">
                      {data.wakeCapabilities.map(cap => {
                        const statusLabel = cap.liveVerified
                          ? "Live verified"
                          : cap.wakeSupported
                            ? (cap.qualificationStatus === "host_contract_only" ? "Host contract (unverified live)" : "Plugin conditional (unverified live)")
                            : (cap.qualificationStatus === "unverified_observer_only" ? "Observer only (needs adapter)" : "Needs adapter");
                        const pillClass = cap.liveVerified ? "is-agent_acknowledged" : cap.wakeSupported ? "is-waiting_idle" : "is-failure";
                        return (
                          <div className="wb-cap-row" key={cap.agent}>
                            <div className="wb-cap-head">
                              <strong>{cap.name}</strong>
                              <span className={`wb-wake-pill ${pillClass}`}>{statusLabel}</span>
                              <span className="wb-cap-meta">{cap.wakeMechanism}</span>
                            </div>
                            <p className="wb-wake-note">{cap.notes}</p>
                          </div>
                        );
                      })}
                    </div>
                  </details>
                )}
              </>
            )}
          </div>
        </div>

        {tab === "Enquiries" && overlay === "Attach" && (
          <div className="wb-inline-skill-drawer" role="region" aria-label="Attach skills and packages">
            <div className="wb-inline-skill-drawer-head">
              <strong>Attach Skills &amp; Packages</strong>
              <button type="button" className="mini-tool-btn" aria-label="Close skills drawer" onClick={() => setOverlay(null)}>
                <X size={14} aria-hidden="true" />
              </button>
            </div>
            <div className="wb-inline-skill-drawer-body">
              <SkillLibraryContent
                packages={false}
                attachment={{ selected: selectedSkills, toggle: toggleSkill }}
                github={githubSkillsApi}
              />
            </div>
          </div>
        )}

        {tab === "Enquiries" && (
          <form className="composer-wrap" onSubmit={e => { e.preventDefault(); void submitMessage(); }}>
            {attachmentError && <p className="wb-attachment-error" role="alert">{attachmentError}</p>}
            {false && activeAgentKey === "antigravity" && draftSlashCommand && !(draftSlashCommand === "compact" && question.trim().toLowerCase() === "/compact" && currentAttachments.length === 0) && (
              <div className="wb-slash-destination">
                {slashTargets.length > 0 ? (
                  <label>
                    Antigravity
                    <select
                      aria-label="Antigravity action destination"
                      value={slashDestination?.id ?? ""}
                      onChange={event => {
                        const destination = slashTargets.find(entry => entry.id === event.target.value);
                        if (destination) {
                          setSlashSelectionByThread(prev => ({ ...prev, [activeThread]: { id: destination.id, project: destination.project } }));
                          setSlashFeedbackByThread(prev => {
                            const next = { ...prev };
                            delete next[activeThread];
                            return next;
                          });
                        }
                      }}
                    >
                      <option value="" disabled>Choose conversation</option>
                      {slashTargets.map(dest => <option key={dest.id} value={dest.id}>{dest.label}</option>)}
                    </select>
                  </label>
                ) : (
                  <span>Open an Antigravity conversation in {project?.name || "a registered project folder"}.</span>
                )}
                {draftSlashCommand === "btw" && (
                  <button type="button" className="mini-tool-btn" title="Copy action" aria-label="Copy action" onClick={() => void copySlashDraft()}>
                    <Copy size={14} aria-hidden="true" />
                  </button>
                )}
              </div>
            )}
            {btwCardByThread[activeThread] && (
              <div className="wb-coord-card" role="status" aria-live="polite">
                <div className="wb-coord-meta">
                  <span className="wb-wake-pill is-result">/btw</span>
                  <span> · Ephemeral side answer (not added to main context)</span>
                  <button
                    type="button"
                    className="mini-tool-btn"
                    style={{ marginLeft: "auto" }}
                    onClick={() => setBtwCardByThread(prev => { const next = { ...prev }; delete next[activeThread]; return next; })}
                  >
                    Dismiss
                  </button>
                </div>
                <p className="motchi-body" style={{ margin: "6px 0 0" }}>{btwCardByThread[activeThread].answer}</p>
              </div>
            )}
            {slashFeedback && (
              <p
                className={`wb-slash-feedback is-${slashFeedback.tone}`}
                role={slashFeedback.tone === "info" ? "status" : "alert"}
                aria-live={slashFeedback.tone === "info" ? "polite" : "assertive"}
              >
                {slashFeedback.text}
              </p>
            )}
            <div className="composer-shell">
              {slashMenuVisible && (
                <div
                  ref={slashListboxRef}
                  id={SLASH_LISTBOX_ID}
                  className="wb-slash-menu"
                  role="listbox"
                  aria-label="Motchi slash actions"
                >
                  {filteredSlashActions.map((action, idx) => {
                    const selected = idx === safeSlashIndex;
                    return (
                      <div
                        key={action.name}
                        id={`wb-slash-opt-${action.name}`}
                        className={`wb-slash-option${selected ? " is-selected" : ""}`}
                        role="option"
                        aria-selected={selected}
                        onMouseEnter={() => setSlashIndex(idx)}
                        onMouseDown={e => e.preventDefault()}
                        onClick={() => selectSlashAction(action.name)}
                      >
                        <span className="wb-slash-cmd">/{action.name}</span>
                        <span className="wb-slash-desc">{action.label}</span>
                      </div>
                    );
                  })}
                </div>
              )}
              {currentAttachments.length > 0 && (
                <div className="wb-attachment-tray" aria-label="Draft attachments">
                  {currentAttachments.map(att => (
                    <div className="wb-att-chip" key={att.id}>
                      {att.previewDataUrl
                        ? <img className="wb-att-thumb" src={att.previewDataUrl} alt={att.name} />
                        : <FileText size={16} aria-hidden="true" />}
                      <div className="wb-att-meta">
                        <span className="wb-att-name" title={att.name}>{att.name}</span>
                        <span className="wb-att-size">{formatByteSize(att.size)}</span>
                      </div>
                      <button className="wb-att-remove" type="button" aria-label={`Remove ${att.name}`} onClick={() => removeAttachment(att.id)}>
                        <X size={12} aria-hidden="true" />
                      </button>
                    </div>
                  ))}
                </div>
              )}
              <textarea
                ref={composerInputRef}
                className="composer-input"
                rows={1}
                aria-label={activeAgentKey === "motchi" ? "Message Motchi" : `Message ${activeAgentLabel}`}
                aria-haspopup="listbox"
                aria-autocomplete="list"
                aria-expanded={slashMenuVisible}
                aria-controls={slashMenuVisible ? SLASH_LISTBOX_ID : undefined}
                aria-activedescendant={slashMenuVisible && activeSlashAction ? `wb-slash-opt-${activeSlashAction.name}` : undefined}
                placeholder=""
                value={question}
                onChange={e => updateQuestion(e.target.value)}
                onBlur={() => { setSlashMenuOpen(false); setSlashIndex(0); }}
                onKeyDown={e => {
                  if (e.nativeEvent.isComposing || e.keyCode === 229) return;
                  if (slashMenuVisible) {
                    if (e.key === "ArrowDown") {
                      e.preventDefault();
                      setSlashIndex(prev => (prev + 1) % filteredSlashActions.length);
                      return;
                    }
                    if (e.key === "ArrowUp") {
                      e.preventDefault();
                      setSlashIndex(prev => (prev - 1 + filteredSlashActions.length) % filteredSlashActions.length);
                      return;
                    }
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      if (activeSlashAction) selectSlashAction(activeSlashAction.name);
                      return;
                    }
                    if (e.key === "Escape") {
                      e.preventDefault();
                      setSlashMenuOpen(false);
                      setSlashIndex(0);
                      return;
                    }
                  }
                  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void submitMessage(); }
                }}
              />
              <div className="composer-toolbar">
                <div className="toolbar-left">
                  <input
                    ref={fileInputRef}
                    type="file"
                    multiple
                    accept={WB_ATTACHMENT_ACCEPT}
                    aria-label="Choose files or images"
                    hidden
                    onChange={e => {
                      if (e.target.files?.length) void addFileList(e.target.files, activeThread);
                      e.target.value = "";
                    }}
                  />
                  <button
                    className="mini-tool-btn"
                    type="button"
                    aria-label="Attach files or images"
                    title="Attach files or images"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <Plus size={15} aria-hidden="true" />
                  </button>
                  <button
                    className="mini-tool-btn"
                    type="button"
                    aria-label="Attach Skill"
                    title="Attach skills & packages"
                    onClick={() => setOverlay(o => o === "Attach" ? null : "Attach")}
                  >
                    <Sparkles size={14} aria-hidden="true" />
                  </button>
                </div>
                <div className="composer-inline-skills" aria-label="Selected skills">
                  {selectedSkills.map(name => (
                    <span key={name} className="mini-skill-pill">
                      <Sparkles size={10} aria-hidden="true" />
                      <span className="mini-label" title={name}>{name}</span>
                      <button className="mini-x" type="button" aria-label={`Remove ${name}`} onClick={() => toggleSkill(name)}>
                        <X size={10} aria-hidden="true" />
                      </button>
                    </span>
                  ))}
                </div>
                <div className="toolbar-right">
                  {!compactBubble && voiceAvailable && (
                    <>
                      <button
                        className="mini-tool-btn"
                        title="Open Motchi voice"
                        aria-label="Open Motchi voice"
                        type="button"
                        onClick={() => void requestRef.current("motchi.open", {}).catch(e => setIssue(String(e)))}
                      >
                        <Mic size={14} aria-hidden="true" />
                      </button>
                      <button
                        className="mini-tool-btn is-live-voice"
                        title="Live voice with Motchi"
                        aria-label="Live voice with Motchi"
                        type="button"
                        onClick={() => void requestRef.current("motchi.open", {}).catch(e => setIssue(String(e)))}
                      >
                        <AudioLines size={14} aria-hidden="true" />
                      </button>
                    </>
                  )}
                  {active ? (
                    <button className="send-btn" type="button" title="Stop response" aria-label="Stop response" disabled={active.status === "stopping" || !!stopping} onClick={() => void stop()}>
                      <Square size={14} aria-hidden="true" />
                    </button>
                  ) : (
                    <button className="send-btn" type="submit" title={activeAgentKey === "motchi" ? "Ask Motchi" : `Send to ${activeAgentLabel}`} aria-label={activeAgentKey === "motchi" ? "Ask Motchi" : `Send to ${activeAgentLabel}`} disabled={asking || slashBusy || clearing || compactingThread === activeThread || uncertainSlashLocked || (!question.trim() && currentAttachments.length === 0)} aria-busy={asking || slashBusy || compactingThread === activeThread}>
                      <ArrowUp size={15} aria-hidden="true" />
                    </button>
                  )}
                </div>
              </div>
            </div>
            {selectedSkills.length > 0 && <p className="composer-footnote" role="status">Runtime skill delivery unavailable</p>}
          </form>
        )}
      </section>

      <aside id="motchi-agents-rail" className="agents-rail" aria-label="Assigned agents and project progress" aria-hidden={rightRailCollapsed || undefined}>
        <div className="rail-header">
          <div className="mrt-segmented" role="tablist" aria-label="Right rail mode">
            <button
              type="button"
              role="tab"
              aria-selected={rightRailMode === "map"}
              className={rightRailMode === "map" ? "active" : ""}
              onClick={() => {
                setRightRailMode("map");
                try { localStorage.setItem("motchi-chat-right-rail-mode", JSON.stringify("map")); } catch {}
                void call("orch_map_snapshot", { project_id: railProject?.id || "" })
                  .then((snap) => setOrchSnapshot(snap as OrchMapSnapshot))
                  .catch(() => {});
              }}
            >
              Map
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={rightRailMode === "agents"}
              className={rightRailMode === "agents" ? "active" : ""}
              onClick={() => {
                setRightRailMode("agents");
                try { localStorage.setItem("motchi-chat-right-rail-mode", JSON.stringify("agents")); } catch {}
              }}
            >
              Agents ({totalAssignedCount})
            </button>
          </div>
          <div className="rail-header-actions">
            {rightRailMode === "map" && (
              <button
                type="button"
                className={`mrt-expand-btn ${railWide ? "active" : ""}`}
                onClick={() => {
                  const next = !railWide;
                  setRailWide(next);
                  try { localStorage.setItem("motchi-chat-rail-wide", JSON.stringify(next)); } catch {}
                }}
              >
                {railWide ? "Compact ↔" : "Expand ↔"}
              </button>
            )}
            <button type="button" className="rail-close-btn" title="Hide assigned agents" aria-label="Hide assigned agents panel" onClick={toggleRightRail}>
              <ChevronRight size={13} aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="agents-scroll">
          {rightRailMode === "map" ? (
            <MrtAgentMap
              projectId={railProject?.id || ""}
              projectName={railProject?.name || "General tasks"}
              snapshot={orchSnapshot}
              teams={(data.orchestraTeams ?? [])
                .filter((t) => !railProject?.id || t.project === railProject.id)
                .map((t) => {
                  const members = Array.from(new Set(Object.values(t.roles || {}).filter(Boolean)));
                  return {
                    id: t.id,
                    name: t.name,
                    leaderAgent: t.roles?.planning || members[0] || "motchi",
                    members: members.length ? members : ["motchi"],
                  };
                })}
              fallbackAssignments={assignments}
              railWide={railWide}
              onResolveGate={async (gate, answer) => {
                await call("orch_gate_resolve", { gate_id: gate.gate_id, answer });
                const snap = await call("orch_map_snapshot", { project_id: railProject?.id || "" });
                setOrchSnapshot(snap as OrchMapSnapshot);
              }}
              onReconcileDispatch={async (station) => {
                if (!station.dispatchId) return;
                await call("orch_dispatch_reconcile", { dispatch_id: station.dispatchId, outcome: "failed" });
                const snap = await call("orch_map_snapshot", { project_id: railProject?.id || "" });
                setOrchSnapshot(snap as OrchMapSnapshot);
              }}
            />
          ) : (<>
          {assignments.map(task => {
            const known = task.percent !== null && !task.stale;
            const name = task.agent.replace(/^./, letter => letter.toUpperCase());
            const key = task.agent.toLowerCase();
            const accent = railAgentColors[key] || "#34d399";
            const selected = tab === "Enquiries" && activeAgentKey === key;
            return (
              <button
                type="button"
                className={`agent-item ${selected ? "is-active" : ""}`}
                data-rail-agent={key}
                aria-pressed={selected}
                key={task.id}
                title={task.title}
                onClick={() => selectAgentConversation(key, { toggleToMotchi: true })}
              >
                <span className="ring-wrap" role={known ? "progressbar" : undefined} aria-label={`${task.title} step progress`} aria-valuenow={known ? task.percent ?? undefined : undefined}>
                  <svg className="ring-svg" viewBox="0 0 34 34" aria-hidden="true">
                    <circle className={known ? "ring-track" : "ring-unknown"} cx="17" cy="17" r="14" />
                    {known && !!task.percent && <circle className="ring-progress" cx="17" cy="17" r="14" pathLength="100" stroke={accent} strokeDasharray={`${task.percent} 100`} />}
                  </svg>
                  <span className="ring-monogram">{railMonograms[key] ?? name.slice(0, 2).toUpperCase()}</span>
                </span>
                <span className="agent-info">
                  <span className="agent-top-line">
                    <strong className="agent-name">{name}</strong>
                    <span className="agent-step-label">{known ? `${task.completed}/${task.total}` : "Unknown"}</span>
                  </span>
                  <span className="agent-role">{teamRolesByAgent(task.agent) || task.title}</span>
                  <span className="agent-meta-line">
                    <span className="agent-meta-dot" style={{ background: known ? accent : "#666c7a" }} />
                    {known ? taskState[task.status] || task.status : "Progress unknown"}
                  </span>
                </span>
              </button>
            );
          })}

          {teamAgentList
            .filter(agentName => !assignments.some(t => t.agent.toLowerCase() === agentName.toLowerCase()))
            .map(agentName => {
              const key = agentName.toLowerCase();
              const accent = railAgentColors[key] || "#60a5fa";
              const connected = orchestraAgents.includes(agentName);
              const selected = tab === "Enquiries" && activeAgentKey === key;
              return (
                <button
                  type="button"
                  className={`rail-team-agent-row ${selected ? "is-active" : ""}`}
                  data-rail-agent={key}
                  aria-pressed={selected}
                  key={agentName}
                  onClick={() => selectAgentConversation(key, { toggleToMotchi: true })}
                  title={`Open ${agentDisplayName(agentName)} conversation`}
                >
                  <span className="ring-wrap">
                    <svg className="ring-svg" viewBox="0 0 34 34" aria-hidden="true">
                      <circle className="ring-unknown" cx="17" cy="17" r="14" style={{ stroke: connected ? accent : undefined }} />
                    </svg>
                    <span className="ring-monogram">{railMonograms[key] ?? agentName.slice(0, 2).toUpperCase()}</span>
                  </span>
                  <span className="agent-info">
                    <span className="agent-top-line">
                      <strong className="agent-name">{agentDisplayName(agentName)}</strong>
                      <span className="agent-step-label is-unknown">Team</span>
                    </span>
                    <span className="agent-role">{teamRolesByAgent(agentName)}</span>
                    <span className="rail-status-pill" style={{ color: connected ? "#6ee7b7" : undefined }}>
                      {connected ? "Connected" : "Configured"}
                    </span>
                  </span>
                </button>
              );
            })}

          {totalAssignedCount === 0 && <p className="motchi-muted rail-empty-note">No agents assigned yet</p>}

          {availableDesktopAgents.length > 0 && (
            <div className="rail-available-section">
              <div className="rail-subhead">
                <h2 className="rail-title">Available Agents</h2>
                <span className="rail-count">{availableDesktopAgents.length} ready</span>
              </div>
              {availableDesktopAgents.map(agentName => {
                const key = agentName.toLowerCase();
                const color = railAgentColors[key] || "#22d3ee";
                const status = agentRouteStatusBadge(agentName);
                const selected = tab === "Enquiries" && activeAgentKey === key;
                return (
                  <div className={`rail-avail-card ${selected ? "is-active" : ""}`} data-rail-agent={key} key={agentName} title={status.detail}>
                    <button
                      type="button"
                      className="rail-avail-select"
                      aria-pressed={selected}
                      aria-label={`Open ${agentDisplayName(agentName)} conversation`}
                      onClick={() => selectAgentConversation(key, { toggleToMotchi: true })}
                    >
                      <span className="rail-chip-dot" style={{ background: color, boxShadow: `0 0 6px ${color}88` }} aria-hidden="true" />
                      <div className="rail-chip-text">
                        <strong className="rail-chip-name">{agentDisplayName(agentName)}</strong>
                        <span className="rail-chip-meta">{status.label}</span>
                      </div>
                    </button>
                    <button type="button" className="rail-add-btn" onClick={() => setTab("Orchestra")} aria-label={`Add ${agentName} in Orchestra`}>
                      + Add
                    </button>
                  </div>
                );
              })}
            </div>
          )}
          </>)}
        </div>

        {railProject && (
          <div className="checklist-footer">
            <h2 className="rail-title">Project Checklist</h2>
            <button type="button" className="checklist-link-btn" onClick={() => showChecklistView(railProject.id)}>
              <span>
                <span className="checklist-path">{railProject.name}/CHECKLIST.md</span>
                <span className="checklist-sub">
                  {railProject.progress.percent != null
                    ? `${railProject.progress.percent}% finished · Open 3-col board`
                    : railProject.progress.total != null
                      ? `${railProject.progress.completed} of ${railProject.progress.total} steps · Open board`
                      : "Open 3-col board"}
                </span>
              </span>
              <ChevronRight size={13} aria-hidden="true" />
            </button>
          </div>
        )}
      </aside>

      <div ref={flightLayerRef} className="wb-flight-layer" aria-hidden="true" />

      {overlay === "Task" && inspectedTask && (
        <GalleryDialog kind="assignment" title="Assignment" close={() => setOverlay(null)}>
          <div className="gallery-scroll"><TaskProgressCard task={inspectedTask} project={railProject?.name} /></div>
        </GalleryDialog>
      )}
    </div>
  );
}
