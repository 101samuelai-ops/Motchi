import { useEffect, useState } from "react";
import { isTauri } from "@tauri-apps/api/core";
import { Copy, ExternalLink, RefreshCw } from "lucide-react";
import { HUDArtwork } from "@agent-hud/hud/HUDArtwork";
import type { NativeMethod } from "@agent-hud/protocol";
import { Button } from "@agent-hud/ui/components/button";
import { Notice, Page, Pill, Row, Section, type Text } from "../SettingsPrimitives";

export const kimiDesktopId = "kimi-desktop";

type Setup = {
  installed: boolean;
  command: string;
  projects: { id: string; name: string; path: string }[];
  mailboxes: { id: string; project: string; conversation: string }[];
};

type Action = (method: NativeMethod, params?: Record<string, unknown>) => Promise<unknown>;

export function KimiDesktopConnection({ action, t }: { action: Action; t: Text }) {
  const [setup, setSetup] = useState<Setup>();
  const [selection, setSelection] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  async function perform(job: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await job();
    } catch (reason) {
      setError(String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function refresh() {
    await perform(async () => {
      const result = await action("extension", {
        method: "motchi.workbench",
        params: { action: "kimi_desktop_setup" },
      }) as Setup;
      setSetup(result);
      setCopied(false);
    });
  }

  useEffect(() => { if (isTauri()) void refresh(); }, []);

  const project = setup?.projects.find(item => item.id === selection);
  const mailboxes = setup?.mailboxes.filter(mailbox => mailbox.project === project?.id) ?? [];
  const args = project ? ["--mcp", "--agent", kimiDesktopId, "--project", project.path] : null;
  const config = args && setup ? JSON.stringify({
    mcpServers: { "motchi-paper-plane": { command: setup.command, args } },
  }, null, 2) : "";

  return <Page>
    <header className="agents-detail-header">
      <HUDArtwork source="kimi" size={24} />
      <div className="agents-detail-title">
        <h2>Kimi Desktop</h2>
        <p>Kimi Work</p>
      </div>
      {setup && <Pill>{setup.installed ? t("Client detected", "已检测到客户端")
        : t("Client not detected", "未检测到客户端")}</Pill>}
    </header>
    <Section title="Paper Plane" action={
      <Button size="sm" variant="outline" disabled={busy || !isTauri()} onClick={() => void refresh()}>
        <RefreshCw size={14} aria-hidden="true" />{t("Refresh", "刷新")}
      </Button>
    }>
      <Row title={t("Kimi Work", "Kimi Work")}>
        <Button size="sm" variant="outline" disabled={busy || !setup?.installed}
          onClick={() => void perform(async () => {
            await action("extension", { method: "motchi.account.open", params: { client: kimiDesktopId } });
          })}><ExternalLink size={14} aria-hidden="true" />{t("Open Kimi", "打开 Kimi")}</Button>
      </Row>
      <Row title={t("Project", "项目")}>
        <select aria-label={t("Paper Plane project", "纸飞机项目")} value={selection}
          disabled={busy || !setup?.projects.length} onChange={event => {
            setSelection(event.target.value);
            setCopied(false);
          }}>
          <option value="">{t("Select a project", "选择项目")}</option>
          {setup?.projects.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </Row>
      {project && <Row title={t("Mailbox", "收件箱")} subtitle={mailboxes.length
        ? mailboxes.map(mailbox => mailbox.conversation).join(" · ")
        : t("Waiting for Kimi to open a mailbox", "等待 Kimi 打开收件箱")} />}
      {error && <Notice tone="error">{error}</Notice>}
    </Section>
    {config && <Section title={t("Local MCP configuration", "本地 MCP 配置")} action={
      <Button size="sm" variant="outline" disabled={busy} onClick={() => void perform(async () => {
        await navigator.clipboard.writeText(config);
        setCopied(true);
      })}><Copy size={14} aria-hidden="true" />{copied ? t("Copied", "已复制") : t("Copy config", "复制配置")}</Button>
    }>
      <textarea aria-label={t("Local MCP configuration", "本地 MCP 配置")} className="w-full font-mono"
        rows={10} readOnly spellCheck={false} value={config} />
    </Section>}
  </Page>;
}
