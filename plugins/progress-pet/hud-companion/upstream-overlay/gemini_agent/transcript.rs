//! Gemini CLI session reader (`~/.gemini/tmp/<project>/chats/session-*.json`).
//! Strictly excludes any `antigravity*` directory so Antigravity and Gemini
//! usage stay completely separated.
use crate::{
    transcript::{
        metering,
        records::{Page, Record},
    },
    Usage,
};
use serde_json::Value;
use std::{fs, io::BufReader, path::Path};

const LIMIT: u64 = 64 * 1024 * 1024;

pub fn is_antigravity_path(path: &Path) -> bool {
    path.components().any(|part| {
        part.as_os_str()
            .to_str()
            .is_some_and(|name| name.starts_with("antigravity"))
    })
}

pub fn accepts(path: &Path) -> bool {
    if is_antigravity_path(path) {
        return false;
    }
    let Some(name) = path.file_name().and_then(|n| n.to_str()) else {
        return false;
    };
    name.starts_with("session-")
        && name.ends_with(".json")
        && path.components().any(|part| part.as_os_str() == "chats")
}

fn count(value: &Value) -> u64 {
    value
        .as_u64()
        .or_else(|| {
            value
                .as_f64()
                .filter(|n| n.is_finite() && *n >= 0.0)
                .map(|n| n as u64)
        })
        .unwrap_or(0)
}

fn timestamp(value: &Value) -> Option<i64> {
    value
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .and_then(metering::date_ms)
        .or_else(|| value.as_i64().filter(|n| *n > 0))
}

fn first_user_title(messages: &[Value]) -> Option<String> {
    messages.iter().find_map(|msg| {
        if msg["type"].as_str() != Some("user") {
            return None;
        }
        let text = msg["content"]
            .as_str()
            .or_else(|| msg["content"].as_array()?.first()?["text"].as_str())?;
        let line = text.lines().map(str::trim).find(|s| !s.is_empty())?;
        Some(line.chars().take(120).collect())
    })
}

pub fn read(path: &Path) -> rusqlite::Result<Page> {
    if is_antigravity_path(path) {
        return Ok(Page {
            records: vec![],
            cursor: None,
            watermark: None,
        });
    }
    let file = fs::File::open(path).map_err(|_| rusqlite::Error::InvalidQuery)?;
    if file
        .metadata()
        .map_err(|_| rusqlite::Error::InvalidQuery)?
        .len()
        > LIMIT
    {
        return Err(rusqlite::Error::InvalidQuery);
    }
    let doc: Value = serde_json::from_reader(BufReader::new(file))
        .map_err(|_| rusqlite::Error::InvalidQuery)?;
    let session_id = doc["sessionId"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .or_else(|| path.file_stem().and_then(|s| s.to_str()))
        .ok_or(rusqlite::Error::InvalidQuery)?;
    let Some(messages) = doc["messages"].as_array() else {
        return Ok(Page {
            records: vec![],
            cursor: None,
            watermark: None,
        });
    };
    let start_at = timestamp(&doc["startTime"]);
    let updated_at = timestamp(&doc["lastUpdated"]);
    let title = first_user_title(messages);
    let mut records = Vec::new();
    for (index, msg) in messages.iter().enumerate() {
        if msg["type"].as_str() != Some("gemini") {
            continue;
        }
        let tokens = &msg["tokens"];
        if !tokens.is_object() {
            continue;
        }
        let at = timestamp(&msg["timestamp"])
            .or(start_at)
            .or(updated_at)
            .ok_or(rusqlite::Error::InvalidQuery)?;
        let msg_id = msg["id"]
            .as_str()
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_owned)
            .unwrap_or_else(|| format!("msg-{index}"));
        let model = msg["model"]
            .as_str()
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or("Unknown")
            .to_owned();
        let input = count(&tokens["input"]);
        let output = count(&tokens["output"]).saturating_add(count(&tokens["tool"]));
        let read = count(&tokens["cached"]);
        let reasoning = count(&tokens["thoughts"]);
        if input == 0 && output == 0 && read == 0 && reasoning == 0 {
            continue;
        }
        records.push(Record {
            id: format!("gemini:{session_id}"),
            title: title.clone(),
            title_fallback: None,
            cwd: None,
            model,
            key: format!("gemini:{session_id}:{msg_id}"),
            at,
            usage: Usage {
                input,
                output,
                read,
                write: 0,
                reasoning,
            },
            parent: None,
            archived: Some(false),
            updated: updated_at.or(Some(at)),
            duration_ms: None,
        });
    }
    Ok(Page {
        records,
        cursor: None,
        watermark: None,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accepts_only_gemini_cli_chat_sessions_and_excludes_antigravity() {
        assert!(accepts(Path::new("/Users/a/.gemini/tmp/hash/chats/session-2026-01-01.json")));
        assert!(!accepts(Path::new("/Users/a/.gemini/antigravity/chats/session-1.json")));
        assert!(!accepts(Path::new("/Users/a/.gemini/antigravity-cli/chats/session-1.json")));
        assert!(!accepts(Path::new("/Users/a/.gemini/tmp/hash/other.json")));
        assert!(!accepts(Path::new("/Users/a/.gemini/tmp/hash/logs.json")));
    }

    #[test]
    fn parses_gemini_tokens_without_double_counting_total() {
        let dir = tempfile::tempdir().unwrap();
        let chats = dir.path().join(".gemini/tmp/proj/chats");
        fs::create_dir_all(&chats).unwrap();
        let session = chats.join("session-abc.json");
        fs::write(
            &session,
            r#"{
              "sessionId": "abc",
              "startTime": "2026-12-30T10:00:00Z",
              "lastUpdated": "2026-12-30T10:05:00Z",
              "messages": [
                {"id": "u1", "type": "user", "content": [{"text": "Check status\nmore"}]},
                {"id": "g1", "type": "gemini", "timestamp": "2026-12-30T10:01:00Z", "model": "gemini-2.5-pro",
                 "tokens": {"input": 100, "output": 40, "cached": 25, "thoughts": 10, "tool": 5, "total": 180}},
                {"id": "g2", "type": "gemini", "timestamp": "2026-12-30T10:02:00Z", "model": "gemini-2.5-pro",
                 "tokens": {"input": 0, "output": 0, "cached": 0, "thoughts": 0, "tool": 0, "total": 0}}
              ]
            }"#,
        )
        .unwrap();
        let page = read(&session).unwrap();
        assert_eq!(page.records.len(), 1);
        let rec = &page.records[0];
        assert_eq!(rec.id, "gemini:abc");
        assert_eq!(rec.key, "gemini:abc:g1");
        assert_eq!(rec.model, "gemini-2.5-pro");
        assert_eq!(rec.title.as_deref(), Some("Check status"));
        assert_eq!(rec.usage.input, 100);
        assert_eq!(rec.usage.output, 45);
        assert_eq!(rec.usage.read, 25);
        assert_eq!(rec.usage.reasoning, 10);
        assert_eq!(rec.usage.write, 0);
    }
}
