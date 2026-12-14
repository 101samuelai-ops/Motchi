import { useEffect, useRef, useState } from "react";
import motchiIcon from "./motchi-hub-icon.png";

type LoginAccount = {
  signedIn?: boolean;
  githubLogin?: string;
  handle?: string;
  os?: string;
  ghCliAvailable?: boolean;
};

// Rounded Motchi silhouette orbit for the glowing point-of-light loader
const MOTCHI_ORBIT_PATH =
  "M 56 12 C 80 12, 100 32, 100 56 C 100 80, 80 100, 56 100 C 32 100, 12 80, 12 56 C 12 32, 32 12, 56 12";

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
  const [statusText, setStatusText] = useState("Starting Motchi Hub…");
  const [error, setError] = useState("");
  const [showToken, setShowToken] = useState(false);
  const [token, setToken] = useState("");
  const startedRef = useRef(false);

  useEffect(() => {
    if (loaded || startedRef.current) return;
    const fallback = window.setTimeout(() => {
      if (!startedRef.current) {
        startedRef.current = true;
        setPhase("prompt");
        setStatusText("Sign in with GitHub to sync your Motchi Hub identity and send cross-OS friend messages.");
      }
    }, 3000);
    return () => window.clearTimeout(fallback);
  }, [loaded]);

  useEffect(() => {
    if (!loaded || startedRef.current) return;
    startedRef.current = true;

    if (account?.signedIn) {
      setPhase("ready");
      setStatusText(`Verifying @${account.githubLogin || account.handle || "GitHub"} & syncing Friends Mailbox…`);
      void call("hub_account", { op: "sync_friends" }).catch(() => {});
      const timer = window.setTimeout(() => {
        setStatusText(`Welcome back, @${account.githubLogin || account.handle || "Motchi"}`);
        window.setTimeout(onEnter, 450);
      }, 650);
      return () => window.clearTimeout(timer);
    }

    setPhase("prompt");
    setStatusText("Sign in with GitHub to sync your Motchi Hub identity and send cross-OS friend messages.");
  }, [loaded, account?.signedIn, account?.githubLogin, account?.handle, call, onEnter]);

  async function signInWithGitHub(explicitToken?: string) {
    setError("");
    setPhase("signing_in");
    setStatusText(explicitToken ? "Verifying GitHub token…" : "Checking GitHub CLI session…");
    try {
      const op = explicitToken ? "github_sign_in" : "github_detect";
      const res = (await call("hub_account", explicitToken ? { op, token: explicitToken } : { op })) as LoginAccount;
      setStatusText(`Signed in as @${res?.githubLogin || res?.handle || "GitHub"} · Preparing Friends Mailbox…`);
      void call("hub_account", { op: "sync_friends" }).catch(() => {});
      setPhase("ready");
      window.setTimeout(onEnter, 650);
    } catch (err) {
      setPhase("prompt");
      setError(String(err));
      setStatusText("Sign in with GitHub CLI or paste a GitHub token with gist scope.");
    }
  }

  const loading = phase === "checking" || phase === "signing_in" || phase === "ready";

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
        padding: 24,
        background:
          "radial-gradient(circle at 50% 38%, rgba(139, 92, 246, 0.16), rgba(14, 17, 27, 0.98) 62%)",
        color: "#f3f4f6",
      }}
    >
      <style>{`
        @keyframes motchi-breathe {
          0%, 100% { transform: scale(1); filter: drop-shadow(0 0 10px rgba(167,139,250,0.45)); }
          50% { transform: scale(1.06); filter: drop-shadow(0 0 22px rgba(56,189,248,0.72)); }
        }
        @keyframes motchi-orbit-trail {
          0% { stroke-dashoffset: 280; }
          100% { stroke-dashoffset: 0; }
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
            <linearGradient id="motchi-login-ring" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor="#a78bfa" />
              <stop offset="50%" stopColor="#38bdf8" />
              <stop offset="100%" stopColor="#34d399" />
            </linearGradient>
            <radialGradient id="motchi-login-point" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="1" />
              <stop offset="45%" stopColor="#7dd3fc" stopOpacity="0.95" />
              <stop offset="100%" stopColor="#a78bfa" stopOpacity="0" />
            </radialGradient>
          </defs>
          <path
            id="motchi-login-orbit"
            d={MOTCHI_ORBIT_PATH}
            fill="none"
            stroke="rgba(255,255,255,0.1)"
            strokeWidth="2.5"
          />
          <path
            d={MOTCHI_ORBIT_PATH}
            fill="none"
            stroke="url(#motchi-login-ring)"
            strokeWidth="3"
            strokeLinecap="round"
            strokeDasharray="64 216"
            style={{
              animation: `motchi-orbit-trail ${loading ? "1.6s" : "3.6s"} linear infinite`,
            }}
          />
          <g>
            <circle r="9" fill="url(#motchi-login-point)" />
            <circle r="3" fill="#ffffff" />
            <animateMotion dur={loading ? "1.6s" : "3.6s"} repeatCount="indefinite">
              <mpath href="#motchi-login-orbit" />
            </animateMotion>
          </g>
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
              border: "1px solid rgba(167, 139, 250, 0.45)",
              background: "linear-gradient(135deg, rgba(139, 92, 246, 0.32), rgba(56, 189, 248, 0.24))",
              color: "#ffffff",
              fontSize: 13,
              fontWeight: 600,
              cursor: "pointer",
            }}
          >
            Continue with GitHub
          </button>

          {!showToken ? (
            <button
              type="button"
              onClick={() => setShowToken(true)}
              style={{
                background: "transparent",
                border: "none",
                color: "rgba(255,255,255,0.68)",
                fontSize: 12,
                cursor: "pointer",
                padding: "4px 8px",
              }}
            >
              Or sign in with a GitHub Token
            </button>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (token.trim()) void signInWithGitHub(token.trim());
              }}
              style={{ display: "flex", gap: 6, width: "100%" }}
            >
              <input
                type="password"
                placeholder="GitHub token (gist scope)"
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
