//! Agent routing, Paper Plane mailboxes, draft queue, and idle wake state in pure Rust.
use crate::store::{now_secs, validate_text, MotchiStore};
use crate::tokens::format_paper_plane_envelope;
use rusqlite::{params, OptionalExtension};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::io::Write;
use std::path::PathBuf;
use std::process::{Command, Stdio};

pub const KNOWN_AGENTS: &[&str] = &[
    "codex",
    "claude",
    "claude-desktop",
    "cursor",
    "copilot",
    "antigravity",
    "gemini",
    "hermes",
    "openclaw",
    "clawcode",
    "opencode",
    "deepseek",
];

pub fn which_executable(name: &str) -> Option<PathBuf> {
    let path_var = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path_var) {
        let candidate = dir.join(name);
        if candidate.is_file() {
            return Some(candidate);
        }
        #[cfg(windows)]
        {
            let exe = dir.join(format!("{name}.exe"));
            if exe.is_file() {
                return Some(exe);
            }
        }
    }
    None
}

pub fn explicit_agents(text: &str) -> Vec<String> {
    let lower = text.to_ascii_lowercase();
    let mut found = Vec::new();
    for &agent in KNOWN_AGENTS {
        let needle = format!("@{agent}");
        if lower.contains(&needle) {
            found.push(agent.to_owned());
        }
    }
    found
}

pub fn mailbox_id(project: &str, agent: &str, conversation: &str, run: &str) -> String {
    let raw = format!("{project}:{agent}:{conversation}:{run}");
    let digest = format!("{:x}", Sha256::digest(raw.as_bytes()));
    format!("mb-{}", &digest[..16])
}

pub fn open_mailbox(
    store: &MotchiStore,
    project: &str,
    agent: &str,
    conversation: &str,
    run: &str,
    ttl_secs: f64,
) -> Result<Value, String> {
    let id = mailbox_id(project, agent, conversation, run);
    let expires = now_secs() + ttl_secs.max(60.0);
    let c = store.connect_projects()?;
    c.execute(
        "INSERT INTO agent_mailboxes(id, project, agent, conversation, run, expires)
         VALUES(?1, ?2, ?3, ?4, ?5, ?6)
         ON CONFLICT(id) DO UPDATE SET expires=MAX(agent_mailboxes.expires, excluded.expires)",
        params![id, project, agent, conversation, run, expires],
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({
        "id": id,
        "project": project,
        "agent": agent,
        "conversation": conversation,
        "run": run,
        "expires": expires,
    }))
}

pub fn list_mailboxes(store: &MotchiStore, project: Option<&str>) -> Result<Vec<Value>, String> {
    let c = store.connect_projects()?;
    let now = now_secs();
    let sql = if project.is_some() {
        "SELECT id, project, agent, conversation, run, expires FROM agent_mailboxes WHERE project=?1 AND expires>?2 ORDER BY expires DESC"
    } else {
        "SELECT id, project, agent, conversation, run, expires FROM agent_mailboxes WHERE expires>?1 ORDER BY expires DESC"
    };
    let mut stmt = c.prepare(sql).map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    let mapper = |r: &rusqlite::Row| {
        Ok(json!({
            "id": r.get::<_, String>(0)?,
            "project": r.get::<_, String>(1)?,
            "agent": r.get::<_, String>(2)?,
            "conversation": r.get::<_, String>(3)?,
            "run": r.get::<_, String>(4)?,
            "expires": r.get::<_, f64>(5)?,
        }))
    };
    if let Some(pid) = project {
        let rows = stmt.query_map(params![pid, now], mapper).map_err(|e| e.to_string())?;
        for r in rows {
            out.push(r.map_err(|e| e.to_string())?);
        }
    } else {
        let rows = stmt.query_map(params![now], mapper).map_err(|e| e.to_string())?;
        for r in rows {
            out.push(r.map_err(|e| e.to_string())?);
        }
    }
    Ok(out)
}

pub fn send_paper_plane(
    store: &MotchiStore,
    project: &str,
    operation: &str,
    sender_id: &str,
    recipient_id: &str,
    body: &str,
    reply_to: Option<&str>,
    depth: i64,
) -> Result<Value, String> {
    let id = format!("plane:{}", &uuid::Uuid::new_v4().simple().to_string()[..16]);
    let digest = format!("{:x}", Sha256::digest(body.as_bytes()));
    let ts = now_secs();
    let c = store.connect_projects()?;
    c.execute(
        "INSERT OR IGNORE INTO paper_planes(id, operation, project, sender, recipient, body, reply_to, depth, digest, status, created)
         VALUES(?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, 'queued', ?10)",
        params![id, operation, project, sender_id, recipient_id, body, reply_to, depth, digest, ts],
    )
    .map_err(|e| e.to_string())?;
    let actual_id: String = c
        .query_row(
            "SELECT id FROM paper_planes WHERE sender=?1 AND operation=?2",
            params![sender_id, operation],
            |r| r.get(0),
        )
        .map_err(|e| e.to_string())?;
    Ok(json!({
        "id": actual_id,
        "operation": operation,
        "project": project,
        "sender": sender_id,
        "recipient": recipient_id,
        "status": "queued",
        "digest": digest,
        "created": ts,
    }))
}

pub fn list_planes(store: &MotchiStore, limit: i64) -> Result<Vec<Value>, String> {
    let c = store.connect_projects()?;
    let mut stmt = c
        .prepare(
            "SELECT p.id, p.operation, p.project, p.sender, p.recipient, p.body, p.reply_to, p.depth, p.digest, p.status, p.created,
                    COALESCE(s.agent, 'motchi') AS from_agent, COALESCE(t.agent, 'agent') AS to_agent
             FROM paper_planes p
             LEFT JOIN agent_mailboxes s ON s.id=p.sender
             LEFT JOIN agent_mailboxes t ON t.id=p.recipient
             ORDER BY p.created DESC LIMIT ?1",
        )
        .map_err(|e| e.to_string())?;
    let rows = stmt
        .query_map([limit], |r| {
            Ok(json!({
                "id": r.get::<_, String>(0)?,
                "operation": r.get::<_, String>(1)?,
                "project": r.get::<_, String>(2)?,
                "sender": r.get::<_, String>(3)?,
                "recipient": r.get::<_, String>(4)?,
                "body": r.get::<_, String>(5)?,
                "reply_to": r.get::<_, Option<String>>(6)?,
                "depth": r.get::<_, i64>(7)?,
                "digest": r.get::<_, Option<String>>(8)?,
                "status": r.get::<_, String>(9)?,
                "created": r.get::<_, f64>(10)?,
                "from_agent": r.get::<_, String>(11)?,
                "to_agent": r.get::<_, String>(12)?,
            }))
        })
        .map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    for r in rows {
        out.push(r.map_err(|e| e.to_string())?);
    }
    Ok(out)
}

pub fn routing_config(store: &MotchiStore) -> Result<Value, String> {
    let saved = store.get_setting("hub_routing")?.unwrap_or_else(|| json!({}));
    let mut obj = saved.as_object().cloned().unwrap_or_default();
    obj.entry("brainAgent").or_insert_with(|| json!("codex"));
    obj.entry("coordinator").or_insert_with(|| json!("codex"));
    obj.entry("executionMode").or_insert_with(|| json!("smart_safety"));
    obj.entry("thinkingProfile").or_insert_with(|| json!("concise_senior"));
    obj.entry("roles").or_insert_with(|| json!({}));
    obj.entry("roleProfiles").or_insert_with(|| json!({}));
    Ok(Value::Object(obj))
}

pub fn configure_routing(store: &MotchiStore, patch: &Value) -> Result<Value, String> {
    let mut current = routing_config(store)?;
    if let (Some(dst), Some(src)) = (current.as_object_mut(), patch.as_object()) {
        for (k, v) in src {
            if matches!(
                k.as_str(),
                "brainAgent"
                    | "brainProfile"
                    | "coordinator"
                    | "executionMode"
                    | "thinkingProfile"
                    | "thinkingStyle"
                    | "replyStyle"
                    | "globalAgentsMd"
                    | "roles"
                    | "roleProfiles"
                    | "passiveNotifications"
                    | "claudeMode"
            ) {
                dst.insert(k.clone(), v.clone());
            }
        }
    }
    store.set_setting("hub_routing", &current)?;
    Ok(current)
}

pub fn inspect_agent_route(store: &MotchiStore, agent: &str, sessions: &[Value]) -> Value {
    let live_session = sessions.iter().find(|s| {
        s["source"].as_str().map(|v| v.eq_ignore_ascii_case(agent)).unwrap_or(false)
            || s["client"].as_str().map(|v| v.eq_ignore_ascii_case(agent)).unwrap_or(false)
    });
    let mailboxes = list_mailboxes(store, None).unwrap_or_default();
    let has_mailbox = mailboxes
        .iter()
        .any(|m| m["agent"].as_str() == Some(agent));
    let cli_bin = match agent {
        "codex" => which_executable("codex"),
        "claude" => which_executable("claude"),
        "antigravity" => which_executable("agy"),
        "gemini" => which_executable("gemini"),
        "hermes" => which_executable("hermes"),
        "opencode" => which_executable("opencode"),
        _ => None,
    };
    let reachable = live_session.is_some() || has_mailbox || cli_bin.is_some();
    let transport = if live_session.is_some() {
        "native_session"
    } else if has_mailbox {
        "paper_plane_mailbox"
    } else if cli_bin.is_some() {
        match agent {
            "hermes" => "local_hermes",
            "claude" => "claude_cli",
            "codex" => "codex_cli",
            "antigravity" => "antigravity_cli",
            "gemini" => "gemini_cli",
            _ => "local_cli",
        }
    } else {
        "unavailable"
    };
    json!({
        "agent": agent,
        "reachable": reachable,
        "transport": transport,
        "blocker": if reachable { Value::Null } else { json!(format!("{agent} is not connected or installed on PATH.")) },
    })
}

fn scan_agent_names(dirs: &[PathBuf]) -> Vec<String> {
    let mut names: Vec<String> = Vec::new();
    for dir in dirs {
        if let Ok(entries) = std::fs::read_dir(dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                let name = if path.is_dir() {
                    path.file_name().and_then(|s| s.to_str()).map(str::to_owned)
                } else if matches!(
                    path.extension().and_then(|s| s.to_str()),
                    Some("md") | Some("json") | Some("yaml") | Some("yml") | Some("toml")
                ) {
                    path.file_stem().and_then(|s| s.to_str()).map(str::to_owned)
                } else {
                    None
                };
                if let Some(n) = name {
                    let clean = n.trim().to_owned();
                    if !clean.is_empty() && !clean.starts_with('.') && !names.contains(&clean) {
                        names.push(clean);
                    }
                }
            }
        }
    }
    names.sort_by_key(|s| s.to_ascii_lowercase());
    names
}

pub fn discover_harness_agents_in(home: &std::path::Path) -> serde_json::Map<String, Value> {
    let mut map = serde_json::Map::new();

    // Hermes: always include "default" when ~/.hermes exists + every profile directory
    if home.join(".hermes").is_dir() {
        let mut hermes = vec!["default".to_owned()];
        for name in scan_agent_names(&[home.join(".hermes/profiles")]) {
            if !name.eq_ignore_ascii_case("default") && !hermes.contains(&name) {
                hermes.push(name);
            }
        }
        map.insert("hermes".into(), json!(hermes));
    }

    let specs: &[(&str, &[&str])] = &[
        ("claude", &[".claude/agents", ".claude/profiles"]),
        ("openclaw", &[".openclaw/agents", ".openclaw/profiles"]),
        ("clawcode", &[".clawcode/agents", ".clawcode/profiles"]),
        ("codex", &[".codex/agents", ".codex/profiles"]),
        ("opencode", &[".config/opencode/agents"]),
        ("gemini", &[".gemini/agents"]),
    ];
    for (id, rels) in specs {
        let dirs: Vec<PathBuf> = rels.iter().map(|r| home.join(r)).collect();
        let found = scan_agent_names(&dirs);
        if !found.is_empty() {
            map.insert((*id).into(), json!(found));
        }
    }
    map
}

pub fn discover_harness_agents() -> serde_json::Map<String, Value> {
    match dirs::home_dir() {
        Some(home) => discover_harness_agents_in(&home),
        None => serde_json::Map::new(),
    }
}

pub fn routing_snapshot(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let mut cfg = routing_config(store)?;
    let sessions = args["sessions"].as_array().cloned().unwrap_or_default();
    let mut connected: HashSet<String> = HashSet::new();
    for s in &sessions {
        if let Some(src) = s["source"].as_str().or_else(|| s["client"].as_str()) {
            connected.insert(src.to_ascii_lowercase());
        }
    }
    for &bin in &["codex", "claude", "hermes", "opencode", "gemini", "openclaw", "clawcode"] {
        if which_executable(bin).is_some() {
            connected.insert(bin.to_owned());
        }
    }
    if which_executable("agy").is_some() {
        connected.insert("antigravity".to_owned());
    }
    let discovered = discover_harness_agents();
    for k in discovered.keys() {
        if k == "openclaw" || k == "clawcode" {
            connected.insert(k.clone());
        }
    }
    let mut connected_vec: Vec<String> = connected.into_iter().collect();
    connected_vec.sort();
    cfg["connectedAgents"] = json!(connected_vec);
    cfg["harnessAgents"] = Value::Object(discovered.clone());
    cfg["hermesProfiles"] = discovered
        .get("hermes")
        .cloned()
        .unwrap_or_else(|| json!(["default"]));
    cfg["standaloneProviders"] = json!([
        "codex", "claude", "hermes", "antigravity", "gemini",
        "openclaw", "clawcode", "deepseek", "cursor", "opencode", "claude-desktop"
    ]);
    Ok(cfg)
}

pub fn queue_list(store: &MotchiStore) -> Result<Vec<Value>, String> {
    let c = store.connect_projects()?;
    let mut stmt = c
        .prepare("SELECT id, target, body, revision, status, receipt, created FROM workbench_queue ORDER BY created DESC LIMIT 80")
        .map_err(|e| e.to_string())?;
    let rows = stmt
        .query_map([], |r| {
            let id: String = r.get(0)?;
            let target: Value = serde_json::from_str(&r.get::<_, String>(1)?).unwrap_or_else(|_| json!({}));
            let receipt: Value = serde_json::from_str(&r.get::<_, String>(5)?).unwrap_or_else(|_| json!({}));
            Ok(json!({
                "id": id,
                "target": target,
                "text": r.get::<_, String>(2)?,
                "revision": r.get::<_, i64>(3)?,
                "status": r.get::<_, String>(4)?,
                "receipt": receipt,
                "created": r.get::<_, f64>(6)?,
            }))
        })
        .map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    for r in rows {
        out.push(r.map_err(|e| e.to_string())?);
    }
    Ok(out)
}

pub fn draft_create(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let id = validate_text(args.get("id"), "id", 200)?;
    let body = validate_text(args.get("text"), "instruction", 8000)?;
    let target = args.get("target").cloned().unwrap_or_else(|| json!({}));
    let kind = target["kind"].as_str().unwrap_or("");
    if !matches!(kind, "native" | "mailbox" | "local_hermes") {
        return Err("Choose a connected destination.".into());
    }
    let ts = now_secs();
    let target_str = serde_json::to_string(&target).map_err(|e| e.to_string())?;
    let c = store.connect_projects()?;
    if let Some((old_body, old_rev, old_status, old_created)) = c
        .query_row(
            "SELECT body, revision, status, created FROM workbench_queue WHERE id=?1",
            [&id],
            |r| Ok((r.get::<_, String>(0)?, r.get::<_, i64>(1)?, r.get::<_, String>(2)?, r.get::<_, f64>(3)?)),
        )
        .optional()
        .map_err(|e| e.to_string())?
    {
        if old_body != body {
            return Err("Draft identity conflict.".into());
        }
        return Ok(json!({
            "id": id, "target": target, "text": old_body,
            "revision": old_rev, "status": old_status, "receipt": {}, "created": old_created
        }));
    }
    c.execute(
        "INSERT INTO workbench_queue(id, target, body, revision, status, receipt, created)
         VALUES(?1, ?2, ?3, 1, 'draft', '{}', ?4)",
        params![id, target_str, body, ts],
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({
        "id": id, "target": target, "text": body,
        "revision": 1, "status": "draft", "receipt": {}, "created": ts
    }))
}

pub fn draft_transition(store: &MotchiStore, method: &str, args: &Value) -> Result<Value, String> {
    let id = validate_text(args.get("id"), "id", 200)?;
    let rev = args["revision"].as_i64().ok_or("Missing draft revision.")?;
    let c = store.connect_projects()?;
    let (target_s, old_body, old_rev, old_status, created): (String, String, i64, String, f64) = c
        .query_row(
            "SELECT target, body, revision, status, created FROM workbench_queue WHERE id=?1",
            [&id],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)),
        )
        .optional()
        .map_err(|e| e.to_string())?
        .ok_or("Draft changed or was already sent. Refresh before continuing.")?;
    if old_status != "draft" || old_rev != rev {
        return Err("Draft changed or was already sent. Refresh before continuing.".into());
    }
    let next_body = if method == "edit" {
        validate_text(args.get("text"), "instruction", 8000)?
    } else {
        old_body
    };
    let next_status = match method {
        "edit" => "draft",
        "cancel" => "cancelled",
        "claim" => "dispatching",
        _ => return Err("Unsupported draft transition.".into()),
    };
    let next_rev = old_rev + 1;
    c.execute(
        "UPDATE workbench_queue SET body=?1, revision=?2, status=?3 WHERE id=?4",
        params![next_body, next_rev, next_status, id],
    )
    .map_err(|e| e.to_string())?;
    let target: Value = serde_json::from_str(&target_s).unwrap_or_else(|_| json!({}));
    Ok(json!({
        "id": id, "target": target, "text": next_body,
        "revision": next_rev, "status": next_status, "receipt": {}, "created": created
    }))
}

pub fn record_receipt(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let id = validate_text(args.get("id"), "id", 200)?;
    let receipt = args.get("receipt").cloned().unwrap_or_else(|| json!({}));
    let status = receipt["state"]
        .as_str()
        .or_else(|| receipt["status"].as_str())
        .filter(|s| {
            matches!(
                *s,
                "queued" | "taken" | "started" | "done" | "replied" | "received" | "refused" | "expired" | "uncertain" | "launched"
            )
        })
        .unwrap_or("uncertain");
    let receipt_str = serde_json::to_string(&receipt).map_err(|e| e.to_string())?;
    let c = store.connect_projects()?;
    let updated = c
        .execute(
            "UPDATE workbench_queue SET status=?1, receipt=?2 WHERE id=?3 AND status NOT IN ('draft','cancelled')",
            params![status, receipt_str, id],
        )
        .map_err(|e| e.to_string())?;
    if updated == 0 {
        return Err("No submitted message for this receipt.".into());
    }
    let row = c
        .query_row(
            "SELECT target, body, revision, status, receipt, created FROM workbench_queue WHERE id=?1",
            [&id],
            |r| {
                Ok(json!({
                    "id": id,
                    "target": serde_json::from_str::<Value>(&r.get::<_, String>(0)?).unwrap_or_else(|_| json!({})),
                    "text": r.get::<_, String>(1)?,
                    "revision": r.get::<_, i64>(2)?,
                    "status": r.get::<_, String>(3)?,
                    "receipt": serde_json::from_str::<Value>(&r.get::<_, String>(4)?).unwrap_or_else(|_| json!({})),
                    "created": r.get::<_, f64>(5)?,
                }))
            },
        )
        .map_err(|e| e.to_string())?;
    Ok(row)
}

pub fn route_task(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let id = validate_text(args.get("id"), "id", 200)?;
    let project = validate_text(args.get("project"), "project", 200)?;
    let text = validate_text(args.get("text"), "instruction", 8000)?;
    let cfg = routing_config(store)?;
    let agent = args["agent"]
        .as_str()
        .filter(|s| !s.is_empty())
        .map(str::to_owned)
        .or_else(|| explicit_agents(&text).into_iter().next())
        .or_else(|| cfg["brainAgent"].as_str().map(str::to_owned))
        .unwrap_or_else(|| "codex".to_owned());

    let compressed = format_paper_plane_envelope("motchi", &agent, &project, &text, &text, 1200);
    let target = args.get("target").cloned().unwrap_or_else(|| {
        if agent == "hermes" {
            json!({"kind": "local_hermes", "id": "hermes-local", "project": project, "agent": "hermes", "label": "Hermes · Local"})
        } else {
            json!({"kind": "mailbox", "id": mailbox_id(&project, &agent, "default", "main"), "project": project, "agent": agent, "label": format!("{agent} · Paper Plane")})
        }
    });
    let draft = draft_create(store, &json!({"id": id, "text": text, "target": target}))?;
    Ok(json!({
        "status": "ready",
        "draft": draft,
        "agent": agent,
        "purpose": args["role"].as_str().unwrap_or("general"),
        "tokenTelemetry": compressed,
    }))
}

fn strip_ansi(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    let mut chars = input.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\x1b' && chars.peek() == Some(&'[') {
            chars.next();
            while let Some(n) = chars.next() {
                if n.is_ascii_alphabetic() {
                    break;
                }
            }
        } else {
            out.push(c);
        }
    }
    out
}

/// Strip CLI banner/footer chrome (e.g. Hermes `Query:`, `───`, `☤ Hermes`, `Resume this session with:`, `Session:`, `Duration:`, `Messages:`)
/// so only the clean assistant reply text is shown in Motchi chat.
pub fn sanitize_cli_output(agent: &str, raw: &str) -> String {
    let clean = strip_ansi(raw);
    if agent != "hermes" {
        return clean.trim().to_owned();
    }
    let mut kept: Vec<&str> = Vec::new();
    let mut in_footer = false;
    for line in clean.lines() {
        let t = line.trim();
        if t.starts_with("Resume this session with:")
            || t.starts_with("hermes --resume ")
            || t.starts_with("Session:")
            || t.starts_with("Duration:")
            || t.starts_with("Messages:")
        {
            in_footer = true;
            continue;
        }
        if t.starts_with("session_id:") {
            continue;
        }
        if in_footer {
            continue;
        }
        if t.starts_with("Query:") || t == "☤ Hermes" || t == "Hermes" {
            continue;
        }
        if !t.is_empty() && t.chars().all(|ch| ch == '─' || ch == '-' || ch == '═' || ch == '_') {
            continue;
        }
        kept.push(line);
    }
    let joined = kept.join("\n").trim().to_owned();
    if joined.is_empty() {
        clean.trim().to_owned()
    } else {
        joined
    }
}

pub fn split_agent_spec(raw: &str) -> (&str, Option<&str>) {
    let trimmed = raw.trim();
    if let Some((base, prof)) = trimmed.split_once(':') {
        let b = base.trim();
        let p = prof.trim();
        if !p.is_empty() && !p.eq_ignore_ascii_case("default") {
            return (b, Some(p));
        }
        return (b, None);
    }
    (trimmed, None)
}

fn build_cli_invocation(agent: &str, prompt: &str, profile: Option<&str>) -> Result<(&'static str, Vec<String>, bool), String> {
    let (base_agent, inline_profile) = split_agent_spec(agent);
    let clean_profile = inline_profile
        .or(profile)
        .map(str::trim)
        .filter(|s| !s.is_empty() && !s.eq_ignore_ascii_case("default"));
    match base_agent {
        "claude" => {
            let mut a = vec!["-p".into()];
            if let Some(p) = clean_profile {
                a.push("--agent".into());
                a.push(p.to_owned());
            }
            Ok(("claude", a, true))
        }
        "codex" => Ok((
            "codex",
            vec!["exec".into(), "--skip-git-repo-check".into(), "-".into()],
            true,
        )),
        "gemini" => Ok(("gemini", vec!["-p".into(), prompt.into()], false)),
        "hermes" => {
            let mut a = Vec::new();
            if let Some(p) = clean_profile {
                a.push("-p".into());
                a.push(p.to_owned());
            }
            a.extend([
                "chat".into(),
                "--query-file".into(),
                "-".into(),
                "--oneshot".into(),
                "-Q".into(),
            ]);
            Ok(("hermes", a, true))
        }
        _ => Err(format!("No local CLI fallback configured for {agent}.")),
    }
}

pub fn run_local_cli_oneshot(
    agent: &str,
    prompt: &str,
    cwd: Option<&str>,
    profile: Option<&str>,
) -> Result<String, String> {
    let (bin, args, pipe_stdin) = build_cli_invocation(agent, prompt, profile)?;
    let exe = which_executable(bin).ok_or_else(|| format!("{bin} CLI not found on PATH."))?;
    let mut cmd = Command::new(exe);
    cmd.args(&args);
    if let Some(dir) = cwd.filter(|d| std::path::Path::new(d).is_dir()) {
        cmd.current_dir(dir);
    }
    let output = if pipe_stdin {
        cmd.stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        let mut child = cmd
            .spawn()
            .map_err(|e| format!("Failed to invoke {bin}: {e}"))?;
        if let Some(mut stdin) = child.stdin.take() {
            let _ = stdin.write_all(prompt.as_bytes());
        }
        child
            .wait_with_output()
            .map_err(|e| format!("Failed to wait for {bin}: {e}"))?
    } else {
        cmd.output()
            .map_err(|e| format!("Failed to invoke {bin}: {e}"))?
    };
    if !output.status.success() {
        let err = String::from_utf8_lossy(&output.stderr).trim().to_owned();
        return Err(if err.is_empty() {
            format!("{bin} exited with status {}", output.status)
        } else {
            err
        });
    }
    let raw = String::from_utf8_lossy(&output.stdout);
    Ok(sanitize_cli_output(agent, &raw))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sanitize_hermes_cli_output_strips_chrome() {
        let sample = "Query: /gril\n────────────────────\n☤ Hermes\nHere is the real answer.\n────────────────────\nResume this session with:\n  hermes --resume local-123\nSession: local-123\nDuration: 3s\nMessages: 2 (1 user, 0 tool calls)\n";
        assert_eq!(sanitize_cli_output("hermes", sample), "Here is the real answer.");
    }

    #[test]
    fn sanitize_hermes_quiet_output_strips_session_id() {
        let sample = "I am Lauren.\n\nsession_id: abc-123\n";
        assert_eq!(sanitize_cli_output("hermes", sample), "I am Lauren.");
    }

    #[test]
    fn discover_harness_agents_scans_profiles_and_agents() {
        let dir = std::env::temp_dir().join(format!("motchi-discover-{}", uuid::Uuid::new_v4()));
        std::fs::create_dir_all(dir.join(".hermes/profiles/lauren")).unwrap();
        std::fs::create_dir_all(dir.join(".hermes/profiles/gd-qa")).unwrap();
        std::fs::create_dir_all(dir.join(".claude/agents")).unwrap();
        std::fs::write(dir.join(".claude/agents/reviewer.md"), "# reviewer").unwrap();
        std::fs::create_dir_all(dir.join(".openclaw/agents/scout")).unwrap();

        let found = discover_harness_agents_in(&dir);
        assert_eq!(found["hermes"], json!(["default", "gd-qa", "lauren"]));
        assert_eq!(found["claude"], json!(["reviewer"]));
        assert_eq!(found["openclaw"], json!(["scout"]));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn cli_invocation_sets_codex_skip_check_and_claude_agent() {
        let (base, prof) = split_agent_spec("hermes:gd-qa");
        assert_eq!(base, "hermes");
        assert_eq!(prof, Some("gd-qa"));
        assert_eq!(split_agent_spec("hermes:default"), ("hermes", None));
        assert_eq!(split_agent_spec("codex"), ("codex", None));

        let (bin, args, pipe) = build_cli_invocation("codex", "hi", None).unwrap();
        assert_eq!(bin, "codex");
        assert!(pipe);
        assert_eq!(args, vec!["exec", "--skip-git-repo-check", "-"]);

        let (cbin, cargs, cpipe) = build_cli_invocation("claude", "hi", Some("reviewer")).unwrap();
        assert_eq!(cbin, "claude");
        assert!(cpipe);
        assert_eq!(cargs, vec!["-p", "--agent", "reviewer"]);

        let (hbin, hargs, hpipe) = build_cli_invocation("hermes:lauren", "hi", None).unwrap();
        assert_eq!(hbin, "hermes");
        assert!(hpipe);
        assert_eq!(hargs, vec!["-p", "lauren", "chat", "--query-file", "-", "--oneshot", "-Q"]);
    }
}
