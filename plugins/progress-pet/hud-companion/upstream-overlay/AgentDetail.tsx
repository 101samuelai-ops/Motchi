/* One agent's settings: its switches, where its accounts come from, what the
 * panel shows of it, the relays it uses and its API credentials. */
import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import type {
  NativeMethod,
  PanelLayout,
  Provider,
  Snapshot,
  SourcePreferences,
} from "@agent-hud/protocol";
import { Button } from "@agent-hud/ui/components/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@agent-hud/ui/components/tooltip";
import { HUDArtwork as HUDLogo } from "@agent-hud/hud/HUDArtwork";
import { LinkButton, ToggleRow } from "../SettingsControls";
import { Notice, Page, Row, Section, type Text } from "../SettingsPrimitives";
import AccountHomes from "../AccountHomes";
import { CodexModelSettings } from "../CodexModelSettings";
import { PanelBlocks } from "./PanelBlocks";
import { AgentRelays } from "./AgentRelays";
import { AgentWebSignIn } from "./AgentWebSignIn";
import { Connection } from "./Connection";
import { AgentRoles } from "./AgentRoles";
import { AgentConnections } from "./AgentConnections";
import { configurationAccess } from "./agent-connection-state";

export interface AgentDetailProps {
  t: Text;
  snapshot: Snapshot;
  source: Provider;
  active?: boolean;
  action: (
    method: NativeMethod,
    params?: Record<string, unknown>,
  ) => Promise<unknown>;
  layout: PanelLayout;
  onLayout: (layout: PanelLayout) => Promise<unknown>;
  preferences: Record<string, SourcePreferences>;
  onPreferences: (source: string, patch: SourcePreferences) => Promise<unknown>;
}

const CLI_CAPABLE_AGENTS = new Set(["claude", "codex", "antigravity", "deepseek", "hermes", "copilot", "qwen", "opencode"]);

function AgentModeRow({ agentId, action, t }: { agentId: string; action: (method: NativeMethod, params?: Record<string, unknown>) => Promise<unknown>; t: Text }) {
  const [mode, setMode] = useState<"normal" | "cli" | "both">("both");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    void (action("extension", { method: "motchi.workbench", params: { action: "snapshot", arguments: {} } }) as Promise<{ routing?: { agentModes?: Record<string, string>; claudeMode?: string } }>)
      .then(snap => {
        if (!active) return;
        const m = snap?.routing?.agentModes?.[agentId] || (agentId === "claude" ? (snap?.routing?.claudeMode === "cli" ? "cli" : "normal") : "both");
        if (m === "normal" || m === "cli" || m === "both") setMode(m);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [agentId, action]);
  const pick = async (next: "normal" | "cli" | "both") => {
    if (busy || next === mode) return;
    setBusy(true);
    setMode(next);
    try {
      await action("extension", { method: "motchi.workbench", params: { action: "configure_routing", arguments: { agentModes: { [agentId]: next } } } });
    } catch {
      /* keep UI responsive */
    } finally {
      setBusy(false);
    }
  };
  return (
    <Row
      title={t("Client version", "客户端模式")}
      subtitle={t("Choose desktop app, CLI, or both.", "选择桌面版、CLI 或同时启用。")}
    >
      <div
        role="group"
        aria-label={t("Client version", "客户端模式")}
        style={{ display: "inline-flex", gap: 3, padding: 2, borderRadius: 999, background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.12)" }}
      >
        {([["normal", t("Normal", "普通版")], ["cli", "CLI"], ["both", t("Both", "两者")]] as const).map(([id, label]) => (
          <button
            key={id}
            type="button"
            disabled={busy}
            aria-pressed={mode === id}
            onClick={() => void pick(id)}
            style={{
              padding: "3px 10px",
              borderRadius: 999,
              border: "none",
              fontSize: 11,
              fontWeight: 600,
              cursor: "pointer",
              background: mode === id ? "rgba(52,211,153,0.22)" : "transparent",
              color: mode === id ? "#6ee7b7" : "rgba(255,255,255,0.68)",
            }}
          >
            {label}
          </button>
        ))}
      </div>
    </Row>
  );
}

export function AgentDetail({
  t,
  snapshot,
  source,
  active,
  action,
  layout,
  onLayout,
  preferences,
  onPreferences,
}: AgentDetailProps) {
  // One save at a time. Its failure shows at the top of the detail, or through
  // `report` where the caller shows it beside its own buttons (Connection,
  // at the bottom of the page, where the top is out of view).
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function perform(
    job: () => Promise<unknown>,
    report: (message: string) => void = setError,
  ) {
    setPending(true);
    setError(null);
    try {
      await job();
      return true;
    } catch (error) {
      report(String(error));
      return false;
    } finally {
      setPending(false);
    }
  }

  const enabled = source.enabled;
  const setup = configurationAccess(snapshot, source);
  // What the client needs before it runs the hooks Agent HUD put in, such as
  // TRAE's own hooks switch.
  const hookStep =
    snapshot.connection.clientHooks?.clients?.find(
      (client) => client.source === source.id && client.installed,
    )?.notice ?? null;
  // The clients whose approval hook goes in only once the user turns it on.
  const optInApprovals = snapshot.settings.optInApprovals ?? [];
  const live = preferences[source.id]?.live !== false;
  const reminders = preferences[source.id]?.reminders !== false;
  const offReason = t("Turn on Enabled first.", "请先启用。");
  const refreshLabel = t("Read all agents again", "重新读取所有智能体");

  return (
    <Page>
      <header className="agents-detail-header">
        <HUDLogo source={source.id} size={24} />
        <div className="agents-detail-title">
          <h2>{source.id === "kimi" ? "Kimi Code" : source.name}</h2>
          {!source.detected && (
            <p>{t("Not on this computer", "未在这台电脑上发现")}</p>
          )}
        </div>
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={refreshLabel}
              disabled={pending}
              onClick={() => void perform(() => action("refresh"))}
            >
              <RefreshCw size={14} />
            </Button>
          </TooltipTrigger>
          <TooltipContent>{refreshLabel}</TooltipContent>
        </Tooltip>
      </header>
      {error && (
        <Notice
          tone="error"
          action={
            <LinkButton onClick={() => setError(null)}>
              {t("Dismiss", "关闭")}
            </LinkButton>
          }
        >
          {error}
        </Notice>
      )}
      <Section footer={source.notice ?? hookStep ?? undefined}>
        <ToggleRow
          title={t("Enabled", "启用")}
          checked={enabled}
          disabled={pending}
          change={(value) =>
            void perform(() =>
              action("set_provider", { id: source.id, enabled: value }),
            )
          }
        />
      </Section>
        <AgentConnections key={source.id} source={source} snapshot={snapshot} action={action} t={t} active={active} preferences={preferences} onPreferences={onPreferences}>
        {source.id === "codex" && (
          <AccountHomes
            t={t}
            label={t("More Codex accounts", "更多 Codex 账户")}
            variable="CODEX_HOME"
            placeholder="~/.codex-work"
            homes={snapshot.settings.codexHomes ?? []}
            onSave={(homes) =>
              action("set_setting", { key: "codexHomes", value: homes })
            }
          />
        )}
        {source.id === "claude" && (
          <AccountHomes
            t={t}
            label={t("More Claude Code accounts", "更多 Claude Code 账户")}
            variable="CLAUDE_CONFIG_DIR"
            placeholder="~/.claude-work"
            homes={snapshot.settings.claudeHomes ?? []}
            onSave={(homes) =>
              action("set_setting", { key: "claudeHomes", value: homes })
            }
          />
        )}
        {source.id === "copilot" && (
          <Section>
            <ToggleRow
              title={t("Read GitHub Copilot quota", "读取 GitHub Copilot 额度")}
              subtitle={t(
                "Uses the GitHub sign-in on this computer.",
                "使用这台电脑上已登录的 GitHub 账号。",
              )}
              checked={snapshot.settings.readCopilotQuota === true}
              disabled={pending}
              change={(value) =>
                void perform(() =>
                  action("set_setting", { key: "readCopilotQuota", value }),
                )
              }
            />
          </Section>
        )}
        <AgentWebSignIn
          t={t}
          source={source}
          action={action}
          perform={perform}
          pending={pending}
        />
        <Connection
          t={t}
          source={source}
          action={action}
          perform={perform}
          pending={pending}
        />
        </AgentConnections>
      <Notice>{t("2 · Review the limits and recent client history above. These are separate from API billing and do not import website chat history.", "2 · 查看上方额度和近期客户端历史。与 API 计费分开，不导入网站聊天记录。")}</Notice>
      {!setup.ready && <Notice>{setup.label}</Notice>}
      {CLI_CAPABLE_AGENTS.has(source.id) && (
        <Section title={t("Client & CLI mode", "客户端与 CLI 模式")}>
          <AgentModeRow agentId={source.id} action={action} t={t} />
        </Section>
      )}
      <AgentRoles key={`roles:${source.id}`} agent={source.id} ready={enabled && setup.ready} action={(method,params)=>action(method as NativeMethod,params)}/>
      <div className={`agents-detail-rest${enabled && setup.ready ? "" : " is-off"}`} inert={!enabled || !setup.ready}>
      <Section title={t("3 · Roles and settings", "3 · 角色与设置")}>
        <ToggleRow
          title={t("Live status", "实时状态")}
          subtitle={t(
            "Running and waiting sessions on the HUD.",
            "在 HUD 上显示运行和等待中的会话。",
          )}
          checked={live}
          disabled={pending || !enabled || !setup.ready}
          reason={!enabled ? offReason : undefined}
          change={(value) =>
            void perform(() => onPreferences(source.id, { live: value }))
          }
        />
        <ToggleRow
          title={t("Completion reminders", "完成提醒")}
          checked={live && reminders}
          disabled={pending || !enabled || !live || !setup.ready}
          reason={
            !enabled
              ? offReason
              : !live
                ? t("Needs Live status.", "需要先打开实时状态。")
                : undefined
          }
          change={(value) =>
            void perform(() => onPreferences(source.id, { reminders: value }))
          }
        />
      </Section>
        {source.id === "copilot" && (
          <Section
            footer={
              snapshot.settings.clientHooks
                ? undefined
                : t(
                    "Takes effect once client hooks are on in Agent plugins.",
                    "在「智能体插件」里打开客户端回调后生效。",
                  )
            }
          >
            <ToggleRow
              title={t(
                "Answer permission requests in the HUD",
                "在 HUD 上回答权限请求",
              )}
              subtitle={t(
                "Copilot then asks Motchi Hub before its own rules and this session's approvals, so every tool call it would run or ask about waits for your answer in the HUD. Runs started with -p, --allow-all-tools, --allow-all or --yolo stay with Copilot.",
                "Copilot 会先问 Motchi Hub，再看自己的规则和本会话的批准，所以它要运行或询问的每次工具调用都会在 HUD 上等你回答。用 -p、--allow-all-tools、--allow-all 或 --yolo 启动的运行仍由 Copilot 自己处理。",
              )}
              checked={optInApprovals.includes(source.id)}
              disabled={pending}
              change={(value) =>
                void perform(() =>
                  action("set_setting", {
                    key: "optInApprovals",
                    value: [
                      ...optInApprovals.filter((id) => id !== source.id),
                      ...(value ? [source.id] : []),
                    ],
                  }),
                )
              }
            />
          </Section>
        )}
        <PanelBlocks
          t={t}
          snapshot={snapshot}
          source={source}
          layout={layout}
          onLayout={onLayout}
          perform={perform}
          pending={pending}
        />
        {source.id === "codex" && (
          <CodexModelSettings
            snapshot={snapshot}
            action={action}
            active={active}
            layout={layout}
            onLayout={onLayout}
          />
        )}
        <AgentRelays t={t} snapshot={snapshot} source={source} />

      </div>
    </Page>
  );
}
