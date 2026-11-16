//! Read only the completed top-level Hermes answer named by an observed session.
use rusqlite::{Connection, OpenFlags, OptionalExtension};
use serde_json::{json, Value};
use std::{path::Path, time::Duration};

pub fn append(snapshot: &Value, replies: &mut Vec<Value>) {
    for session in snapshot["sessions"].as_array().into_iter().flatten()
        .filter(|s| s["source"] == "hermes").take(32)
    {
        let Ok(Some(reply)) = read(session) else { continue; };
        if let Some(existing) = replies.iter_mut().find(|r| r["key"] == reply["key"]) {
            *existing = reply;
        } else {
            replies.push(reply);
        }
    }
    replies.sort_by(|a,b| b["at"].as_f64().unwrap_or(0.).total_cmp(&a["at"].as_f64().unwrap_or(0.)));
    replies.truncate(64);
}

pub fn read(session: &Value) -> rusqlite::Result<Option<Value>> {
    let live = &session["liveFacts"];
    if session["source"] != "hermes" || session["state"] != "idle"
        || live["outcome"] != "completed"
        || !live["requests"].as_array().is_some_and(Vec::is_empty)
    {
        return Ok(None);
    }
    let parse_time = |value: &Value| chrono::DateTime::parse_from_rfc3339(value.as_str()?).ok()
        .map(|at| at.timestamp_millis() as f64 / 1000.);
    let (Some(started), Some(ended)) = (parse_time(&live["turnStartedAt"]), parse_time(&live["endedAt"])) else {
        return Ok(None);
    };
    let id = session["id"].as_str().unwrap_or_default();
    let cwd = session["cwd"].as_str().unwrap_or_default();
    let turn = live["turnId"].as_str().unwrap_or_default();
    let path = Path::new(session["logPath"].as_str().unwrap_or_default());
    if cwd.is_empty() || turn.is_empty() || started > ended || !path.is_absolute()
        || path.file_name().is_none_or(|name| name != "state.db")
    {
        return Ok(None);
    }
    let profile = path.parent().filter(|folder| folder.parent().and_then(Path::file_name)
        .is_some_and(|name| name == "profiles")).and_then(Path::file_name).and_then(|name| name.to_str());
    let prefix = profile.map(|name| format!("hermes:{name}:")).unwrap_or_else(|| "hermes:".into());
    let Some(raw) = id.strip_prefix(&prefix).filter(|raw| !raw.is_empty() && !raw.contains(':')) else {
        return Ok(None);
    };
    let db = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_ONLY | OpenFlags::SQLITE_OPEN_NO_MUTEX)?;
    db.busy_timeout(Duration::from_millis(25))?;
    // Read the latest visible message, not an earlier answer behind a new prompt/tool call.
    let last = db.query_row(
        "SELECT role,content,timestamp,finish_reason,has_tools FROM (
         SELECT m.id,m.role,substr(m.content,1,12001) AS content,m.timestamp,m.finish_reason,
            NOT (m.tool_calls IS NULL OR trim(m.tool_calls) IN ('','[]')) AS has_tools,
            m.active,m.compacted,m._compressed_summary
         FROM messages m JOIN sessions s ON s.id=m.session_id
         WHERE s.id=?1 AND s.cwd=?2 AND s.parent_session_id IS NULL
            AND s.source IN ('cli','tui','desktop')
         ORDER BY m.id DESC LIMIT 64)
         WHERE COALESCE(active,1)=1 AND COALESCE(compacted,0)=0
            AND COALESCE(_compressed_summary,0)=0
         ORDER BY id DESC LIMIT 1", [raw,cwd],
        |row| Ok((row.get::<_,String>(0)?,row.get::<_,Option<String>>(1)?,row.get::<_,f64>(2)?,
            row.get::<_,Option<String>>(3)?,row.get::<_,bool>(4)?)),
    ).optional()?;
    let Some((role, Some(text), at, finish, tools)) = last else { return Ok(None); };
    if role != "assistant" || finish.as_deref() != Some("stop") || tools || text.trim().is_empty()
        || !at.is_finite() || at < started || at > ended
    {
        return Ok(None);
    }
    Ok(Some(json!({"key":format!("hermes:{id}:{turn}"),"session":id,"source":"hermes",
        "turn":turn,"text":text.chars().take(12000).collect::<String>(),
        "truncated":text.chars().count()>12000,"at":at})))
}

#[cfg(test)]
#[path = "hermes_replies_tests.rs"]
mod tests;
