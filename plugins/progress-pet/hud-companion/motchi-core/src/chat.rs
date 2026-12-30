//! Chat persistence, views, compaction, branching, and async multi-agent enquiries.
use crate::group_room;
use crate::routing::{explicit_agents, routing_config, run_local_cli_oneshot};
use crate::skills::{format_skills_prompt, resolve_skills};
use crate::store::{now_secs, validate_text, MotchiStore};
use crate::tokens::{compact_line, count_tokens_o200k};
use rusqlite::{params, OptionalExtension};
use serde_json::{json, Value};
use std::collections::BTreeMap;

fn expand_motchi_slash_prompt(raw: &str) -> String {
    let trimmed = raw.trim();
    if let Some(rest) = trimmed.strip_prefix("/grill-me") {
        return format!(
            "Interview me step-by-step with one concise question at a time (offering a recommended option first) to clarify every design decision before acting. Topic: {}",
            rest.trim()
        );
    }
    if let Some(rest) = trimmed.strip_prefix("/plan") {
        return format!(
            "Draft a clear step-by-step plan without editing files yet. Present 3 realistic options and recommend one. Topic: {}",
            rest.trim()
        );
    }
    if let Some(rest) = trimmed.strip_prefix("/goal") {
        return format!(
            "Execute this goal thoroughly end-to-end and verify all results before finishing: {}",
            rest.trim()
        );
    }
    if let Some(rest) = trimmed.strip_prefix("/teamwork") {
        return format!(
            "Break this into parallel specialist tasks and coordinate the team cleanly: {}",
            rest.trim()
        );
    }
    raw.to_owned()
}

fn agent_from_thread(thread: &str) -> Option<&str> {
    thread.strip_prefix("agent-chat:").filter(|s| !s.is_empty())
}

pub fn chat_views(store: &MotchiStore) -> Result<Value, String> {
    let c = store.connect_conversations()?;
    let mut meta_map: BTreeMap<String, Value> = BTreeMap::new();
    let mut mstmt = c
        .prepare("SELECT thread, title, pinned, unread, archived, project_id, updated FROM chat_meta")
        .map_err(|e| e.to_string())?;
    for row in mstmt
        .query_map([], |r| {
            let thread: String = r.get(0)?;
            Ok((
                thread.clone(),
                json!({
                    "thread": thread,
                    "title": r.get::<_, String>(1)?,
                    "pinned": r.get::<_, i64>(2)? != 0,
                    "unread": r.get::<_, i64>(3)? != 0,
                    "archived": r.get::<_, i64>(4)? != 0,
                    "projectId": r.get::<_, Option<String>>(5)?,
                    "updated": r.get::<_, f64>(6)?,
                    "turns": [],
                }),
            ))
        })
        .map_err(|e| e.to_string())?
    {
        let (k, v) = row.map_err(|e| e.to_string())?;
        meta_map.insert(k, v);
    }

    let mut tstmt = c
        .prepare("SELECT id, thread, question, answer, status, result, created FROM chat_turns WHERE superseded=0 ORDER BY seq ASC")
        .map_err(|e| e.to_string())?;
    for row in tstmt
        .query_map([], |r| {
            let id: String = r.get(0)?;
            let thread: String = r.get(1)?;
            let question: String = r.get(2)?;
            let answer: String = r.get(3)?;
            let status: String = r.get(4)?;
            let result_raw: String = r.get(5)?;
            let result_val: Value = serde_json::from_str(&result_raw).unwrap_or_else(|_| json!({}));
            let created: f64 = r.get(6)?;
            Ok((
                thread.clone(),
                json!({
                    "id": id,
                    "thread": thread,
                    "question": question,
                    "answer": answer,
                    "status": status,
                    "result": result_val,
                    "created": created,
                }),
            ))
        })
        .map_err(|e| e.to_string())?
    {
        let (thread, turn) = row.map_err(|e| e.to_string())?;
        let entry = meta_map.entry(thread.clone()).or_insert_with(|| {
            json!({
                "thread": thread,
                "title": "",
                "pinned": false,
                "unread": false,
                "archived": false,
                "projectId": null,
                "updated": turn["created"],
                "turns": [],
            })
        });
        if let Some(arr) = entry["turns"].as_array_mut() {
            arr.push(turn);
        }
    }

    let mut obj = serde_json::Map::new();
    for (k, mut v) in meta_map {
        let total_tokens: usize = v["turns"]
            .as_array()
            .into_iter()
            .flatten()
            .map(|t| {
                count_tokens_o200k(t["question"].as_str().unwrap_or(""))
                    + count_tokens_o200k(t["answer"].as_str().unwrap_or(""))
            })
            .sum();
        v["tokenCount"] = json!(total_tokens);
        obj.insert(k, v);
    }
    Ok(Value::Object(obj))
}

pub fn project_threads(store: &MotchiStore) -> Result<Value, String> {
    let c = store.connect_conversations()?;
    let mut stmt = c
        .prepare("SELECT project_id, thread_id FROM chat_project_threads")
        .map_err(|e| e.to_string())?;
    let mut out = serde_json::Map::new();
    for row in stmt
        .query_map([], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))
        .map_err(|e| e.to_string())?
    {
        let (pid, tid) = row.map_err(|e| e.to_string())?;
        out.insert(pid, json!(tid));
    }
    Ok(Value::Object(out))
}

pub fn update_meta(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let thread = validate_text(args.get("thread"), "thread", 200)?;
    let ts = now_secs();
    let c = store.connect_conversations()?;
    let existing: Option<(String, i64, i64, i64, Option<String>)> = c
        .query_row(
            "SELECT title, pinned, unread, archived, project_id FROM chat_meta WHERE thread=?1",
            [&thread],
            |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)),
        )
        .optional()
        .map_err(|e| e.to_string())?;
    let (mut title, mut pinned, mut unread, mut archived, mut project_id) =
        existing.unwrap_or_else(|| (String::new(), 0, 0, 0, None));
    if let Some(t) = args["title"].as_str() {
        title = t.trim().chars().take(120).collect();
    }
    if let Some(p) = args["pinned"].as_bool() {
        pinned = if p { 1 } else { 0 };
    }
    if let Some(u) = args["unread"].as_bool() {
        unread = if u { 1 } else { 0 };
    }
    if let Some(a) = args["archived"].as_bool() {
        archived = if a { 1 } else { 0 };
    }
    if let Some(pid) = args.get("projectId").or_else(|| args.get("project_id")) {
        project_id = pid.as_str().filter(|s| !s.is_empty()).map(str::to_owned);
    }
    c.execute(
        "INSERT INTO chat_meta(thread, title, pinned, unread, archived, project_id, updated)
         VALUES(?1, ?2, ?3, ?4, ?5, ?6, ?7)
         ON CONFLICT(thread) DO UPDATE SET title=excluded.title, pinned=excluded.pinned, unread=excluded.unread, archived=excluded.archived, project_id=excluded.project_id, updated=excluded.updated",
        params![thread, title, pinned, unread, archived, project_id, ts],
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({
        "thread": thread,
        "title": title,
        "pinned": pinned != 0,
        "unread": unread != 0,
        "archived": archived != 0,
        "projectId": project_id,
        "updated": ts,
    }))
}

pub fn clear_chat(store: &MotchiStore, thread: &str) -> Result<Value, String> {
    let c = store.connect_conversations()?;
    c.execute("DELETE FROM chat_turns WHERE thread=?1", [thread])
        .map_err(|e| e.to_string())?;
    c.execute("DELETE FROM chat_memory WHERE thread=?1", [thread])
        .map_err(|e| e.to_string())?;
    c.execute(
        "INSERT INTO chat_clears(thread, version) VALUES(?1, 1)
         ON CONFLICT(thread) DO UPDATE SET version=chat_clears.version+1",
        [thread],
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({"thread": thread, "cleared": true}))
}

pub fn compact_chat(store: &MotchiStore, thread: &str) -> Result<Value, String> {
    let c = store.connect_conversations()?;
    let mut stmt = c
        .prepare("SELECT seq, question, answer FROM chat_turns WHERE thread=?1 AND superseded=0 ORDER BY seq ASC")
        .map_err(|e| e.to_string())?;
    let mut lines = Vec::new();
    let mut max_seq = 0i64;
    let mut raw_tokens = 0usize;
    for row in stmt
        .query_map([thread], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?)))
        .map_err(|e| e.to_string())?
    {
        let (seq, q, a) = row.map_err(|e| e.to_string())?;
        max_seq = max_seq.max(seq);
        raw_tokens += count_tokens_o200k(&q) + count_tokens_o200k(&a);
        lines.push(format!("Q: {} | A: {}", compact_line(&q, 100), compact_line(&a, 140)));
    }
    let memo = lines.join("\n");
    let memo_tokens = count_tokens_o200k(&memo);
    c.execute(
        "INSERT INTO chat_memory(thread, memo, through_seq, revision, issue) VALUES(?1, ?2, ?3, 1, '')
         ON CONFLICT(thread) DO UPDATE SET memo=excluded.memo, through_seq=excluded.through_seq, revision=chat_memory.revision+1",
        params![thread, memo, max_seq],
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({
        "thread": thread,
        "throughSeq": max_seq,
        "rawTokens": raw_tokens,
        "compressedTokens": memo_tokens,
        "savedTokens": raw_tokens.saturating_sub(memo_tokens),
    }))
}

pub fn branch_chat(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let source = validate_text(args.get("thread").or_else(|| args.get("sourceThread")), "thread", 200)?;
    let target = args["targetThread"]
        .as_str()
        .filter(|s| !s.is_empty())
        .map(str::to_owned)
        .unwrap_or_else(|| format!("chat-{}", &uuid::Uuid::new_v4().simple().to_string()[..12]));
    let ts = now_secs();
    let c = store.connect_conversations()?;
    let mut stmt = c
        .prepare("SELECT question, answer, status, result, created FROM chat_turns WHERE thread=?1 AND superseded=0 ORDER BY seq ASC")
        .map_err(|e| e.to_string())?;
    let mut copied = 0usize;
    let rows: Vec<(String, String, String, String, f64)> = stmt
        .query_map([&source], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?, r.get(4)?)))
        .map_err(|e| e.to_string())?
        .filter_map(Result::ok)
        .collect();
    for (i, (q, a, st, res, cr)) in rows.into_iter().enumerate() {
        let tid = format!("turn-{}", &uuid::Uuid::new_v4().simple().to_string()[..12]);
        let req = format!("branch-{i}-{}", &uuid::Uuid::new_v4().simple().to_string()[..8]);
        c.execute(
            "INSERT INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
             VALUES(?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, 0)",
            params![tid, target, req, q, a, st, res, cr, ts],
        )
        .map_err(|e| e.to_string())?;
        copied += 1;
    }
    update_meta(store, &json!({"thread": target, "title": args["title"].as_str().unwrap_or("Branched chat")}))?;
    Ok(json!({"source": source, "thread": target, "copiedTurns": copied}))
}

pub fn enquire<F>(store: &MotchiStore, args: &Value, mut emit: F) -> Result<Value, String>
where
    F: FnMut(Value),
{
    let thread = args["thread"]
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or("motchi-general-chat")
        .to_owned();
    let question = validate_text(args.get("question").or_else(|| args.get("text")), "question", 16000)?;
    let id = args["id"]
        .as_str()
        .filter(|s| !s.is_empty())
        .map(str::to_owned)
        .unwrap_or_else(|| format!("enq-{}", &uuid::Uuid::new_v4().simple().to_string()[..12]));
    let req_id = args["request"]
        .as_str()
        .map(str::to_owned)
        .unwrap_or_else(|| id.clone());
    let ts = now_secs();

    // Inject attached skills if requested.
    // Dedicated per-agent thread metadata (agent-chat:claude, agent-chat:codex, etc.)
    if let Some(dedicated_agent) = agent_from_thread(&thread) {
        let pretty = dedicated_agent
            .chars()
            .next()
            .map(|c| c.to_uppercase().to_string() + &dedicated_agent[c.len_utf8()..])
            .unwrap_or_else(|| dedicated_agent.to_owned());
        let _ = update_meta(store, &json!({ "thread": thread, "title": pretty }));
    }

    // Handle built-in /compact directly in SQLite without calling external CLI
    if question.trim() == "/compact" {
        let compacted = compact_chat(store, &thread)?;
        let summary = format!(
            "Compacted {} turns via BabelTele.",
            compacted["compactedTurns"].as_u64().unwrap_or(0)
        );
        emit(json!({"type": "delta", "id": id, "thread": thread, "text": summary}));
        return Ok(json!({
            "id": id,
            "thread": thread,
            "question": question,
            "answer": summary,
            "status": "answered",
            "created": ts,
            "result": { "engine": "motchi-core-rust", "tokens": count_tokens_o200k(&summary) },
        }));
    }

    let mut prompt = expand_motchi_slash_prompt(&question);
    if let Some(skills_arr) = args["skills"].as_array() {
        let names: Vec<String> = skills_arr
            .iter()
            .filter_map(|v| v.as_str().map(str::to_owned))
            .collect();
        if !names.is_empty() {
            let resolved = resolve_skills(&names, &store.folder.join("downloaded-skills"), None, 1600, 3500);
            let block = format_skills_prompt(&resolved);
            if !block.is_empty() {
                prompt = format!("{prompt}\n\n{block}");
            }
        }
    }

    emit(json!({"type": "status", "id": id, "thread": thread, "status": "thinking"}));

    // If this is a group room thread (`group:...`), log event and fan out explicit @mentions in parallel.
    let answer = if thread.starts_with("group:") {
        let _ = group_room::post_event(
            store,
            &json!({"room_id": thread, "speaker": "user", "body": question}),
        );
        let mentions = explicit_agents(&question);
        if mentions.is_empty() {
            "Posted to group room. Tag @codex, @claude, or @hermes for parallel agent responses.".to_owned()
        } else {
            let rt = tokio::runtime::Builder::new_multi_thread()
                .worker_threads(mentions.len().clamp(1, 4))
                .enable_all()
                .build()
                .map_err(|e| e.to_string())?;
            let results: Vec<(String, Result<String, String>)> = rt.block_on(async {
                let mut handles = Vec::new();
                for agent in mentions {
                    let p = prompt.clone();
                    handles.push(tokio::task::spawn_blocking(move || {
                        let res = run_local_cli_oneshot(&agent, &p, None);
                        (agent, res)
                    }));
                }
                let mut collected = Vec::new();
                for h in handles {
                    if let Ok(item) = h.await {
                        collected.push(item);
                    }
                }
                collected
            });
            let mut parts = Vec::new();
            for (agent, res) in results {
                let reply = match res {
                    Ok(out) if !out.is_empty() => out,
                    Ok(_) => "(no output)".to_owned(),
                    Err(e) => format!("({e})"),
                };
                let _ = group_room::post_event(
                    store,
                    &json!({"room_id": thread, "speaker": agent, "body": reply, "hop": 1}),
                );
                parts.push(format!("**@{agent}**: {reply}"));
            }
            parts.join("\n\n")
        }
    } else {
        let cfg = routing_config(store)?;
        let brain = agent_from_thread(&thread)
            .or_else(|| args["agent"].as_str().filter(|s| !s.is_empty() && *s != "motchi"))
            .or_else(|| cfg["brainAgent"].as_str())
            .unwrap_or("codex");
        match run_local_cli_oneshot(brain, &prompt, None) {
            Ok(out) if !out.is_empty() => out,
            Ok(_) => format!("Motchi Rust core recorded your message for {brain}."),
            Err(err) => format!("Motchi Rust core (in-process): {err}"),
        }
    };

    emit(json!({"type": "delta", "id": id, "thread": thread, "text": answer}));

    let c = store.connect_conversations()?;
    let result_meta = json!({
        "engine": "motchi-core-rust",
        "tokens": count_tokens_o200k(&question) + count_tokens_o200k(&answer),
    });
    c.execute(
        "INSERT OR REPLACE INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
         VALUES(?1, ?2, ?3, ?4, ?5, 'answered', ?6, ?7, ?8, 0)",
        params![
            id,
            thread,
            req_id,
            question,
            answer,
            serde_json::to_string(&result_meta).unwrap_or_else(|_| "{}".into()),
            ts,
            now_secs()
        ],
    )
    .map_err(|e| e.to_string())?;

    Ok(json!({
        "id": id,
        "thread": thread,
        "question": question,
        "answer": answer,
        "status": "answered",
        "created": ts,
        "result": result_meta,
    }))
}
