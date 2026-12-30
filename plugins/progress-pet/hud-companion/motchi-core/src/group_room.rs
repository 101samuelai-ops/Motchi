//! Group Chat Room backend in pure Rust:
//! - Single append-only SQLite event log (`group_room_events`)
//! - Decision Ledger (`group_room_decisions`) with struck-off/final states linked to MRT Map `station_event_id`
//! - Idea 2: 3-tier BabelTele + Decision-Diff token-saving context bundle
//! - Explicit `@mention` parallel fan-out + hard 3-hop cap + blocking approval gates
use crate::routing::explicit_agents;
use crate::store::{now_secs, validate_text, MotchiStore};
use crate::tokens::{build_babeltele_bundle, DecisionItem};
use rusqlite::params;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};

pub const MAX_MENTION_HOPS: i64 = 3;

pub fn post_event(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let room_id = validate_text(args.get("room_id").or_else(|| args.get("roomId")), "room_id", 200)?;
    let project_id = args["project_id"]
        .as_str()
        .or_else(|| args["projectId"].as_str())
        .unwrap_or("")
        .to_owned();
    let speaker = args["speaker"].as_str().unwrap_or("user").to_owned();
    let kind = args["kind"].as_str().unwrap_or("message").to_owned();
    let visibility = args["visibility"].as_str().unwrap_or("chat").to_owned();
    let body = validate_text(args.get("body").or_else(|| args.get("text")), "body", 16000)?;
    let parent_id = args["parent_id"].as_str().map(str::to_owned);
    let reply_to = args["reply_to"].as_str().map(str::to_owned);
    let hop = args["hop"].as_i64().unwrap_or(0);
    if hop > MAX_MENTION_HOPS {
        return Err(format!("Group room hop cap ({MAX_MENTION_HOPS}) exceeded."));
    }
    let mentions = explicit_agents(&body);
    let event_id = format!("ev-{}", &uuid::Uuid::new_v4().simple().to_string()[..12]);
    let content_hash = format!("{:x}", Sha256::digest(body.as_bytes()));
    let meta = json!({"mentions": mentions});
    let meta_str = serde_json::to_string(&meta).unwrap_or_else(|_| "{}".into());
    let ts = now_secs();
    let c = store.connect_projects()?;
    c.execute(
        "INSERT INTO group_room_events(event_id, room_id, project_id, parent_id, reply_to, speaker, kind, visibility, body, content_hash, hop, meta, created_at)
         VALUES(?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13)",
        params![
            event_id, room_id, project_id, parent_id, reply_to, speaker, kind, visibility, body, content_hash, hop, meta_str, ts
        ],
    )
    .map_err(|e| e.to_string())?;
    let seq = c.last_insert_rowid();
    Ok(json!({
        "seq": seq,
        "event_id": event_id,
        "room_id": room_id,
        "project_id": project_id,
        "speaker": speaker,
        "kind": kind,
        "body": body,
        "hop": hop,
        "mentions": mentions,
        "created_at": ts,
    }))
}

pub fn record_decision(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let room_id = validate_text(args.get("room_id").or_else(|| args.get("roomId")), "room_id", 200)?;
    let title = validate_text(args.get("title"), "title", 240)?;
    let body = args["body"].as_str().unwrap_or("").to_owned();
    let proposed_by = args["proposed_by"].as_str().unwrap_or("user").to_owned();
    let status = args["status"].as_str().unwrap_or("final").to_owned();
    let station_event_id = args["station_event_id"]
        .as_str()
        .map(str::to_owned)
        .unwrap_or_else(|| format!("ev-{}", &uuid::Uuid::new_v4().simple().to_string()[..12]));
    let decision_id = args["decision_id"]
        .as_str()
        .map(str::to_owned)
        .unwrap_or_else(|| format!("dec-{}", &uuid::Uuid::new_v4().simple().to_string()[..10]));
    let ts = now_secs();
    let c = store.connect_projects()?;
    c.execute(
        "INSERT INTO group_room_decisions(decision_id, room_id, title, body, proposed_by, status, superseded_by, reason, station_event_id, updated_at)
         VALUES(?1, ?2, ?3, ?4, ?5, ?6, NULL, '', ?7, ?8)
         ON CONFLICT(decision_id) DO UPDATE SET title=excluded.title, body=excluded.body, status=excluded.status, updated_at=excluded.updated_at",
        params![decision_id, room_id, title, body, proposed_by, status, station_event_id, ts],
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({
        "decision_id": decision_id,
        "room_id": room_id,
        "title": title,
        "body": body,
        "status": status,
        "station_event_id": station_event_id,
        "updated_at": ts,
    }))
}

pub fn strike_decision(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let decision_id = validate_text(args.get("decision_id"), "decision_id", 120)?;
    let reason = args["reason"].as_str().unwrap_or("Struck off").to_owned();
    let superseded_by = args["superseded_by"].as_str().map(str::to_owned);
    let ts = now_secs();
    let c = store.connect_projects()?;
    let n = c
        .execute(
            "UPDATE group_room_decisions SET status='struck_off', reason=?1, superseded_by=?2, updated_at=?3 WHERE decision_id=?4",
            params![reason, superseded_by, ts, decision_id],
        )
        .map_err(|e| e.to_string())?;
    if n == 0 {
        return Err("Unknown decision_id.".into());
    }
    Ok(json!({"decision_id": decision_id, "status": "struck_off", "reason": reason, "updated_at": ts}))
}

pub fn resolve_gate(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let gate_id = validate_text(args.get("gate_id"), "gate_id", 120)?;
    let answer = validate_text(args.get("answer"), "answer", 2000)?;
    let status = args["status"].as_str().unwrap_or("approved");
    let ts = now_secs();
    let c = store.connect_projects()?;
    let n = c
        .execute(
            "UPDATE group_room_gates SET status=?1, answer=?2, resolved_at=?3 WHERE gate_id=?4",
            params![status, answer, ts, gate_id],
        )
        .map_err(|e| e.to_string())?;
    if n == 0 {
        return Err("Unknown gate_id.".into());
    }
    Ok(json!({"gate_id": gate_id, "status": status, "answer": answer, "resolved_at": ts}))
}

pub fn snapshot(store: &MotchiStore, room_id: &str, max_tokens: usize) -> Result<Value, String> {
    let c = store.connect_projects()?;
    let mut ev_stmt = c
        .prepare("SELECT seq, event_id, speaker, kind, visibility, body, hop, meta, created_at FROM group_room_events WHERE room_id=?1 ORDER BY seq ASC LIMIT 200")
        .map_err(|e| e.to_string())?;
    let mut events = Vec::new();
    let mut raw_events = Vec::new();
    for row in ev_stmt
        .query_map([room_id], |r| {
            let eid: String = r.get(1)?;
            let speaker: String = r.get(2)?;
            let body: String = r.get(5)?;
            let meta: Value = serde_json::from_str(&r.get::<_, String>(7)?).unwrap_or_else(|_| json!({}));
            Ok((
                json!({
                    "seq": r.get::<_, i64>(0)?,
                    "event_id": eid,
                    "speaker": speaker,
                    "kind": r.get::<_, String>(3)?,
                    "visibility": r.get::<_, String>(4)?,
                    "body": body,
                    "hop": r.get::<_, i64>(6)?,
                    "meta": meta,
                    "created_at": r.get::<_, f64>(8)?,
                }),
                (eid, speaker, body),
            ))
        })
        .map_err(|e| e.to_string())?
    {
        let (ev_json, raw) = row.map_err(|e| e.to_string())?;
        events.push(ev_json);
        raw_events.push(raw);
    }

    let mut dec_stmt = c
        .prepare("SELECT decision_id, title, body, proposed_by, status, superseded_by, reason, station_event_id, updated_at FROM group_room_decisions WHERE room_id=?1 ORDER BY updated_at ASC")
        .map_err(|e| e.to_string())?;
    let mut decisions_json = Vec::new();
    let mut decision_items = Vec::new();
    for row in dec_stmt
        .query_map([room_id], |r| {
            let item = DecisionItem {
                decision_id: r.get(0)?,
                title: r.get(1)?,
                body: r.get(2)?,
                status: r.get(4)?,
                reason: r.get(6)?,
                station_event_id: r.get(7)?,
            };
            let v = json!({
                "decision_id": item.decision_id,
                "title": item.title,
                "body": item.body,
                "proposed_by": r.get::<_, String>(3)?,
                "status": item.status,
                "superseded_by": r.get::<_, Option<String>>(5)?,
                "reason": item.reason,
                "station_event_id": item.station_event_id,
                "updated_at": r.get::<_, f64>(8)?,
            });
            Ok((v, item))
        })
        .map_err(|e| e.to_string())?
    {
        let (v, item) = row.map_err(|e| e.to_string())?;
        decisions_json.push(v);
        decision_items.push(item);
    }

    let mut gate_stmt = c
        .prepare("SELECT gate_id, event_id, agent, action_summary, status, answer, created_at, resolved_at FROM group_room_gates WHERE room_id=?1 ORDER BY created_at DESC LIMIT 30")
        .map_err(|e| e.to_string())?;
    let mut gates = Vec::new();
    for row in gate_stmt
        .query_map([room_id], |r| {
            Ok(json!({
                "gate_id": r.get::<_, String>(0)?,
                "event_id": r.get::<_, String>(1)?,
                "agent": r.get::<_, String>(2)?,
                "action_summary": r.get::<_, String>(3)?,
                "status": r.get::<_, String>(4)?,
                "answer": r.get::<_, String>(5)?,
                "created_at": r.get::<_, f64>(6)?,
                "resolved_at": r.get::<_, Option<f64>>(7)?,
            }))
        })
        .map_err(|e| e.to_string())?
    {
        gates.push(row.map_err(|e| e.to_string())?);
    }

    let bundle = build_babeltele_bundle(&decision_items, &raw_events, "", max_tokens.max(256));
    Ok(json!({
        "room_id": room_id,
        "events": events,
        "decisions": decisions_json,
        "gates": gates,
        "contextBundle": bundle,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    #[test]
    fn group_room_post_decision_and_bundle_work() {
        let dir = PathBuf::from(format!("/tmp/motchi-core-gr-{}", uuid::Uuid::new_v4().simple()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let ev = post_event(&store, &json!({"room_id": "group:p1:coding", "speaker": "user", "body": "@codex @claude audit the API"})).unwrap();
        assert_eq!(ev["mentions"], json!(["codex", "claude"]));
        let dec = record_decision(&store, &json!({"room_id": "group:p1:coding", "title": "Use Rust", "body": "In-process motchi-core"})).unwrap();
        assert_eq!(dec["status"], "final");
        let snap = snapshot(&store, "group:p1:coding", 512).unwrap();
        assert_eq!(snap["events"].as_array().unwrap().len(), 1);
        assert_eq!(snap["decisions"].as_array().unwrap().len(), 1);
        let _ = std::fs::remove_dir_all(dir);
    }
}
