/* Live ?preview=1 Mock-RPC adapter for the REAL React Motchi Hub app.
 * Lets Desktop, Bubble, Group Chat, MRT Map, 3D Code Map, Fork/Split, and Settings
 * run in Chrome via Vite HMR (<100ms) with zero Tauri/Cargo build or throwaway HTML prototypes. */

const DEMO_PROJECTS = [
  {
    id: "proj-motchi-hub",
    name: "Motchi Hub",
    path: "/Users/demo/Motchi",
    revision: 12,
    updated: Date.now() / 1000,
    coverage: {},
    progress: { percent: 84, completed: 16, total: 19 },
  },
  {
    id: "proj-mobile-client",
    name: "Motchi Mobile",
    path: "/Users/demo/Motchi-Mobile",
    revision: 3,
    updated: Date.now() / 1000 - 3600,
    coverage: {},
    progress: { percent: 35, completed: 4, total: 11 },
  },
];

const DEMO_STATE: Record<string, unknown> = {
  engine: "motchi-core-rust-preview",
  version: "0.24.1",
  projects: DEMO_PROJECTS,
  projectThreads: {
    "proj-motchi-hub": "group:proj-motchi-hub:coding",
    "proj-mobile-client": "group:proj-mobile-client:general",
  },
  projectGroups: {
    "proj-motchi-hub": [
      { id: "general", name: "General", agents: ["codex", "claude"] },
      { id: "coding", name: "Coding", agents: ["codex", "claude", "hermes"] },
      { id: "design", name: "Design", agents: ["antigravity", "claude"] },
    ],
    "proj-mobile-client": [
      { id: "general", name: "General", agents: ["codex"] },
    ],
  },
  orchestraTeams: [
    {
      id: "team-core",
      project: "proj-motchi-hub",
      name: "Rust Core Squad",
      roles: { planning: "claude", coding: "codex", review: "hermes", testing: "antigravity" },
    },
  ],
  chatViews: {
    general: {
      thread: "general",
      title: "General chat",
      pinned: true,
      unread: false,
      archived: false,
      projectId: null,
      updated: Date.now() / 1000,
      tokenCount: 412,
      contextPercent: 18,
      turns: [
        {
          id: "turn-gen-1",
          thread: "general",
          question: "Check Motchi Hub v0.24.6 status",
          answer: "Motchi Hub is running 100% in-process Rust (`motchi-core`) with the restored Dec 29 warm-graphite workbench, borderless parallel-run cards, and Husky-only companion.",
          status: "answered",
          agent: "motchi",
          created: Date.now() / 1000 - 180,
          result: { engine: "motchi-core-rust", tokens: 412 },
        },
      ],
    },
    "agent-chat:claude": {
      thread: "agent-chat:claude",
      title: "Claude",
      pinned: false,
      unread: false,
      archived: false,
      projectId: null,
      updated: Date.now() / 1000 - 90,
      tokenCount: 220,
      contextPercent: 9,
      turns: [
        {
          id: "turn-claude-1",
          thread: "agent-chat:claude",
          question: "Confirm dedicated thread isolation",
          answer: "You are chatting with Claude in the dedicated persisted thread `agent-chat:claude`. Context stays separate from Motchi general chat.",
          status: "answered",
          agent: "claude",
          created: Date.now() / 1000 - 90,
          result: { engine: "motchi-core-rust", tokens: 220 },
        },
      ],
    },
    "agent-chat:codex": {
      thread: "agent-chat:codex",
      title: "Codex",
      pinned: false,
      unread: false,
      archived: false,
      projectId: null,
      updated: Date.now() / 1000 - 120,
      tokenCount: 0,
      turns: [],
    },
    "agent-chat:hermes": {
      thread: "agent-chat:hermes",
      title: "Hermes",
      pinned: false,
      unread: false,
      archived: false,
      projectId: null,
      updated: Date.now() / 1000 - 45,
      tokenCount: 16,
      turns: [
        {
          id: "turn-hermes-1",
          thread: "agent-chat:hermes",
          question: "Reply with only the single word PONG.",
          answer: "PONG",
          status: "answered",
          created: Date.now() / 1000 - 45,
          result: { engine: "motchi-core-rust", tokens: 16 },
        },
      ],
    },
    "chat-recent-1": {
      thread: "chat-recent-1",
      title: "Quick scratch chat",
      pinned: false,
      unread: false,
      archived: false,
      projectId: null,
      updated: Date.now() / 1000 - 240,
      tokenCount: 0,
      turns: [],
    },
    "project:proj-motchi-hub:main": {
      thread: "project:proj-motchi-hub:main",
      title: "Motchi Hub · Main Group",
      pinned: true,
      unread: false,
      archived: false,
      projectId: "proj-motchi-hub",
      updated: Date.now() / 1000 - 30,
      tokenCount: 680,
      contextPercent: 34,
      turns: [
        {
          id: "turn-grp-1",
          thread: "project:proj-motchi-hub:main",
          question: "@codex @claude verify per-project isolation for CodeGraph3D and MRT Map",
          answer: "All checks passed cleanly across `motchi-core` and the Dec 29 workbench.",
          status: "answered",
          created: Date.now() / 1000 - 60,
          agentRuns: [
            {
              runId: "run-codex-1",
              agent: "codex",
              title: "Parallel thinking",
              phase: "done",
              hasStructuredWork: true,
              elapsedSec: 1.8,
              sources: 2,
              tokens: 340,
              branches: [
                {
                  id: "b1",
                  title: "Inspect context & constraints",
                  state: "done",
                  elapsedSec: 0.7,
                  summary: "Scoped to proj-motchi-hub; 0 cross-project edges",
                  steps: [
                    { id: "s1", toolKind: "search", label: "Check code_graph_snapshot filter", state: "done" },
                    { id: "s2", toolKind: "doc", label: "Verify project_id isolation contract", state: "done" },
                  ],
                },
                {
                  id: "b2",
                  title: "Synthesize verified reply",
                  state: "done",
                  elapsedSec: 1.1,
                  summary: "Confirmed zero leaked edges across worktrees",
                  steps: [
                    { id: "s3", toolKind: "calc", label: "Audit edge endpoints against project nodes", state: "done" },
                    { id: "s4", toolKind: "terminal", label: "Run isolation self-check", state: "done" },
                  ],
                },
              ],
              answer: "`code_graph_snapshot` filters strictly by `project_id` and returns 0 cross-project edges.",
            },
            {
              runId: "run-claude-1",
              agent: "claude",
              title: "Parallel thinking",
              phase: "done",
              hasStructuredWork: true,
              elapsedSec: 2.1,
              sources: 2,
              tokens: 340,
              branches: [
                {
                  id: "b1",
                  title: "Inspect context & constraints",
                  state: "done",
                  elapsedSec: 0.8,
                  summary: "Verified MrtAgentMap & checklist props",
                  steps: [
                    { id: "s1", toolKind: "search", label: "Read MrtAgentMap station filter", state: "done" },
                    { id: "s2", toolKind: "doc", label: "Check AgentChecklistPanel scoping", state: "done" },
                  ],
                },
                {
                  id: "b2",
                  title: "Synthesize verified reply",
                  state: "done",
                  elapsedSec: 1.3,
                  summary: "Both components strictly scoped to active project",
                  steps: [
                    { id: "s3", toolKind: "calc", label: "Cross-check projectId boundaries", state: "done" },
                  ],
                },
              ],
              answer: "Verified `MrtAgentMap` and `AgentChecklistPanel` scope strictly to the active project.",
            },
          ],
          result: { engine: "motchi-core-rust", tokens: 680 },
        },
      ],
    },
    "motchi-general-chat": {
      thread: "motchi-general-chat",
      title: "General chat",
      pinned: true,
      unread: false,
      archived: false,
      projectId: null,
      updated: Date.now() / 1000,
      tokenCount: 412,
      turns: [
        {
          id: "turn-gen-1",
          thread: "motchi-general-chat",
          question: "Check Motchi Hub v0.24.1 status",
          answer: "Motchi Hub is running 100% in-process Rust (`motchi-core`), Husky-only companion, with local voice removed.",
          status: "answered",
          created: Date.now() / 1000 - 180,
          result: { engine: "motchi-core-rust", tokens: 412 },
        },
      ],
    },
    "group:proj-motchi-hub:coding": {
      thread: "group:proj-motchi-hub:coding",
      title: "Motchi Hub · Coding",
      pinned: true,
      unread: false,
      archived: false,
      projectId: "proj-motchi-hub",
      updated: Date.now() / 1000 - 30,
      tokenCount: 680,
      turns: [
        {
          id: "turn-grp-1",
          thread: "group:proj-motchi-hub:coding",
          question: "@codex @claude verify per-project isolation for CodeGraph3D and MRT Map",
          answer: "**@codex**: `code_graph_snapshot` filters strictly by `project_id` and returns 0 cross-project edges.\n\n**@claude**: Verified `DecisionLedgerPanel` and `MrtAgentMap` reject foreign `project_id` payloads.",
          status: "answered",
          created: Date.now() / 1000 - 60,
          result: { engine: "motchi-core-rust", tokens: 680 },
        },
      ],
    },
  },
  enquiries: [],
  queue: [],
  proposals: [],
  questions: [],
  messages: [],
  mailboxes: [],
  planes: [],
  workflows: [],
  wakes: [],
  wakeActions: [],
  wakeCapabilities: { supported: true, engine: "rust" },
  wakeSessions: [],
  hermesGateway: { readyForPickup: true },
  hermesPickups: [],
  agentRoutes: {
    codex: { agent: "codex", reachable: true, transport: "codex_cli", blocker: null },
    claude: { agent: "claude", reachable: true, transport: "claude_cli", blocker: null },
    hermes: { agent: "hermes", reachable: true, transport: "local_hermes", blocker: null },
    antigravity: { agent: "antigravity", reachable: true, transport: "native_session", blocker: null },
  },
  roles: {},
  routing: {
    brainAgent: "codex",
    coordinator: "codex",
    executionMode: "smart_safety",
    thinkingProfile: "concise_senior",
    thinkingStyle: "",
    replyStyle: "Concise, direct, verified against real code.",
    globalAgentsMd: "# Motchi Global Rules\n- Strictly isolate project maps, graphs & decisions per project.",
    connectedAgents: ["codex", "claude", "hermes", "antigravity"],
    standaloneProviders: ["codex", "claude", "hermes", "antigravity", "deepseek", "cursor", "opencode"],
  },
  taskProgress: [
    {
      id: "tp-1",
      projectId: "proj-motchi-hub",
      agent: "codex",
      status: "running",
      percent: 84,
      stale: false,
      summary: "SQLite WAL + o200k Token Engine",
      fileHint: "motchi-core/src/tokens.rs",
      updated: Date.now() / 1000,
    },
    {
      id: "tp-2",
      projectId: "proj-motchi-hub",
      agent: "claude",
      status: "verifying",
      percent: 92,
      stale: false,
      summary: "Luminous 3D Synaptic Field & isolation",
      fileHint: "ui-modules/CodeGraph3D.tsx",
      updated: Date.now() / 1000,
    },
    {
      id: "tp-3",
      projectId: "proj-motchi-hub",
      agent: "antigravity",
      status: "running",
      percent: 70,
      stale: false,
      summary: "macOS HIG Liquid Glass dark & light tokens",
      fileHint: "ui-modules/FrontDeskV3.tsx",
      updated: Date.now() / 1000,
    },
  ],
  hubAccount: { signedIn: true, email: "preview@motchi.local" },
  provider: { codex: true, claude: true, hermes: true, voice: false },
};

export function isPreviewMode(): boolean {
  try {
    return new URLSearchParams(window.location.search).get("preview") === "1";
  } catch {
    return false;
  }
}

/**
 * Intercept `/__bridge` when `?preview=1` is active so the REAL `<App>` runs in its
 * native browser mode (`isTauri() === false`), rendering FrontDeskV3 AND every real
 * Settings page (General, Display / Notch vs Simple, Agents & API Linking, Companion,
 * Device Connection, Updates) with zero Tauri/Cargo build needed.
 */
export function installPreviewTauriShim(): void {
  if (!isPreviewMode()) return;
  const w = window as unknown as { __motchiPreviewFetchPatched?: boolean };
  if (w.__motchiPreviewFetchPatched) return;
  w.__motchiPreviewFetchPatched = true;

  const mockHudSnapshot = {
    schemaVersion: 1,
    version: "0.24.7",
    collectedAt: new Date().toISOString(),
    settings: {
      hudVisible: true,
      hudMode: "notch",
      appearance: "dark",
      solidTransparency: 0.86,
      panelWidth: 380,
      layoutDensity: "comfortable",
      language: "en",
      geminiAgyEnabled: true,
      currency: "USD",
    },
    status: { paused: false, connected: true, running: true },
    connection: {
      system: {
        launchAtLogin: { supported: true, enabled: true, status: "enabled" },
      },
    },
    providers: [
      { id: "claude", name: "Claude Code", enabled: true, detected: true, installed: true, connected: true, status: "connected", accounts: [] },
      { id: "codex", name: "Codex", enabled: true, detected: true, installed: true, connected: true, status: "connected", accounts: [] },
      { id: "hermes", name: "Hermes", enabled: true, detected: true, installed: true, connected: true, status: "connected", accounts: [] },
      { id: "antigravity", name: "Antigravity", enabled: true, detected: true, installed: true, connected: true, status: "connected", accounts: [] },
      { id: "cursor", name: "Cursor", enabled: true, detected: true, installed: true, connected: false, status: "idle", accounts: [] },
    ],
    sessions: [],
    approvals: [],
    quotas: [],
    billing: [],
    windows: [],
    balances: [],
    accounts: [],
    relays: [],
    prices: [],
    usage: { todayUsd: 0, monthUsd: 0, sessions: 0 },
    islandEvents: { items: [] },
    screens: [{ id: "main", name: "Built-in Retina Display", primary: true, hasNotch: true, width: 1512, height: 982 }],
  };

  const origFetch = window.fetch.bind(window);
  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    if (url.endsWith("/__bridge")) {
      let body: { method?: string; params?: Record<string, unknown> } = {};
      try {
        if (typeof init?.body === "string") body = JSON.parse(init.body);
      } catch {
        // ignore
      }
      const method = String(body.method || "");
      const params = (body.params || {}) as Record<string, unknown>;
      let result: unknown = mockHudSnapshot;
      if (method === "extension") {
        result = await mockRequestExtension(String(params.method || ""), params.params);
      } else if (method === "set_setting") {
        const key = String(params.key || "");
        if (key) {
          (mockHudSnapshot.settings as Record<string, unknown>)[key] = params.value;
        }
        result = structuredClone(mockHudSnapshot);
      } else if (method === "update_settings" || method === "set_settings" || method === "settings") {
        Object.assign(mockHudSnapshot.settings, params);
        result = structuredClone(mockHudSnapshot);
      } else if (method === "refresh" || method === "snapshot") {
        result = structuredClone(mockHudSnapshot);
      }
      return new Response(JSON.stringify({ result }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return origFetch(input, init);
  };
}

export async function mockRequestExtension(method: string, params?: unknown): Promise<unknown> {
  if (method === "motchi.open") {
    return { workbench: true };
  }
  if (method === "motchi.updates.check") {
    return {
      status: "current",
      installed: "0.24.7",
      version: "0.23.25",
      prerelease: false,
      url: "https://github.com/101samuelai-ops/motchi-hub/releases/tag/v0.23.25",
      asset: "Motchi-Hub-0.23.25-macOS-arm64.app.tar.gz",
    };
  }
  if (method !== "motchi.workbench") {
    return {};
  }
  const p = (params || {}) as { action?: string; arguments?: Record<string, unknown> };
  const action = p.action || "";
  const args = p.arguments || {};

  switch (action) {
    case "snapshot":
      return structuredClone(DEMO_STATE);

    case "configure_routing": {
      const routing = DEMO_STATE.routing as Record<string, unknown>;
      Object.assign(routing, args);
      return structuredClone(routing);
    }

    case "orch_map_snapshot": {
      const pid = String(args.project_id || args.project || "");
      if (pid !== "proj-motchi-hub") {
        return { project_id: pid, runs: [], tasks: [], dispatches: [], gates: [], receipts: [], leases: [], evidence: [], groupRoom: null };
      }
      return {
        project_id: pid,
        runs: [{ run_id: "run-v241", project_id: pid, chat_id: "group:proj-motchi-hub:coding", objective: "Modular UI & Rust Core", status: "running" }],
        tasks: [
          { task_id: "t-1", run_id: "run-v241", title: "SQLite WAL + o200k Token Engine", spec: "motchi-core/src/tokens.rs", status: "approved", worktree_mode: "shared", duration_sec: 35 },
          { task_id: "t-2", run_id: "run-v241", title: "Isolated CodeGraph3D + Decision Ledger", spec: "ui-modules/CodeGraph3D.tsx", status: "verifying", worktree_mode: "shared", duration_sec: 120 },
          { task_id: "t-3", run_id: "run-v241", title: "Design & token sync", spec: "ui-modules/ui-modules.css", status: "running", worktree_mode: "shared", duration_sec: 240 },
          { task_id: "t-4", run_id: "run-v241", title: "Reviewer gate check", spec: "motchi-core/src/chat.rs", status: "verifying", worktree_mode: "shared", duration_sec: 42 },
          { task_id: "t-4b", run_id: "run-v241", title: "Legacy card layout (unused)", spec: "ui-modules/FrontDeskV3.tsx", status: "struck", worktree_mode: "shared" },
          { task_id: "t-5", run_id: "run-v241", title: "Merge & verify release", spec: "plugins/progress-pet/plugin.json", status: "approved", worktree_mode: "shared" },
        ],
        dispatches: [
          { dispatch_id: "d-1", task_id: "t-1", run_id: "run-v241", agent_id: "codex", role: "coding", status: "approved", operation_id: "op-1" },
          { dispatch_id: "d-2", task_id: "t-2", run_id: "run-v241", agent_id: "claude", role: "review", status: "verifying", operation_id: "op-2" },
          { dispatch_id: "d-3", task_id: "t-3", run_id: "run-v241", agent_id: "hermes", role: "design", status: "running", operation_id: "op-3" },
          { dispatch_id: "d-4", task_id: "t-4", run_id: "run-v241", agent_id: "codex", role: "review", status: "verifying", operation_id: "op-4" },
          { dispatch_id: "d-4b", task_id: "t-4b", run_id: "run-v241", agent_id: "antigravity", role: "design", status: "struck", operation_id: "op-4b" },
          { dispatch_id: "d-5", task_id: "t-5", run_id: "run-v241", agent_id: "claude", role: "coding", status: "approved", operation_id: "op-5" },
        ],
        gates: [],
        receipts: [],
        leases: [],
        evidence: [],
      };
    }

    case "project_worktrees": {
      const pid = String(args.project_id || args.projectId || "");
      if (pid === "proj-mobile-client") {
        return {
          projectId: pid,
          projectName: "Motchi Mobile",
          activePath: "/Users/demo/Motchi-Mobile",
          worktrees: [
            { path: "/Users/demo/Motchi-Mobile", branch: "main", head: "4a91f02", isMain: true },
          ],
          isolated: true,
        };
      }
      return {
        projectId: pid,
        projectName: "Motchi Hub",
        activePath: "/Users/demo/Motchi",
        worktrees: [
          { path: "/Users/demo/Motchi", branch: "motchi/hub-rust-v2", head: "94ad4be", isMain: true },
          { path: "/Users/demo/Motchi-wt-glass", branch: "feat/liquid-glass-ui", head: "e21c09b", isMain: false },
        ],
        isolated: true,
      };
    }

    case "code_graph_snapshot": {
      const pid = String(args.project_id || args.projectId || "");
      if (!pid) {
        return { projectId: null, projectName: null, nodes: [], edges: [], isolated: true };
      }
      if (pid === "proj-mobile-client") {
        return {
          projectId: pid,
          projectName: "Motchi Mobile",
          isolated: true,
          nodes: [
            { id: `${pid}:d:src`, projectId: pid, label: "src", kind: "dir", lang: "dir", cluster: "src", size: 14 },
            { id: `${pid}:f:0`, projectId: pid, label: "TaskAllocator.tsx", path: "src/TaskAllocator.tsx", kind: "file", lang: "typescript", cluster: "src", size: 9 },
            { id: `${pid}:f:1`, projectId: pid, label: "ProgressFeed.tsx", path: "src/ProgressFeed.tsx", kind: "file", lang: "typescript", cluster: "src", size: 8 },
          ],
          edges: [
            { from: `${pid}:d:src`, to: `${pid}:f:0`, projectId: pid, kind: "contains" },
            { from: `${pid}:d:src`, to: `${pid}:f:1`, projectId: pid, kind: "contains" },
            { from: `${pid}:f:0`, to: `${pid}:f:1`, projectId: pid, kind: "import" },
          ],
        };
      }
      return {
        projectId: pid,
        projectName: "Motchi Hub",
        worktreePath: String(args.worktree_path || "/Users/demo/Motchi"),
        isolated: true,
        nodes: [
          { id: `${pid}:d:core`, projectId: pid, label: "motchi-core/src", kind: "dir", lang: "dir", cluster: "motchi-core/src", size: 14 },
          { id: `${pid}:d:ui`, projectId: pid, label: "ui-modules", kind: "dir", lang: "dir", cluster: "ui-modules", size: 14 },
          { id: `${pid}:d:tauri`, projectId: pid, label: "src-tauri", kind: "dir", lang: "dir", cluster: "src-tauri", size: 14 },
          { id: `${pid}:f:0`, projectId: pid, label: "lib.rs", path: "motchi-core/src/lib.rs", kind: "file", lang: "rust", cluster: "motchi-core/src", size: 10 },
          { id: `${pid}:f:1`, projectId: pid, label: "tokens.rs", path: "motchi-core/src/tokens.rs", kind: "file", lang: "rust", cluster: "motchi-core/src", size: 9 },
          { id: `${pid}:f:2`, projectId: pid, label: "code_graph.rs", path: "motchi-core/src/code_graph.rs", kind: "file", lang: "rust", cluster: "motchi-core/src", size: 8 },
          { id: `${pid}:f:3`, projectId: pid, label: "orchestra.rs", path: "motchi-core/src/orchestra.rs", kind: "file", lang: "rust", cluster: "motchi-core/src", size: 9 },
          { id: `${pid}:f:4`, projectId: pid, label: "CodeGraph3D.tsx", path: "ui-modules/CodeGraph3D.tsx", kind: "file", lang: "typescript", cluster: "ui-modules", size: 9 },
          { id: `${pid}:f:5`, projectId: pid, label: "FrontDeskV3.tsx", path: "ui-modules/FrontDeskV3.tsx", kind: "file", lang: "typescript", cluster: "ui-modules", size: 10 },
          { id: `${pid}:f:6`, projectId: pid, label: "AgentChecklistPanel.tsx", path: "ui-modules/AgentChecklistPanel.tsx", kind: "file", lang: "typescript", cluster: "ui-modules", size: 8 },
          { id: `${pid}:f:7`, projectId: pid, label: "front-desk-v3.css", path: "ui-modules/front-desk-v3.css", kind: "file", lang: "css", cluster: "ui-modules", size: 8 },
          { id: `${pid}:f:8`, projectId: pid, label: "motchi.rs", path: "src-tauri/motchi.rs", kind: "file", lang: "rust", cluster: "src-tauri", size: 9 },
        ],
        edges: [
          { from: `${pid}:d:core`, to: `${pid}:f:0`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:core`, to: `${pid}:f:1`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:core`, to: `${pid}:f:2`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:core`, to: `${pid}:f:3`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:ui`, to: `${pid}:f:4`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:ui`, to: `${pid}:f:5`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:ui`, to: `${pid}:f:6`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:ui`, to: `${pid}:f:7`, projectId: pid, kind: "contains" },
          { from: `${pid}:d:tauri`, to: `${pid}:f:8`, projectId: pid, kind: "contains" },
          { from: `${pid}:f:0`, to: `${pid}:f:1`, projectId: pid, kind: "import" },
          { from: `${pid}:f:0`, to: `${pid}:f:2`, projectId: pid, kind: "import" },
          { from: `${pid}:f:0`, to: `${pid}:f:3`, projectId: pid, kind: "import" },
          { from: `${pid}:f:5`, to: `${pid}:f:4`, projectId: pid, kind: "import" },
          { from: `${pid}:f:5`, to: `${pid}:f:6`, projectId: pid, kind: "import" },
          { from: `${pid}:f:5`, to: `${pid}:f:7`, projectId: pid, kind: "import" },
          { from: `${pid}:f:8`, to: `${pid}:f:0`, projectId: pid, kind: "import" },
        ],
      };
    }

    case "group_room_snapshot": {
      const roomId = String(args.room_id || "");
      if (!roomId.includes("proj-motchi-hub")) {
        return { room_id: roomId, events: [], decisions: [], gates: [], contextBundle: { raw_tokens: 0, compressed_tokens: 0, saved_tokens: 0, compression_ratio: 1 } };
      }
      return {
        room_id: roomId,
        events: [],
        decisions: [
          { decision_id: "dec-1", title: "100% Rust in-process motchi-core", body: "Eliminate Python & PyInstaller subprocesses.", status: "final", station_event_id: "ev-1" },
          { decision_id: "dec-2", title: "Strict per-project isolation", body: "Map, CodeGraph3D, and Decisions never link across projects.", status: "final", station_event_id: "ev-2" },
          { decision_id: "dec-3", title: "Standalone HTML prototypes", body: "Replaced by real React ?preview=1 HMR mode.", status: "struck_off", reason: "Eliminates prototype-to-React drift", station_event_id: "ev-3" },
        ],
        gates: [],
        contextBundle: { raw_tokens: 4820, compressed_tokens: 1140, saved_tokens: 3680, compression_ratio: 0.236 },
      };
    }

    case "chat_meta": {
      const thread = String(args.thread || "");
      const views = DEMO_STATE.chatViews as Record<string, Record<string, unknown>>;
      if (views[thread]) {
        if (typeof args.title === "string") views[thread].title = args.title;
        if (typeof args.pinned === "boolean") views[thread].pinned = args.pinned;
        if (typeof args.unread === "boolean") views[thread].unread = args.unread;
        if (typeof args.archived === "boolean") views[thread].archived = args.archived;
      }
      return views[thread] || { thread };
    }

    case "chat_clear": {
      const thread = String(args.thread || "");
      const views = DEMO_STATE.chatViews as Record<string, Record<string, unknown>>;
      const fixed =
        thread === "general" ||
        thread === "motchi-general-chat" ||
        thread.startsWith("agent-chat:") ||
        thread.startsWith("project:") ||
        thread.startsWith("group:");
      if (fixed) {
        if (views[thread]) {
          views[thread].turns = [];
          views[thread].tokenCount = 0;
        }
      } else {
        delete views[thread];
      }
      return { thread, cleared: true, deleted: !fixed };
    }

    case "unregister": {
      const id = String(args.id || args.project || args.projectId || "");
      DEMO_STATE.projects = (DEMO_STATE.projects as Array<{ id: string }>).filter((p) => p.id !== id);
      return { id, removed: true };
    }

    case "chat_branch": {
      const newThread = `chat-fork-${Date.now().toString(36)}`;
      const views = DEMO_STATE.chatViews as Record<string, Record<string, unknown>>;
      views[newThread] = {
        thread: newThread,
        title: String(args.title || "Forked chat"),
        pinned: false,
        unread: false,
        archived: false,
        projectId: null,
        updated: Date.now() / 1000,
        tokenCount: 120,
        turns: [],
      };
      return { thread: newThread, copiedTurns: 1 };
    }

    case "save_orchestra_team": {
      const teams = (DEMO_STATE.orchestraTeams as Array<Record<string, unknown>>) || [];
      const created = {
        id: `team-${Date.now().toString(36)}`,
        project: String(args.project || "proj-motchi-hub"),
        name: String(args.name || "New Team"),
        purpose: String(args.purpose || ""),
        roles: (args.roles as Record<string, string>) || { planning: "claude", coding: "codex", review: "hermes", testing: "antigravity" },
      };
      teams.push(created);
      DEMO_STATE.orchestraTeams = teams;
      return created;
    }

    case "enquire": {
      const thread = String(args.thread || "motchi-general-chat");
      const question = String(args.question || args.text || "");
      const dedicated = thread.startsWith("agent-chat:") ? thread.slice("agent-chat:".length) : String(args.agent || "motchi");
      const agentRuns = [
        {
          runId: `run-${Date.now().toString(36)}`,
          agent: dedicated,
          title: "Parallel thinking",
          phase: "done",
          hasStructuredWork: true,
          elapsedSec: 1.4,
          sources: 2,
          tokens: 64,
          branches: [
            {
              id: "b1",
              title: "Inspect context & constraints",
              state: "done",
              elapsedSec: 0.6,
              summary: `Loaded thread ${thread}`,
              steps: [{ id: "s1", toolKind: "search", label: "Check thread history & project scope", state: "done" }],
            },
            {
              id: "b2",
              title: "Synthesize verified reply",
              state: "done",
              elapsedSec: 0.8,
              summary: "Drafted concise response",
              steps: [{ id: "s2", toolKind: "doc", label: "Compose answer", state: "done" }],
            },
          ],
          answer: `Clean reply from ${dedicated} in dedicated thread (${thread}) for "${question}"`,
        },
      ];
      const turn = {
        id: `enq-${Date.now().toString(36)}`,
        thread,
        question,
        answer: `Clean reply from ${dedicated} in dedicated thread (${thread}) for "${question}"`,
        status: "answered",
        created: Date.now() / 1000,
        agentRuns,
        result: { engine: "motchi-core-rust-preview", tokens: 64, agentRuns },
      };
      const views = DEMO_STATE.chatViews as Record<string, Record<string, unknown>>;
      if (!views[thread]) {
        views[thread] = {
          thread,
          title: dedicated[0].toUpperCase() + dedicated.slice(1),
          pinned: false,
          unread: false,
          archived: false,
          projectId: null,
          updated: Date.now() / 1000,
          tokenCount: 0,
          turns: [],
        };
      }
      (views[thread].turns as unknown[]).push(turn);
      views[thread].tokenCount = Number(views[thread].tokenCount || 0) + 64;
      return turn;
    }

    default:
      return { ok: true, action };
  }
}
