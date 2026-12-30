// Strict per-project Group Room Decision Ledger & BabelTele Token-Savings Pill.
import { useEffect, useState } from "react";
import "./ui-modules.css";

interface DecisionRow {
  decision_id: string;
  title: string;
  body: string;
  status: string;
  reason?: string;
  station_event_id?: string;
}

interface RoomBundle {
  raw_tokens: number;
  compressed_tokens: number;
  saved_tokens: number;
  compression_ratio: number;
}

export function DecisionLedgerPanel({
  projectId,
  roomId,
  request,
}: {
  projectId?: string | null;
  roomId?: string | null;
  request: (method: string, params?: unknown) => Promise<unknown>;
}) {
  const [decisions, setDecisions] = useState<DecisionRow[]>([]);
  const [bundle, setBundle] = useState<RoomBundle | null>(null);
  const [hideStruck, setHideStruck] = useState(false);

  useEffect(() => {
    if (!projectId || !roomId || !roomId.includes(projectId)) {
      setDecisions([]);
      setBundle(null);
      return;
    }
    let active = true;
    void (request("motchi.workbench", {
      action: "group_room_snapshot",
      arguments: { room_id: roomId, max_tokens: 1600 },
    }) as Promise<{ decisions?: DecisionRow[]; contextBundle?: RoomBundle }>)
      .then(snap => {
        if (!active) return;
        setDecisions(Array.isArray(snap?.decisions) ? snap.decisions : []);
        setBundle(snap?.contextBundle || null);
      })
      .catch(() => {
        if (active) {
          setDecisions([]);
          setBundle(null);
        }
      });
    return () => {
      active = false;
    };
  }, [projectId, roomId, request]);

  const visible = hideStruck
    ? decisions.filter(d => d.status !== "struck_off" && d.status !== "superseded")
    : decisions;

  return (
    <div className="decision-ledger-panel">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
        {bundle && (
          <span className="token-savings-pill" title="BabelTele + Decision-Diff token compression">
            Saved {bundle.saved_tokens} tok ({Math.round((1 - bundle.compression_ratio) * 100)}%)
          </span>
        )}
        <button
          type="button"
          className="wb-turn-action-btn"
          onClick={() => setHideStruck(v => !v)}
        >
          {hideStruck ? "Show struck-off" : "Hide struck-off"}
        </button>
      </div>
      {visible.length === 0 ? (
        <div className="neural-brief-card">
          No decisions recorded for this project room yet. Decisions stay strictly scoped to this project.
        </div>
      ) : (
        visible.map(d => {
          const isStruck = d.status === "struck_off" || d.status === "superseded";
          return (
            <div key={d.decision_id} className={`decision-card${isStruck ? " is-struck" : ""}`}>
              <div className="decision-card-head">
                <strong>{d.title}</strong>
                <span className={`decision-badge ${isStruck ? "is-struck" : d.status === "final" ? "is-final" : "is-proposed"}`}>
                  {d.status}
                </span>
              </div>
              {d.body && <div style={{ opacity: 0.82 }}>{d.body}</div>}
              {isStruck && d.reason && <div style={{ opacity: 0.65, fontSize: 11 }}>Reason: {d.reason}</div>}
            </div>
          );
        })
      )}
    </div>
  );
}
