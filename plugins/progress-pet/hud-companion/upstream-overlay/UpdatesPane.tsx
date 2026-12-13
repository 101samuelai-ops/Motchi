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

const releases = "https://github.com/101samuelai-ops/Motchi-Hub-Downloads/releases";

export function UpdatesPane({ snapshot, action, active = true }: SettingsPaneProps) {
  const t = useText(snapshot);
  const actionRef = useRef(action);
  actionRef.current = action;
  const checking = useRef(false);
  const [busy, setBusy] = useState(false);
  const [installing, setInstalling] = useState(false);
  const [error, setError] = useState("");
  const [release, setRelease] = useState<Release>();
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
      {error && <p role="alert">{error}</p>}
    </Section>
  </Page>;
}
