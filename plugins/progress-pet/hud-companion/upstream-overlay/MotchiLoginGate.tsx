import { useEffect, useRef, useState } from "react";
import motchiIcon from "./motchi-hub-icon.png";

type LoginAccount = {
  signedIn?: boolean;
  githubLogin?: string;
  handle?: string;
  os?: string;
  ghCliAvailable?: boolean;
};

// Exact circle r=44 centered at (56,56): circumference = 2 * pi * 44 = 276.46
const ORBIT_R = 44;
const ORBIT_CIRC = 2 * Math.PI * ORBIT_R;
const TAIL_LEN = 66;
const GITHUB_DIRECT_AUTH_URL =
  "https://github.com/settings/tokens/new?description=Motchi%20Hub%20Friends&scopes=gist,read:user";

export function MotchiLoginGate({
  account,
  loaded,
  call,
  onEnter,
}: {
  account?: LoginAccount;
  loaded: boolean;
  call: (action: string, args: unknown) => Promise<unknown>;
  onEnter: () => void;
}) {
  const [phase, setPhase] = useState<"checking" | "prompt" | "signing_in" | "ready">("checking");
  const phaseRef = useRef(phase);
  phaseRef.current = phase;
  const [statusText, setStatusText] = useState("Starting Motchi Hub…");
  const [error, setError] = useState("");
  const [showToken, setShowToken] = useState(false);
  const [token, setToken] = useState("");
  const [angle, setAngle] = useState(0);
  const startedRef = useRef(false);
  const manualAuthRef = useRef(false);
  const onEnterRef = useRef(onEnter);
  const callRef = useRef(call);
  const accountLabelRef = useRef("Motchi");
  onEnterRef.current = onEnter;
  callRef.current = call;
  if (account?.githubLogin || account?.handle) {
    accountLabelRef.current = account.githubLogin || account.handle || "Motchi";
  }

  const loading = phase === "checking" || phase === "signing_in" || phase === "ready";

  // Smooth rAF loop so the glowing point of light ALWAYS leads at the exact front of the trail
  useEffect(() => {
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      const speed = loading ? 3.8 : 1.75; // rad/s
      setAngle((prev) => (prev + dt * speed) % (Math.PI * 2));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [loading]);

  useEffect(() => {
    if (loaded || startedRef.current) return;
    const fallback = window.setTimeout(() => {
      if (!startedRef.current && phaseRef.current === "checking") {
        setPhase("prompt");
        setStatusText("Sign in with GitHub to sync your Motchi Hub identity and send cross-OS friend messages.");
      }
    }, 3000);
    return () => window.clearTimeout(fallback);
  }, [loaded]);

  useEffect(() => {
    if (!loaded || startedRef.current || manualAuthRef.current) return;
    startedRef.current = true;

    if (account?.signedIn) {
      const label = account.githubLogin || account.handle || "GitHub";
      accountLabelRef.current = account.githubLogin || account.handle || "Motchi";
      setPhase("ready");
      setStatusText(`Verifying @${label} & syncing Friends Mailbox…`);
      void callRef.current("hub_account", { op: "sync_friends" }).catch(() => {});
      return;
    }

    setPhase("prompt");
    setStatusText("Sign in with GitHub to sync your Motchi Hub identity and send cross-OS friend messages.");
  }, [loaded, account?.signedIn, account?.githubLogin, account?.handle]);

  // Enter once when ready; using refs keeps parent re-renders (inline onEnter) from cancelling the timer.
  useEffect(() => {
    if (phase !== "ready") return;
    let enterTimer: number | undefined;
    const welcomeTimer = window.setTimeout(() => {
      setStatusText(`Welcome back, @${accountLabelRef.current}`);
      enterTimer = window.setTimeout(() => onEnterRef.current(), 450);
    }, 650);
    return () => {
      window.clearTimeout(welcomeTimer);
      if (enterTimer !== undefined) window.clearTimeout(enterTimer);
    };
  }, [phase]);

  async function signInWithGitHub(explicitToken?: string) {
    manualAuthRef.current = true;
    startedRef.current = true;
    setError("");
    setPhase("signing_in");
    setStatusText(explicitToken ? "Verifying GitHub token…" : "Checking GitHub sign-in…");
    try {
      const op = explicitToken ? "github_sign_in" : "github_detect";
      const res = (await call("hub_account", explicitToken ? { op, token: explicitToken } : { op })) as LoginAccount;
      const label = res?.githubLogin || res?.handle || "GitHub";
      accountLabelRef.current = res?.githubLogin || res?.handle || "Motchi";
      setStatusText(`Signed in as @${label} · Preparing Friends Mailbox…`);
      void call("hub_account", { op: "sync_friends" }).catch(() => {});
      setPhase("ready");
    } catch (err) {
      setPhase("prompt");
      setError(String(err));
      setShowToken(true);
      setStatusText("Click 'Open GitHub in Browser' to authorize Motchi Hub, then paste the token below.");
    }
  }

  function openGitHubBrowser() {
    setShowToken(true);
    setStatusText("Opening GitHub in your browser — authorize gist + read:user and paste the token here.");
    void callRef.current("open_external_url", { url: GITHUB_DIRECT_AUTH_URL }).catch(() => {
      window.open(GITHUB_DIRECT_AUTH_URL, "_blank", "noopener,noreferrer");
    });
  }

  // Leading point coordinates on the circle (starting from top -pi/2, moving clockwise)
  const theta = angle - Math.PI / 2;
  const leadX = 56 + ORBIT_R * Math.cos(theta);
  const leadY = 56 + ORBIT_R * Math.sin(theta);
  // Trail sits strictly behind the leading point
  const progress = angle / (Math.PI * 2);
  const trailOffset = TAIL_LEN - progress * ORBIT_CIRC;
  // Motchi edge color shifts smoothly green -> amber -> coral along the orbit
  const hudColor = (() => {
    const lerp = (a: number, b: number, t: number) => Math.round(a + (b - a) * t);
    const [c0, c1, k] = progress < 0.5
      ? [[52, 211, 153], [251, 191, 36], progress * 2]
      : [[251, 191, 36], [251, 113, 133], (progress - 0.5) * 2];
    return `rgb(${lerp(c0[0], c1[0], k)}, ${lerp(c0[1], c1[1], k)}, ${lerp(c0[2], c1[2], k)})`;
  })();

  return (
    <div
      className="motchi-login-gate"
      role="main"
      aria-label="Motchi Hub Sign-in"
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 90,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        overflowY: "auto",
        padding: "24px 24px 68px",
        background:
          "radial-gradient(circle at 50% 38%, rgba(52, 211, 153, 0.10), rgba(14, 17, 27, 0.98) 62%)",
        color: "#f3f4f6",
      }}
    >
      <style>{`
        @keyframes motchi-breathe {
          0%, 100% { transform: scale(1); filter: drop-shadow(0 0 10px rgba(52,211,153,0.4)); }
          50% { transform: scale(1.06); filter: drop-shadow(0 0 20px rgba(251,191,36,0.62)); }
        }
      `}</style>

      <div
        style={{
          position: "relative",
          width: 112,
          height: 112,
          display: "grid",
          placeItems: "center",
          marginBottom: 18,
        }}
      >
        <svg
          width="112"
          height="112"
          viewBox="0 0 112 112"
          aria-hidden="true"
          style={{ position: "absolute", inset: 0, overflow: "visible" }}
        >
          <defs>
            <linearGradient id="motchi-hud-orbit-grad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#34d399" />
              <stop offset="50%" stopColor="#fbbf24" />
              <stop offset="100%" stopColor="#fb7185" />
            </linearGradient>
          </defs>
          <circle
            cx="56"
            cy="56"
            r={ORBIT_R}
            fill="none"
            stroke="rgba(255,255,255,0.16)"
            strokeWidth="2.5"
          />
          <circle
            cx="56"
            cy="56"
            r={ORBIT_R}
            fill="none"
            stroke="url(#motchi-hud-orbit-grad)"
            strokeWidth="3.2"
            strokeLinecap="round"
            strokeDasharray={`${TAIL_LEN} ${ORBIT_CIRC - TAIL_LEN}`}
            strokeDashoffset={trailOffset}
            transform="rotate(-90 56 56)"
          />
          <circle cx={leadX} cy={leadY} r="9" fill={hudColor} opacity="0.34" />
          <circle cx={leadX} cy={leadY} r="3.6" fill="#ffffff" />
        </svg>

        <img
          src={motchiIcon}
          alt="Motchi Hub"
          width={54}
          height={54}
          style={{
            borderRadius: 14,
            animation: "motchi-breathe 3.2s ease-in-out infinite",
          }}
        />
      </div>

      <h1 style={{ margin: "0 0 6px", fontSize: 20, fontWeight: 700, letterSpacing: "-0.02em" }}>
        Motchi Hub
      </h1>

      {phase === "prompt" && (
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 10,
            marginTop: 14,
            width: "100%",
            maxWidth: 340,
          }}
        >
          <button
            type="button"
            onClick={() => void signInWithGitHub()}
            style={{
              width: "100%",
              padding: "10px 16px",
              borderRadius: 10,
              border: "1px solid rgba(52, 211, 153, 0.45)",
              background: "linear-gradient(135deg, rgba(52, 211, 153, 0.24), rgba(251, 191, 36, 0.16), rgba(251, 113, 133, 0.2))",
              color: "#ffffff",
              fontSize: 13,
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            Continue with GitHub
          </button>

          <button
            type="button"
            onClick={openGitHubBrowser}
            style={{
              width: "100%",
              padding: "8px 14px",
              borderRadius: 10,
              border: "1px solid rgba(255,255,255,0.16)",
              background: "rgba(255,255,255,0.05)",
              color: "#e2e8f0",
              fontSize: 12,
              fontWeight: 500,
              cursor: "pointer",
            }}
          >
            Open GitHub Sign-in in Browser ↗
          </button>

          {showToken && (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (token.trim()) void signInWithGitHub(token.trim());
              }}
              style={{ display: "flex", gap: 6, width: "100%" }}
            >
              <input
                type="password"
                placeholder="Paste GitHub token (gist + read:user)"
                autoFocus
                value={token}
                onChange={(e) => setToken(e.target.value)}
                style={{
                  flex: 1,
                  padding: "8px 10px",
                  borderRadius: 8,
                  border: "1px solid rgba(255,255,255,0.16)",
                  background: "rgba(0,0,0,0.38)",
                  color: "#ffffff",
                  fontSize: 12,
                }}
              />
              <button
                type="submit"
                disabled={!token.trim()}
                style={{
                  padding: "8px 12px",
                  borderRadius: 8,
                  border: "1px solid rgba(52,211,153,0.45)",
                  background: "rgba(52,211,153,0.2)",
                  color: "#6ee7b7",
                  fontSize: 12,
                  fontWeight: 600,
                  cursor: "pointer",
                }}
              >
                Connect
              </button>
            </form>
          )}

          <button
            type="button"
            onClick={() => {
              try {
                sessionStorage.setItem("motchi-login-skipped", "1");
              } catch {
                /* ignore */
              }
              onEnter();
            }}
            style={{
              marginTop: 4,
              background: "transparent",
              border: "none",
              color: "rgba(255,255,255,0.48)",
              fontSize: 12,
              cursor: "pointer",
              padding: "4px 10px",
            }}
          >
            Skip for now
          </button>
        </div>
      )}

      {error && (
        <p
          role="alert"
          style={{
            marginTop: 12,
            maxWidth: 380,
            textAlign: "center",
            fontSize: 12,
            color: "#fda4af",
          }}
        >
          {error}
        </p>
      )}

      <div
        role="status"
        aria-live="polite"
        style={{
          position: "fixed",
          bottom: 26,
          left: 16,
          right: 16,
          textAlign: "center",
          fontSize: 12,
          color: "rgba(226, 232, 240, 0.72)",
        }}
      >
        {statusText}
      </div>
    </div>
  );
}
