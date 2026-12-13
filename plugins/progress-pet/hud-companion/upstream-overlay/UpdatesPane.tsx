import { useCallback, useEffect, useRef, useState } from "react";
import { Page, Row, Section, useText, type SettingsPaneProps } from "./SettingsPrimitives";
import { SmallButton } from "./SettingsControls";

type ReleaseStatus = "available" | "no_installer" | "current" | "cli_missing" | "access_required" | "unavailable" | "bootstrap_required";
type Release = {
  status: ReleaseStatus;
  installed?: string;
  version?: string;
  prerelease?: boolean;
  url?: string;
  asset?: string;
};

const releases = "https://github.com/101samuelai-ops/motchi-hub/releases";

function MotchiInfinityUpdate({
  stage,
  version,
  checking,
  t,
}: {
  stage: number;
  version?: string;
  checking?: boolean;
  t: (en: string, zh: string) => string;
}) {
  const steps = [
    t("Downloading", "下载中"),
    t("Verifying", "校验中"),
    t("Installing", "安装中"),
  ];
  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        marginTop: 12,
        padding: "18px 16px 14px",
        borderRadius: 14,
        border: "1px solid rgba(167, 139, 250, 0.28)",
        background: "radial-gradient(circle at 50% 35%, rgba(139, 92, 246, 0.16), rgba(16, 19, 30, 0.72) 72%)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 10,
      }}
    >
      <style>{`
        @keyframes motchi-infinity-flow {
          0% { stroke-dashoffset: 0; }
          100% { stroke-dashoffset: -240; }
        }
        @keyframes motchi-infinity-pulse {
          0%, 100% { filter: drop-shadow(0 0 6px rgba(167,139,250,0.55)); }
          50% { filter: drop-shadow(0 0 14px rgba(56,189,248,0.85)); }
        }
      `}</style>
      <svg
        width="108"
        height="52"
        viewBox="0 0 120 56"
        aria-hidden="true"
        style={{ animation: "motchi-infinity-pulse 2.4s ease-in-out infinite" }}
      >
        <defs>
          <linearGradient id="motchi-inf-grad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#a78bfa" />
            <stop offset="50%" stopColor="#38bdf8" />
            <stop offset="100%" stopColor="#34d399" />
          </linearGradient>
        </defs>
        <path
          d="M 32 28 C 32 14, 52 14, 60 28 C 68 42, 88 42, 88 28 C 88 14, 68 14, 60 28 C 52 42, 32 42, 32 28 Z"
          fill="none"
          stroke="rgba(255,255,255,0.12)"
          strokeWidth="5"
          strokeLinecap="round"
        />
        <path
          d="M 32 28 C 32 14, 52 14, 60 28 C 68 42, 88 42, 88 28 C 88 14, 68 14, 60 28 C 52 42, 32 42, 32 28 Z"
          fill="none"
          stroke="url(#motchi-inf-grad)"
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray="68 172"
          style={{ animation: "motchi-infinity-flow 1.8s linear infinite" }}
        />
      </svg>
      <div style={{ fontSize: 12, fontWeight: 600, color: "#e5e7eb" }}>
        {checking
          ? t("Checking Motchi Hub releases…", "正在检查 Motchi Hub 版本…")
          : t(`Updating Motchi Hub to ${version ?? "latest"}…`, `正在更新 Motchi Hub 到 ${version ?? "最新版"}…`)}
      </div>
      {!checking && (
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", justifyContent: "center" }}>
          {steps.map((label, idx) => {
            const active = idx === stage;
            const done = idx < stage;
            return (
              <span
                key={label}
                style={{
                  fontSize: 11,
                  fontWeight: active ? 700 : 500,
                  padding: "3px 10px",
                  borderRadius: 999,
                  border: active ? "1px solid rgba(56, 189, 248, 0.55)" : "1px solid rgba(255,255,255,0.1)",
                  background: active ? "rgba(56, 189, 248, 0.18)" : done ? "rgba(52, 211, 153, 0.14)" : "rgba(255,255,255,0.04)",
                  color: active ? "#7dd3fc" : done ? "#6ee7b7" : "rgba(255,255,255,0.52)",
                  transition: "all 220ms ease",
                }}
              >
                {done ? "✓ " : active ? "● " : ""}{label}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function UpdatesPane({ snapshot, action, active = true }: SettingsPaneProps) {
  const t = useText(snapshot);
  const actionRef = useRef(action);
  actionRef.current = action;
  const checking = useRef(false);
  const [busy, setBusy] = useState(false);
  const [installing, setInstalling] = useState(false);
  const [stage, setStage] = useState(0);
  const [error, setError] = useState("");
  const [release, setRelease] = useState<Release>();

  useEffect(() => {
    if (!installing) {
      setStage(0);
      return;
    }
    setStage(0);
    const t1 = window.setTimeout(() => setStage(1), 2400);
    const t2 = window.setTimeout(() => setStage(2), 5400);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [installing]);

  const check = useCallback(async () => {
    if (checking.current) return;
    checking.current = true;
    setBusy(true);
    try {
      setRelease(await actionRef.current("extension", { method: "motchi.updates.check" }) as Release);
    } catch {
      setRelease(previous => ({ installed: previous?.installed, status: "unavailable" }));
    } finally {
      checking.current = false;
      setBusy(false);
    }
  }, []);
  useEffect(() => { if (active) void check(); }, [active, check]);

  const install = async () => {
    if (installing || !release?.version) return;
    setError("");
    setInstalling(true);
    try {
      await actionRef.current("extension", { method: "motchi.updates.install", params: { version: release.version } });
    } catch (failure) {
      setError(String(failure));
      setInstalling(false);
    }
  };

  const status = {
    available: t("Ready to update", "可以更新"),
    no_installer: t("This release has no installer for this device.", "此版本没有适用于此设备的安装包。"),
    current: t("You have the latest release.", "已安装最新版本。"),
    cli_missing: t("Install GitHub CLI and sign in to check this private repository.", "安装 GitHub CLI 并登录以检查此私有仓库。"),
    access_required: t("Sign in with GitHub CLI using your invited account.", "使用已受邀账户登录 GitHub CLI。"),
    unavailable: t("Could not check GitHub. Try again.", "无法检查 GitHub，请重试。"),
    bootstrap_required: t("Install the latest desktop package once to enable in-app updates.", "请先安装最新桌面版本以启用应用内更新。"),
  };

  return <Page>
    <Section title={t("Motchi Hub updates", "Motchi Hub 更新")}>
      <Row title={t("Installed version", "已安装版本")} subtitle={release?.installed ?? "—"}>
        <SmallButton disabled={busy || installing} onClick={() => void check()}>
          {busy ? t("Checking…", "正在检查…") : t("Check for updates", "检查更新")}
        </SmallButton>
      </Row>
      <Row title={release?.version ? `${release.version}${release.prerelease ? t(" preview", " 预览版") : ""}` : t("Beta downloads", "测试版下载")}
        subtitle={release ? status[release.status] : undefined} detail={release?.asset}>
        {release?.status === "available"
          ? <SmallButton disabled={installing || busy} onClick={() => void install()}>
              {installing ? t("Updating…", "正在更新…") : t("Update", "更新")}
            </SmallButton>
          : <SmallButton onClick={() => {
              const target = release?.url ?? releases;
              window.open(target, "_blank", "noopener,noreferrer");
              navigator.clipboard?.writeText(target).catch(() => {});
            }}>{t("Open releases", "打开版本页")}</SmallButton>}
      </Row>
      {(installing || busy) && (
        <MotchiInfinityUpdate stage={stage} version={release?.version} checking={busy && !installing} t={t} />
      )}
      {error && <p role="alert">{error}</p>}
    </Section>
  </Page>;
}
