// Settings → Motchi Hub Plugins: clean per-agent plugin cards with collapsible Advanced Hooks & MCP tools.
import { useState } from "react";
import { Braces, ChevronRight, Plug } from "lucide-react";
import type { Snapshot } from "@agent-hud/protocol";
import { TooltipProvider } from "@agent-hud/ui/components/tooltip";
import {
  Page,
  Section,
  useText,
  type SettingsPaneProps,
  type Text,
} from "./SettingsPrimitives";
import {
  OtherAgentsCard,
  ProductClientCard,
} from "./agent-plugins/ClientCards";
import { KnownClientCard } from "./agent-plugins/KnownClientCard";
import { DetailsSection } from "./agent-plugins/DetailsSection";
import { HooksSection } from "./agent-plugins/HooksSection";
import { ToolsSection } from "./agent-plugins/ToolsSection";
import {
  knownClients,
  nativeClients,
  nativeDeepSeekPlugin,
  nativePlugin,
  type ClaudePluginService,
  type MCPClientsService,
} from "./agent-plugins/services";
import type {
  AgentPluginContext,
  AgentPluginItem,
} from "./agent-plugins/types";
import {
  useHudTools,
  useLightTheme,
  useMcpClients,
  usePlugin,
} from "./agent-plugins/use-status";

export type {
  AgentPluginContext,
  AgentPluginItem,
} from "./agent-plugins/types";
export type {
  ClaudePluginService,
  ClaudePluginStatus,
  MCPClientsService,
  MCPClientsStatus,
} from "./agent-plugins/services";
export { PluginControl, ToolSwitchRow } from "./agent-plugins/rows";

function setupNote(snapshot: Snapshot, t: Text) {
  const platform =
    snapshot.connection.platformCapabilities?.os ??
    snapshot.connection.platform;
  return platform === "windows"
    ? t(
        "Adding Motchi Hub tools needs Motchi Hub in its standard Windows location.",
        "需要从 Windows 标准安装位置运行 Motchi Hub，才能添加插件工具。",
      )
    : platform === "macos"
      ? t(
          "Adding Motchi Hub tools needs Motchi Hub in an approved macOS location.",
          "需要从 macOS 指定安装位置运行 Motchi Hub，才能添加插件工具。",
        )
      : t("This build can't add Motchi Hub tools.", "当前版本无法添加 Motchi Hub 工具。");
}

function productClients(items: AgentPluginItem[]) {
  return items
    .filter((item) => item.place !== "tools")
    .filter((item) => !knownClients.some((client) => client.id === item.client))
    .filter(
      (item, index, all) =>
        all.findIndex((other) => other.client === item.client) === index,
    )
    .map((item) => ({ id: item.client, name: item.clientName ?? item.client }));
}

export function AgentPluginsPane({
  snapshot,
  action,
  active = true,
  items = [],
  request,
  clients = nativeClients,
  plugin = nativePlugin,
  deepseekPlugin = nativeDeepSeekPlugin,
}: {
  snapshot: Snapshot;
  action: SettingsPaneProps["action"];
  active?: boolean;
  items?: AgentPluginItem[];
  request: AgentPluginContext["request"];
  clients?: MCPClientsService;
  plugin?: ClaudePluginService;
  deepseekPlugin?: ClaudePluginService;
}) {
  const t = useText(snapshot);
  const light = useLightTheme();
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const mcp = useMcpClients(clients, active, t);
  const plugins: Record<string, ReturnType<typeof usePlugin>> = {
    claudeCode: usePlugin("claudeCode", plugin, active, t),
    deepseek: usePlugin("deepseek", deepseekPlugin, active, t),
  };
  const tools = useHudTools(snapshot, action);
  const forClient = (id: string) =>
    items.filter((item) => item.client === id && item.place !== "tools");

  const activeAgentIds = new Set<string>();
  for (const c of mcp.status?.clients ?? []) {
    if (c.installed) activeAgentIds.add(c.id);
  }
  for (const [id, p] of Object.entries(plugins)) {
    if (p.status?.installed) activeAgentIds.add(id);
  }
  const connectedCount = activeAgentIds.size;

  return (
    <TooltipProvider delayDuration={300}>
      <Page>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 12,
            padding: "12px 14px",
            borderRadius: 12,
            border: "1px solid rgba(167, 139, 250, 0.24)",
            background: "linear-gradient(135deg, rgba(139, 92, 246, 0.12), rgba(56, 189, 248, 0.06))",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Plug size={18} aria-hidden="true" style={{ color: "#a78bfa" }} />
            <div>
              <strong style={{ fontSize: 13, display: "block" }}>
                {t("Motchi Hub Agent Plugins", "Motchi Hub 智能体插件")}
              </strong>
              <span style={{ fontSize: 11, opacity: 0.72 }}>
                {t(
                  "Connect and enable Motchi Hub integrations for each AI agent on this computer.",
                  "为这台电脑上的每个 AI 智能体启用 Motchi Hub 插件集成。",
                )}
              </span>
            </div>
          </div>
          <span
            style={{
              fontSize: 11,
              fontWeight: 600,
              padding: "3px 10px",
              borderRadius: 999,
              whiteSpace: "nowrap",
              flexShrink: 0,
              background: connectedCount > 0 ? "rgba(52, 211, 153, 0.16)" : "rgba(255,255,255,0.08)",
              color: connectedCount > 0 ? "#6ee7b7" : "rgba(255,255,255,0.7)",
            }}
          >
            {connectedCount > 0
              ? t(`${connectedCount} active`, `${connectedCount} 个已启用`)
              : t("Ready to connect", "待连接")}
          </span>
        </div>

        <Section
          title={t("Connected Agents", "已支持的智能体")}
          plain
          footer={mcp.status?.ready === false ? setupNote(snapshot, t) : null}
        >
          {knownClients.map((client) => (
            <KnownClientCard
              key={client.id}
              client={client}
              plugin={client.plugin ? (plugins[client.id] ?? null) : null}
              clients={mcp}
              tools={tools}
              items={forClient(client.id)}
              snapshot={snapshot}
              action={action}
              request={request}
              active={active}
              light={light}
              t={t}
            />
          ))}
          {productClients(items).map((client) => (
            <ProductClientCard
              key={client.id}
              name={client.name}
              light={light}
              items={forClient(client.id).filter(
                (item) => (item.place ?? "row") === "row",
              )}
              context={{
                snapshot,
                request,
                active,
                clientFound:
                  mcp.status?.clients.find((entry) => entry.id === client.id)
                    ?.available ?? null,
                plugin: { installed: null },
              }}
            />
          ))}
        </Section>

        <div
          style={{
            border: "1px solid rgba(255,255,255,0.1)",
            borderRadius: 12,
            background: "rgba(255,255,255,0.025)",
            overflow: "hidden",
          }}
        >
          <button
            type="button"
            aria-expanded={advancedOpen}
            onClick={() => setAdvancedOpen((v) => !v)}
            style={{
              width: "100%",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 10,
              padding: "11px 14px",
              border: "none",
              background: "transparent",
              color: "inherit",
              cursor: "pointer",
              textAlign: "left",
            }}
          >
            <div>
              <div style={{ fontSize: 13, fontWeight: 600 }}>
                {t("Advanced · Hooks, MCP Tools & Custom Clients", "高级 · 客户端回调、MCP 工具与自定义接入")}
              </div>
              <div style={{ fontSize: 11, opacity: 0.65, marginTop: 2 }}>
                {t(
                  "Manage Motchi Hub hooks, app-wide MCP tool switches, and manual JSON config",
                  "管理 Motchi Hub 回调、全局 MCP 工具开关与手动 JSON 配置",
                )}
              </div>
            </div>
            <ChevronRight
              size={15}
              aria-hidden="true"
              style={{
                opacity: 0.72,
                transform: advancedOpen ? "rotate(90deg)" : "rotate(0deg)",
                transition: "transform 160ms ease",
                flexShrink: 0,
              }}
            />
          </button>
          {advancedOpen && (
            <div
              style={{
                padding: "8px 12px 14px",
                borderTop: "1px solid rgba(255,255,255,0.07)",
                display: "flex",
                flexDirection: "column",
                gap: 12,
              }}
            >
              <HooksSection snapshot={snapshot} action={action} t={t} />
              <ToolsSection
                tools={tools}
                groups={items.filter((item) => item.place === "tools")}
                snapshot={snapshot}
                action={action}
                request={request}
                active={active}
                t={t}
              />
              <OtherAgentsCard
                json={mcp.status?.json}
                icon={<Braces size={16} strokeWidth={1.8} />}
                t={t}
              />
              <DetailsSection
                snapshot={snapshot}
                clients={mcp.status}
                tools={tools}
                t={t}
              />
            </div>
          )}
        </div>
      </Page>
    </TooltipProvider>
  );
}
