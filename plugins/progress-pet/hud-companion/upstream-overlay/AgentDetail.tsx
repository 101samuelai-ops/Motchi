/* One agent's settings: its switches, where its accounts come from, what the
 * panel shows of it, the relays it uses and its API credentials. */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { ChevronRight, RefreshCw } from "lucide-react";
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
import AntigravityAccounts from "../AntigravityAccounts";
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

const CLI_CAPABLE_AGENTS = new Set(["claude", "codex", "antigravity", "gemini", "deepseek", "hermes", "copilot", "qwen", "opencode"]);

function AgentModeRow({ agentId, action, t }: { agentId: string; action: (method: NativeMethod, params?: Record<string, unknown>) => Promise<unknown>; t: Text }) {
  const [mode, setMode] = useState<"normal" | "cli" | "both">("both");
  const [busy, setBusy] = useState(false);
  const [errMsg, setErrMsg] = useState("");
  const actionRef = useRef(action);
  actionRef.current = action;
  useEffect(() => {
    let active = true;
    void (actionRef.current("extension", { method: "motchi.workbench", params: { action: "snapshot", arguments: {} } }) as Promise<{ routing?: { agentModes?: Record<string, string>; claudeMode?: string } }>)
      .then(snap => {
        if (!active) return;
        const m = snap?.routing?.agentModes?.[agentId] || (agentId === "claude" ? (snap?.routing?.claudeMode === "cli" ? "cli" : "normal") : "both");
        if (m === "normal" || m === "cli" || m === "both") setMode(m);
      })
      .catch(() => {});
    return () => { active = false; };
  }, [agentId]);
  const pick = async (next: "normal" | "cli" | "both") => {
    if (busy || next === mode) return;
    const previous = mode;
    setBusy(true);
    setErrMsg("");
    setMode(next);
    try {
      await actionRef.current("extension", { method: "motchi.workbench", params: { action: "configure_routing", arguments: { agentModes: { [agentId]: next } } } });
    } catch (err) {
      setMode(previous);
      setErrMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Row
      title={t("Client version", "客户端模式")}
      subtitle={errMsg || t("Choose desktop app, CLI, or both.", "选择桌面版、CLI 或同时启用。")}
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

function AgentDropdown({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return (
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
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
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
          <div style={{ fontSize: 13, fontWeight: 600 }}>{title}</div>
          {subtitle && (
            <div style={{ fontSize: 11, opacity: 0.65, marginTop: 2 }}>{subtitle}</div>
          )}
        </div>
        <ChevronRight
          size={15}
          aria-hidden="true"
          style={{
            opacity: 0.72,
            transform: open ? "rotate(90deg)" : "rotate(0deg)",
            transition: "transform 160ms ease",
            flexShrink: 0,
          }}
        />
      </button>
      {open && (
        <div
          style={{
            padding: "4px 12px 12px",
            borderTop: "1px solid rgba(255,255,255,0.07)",
            display: "flex",
            flexDirection: "column",
            gap: 10,
          }}
        >
          {children}
        </div>
      )}
    </div>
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
        {CLI_CAPABLE_AGENTS.has(source.id) && (
          <AgentModeRow key={source.id} agentId={source.id} action={action} t={t} />
        )}
      </Section>

      {!setup.ready && <Notice>{setup.label}</Notice>}

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <AgentDropdown
          title={t("Connections & Accounts", "连接与账户")}
          subtitle={t("Sign-in, local accounts, API credentials, and limits", "登录、本地账户、API 凭证与额度")}
        >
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
            {source.id === "antigravity" && (
              <AntigravityAccounts
                t={t}
                settings={snapshot.settings.antigravityCliSettings ?? []}
                action={action}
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
        </AgentDropdown>

        <AgentDropdown
          title={t("Agent Roles", "智能体角色")}
          subtitle={t("Assign planning, coding, review, or custom duties", "分配规划、编程、审查或自定义职责")}
        >
          <AgentRoles key={`roles:${source.id}`} agent={source.id} ready={enabled && setup.ready} action={(method,params)=>action(method as NativeMethod,params)}/>
        </AgentDropdown>

        <div className={`agents-detail-rest${enabled && setup.ready ? "" : " is-off"}`} inert={!enabled || !setup.ready} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          <AgentDropdown
            title={t("Live Status & Reminders", "实时状态与提醒")}
            subtitle={t("Motchi Hub session tracking and completion notifications", "Motchi Hub 会话追踪与完成提醒")}
          >
            <Section>
              <ToggleRow
                title={t("Live status", "实时状态")}
                subtitle={t(
                  "Running and waiting sessions in Motchi Hub.",
                  "在 Motchi Hub 中显示运行和等待中的会话。",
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
                        "Takes effect once client hooks are on in Motchi Hub Plugins.",
                        "在「Motchi Hub 插件」里打开客户端回调后生效。",
                      )
                }
              >
                <ToggleRow
                  title={t(
                    "Answer permission requests in Motchi Hub",
                    "在 Motchi Hub 中回答权限请求",
                  )}
                  subtitle={t(
                    "Copilot then asks Motchi Hub before its own rules and this session's approvals, so every tool call waits for your answer in Motchi Hub.",
                    "Copilot 会先询问 Motchi Hub，再检查自身规则，使工具调用在 Motchi Hub 中等待你的确认。",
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
          </AgentDropdown>

          <AgentDropdown
            title={t("Display & Usage Blocks", "显示与用量模块")}
            subtitle={t("Choose which meters and blocks appear in Motchi Hub", "选择在 Motchi Hub 中显示的用量与状态块")}
          >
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
          </AgentDropdown>

          <AgentDropdown
            title={t("Relays", "中继")}
            subtitle={t("Third-party API relays for this agent", "此智能体的第三方 API 中继")}
          >
            <AgentRelays t={t} snapshot={snapshot} source={source} />
          </AgentDropdown>
        </div>
      </div>
    </Page>
  );
}
