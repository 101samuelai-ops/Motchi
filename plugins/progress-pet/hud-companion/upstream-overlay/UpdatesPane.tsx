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

function compareSemver(a: string, b: string): number {
  const parse = (v: string) =>
    v.trim().replace(/^v/i, "").split(".").slice(0, 3).map((s) => parseInt(s, 10) || 0);
  const pa = parse(a);
  const pb = parse(b);
  for (let i = 0; i < 3; i++) {
    if ((pa[i] ?? 0) !== (pb[i] ?? 0)) return (pa[i] ?? 0) - (pb[i] ?? 0);
  }
  return 0;
}

type Pt = [number, number];
const SAMPLES = 72;

function resampleClosedCatmullRom(anchors: Pt[], n: number): Pt[] {
  const m = anchors.length;
  const pts: Pt[] = [];
  for (let i = 0; i < n; i++) {
    const u = (i / n) * m;
    const idx = Math.floor(u);
    const f = u - idx;
    const p0 = anchors[(idx - 1 + m) % m];
    const p1 = anchors[idx % m];
    const p2 = anchors[(idx + 1) % m];
    const p3 = anchors[(idx + 2) % m];
    const f2 = f * f;
    const f3 = f2 * f;
    const x =
      0.5 *
      (2 * p1[0] +
        (-p0[0] + p2[0]) * f +
        (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * f2 +
        (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * f3);
    const y =
      0.5 *
      (2 * p1[1] +
        (-p0[1] + p2[1]) * f +
        (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * f2 +
        (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * f3);
    pts.push([x, y]);
  }
  return pts;
}

// Infinity (∞) contour aligned clockwise from top center (60, 39.2) -> right loop -> bottom pinch (60, 40.8) -> left loop
// Matching clockwise winding with MOTCHI_PTS prevents self-folding during the left-to-right morph.
function buildInfinityPoints(n: number): Pt[] {
  const anchors: Pt[] = [
    [60, 39.2],
    [68, 30],
    [77, 25],
    [87, 26],
    [93, 33],
    [94, 40],
    [93, 47],
    [87, 54],
    [77, 55],
    [68, 50],
    [60, 40.8],
    [52, 50],
    [43, 55],
    [33, 54],
    [27, 47],
    [26, 40],
    [27, 33],
    [33, 26],
    [43, 25],
    [52, 30],
  ];
  return resampleClosedCatmullRom(anchors, n);
}

// Exact Motchi Hub desktop icon silhouette (white outline: rounded ears, gentle crown dip, cheek tuck, round chin)
function buildMotchiPoints(n: number): Pt[] {
  const anchors: Pt[] = [
    [60, 21], // top crown center
    [68, 20],
    [76, 13], // right ear outer peak
    [82, 16],
    [83, 27], // right ear base
    [81, 34], // right cheek tuck
    [86, 44], // right lower cheek
    [82, 56],
    [72, 64],
    [60, 66], // chin bottom center
    [48, 64],
    [38, 56],
    [34, 44], // left lower cheek
    [39, 34], // left cheek tuck
    [37, 27], // left ear base
    [38, 16],
    [44, 13], // left ear outer peak
    [52, 20],
  ];
  return resampleClosedCatmullRom(anchors, n);
}

const INF_PTS = buildInfinityPoints(SAMPLES);
const MOTCHI_PTS = buildMotchiPoints(SAMPLES);

function easeInOut(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

function pointsToPath(pts: Pt[]): string {
  if (!pts.length) return "";
  return (
    `M ${pts[0][0].toFixed(2)} ${pts[0][1].toFixed(2)} ` +
    pts
      .slice(1)
      .map((p) => `L ${p[0].toFixed(2)} ${p[1].toFixed(2)}`)
      .join(" ") +
    " Z"
  );
}

function segmentPath(pts: Pt[], headIdx: number, tailCount: number): string {
  const n = pts.length;
  if (!n) return "";
  const seg: Pt[] = [];
  for (let k = tailCount; k >= 0; k--) {
    const idx = (((headIdx - k) % n) + n) % n;
    seg.push(pts[idx]);
  }
  return (
    `M ${seg[0][0].toFixed(2)} ${seg[0][1].toFixed(2)} ` +
    seg
      .slice(1)
      .map((p) => `L ${p[0].toFixed(2)} ${p[1].toFixed(2)}`)
      .join(" ")
  );
}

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
  const [frame, setFrame] = useState(0);

  // Continuous GIF-like 5.6s cycle:
  // 0..0.32: Infinity -> Motchi (sweeping left-to-right), 0.32..0.55: Motchi full loop,
  // 0.55..0.87: Motchi -> Infinity, 0.87..1.0: Infinity hold & repeat
  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    const tick = (now: number) => {
      setFrame(Math.max(0, (now - start) / 1000));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, []);

  const safeFrame = Math.max(0, frame);
  const cycle = (safeFrame % 5.6) / 5.6;
  const rawMorph =
    cycle < 0.32
      ? easeInOut(cycle / 0.32)
      : cycle < 0.55
        ? 1
        : cycle < 0.87
          ? 1 - easeInOut((cycle - 0.55) / 0.32)
          : 0;

  // Sweep morph left-to-right across the shape so the left side transforms first and right follows
  const morphed: Pt[] = INF_PTS.map((ip, i) => {
    const mp = MOTCHI_PTS[i];
    const xNorm = Math.max(0, Math.min(1, (ip[0] - 24) / 72));
    const localM = Math.max(0, Math.min(1, rawMorph * 1.45 - xNorm * 0.45));
    return [ip[0] + (mp[0] - ip[0]) * localM, ip[1] + (mp[1] - ip[1]) * localM];
  });

  // Leading point of light completes 2 full loops per 5.6s cycle
  const lightFrac = ((safeFrame / 2.2) % 1 + 1) % 1;
  const exactIdx = lightFrac * SAMPLES;
  const headIdx = ((Math.floor(exactIdx) % SAMPLES) + SAMPLES) % SAMPLES;
  const nextIdx = (headIdx + 1) % SAMPLES;
  const frac = exactIdx - Math.floor(exactIdx);
  const leadPt: Pt = [
    morphed[headIdx][0] + (morphed[nextIdx][0] - morphed[headIdx][0]) * frac,
    morphed[headIdx][1] + (morphed[nextIdx][1] - morphed[headIdx][1]) * frac,
  ];
  const basePath = pointsToPath(morphed);
  const trailPath = segmentPath(morphed, headIdx, 18);
  // Motchi edge color shifts smoothly green -> amber -> coral along the outer line
  const leadColor = (() => {
    const lerp = (a: number, b: number, k: number) => Math.round(a + (b - a) * k);
    const [c0, c1, k] = lightFrac < 0.5
      ? [[52, 211, 153], [251, 191, 36], lightFrac * 2]
      : [[251, 191, 36], [251, 113, 133], (lightFrac - 0.5) * 2];
    return `rgb(${lerp(c0[0], c1[0], k)}, ${lerp(c0[1], c1[1], k)}, ${lerp(c0[2], c1[2], k)})`;
  })();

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
        border: "1px solid rgba(255, 255, 255, 0.14)",
        background: "radial-gradient(circle at 50% 40%, rgba(52, 211, 153, 0.10), rgba(14, 17, 25, 0.88) 72%)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 10,
      }}
    >
      <div
        style={{
          width: 120,
          height: 82,
          borderRadius: 22,
          border: "1px solid rgba(255,255,255,0.12)",
          background: "rgba(12, 13, 18, 0.92)",
          boxShadow: `0 0 22px ${leadColor}26`,
          display: "grid",
          placeItems: "center",
        }}
      >
        <svg width="120" height="80" viewBox="0 0 120 80" aria-hidden="true" style={{ overflow: "visible" }}>
          <defs>
            <linearGradient id="motchi-morph-hud-grad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#34d399" />
              <stop offset="50%" stopColor="#fbbf24" />
              <stop offset="100%" stopColor="#fb7185" />
            </linearGradient>
          </defs>
          {/* Crisp white base outer line */}
          <path
            d={basePath}
            fill="none"
            stroke="#ffffff"
            strokeOpacity="0.9"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Agent HUD color highlight right where the point of light sweeps */}
          <path
            d={trailPath}
            fill="none"
            stroke="url(#motchi-morph-hud-grad)"
            strokeWidth="4.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          {/* Leading point of light */}
          <circle cx={leadPt[0]} cy={leadPt[1]} r="8.5" fill={leadColor} opacity="0.38" />
          <circle cx={leadPt[0]} cy={leadPt[1]} r="3.4" fill="#ffffff" />
        </svg>
      </div>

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
                  border: active ? "1px solid rgba(52, 211, 153, 0.55)" : "1px solid rgba(255,255,255,0.1)",
                  background: active ? "rgba(52, 211, 153, 0.16)" : done ? "rgba(251, 191, 36, 0.14)" : "rgba(255,255,255,0.04)",
                  color: active ? "#6ee7b7" : done ? "#fde68a" : "rgba(255,255,255,0.52)",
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

  const aheadOfRelease =
    release?.status === "current" &&
    Boolean(release.installed) &&
    Boolean(release.version) &&
    compareSemver(release.installed!, release.version!) > 0;
  const releaseSubtitle = !release
    ? undefined
    : aheadOfRelease
      ? t(
          `You're running a newer local build (${release.installed}) than the latest GitHub release.`,
          `当前为较新的本地版本（${release.installed}），高于最新 GitHub 版本。`,
        )
      : status[release.status];

  return <Page>
    <Section title={t("Motchi Hub updates", "Motchi Hub 更新")}>
      <Row title={t("Installed version", "已安装版本")} subtitle={release?.installed ?? "—"}>
        <SmallButton disabled={busy || installing} onClick={() => void check()}>
          {busy ? t("Checking…", "正在检查…") : t("Check for updates", "检查更新")}
        </SmallButton>
      </Row>
      <Row
        title={
          release?.version
            ? `${t("Latest GitHub release", "最新 GitHub 版本")}: v${release.version.replace(/^v/, "")}${release.prerelease ? t(" preview", " 预览版") : ""}`
            : t("Beta downloads", "测试版下载")
        }
        subtitle={releaseSubtitle}
        detail={release?.status === "available" || release?.status === "bootstrap_required" ? release?.asset : undefined}
      >
        {release?.status === "available"
          ? <SmallButton disabled={installing || busy} onClick={() => void install()}>
              {installing ? t("Updating…", "正在更新…") : t("Update", "更新")}
            </SmallButton>
            : <SmallButton onClick={() => {
              const target = release?.url ?? releases;
              void actionRef.current("extension", {
                method: "motchi.workbench",
                params: { action: "open_external_url", arguments: { url: target } },
              }).catch(() => {
                window.open(target, "_blank", "noopener,noreferrer");
              });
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
