import { useEffect, useState } from "react";
import { invoke, isTauri } from "@tauri-apps/api/core";
import { Button } from "@agent-hud/ui/components/button";
import { HUDArtwork } from "@agent-hud/hud/HUDArtwork";
import { geminiAgyId, geminiAgyName, isAgyQuota } from "@agent-hud/hud/scene/GeminiAgyQuota";
import type { NativeMethod, Snapshot } from "@agent-hud/protocol";
import AntigravityAccounts from "../AntigravityAccounts";
import { ToggleRow } from "../SettingsControls";
import { Notice, Pill, Row, Section, type Text } from "../SettingsPrimitives";
import { recentReading } from "./agent-connection-state";
import { AgentRoles } from "./AgentRoles";

type ClientStatus = { available: boolean; canLaunch: boolean; signedIn?: boolean | null };
type Action = (method: NativeMethod, params?: Record<string, unknown>) => Promise<unknown>;

function accountRequest<T>(method: string, params: Record<string, unknown>): Promise<T> {
  return invoke("native_request", { method: "extension", params: { method, params } });
}

export function useGeminiAgyClient(active = true, checkAccount = false) {
  const [status, setStatus] = useState<ClientStatus>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (!isTauri() || !active) return;
    let current = true;
    let checking = false;
    const check = () => {
      if (checking) return;
      checking = true;
      void accountRequest<ClientStatus>("motchi.account.status", { client: "antigravity-cli", checkAccount })
        .then(value => { if (current) { setStatus(value); setError(""); } })
        .catch(reason => { if (current) setError(String(reason)); })
        .finally(() => { checking = false; });
    };
    check();
    window.addEventListener("focus", check);
    const timer = window.setInterval(check, 60_000);
    return () => {
      current = false;
      window.clearInterval(timer);
      window.removeEventListener("focus", check);
    };
  }, [active, checkAccount]);
  return { status, error };
}

export function GeminiAgyAccount({ snapshot, action, active, t }: {
  snapshot: Snapshot;
  action: Action;
  active?: boolean;
  t: Text;
}) {
  const { status, error: detectionError } = useGeminiAgyClient(active, true);
  const enabled = snapshot.settings.geminiAgyEnabled !== false;
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  const quotas = snapshot.quotas.filter(isAgyQuota);
  const profiles = (snapshot.accounts ?? []).filter(account => account.source === "antigravity_cli" &&
    account.current !== false);
  const signedIn = status?.signedIn ?? profiles.some(profile => !profile.stale && recentReading(profile.checkedAt, now));

  async function perform(job: () => Promise<unknown>) {
    setPending(true);
    setNotice("");
    setError("");
    try {
      await job();
      setNow(Date.now());
    } catch (reason) {
      setError(String(reason));
    } finally {
      setPending(false);
    }
  }

  function open(checkDocs: boolean) {
    return perform(async () => {
      const result = await accountRequest<{ instruction?: string }>("motchi.account.open",
        checkDocs ? { documentation: "antigravity-cli" } : signedIn
          ? { client: "antigravity-cli", signOut: true } : { client: "antigravity-cli" });
      if (result.instruction) setNotice(result.instruction);
    });
  }

  return <>
    <div className="agents-detail-header">
      <HUDArtwork source={geminiAgyId} size={18} />
      <div className="agents-detail-title"><h2>{geminiAgyName}</h2><p>Antigravity CLI</p></div>
      <Pill>{status?.available ? t("Client detected", "已检测到客户端")
        : status ? t("Client not detected", "未检测到客户端")
          : t("Detection unavailable", "检测状态不可用")}</Pill>
    </div>
    <Section>
      <ToggleRow title={t("Enabled", "启用")} checked={enabled}
        disabled={pending || !isTauri()}
        change={value => void perform(() =>
          action("set_setting", { key: "geminiAgyEnabled", value }))} />
    </Section>
    <Section title={t("Account sign-in", "账号登录")}>
      <Row title={t("Google account", "Google 账号")}
        subtitle={signedIn ? t("Signed in", "已登录") : t("Free, Google AI Pro, and Google AI Ultra", "免费、Google AI Pro 和 Google AI Ultra")}>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", justifyContent: "flex-end" }}>
          <Button size="sm" variant={signedIn ? "outline" : "default"} disabled={pending || !status?.available || !status.canLaunch}
            onClick={() => void open(false)}>{signedIn ? t("Sign out", "退出登录") : t("Sign in", "登录")}</Button>
          <Button size="sm" variant="outline" disabled={pending || !isTauri()}
            onClick={() => void open(true)}>{t("Setup guide", "设置指南")}</Button>
        </div>
      </Row>
      {notice && <Notice>{notice}</Notice>}
      {(error || detectionError) && <Notice tone="error">{error || detectionError}</Notice>}
    </Section>
    <Section title={t("Account limits", "账户额度")} action={<Button size="sm" variant="outline"
      disabled={pending} onClick={() => void perform(() => action("refresh"))}>
      {t("Refresh limits", "刷新额度")}
    </Button>}>
      {profiles.map(profile => <Row key={profile.id} title={profile.label ?? t("Google account", "Google 账号")}
        subtitle={profile.planLabel ?? profile.plan ?? t("Plan unavailable", "套餐不可用")} />)}
      {quotas.map(quota => {
        const reset = quota.resetAt ? Date.parse(quota.resetAt) : NaN;
        const fresh = quota.status !== "stale" && recentReading(quota.observedAt, now) &&
          (!quota.resetAt || reset > now);
        const used = quota.usedPercent;
        const remaining = used != null && Number.isFinite(used) && used >= 0 && used <= 100
          ? t(`${Number((100 - used).toFixed(1))}% remaining`, `剩余 ${Number((100 - used).toFixed(1))}%`)
          : t("Remaining unavailable", "剩余额度不可用");
        const account = profiles.find(profile => profile.id === quota.accountId);
        return <Row key={quota.id} title={quota.name}
          subtitle={[account?.label, fresh ? null : t("Last reported", "上次报告"), remaining].filter(Boolean).join(" · ")}
          detail={Number.isFinite(reset) ? t(`Resets ${new Date(reset).toLocaleString()}`,
            `重置时间 ${new Date(reset).toLocaleString()}`) : t("Reset time unavailable", "重置时间不可用")} />;
      })}
      {!quotas.length && <Row title={t("Remaining unavailable", "剩余额度不可用")} />}
    </Section>
    <AntigravityAccounts t={t} settings={snapshot.settings.antigravityCliSettings ?? []} action={action} />
    <AgentRoles agent={geminiAgyId} agentLabel={geminiAgyName} ready={false} enabled={enabled}
      action={(method, params) => action(method as NativeMethod, params)} />
  </>;
}
