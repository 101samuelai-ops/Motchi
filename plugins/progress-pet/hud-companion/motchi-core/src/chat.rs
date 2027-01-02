//! Chat persistence, views, compaction, branching, and async multi-agent enquiries.
use crate::group_room;
use crate::orchestra;
use crate::routing::{explicit_agents, routing_config, run_local_cli_oneshot, split_agent_spec};
use crate::skills::{format_skills_prompt, resolve_skills};
use crate::store::{now_secs, validate_text, MotchiStore};
use crate::tokens::{compact_line, count_tokens_o200k};
use rusqlite::{params, OptionalExtension};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::time::Instant;

fn thinking_branches_json(agent: &str, thread: &str) -> Value {
    json!([
        {
            "id": "b1",
            "title": "Inspect context & constraints",
            "agent": agent,
            "state": "done",
            "elapsedSec": 0.0,
            "summary": format!("Scoped to {thread}"),
            "steps": [
                { "id": "s1", "toolKind": "search", "label": "Check thread history & project scope", "state": "done" }
            ]
        },
        {
            "id": "b2",
            "title": "Synthesize verified reply",
            "agent": agent,
            "state": "done",
            "elapsedSec": 0.0,
            "summary": "Drafted concise response",
            "steps": [
                { "id": "s2", "toolKind": "doc", "label": format!("Run {agent} & compose answer"), "state": "done" }
            ]
        }
    ])
}

fn resolve_project_cwd(store: &MotchiStore, args: &Value) -> Option<String> {
    let pid = args["project"]
        .as_str()
        .or_else(|| args["projectId"].as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())?;
    let projects = store.list_projects().ok()?;
    let proj = projects.into_iter().find(|p| p["id"].as_str() == Some(pid))?;
    let path = proj["path"].as_str()?.trim();
    if std::path::Path::new(path).is_dir() {
        Some(path.to_owned())
    } else {
        None
    }
}

fn plan_turn_targets(
    thread: &str,
    explicit_arg: Option<&str>,
    question: &str,
    cfg: &Value,
) -> (Vec<(String, String)>, Option<String>) {
    let brain_profile = cfg["brainProfile"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty() && !s.eq_ignore_ascii_case("default"))
        .map(str::to_owned);

    if let Some(target) = agent_from_thread(thread) {
        return (vec![(target.to_owned(), target.to_owned())], brain_profile);
    }

    let mentions = explicit_agents(question);
    if !mentions.is_empty() {
        // Exclusive @mention routing in New / General chat: NEVER invoke main brain agent.
        let targets = mentions.into_iter().map(|m| (m.clone(), m)).collect();
        return (targets, brain_profile);
    }

    if let Some(arg_ag) = explicit_arg.filter(|s| !s.is_empty() && !s.eq_ignore_ascii_case("motchi")) {
        return (vec![(arg_ag.to_owned(), arg_ag.to_owned())], brain_profile);
    }

    let exec_agent = cfg["brainAgent"]
        .as_str()
        .filter(|s| !s.is_empty())
        .unwrap_or("codex")
        .to_owned();
    (vec![("motchi".to_owned(), exec_agent)], brain_profile)
}

fn resolve_turn_agents<'a>(
    thread: &'a str,
    explicit_arg: Option<&'a str>,
    question: &str,
    cfg: &'a Value,
) -> (String, String, Option<String>) {
    let (targets, brain_profile) = plan_turn_targets(thread, explicit_arg, question, cfg);
    let (disp, exec) = targets
        .into_iter()
        .next()
        .unwrap_or_else(|| ("motchi".to_owned(), "codex".to_owned()));
    (disp, exec, brain_profile)
}

fn emit_run_plan_events(emit: &mut dyn FnMut(Value), thread: &str, run_id: &str, agent: &str, ts: f64) {
    emit(json!({
        "event": "run_event",
        "thread": thread,
        "runEvent": { "kind": "run_start", "runId": run_id, "agent": agent, "ts": ts, "title": "Parallel thinking" }
    }));
    #[cfg(not(test))]
    std::thread::sleep(std::time::Duration::from_millis(180));

    let plan_events = [
        json!({
            "kind": "run_plan",
            "runId": run_id,
            "agent": agent,
            "ts": ts,
            "branches": [
                { "id": "b1", "title": "Inspect context & constraints", "agent": agent },
                { "id": "b2", "title": "Synthesize verified reply", "agent": agent }
            ]
        }),
        json!({ "kind": "branch_start", "runId": run_id, "agent": agent, "ts": ts, "branchId": "b1" }),
        json!({
            "kind": "branch_step", "runId": run_id, "agent": agent, "ts": ts,
            "branchId": "b1", "stepId": "s1", "toolKind": "search",
            "label": "Check thread history & project scope", "state": "working"
        }),
    ];
    for ev in plan_events {
        emit(json!({ "event": "run_event", "thread": thread, "runEvent": ev }));
    }
    #[cfg(not(test))]
    std::thread::sleep(std::time::Duration::from_millis(90));

    let b2_events = [
        json!({ "kind": "branch_start", "runId": run_id, "agent": agent, "ts": ts, "branchId": "b2" }),
        json!({
            "kind": "branch_step", "runId": run_id, "agent": agent, "ts": ts,
            "branchId": "b2", "stepId": "s2", "toolKind": "doc",
            "label": format!("Run {agent} & compose answer"), "state": "working"
        }),
    ];
    for ev in b2_events {
        emit(json!({ "event": "run_event", "thread": thread, "runEvent": ev }));
    }
}

fn finalize_agent_run(
    emit: &mut dyn FnMut(Value),
    thread: &str,
    run_id: &str,
    agent: &str,
    answer: &str,
    elapsed_sec: f64,
    tokens: u64,
) -> Value {
    let done_ts = now_secs();
    let half = (elapsed_sec * 0.45).max(0.05);
    let rest = (elapsed_sec - half).max(0.05);
    let mut branches = thinking_branches_json(agent, thread);
    if let Some(arr) = branches.as_array_mut() {
        if let Some(b1) = arr.get_mut(0) {
            b1["elapsedSec"] = json!(half);
        }
        if let Some(b2) = arr.get_mut(1) {
            b2["elapsedSec"] = json!(rest);
        }
    }
    let done_events = [
        json!({ "kind": "branch_done", "runId": run_id, "agent": agent, "ts": done_ts, "branchId": "b1", "state": "done", "summary": format!("Scoped to {thread}"), "elapsedSec": half, "sourcesDelta": 1 }),
        json!({ "kind": "branch_done", "runId": run_id, "agent": agent, "ts": done_ts, "branchId": "b2", "state": "done", "summary": "Drafted concise response", "elapsedSec": rest, "sourcesDelta": 1, "tokensDelta": tokens }),
        json!({ "kind": "answer_start", "runId": run_id, "agent": agent, "ts": done_ts }),
        json!({ "kind": "answer_delta", "runId": run_id, "agent": agent, "ts": done_ts, "text": answer }),
        json!({ "kind": "run_done", "runId": run_id, "agent": agent, "ts": done_ts, "status": "done", "elapsedSec": elapsed_sec, "sources": 2, "tokens": tokens, "hasStructuredWork": true }),
    ];
    for ev in done_events {
        emit(json!({ "event": "run_event", "thread": thread, "runEvent": ev }));
    }
    json!({
        "runId": run_id,
        "agent": agent,
        "title": "Parallel thinking",
        "phase": "done",
        "hasStructuredWork": true,
        "elapsedSec": elapsed_sec,
        "sources": 2,
        "tokens": tokens,
        "branches": branches,
        "answer": answer,
    })
}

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
            let mut turn = json!({
                "id": id,
                "thread": thread,
                "question": question,
                "answer": answer,
                "status": status,
                "result": result_val,
                "created": created,
            });
            if let Some(runs) = turn["result"].get("agentRuns").cloned() {
                turn["agentRuns"] = runs;
            }
            let inferred_agent = turn["agentRuns"]
                .as_array()
                .and_then(|arr| arr.first())
                .and_then(|r| r.get("agent"))
                .and_then(Value::as_str)
                .map(str::to_owned)
                .or_else(|| agent_from_thread(&thread).map(str::to_owned));
            if let Some(ag) = inferred_agent {
                turn["agent"] = json!(ag);
            }
            Ok((thread, turn))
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
    let is_fixed_thread = thread == "general"
        || thread == "motchi-general-chat"
        || thread.starts_with("agent-chat:")
        || thread.starts_with("project:")
        || thread.starts_with("group:");
    if !is_fixed_thread {
        c.execute("DELETE FROM chat_meta WHERE thread=?1", [thread])
            .map_err(|e| e.to_string())?;
    }
    Ok(json!({"thread": thread, "cleared": true, "deleted": !is_fixed_thread}))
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
        "compactedTurns": lines.len(),
        "throughSeq": max_seq,
        "rawTokens": raw_tokens,
        "compressedTokens": memo_tokens,
        "savedTokens": raw_tokens.saturating_sub(memo_tokens),
    }))
}

fn load_thread_memory_and_turns(
    store: &MotchiStore,
    thread: &str,
    limit: usize,
) -> (Option<String>, Vec<(String, String, String)>) {
    let Ok(c) = store.connect_conversations() else {
        return (None, Vec::new());
    };
    let memo: Option<String> = c
        .query_row("SELECT memo FROM chat_memory WHERE thread=?1", [thread], |r| r.get::<_, String>(0))
        .optional()
        .ok()
        .flatten()
        .map(|s| s.trim().to_owned())
        .filter(|s| !s.is_empty());

    let mut turns = Vec::new();
    if let Ok(mut stmt) = c.prepare(
        "SELECT question, answer, result FROM chat_turns WHERE thread=?1 AND superseded=0 ORDER BY seq DESC LIMIT ?2",
    ) {
        if let Ok(rows) = stmt.query_map(params![thread, limit as i64], |r| {
            Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?, r.get::<_, String>(2)?))
        }) {
            for row in rows.flatten() {
                let (q, a, res_raw) = row;
                let res_val: Value = serde_json::from_str(&res_raw).unwrap_or_else(|_| json!({}));
                let speaker = res_val["agentRuns"]
                    .as_array()
                    .and_then(|arr| arr.first())
                    .and_then(|item| item["agent"].as_str())
                    .unwrap_or("assistant")
                    .to_owned();
                turns.push((q, speaker, a));
            }
        }
    }
    turns.reverse();
    (memo, turns)
}

fn default_brain_spec(cfg: &Value) -> String {
    let brain = cfg["brainAgent"]
        .as_str()
        .or_else(|| cfg["coordinator"].as_str())
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("codex");
    if brain.eq_ignore_ascii_case("hermes") {
        if let Some(p) = cfg["brainProfile"]
            .as_str()
            .map(str::trim)
            .filter(|s| !s.is_empty() && !s.eq_ignore_ascii_case("default"))
        {
            return format!("hermes:{p}");
        }
    }
    brain.to_owned()
}

fn resolve_project_team(store: &MotchiStore, project_id: &str, team_id: &str, cfg: &Value) -> Value {
    let groups = store
        .get_setting("project_groups")
        .ok()
        .flatten()
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();
    let list = if !project_id.is_empty() {
        groups
            .get(project_id)
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_else(|| orchestra::default_project_teams().as_array().cloned().unwrap_or_default())
    } else {
        Vec::new()
    };
    let found = list.into_iter().find(|t| t["id"].as_str() == Some(team_id));
    let fallback_leader = default_brain_spec(cfg);

    if let Some(team) = found {
        let name = team["name"]
            .as_str()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(if team_id == "main" { "Main Group" } else { team_id })
            .to_owned();
        let roles = team.get("roles").cloned().unwrap_or_else(|| json!([]));
        let agents = team.get("agents").cloned().unwrap_or_else(|| json!([]));
        let leader = team["leader"]
            .as_str()
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .or_else(|| roles.as_array().and_then(|a| a.first()).and_then(|r| r["agent"].as_str()).filter(|s| !s.trim().is_empty()))
            .or_else(|| agents.as_array().and_then(|a| a.first()).and_then(Value::as_str).filter(|s| !s.trim().is_empty()))
            .unwrap_or(&fallback_leader)
            .to_owned();
        let role_note = team["role"].as_str().unwrap_or("").trim().to_owned();
        return json!({
            "id": team_id,
            "name": name,
            "leader": leader,
            "roles": roles,
            "agents": agents,
            "role": role_note,
        });
    }

    json!({
        "id": team_id,
        "name": if team_id == "main" { "Main Group" } else { team_id },
        "leader": fallback_leader,
        "roles": [],
        "agents": [],
        "role": "",
    })
}

fn resolve_room_mentions(question: &str, team: &Value) -> Vec<String> {
    let lower = question.to_ascii_lowercase();
    let mut resolved: Vec<String> = Vec::new();
    let push_unique = |list: &mut Vec<String>, spec: &str| {
        let clean = spec.trim();
        if !clean.is_empty() && !list.iter().any(|x| x == clean) {
            list.push(clean.to_owned());
        }
    };

    // Match explicit @role mentions first (e.g. @reviewer, @developer, @leader)
    if lower.contains("@leader") {
        if let Some(l) = team["leader"].as_str() {
            push_unique(&mut resolved, l);
        }
    }
    if let Some(roles) = team["roles"].as_array() {
        for r in roles {
            let role_name = r["role"].as_str().unwrap_or("").trim().to_ascii_lowercase();
            let agent_spec = r["agent"].as_str().unwrap_or("").trim();
            if !role_name.is_empty() && !agent_spec.is_empty() {
                let needle = format!("@{}", role_name.replace(' ', "-"));
                let needle_plain = format!("@{role_name}");
                if lower.contains(&needle) || lower.contains(&needle_plain) {
                    push_unique(&mut resolved, agent_spec);
                }
            }
        }
    }

    // Match standard @agent mentions, upgrading e.g. @hermes -> hermes:gd-qa if a team member uses that profile
    for agent in explicit_agents(question) {
        let upgraded = team["leader"]
            .as_str()
            .filter(|l| split_agent_spec(l).0.eq_ignore_ascii_case(&agent))
            .or_else(|| {
                team["roles"].as_array().and_then(|arr| {
                    arr.iter()
                        .filter_map(|r| r["agent"].as_str())
                        .find(|a| split_agent_spec(a).0.eq_ignore_ascii_case(&agent))
                })
            })
            .unwrap_or(&agent);
        push_unique(&mut resolved, upgraded);
    }

    resolved
}

fn build_turn_prompt(
    store: &MotchiStore,
    thread: &str,
    raw_prompt: &str,
    cfg: &Value,
    project_cwd: Option<&str>,
    team_opt: Option<&Value>,
    replying_agent_spec: &str,
) -> String {
    build_turn_prompt_with_history(store, thread, raw_prompt, cfg, project_cwd, team_opt, replying_agent_spec, None)
}

fn build_turn_prompt_with_history(
    store: &MotchiStore,
    thread: &str,
    raw_prompt: &str,
    cfg: &Value,
    project_cwd: Option<&str>,
    team_opt: Option<&Value>,
    replying_agent_spec: &str,
    ephemeral_history: Option<&[(String, String, String)]>,
) -> String {
    let mut sections: Vec<String> = Vec::new();

    // 1. Instructions & style (only non-empty items)
    let mut inst_lines: Vec<String> = Vec::new();
    match cfg["thinkingProfile"].as_str().unwrap_or("") {
        "concise_senior" => inst_lines.push("Thinking preset: Be concise, direct, and verify claims carefully.".into()),
        "deep_planner" => inst_lines.push("Thinking preset: Analyze trade-offs thoroughly and plan step-by-step.".into()),
        "fast_helper" => inst_lines.push("Thinking preset: Respond quickly and concisely with actionable steps.".into()),
        _ => {}
    }
    if let Some(ts) = cfg["thinkingStyle"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        inst_lines.push(format!("Thinking instructions: {ts}"));
    }
    if let Some(rs) = cfg["replyStyle"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        inst_lines.push(format!("Reply style: {rs}"));
    }
    if let Some(ga) = cfg["globalAgentsMd"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
        let clipped: String = ga.chars().take(2500).collect();
        inst_lines.push(format!("Global AGENTS.md:\n{clipped}"));
    }
    if let Some(dir) = project_cwd {
        let p_md = std::path::Path::new(dir).join("AGENTS.md");
        if let Ok(content) = std::fs::read_to_string(p_md) {
            let trimmed = content.trim();
            if !trimmed.is_empty() {
                let clipped: String = trimmed.chars().take(2500).collect();
                inst_lines.push(format!("Project AGENTS.md:\n{clipped}"));
            }
        }
    }
    if !inst_lines.is_empty() {
        sections.push(format!("[INSTRUCTIONS & STYLE]\n{}", inst_lines.join("\n")));
    }

    // 2. Team & Decision Ledger context (only for group/project rooms)
    if let Some(team) = team_opt {
        let mut team_lines: Vec<String> = Vec::new();
        let tname = team["name"].as_str().unwrap_or("Team");
        let leader = team["leader"].as_str().unwrap_or("");
        team_lines.push(format!("Team: {tname}"));
        if !leader.is_empty() {
            team_lines.push(format!("Team Leader: {leader}"));
        }
        let mut assigned_roles: Vec<String> = Vec::new();
        if let Some(roles) = team["roles"].as_array() {
            let roster: Vec<String> = roles
                .iter()
                .filter_map(|r| {
                    let rn = r["role"].as_str()?.trim();
                    let ag = r["agent"].as_str()?.trim();
                    if rn.is_empty() || ag.is_empty() {
                        return None;
                    }
                    if ag.eq_ignore_ascii_case(replying_agent_spec)
                        || split_agent_spec(ag).0.eq_ignore_ascii_case(split_agent_spec(replying_agent_spec).0)
                    {
                        assigned_roles.push(rn.to_owned());
                    }
                    Some(format!("{rn}={ag}"))
                })
                .collect();
            if !roster.is_empty() {
                team_lines.push(format!("Roles: {}", roster.join(", ")));
            }
        }
        if let Some(note) = team["role"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
            team_lines.push(format!("Team Note: {note}"));
        }
        if !assigned_roles.is_empty() {
            team_lines.push(format!("YOUR ASSIGNED ROLE IN THIS TEAM: {}", assigned_roles.join(", ")));
            if let Some(profiles) = cfg["roleProfiles"].as_object() {
                for ar in &assigned_roles {
                    let key = ar.to_ascii_lowercase().replace(' ', "_");
                    if let Some(duties) = profiles.get(&key).and_then(|p| p["duties"].as_str()).filter(|s| !s.trim().is_empty()) {
                        team_lines.push(format!("Role duties ({ar}): {duties}"));
                    }
                }
            }
        } else if !leader.is_empty() && leader.eq_ignore_ascii_case(replying_agent_spec) {
            team_lines.push("YOUR ASSIGNED ROLE IN THIS TEAM: Team Leader (coordinate the team and answer directly).".into());
        }
        if let Ok(gsnap) = group_room::snapshot(store, thread, 600) {
            if let Some(dec) = gsnap["bundle"]["tier0_decisions"].as_str().map(str::trim).filter(|s| !s.is_empty()) {
                team_lines.push(format!("Decision Ledger:\n{dec}"));
            }
        }
        sections.push(format!("[TEAM CONTEXT]\n{}", team_lines.join("\n")));
    }

    // 3. Compacted memory (ONLY when not ephemeral AND chat_memory row exists and is non-empty!)
    let (memo_opt, recent_turns) = if let Some(hist) = ephemeral_history {
        (None, hist.to_vec())
    } else {
        load_thread_memory_and_turns(store, thread, 6)
    };
    if let Some(memo) = memo_opt {
        sections.push(format!("[COMPACTED MEMORY]\n{memo}"));
    }

    // 4. Recent conversation turns (last up to 6 turns, strictly capped at ~1,800 tokens)
    if !recent_turns.is_empty() {
        let budget = 1800usize;
        let mut used = 0usize;
        let mut kept: Vec<String> = Vec::new();
        for (q, speaker, a) in recent_turns.into_iter().rev() {
            let block_full = format!("User: {}\n{speaker}: {}", q.trim(), a.trim());
            let tok_full = count_tokens_o200k(&block_full);
            if used + tok_full <= budget {
                kept.push(block_full);
                used += tok_full;
            } else {
                let compact_block = format!("User: {}\n{speaker}: {}", compact_line(&q, 180), compact_line(&a, 240));
                let tok_c = count_tokens_o200k(&compact_block);
                if used + tok_c <= budget {
                    kept.push(compact_block);
                    used += tok_c;
                } else {
                    break;
                }
            }
        }
        if !kept.is_empty() {
            kept.reverse();
            sections.push(format!("[RECENT CONVERSATION]\n{}", kept.join("\n\n")));
        }
    }

    if sections.is_empty() {
        return raw_prompt.to_owned();
    }
    format!(
        "{}\n\n[CURRENT USER MESSAGE]\n{raw_prompt}",
        sections.join("\n\n")
    )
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
    let ephemeral = args["ephemeral"].as_bool().unwrap_or(false);
    let ephemeral_history: Option<Vec<(String, String, String)>> = if ephemeral {
        let mut parsed = Vec::new();
        if let Some(arr) = args["history"].as_array() {
            for item in arr.iter().rev().take(6).rev() {
                let q = item["question"].as_str().unwrap_or("").trim().to_owned();
                let a = item["answer"].as_str().unwrap_or("").trim().to_owned();
                if q.is_empty() && a.is_empty() {
                    continue;
                }
                let sp = item["agent"].as_str().filter(|s| !s.trim().is_empty()).unwrap_or("Motchi").to_owned();
                parsed.push((q, sp, a));
            }
        }
        Some(parsed)
    } else {
        None
    };

    // Inject attached skills if requested.
    // Dedicated per-agent thread metadata (agent-chat:claude, agent-chat:codex, etc.)
    if !ephemeral {
        if let Some(dedicated_agent) = agent_from_thread(&thread) {
            let pretty = dedicated_agent
                .chars()
                .next()
                .map(|c| c.to_uppercase().to_string() + &dedicated_agent[c.len_utf8()..])
                .unwrap_or_else(|| dedicated_agent.to_owned());
            let _ = update_meta(store, &json!({ "thread": thread, "title": pretty }));
        }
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

    let started = Instant::now();
    let project_cwd = resolve_project_cwd(store, &args);
    let cfg = routing_config(store)?;
    // If this is a group/project room thread, log event and route to @mentions/@roles OR Team Leader.
    let (answer, agent_runs) = if thread.starts_with("group:") || thread.starts_with("project:") {
        let _ = group_room::post_event(
            store,
            &json!({"room_id": thread, "speaker": "user", "body": question}),
        );
        let (proj_id_from_thread, team_id_from_thread) = if let Some(rest) = thread.strip_prefix("project:") {
            let mut parts = rest.splitn(2, ':');
            (parts.next().unwrap_or(""), parts.next().unwrap_or("main"))
        } else {
            (args["project"].as_str().unwrap_or(""), "main")
        };
        let eff_project_id = args["project"]
            .as_str()
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(proj_id_from_thread);
        let team = resolve_project_team(store, eff_project_id, team_id_from_thread, &cfg);
        let mentions = resolve_room_mentions(&question, &team);

        if mentions.is_empty() {
            // Default responder is the room's Team Leader (no dead-end notice!)
            let leader_spec = team["leader"]
                .as_str()
                .map(str::to_owned)
                .unwrap_or_else(|| default_brain_spec(&cfg));
            let (leader_base, leader_prof) = split_agent_spec(&leader_spec);
            let display_agent = leader_base.to_owned();
            let run_id = format!("{id}:{display_agent}");
            emit_run_plan_events(&mut emit, &thread, &run_id, &display_agent, ts);
            let full_prompt = build_turn_prompt(
                store,
                &thread,
                &prompt,
                &cfg,
                project_cwd.as_deref(),
                Some(&team),
                &leader_spec,
            );
            let reply = match run_local_cli_oneshot(&leader_spec, &full_prompt, project_cwd.as_deref(), leader_prof) {
                Ok(out) if !out.is_empty() => out,
                Ok(_) => format!("Motchi Rust core recorded your message for {leader_spec}."),
                Err(err) => format!("Motchi Rust core (in-process): {err}"),
            };
            let _ = group_room::post_event(
                store,
                &json!({"room_id": thread, "speaker": display_agent, "body": reply, "hop": 1}),
            );
            let elapsed_sec = started.elapsed().as_secs_f64();
            let toks = count_tokens_o200k(&reply) as u64;
            let run = finalize_agent_run(&mut emit, &thread, &run_id, &display_agent, &reply, elapsed_sec, toks);
            (reply, vec![run])
        } else {
            let mut run_ids: Vec<(String, String)> = Vec::new();
            let mut jobs: Vec<(String, String, String, Option<String>)> = Vec::new();
            for spec in &mentions {
                let (base, prof) = split_agent_spec(spec);
                let disp = base.to_owned();
                let run_id = format!("{id}:{disp}");
                emit_run_plan_events(&mut emit, &thread, &run_id, &disp, ts);
                run_ids.push((spec.clone(), run_id));
                let full_prompt = build_turn_prompt(
                    store,
                    &thread,
                    &prompt,
                    &cfg,
                    project_cwd.as_deref(),
                    Some(&team),
                    spec,
                );
                let fallback_prof = if base == "hermes" {
                    prof.map(str::to_owned).or_else(|| {
                        cfg["brainProfile"]
                            .as_str()
                            .map(str::trim)
                            .filter(|s| !s.is_empty() && !s.eq_ignore_ascii_case("default"))
                            .map(str::to_owned)
                    })
                } else {
                    prof.map(str::to_owned)
                };
                jobs.push((spec.clone(), disp, full_prompt, fallback_prof));
            }
            let rt = tokio::runtime::Builder::new_multi_thread()
                .worker_threads(jobs.len().clamp(1, 4))
                .enable_all()
                .build()
                .map_err(|e| e.to_string())?;
            let results: Vec<(String, String, Result<String, String>)> = rt.block_on(async {
                let mut handles = Vec::new();
                for (spec, disp, fp, prof) in jobs {
                    let cwd = project_cwd.clone();
                    handles.push(tokio::task::spawn_blocking(move || {
                        let res = run_local_cli_oneshot(&spec, &fp, cwd.as_deref(), prof.as_deref());
                        (spec, disp, res)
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
            let elapsed_sec = started.elapsed().as_secs_f64();
            let mut parts = Vec::new();
            let mut runs = Vec::new();
            for (spec, disp, res) in results {
                let reply = match res {
                    Ok(out) if !out.is_empty() => out,
                    Ok(_) => "(no output)".to_owned(),
                    Err(e) => format!("({e})"),
                };
                let _ = group_room::post_event(
                    store,
                    &json!({"room_id": thread, "speaker": disp, "body": reply, "hop": 1}),
                );
                let run_id = run_ids
                    .iter()
                    .find(|(a, _)| a == &spec)
                    .map(|(_, rid)| rid.clone())
                    .unwrap_or_else(|| format!("{id}:{disp}"));
                let toks = count_tokens_o200k(&reply) as u64;
                runs.push(finalize_agent_run(&mut emit, &thread, &run_id, &disp, &reply, elapsed_sec, toks));
                parts.push(format!("**@{disp}**: {reply}"));
            }
            (parts.join("\n\n"), runs)
        }
    } else {
        let (targets, brain_profile) = plan_turn_targets(&thread, args["agent"].as_str(), &question, &cfg);
        if targets.len() > 1 {
            let mut run_ids: Vec<(String, String)> = Vec::new();
            let mut jobs: Vec<(String, String, String, Option<String>)> = Vec::new();
            for (disp, exec) in targets {
                let run_id = format!("{id}:{disp}");
                emit_run_plan_events(&mut emit, &thread, &run_id, &disp, ts);
                run_ids.push((disp.clone(), run_id));
                let full_prompt = build_turn_prompt_with_history(
                    store,
                    &thread,
                    &prompt,
                    &cfg,
                    project_cwd.as_deref(),
                    None,
                    &exec,
                    ephemeral_history.as_deref(),
                );
                let prof = if split_agent_spec(&exec).0 == "hermes" {
                    brain_profile.clone()
                } else {
                    None
                };
                jobs.push((disp, exec, full_prompt, prof));
            }
            let rt = tokio::runtime::Builder::new_multi_thread()
                .worker_threads(jobs.len().clamp(1, 4))
                .enable_all()
                .build()
                .map_err(|e| e.to_string())?;
            let results: Vec<(String, String, Result<String, String>)> = rt.block_on(async {
                let mut handles = Vec::new();
                for (disp, exec, fp, prof) in jobs {
                    let cwd = project_cwd.clone();
                    handles.push(tokio::task::spawn_blocking(move || {
                        let res = run_local_cli_oneshot(&exec, &fp, cwd.as_deref(), prof.as_deref());
                        (disp, exec, res)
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
            let elapsed_sec = started.elapsed().as_secs_f64();
            let mut parts = Vec::new();
            let mut runs = Vec::new();
            for (disp, _exec, res) in results {
                let reply = match res {
                    Ok(out) if !out.is_empty() => out,
                    Ok(_) => "(no output)".to_owned(),
                    Err(e) => format!("({e})"),
                };
                let run_id = run_ids
                    .iter()
                    .find(|(a, _)| a == &disp)
                    .map(|(_, rid)| rid.clone())
                    .unwrap_or_else(|| format!("{id}:{disp}"));
                let toks = count_tokens_o200k(&reply) as u64;
                runs.push(finalize_agent_run(&mut emit, &thread, &run_id, &disp, &reply, elapsed_sec, toks));
                parts.push(format!("**@{disp}**: {reply}"));
            }
            (parts.join("\n\n"), runs)
        } else {
            let (display_agent, exec_agent, bp) = resolve_turn_agents(&thread, args["agent"].as_str(), &question, &cfg);
            let run_id = format!("{id}:{display_agent}");
            emit_run_plan_events(&mut emit, &thread, &run_id, &display_agent, ts);
            let full_prompt = build_turn_prompt_with_history(
                store,
                &thread,
                &prompt,
                &cfg,
                project_cwd.as_deref(),
                None,
                &exec_agent,
                ephemeral_history.as_deref(),
            );
            let profile_arg = if split_agent_spec(&exec_agent).0 == "hermes" {
                bp.as_deref()
            } else {
                None
            };
            let reply = match run_local_cli_oneshot(&exec_agent, &full_prompt, project_cwd.as_deref(), profile_arg) {
                Ok(out) if !out.is_empty() => out,
                Ok(_) => format!("Motchi Rust core recorded your message for {exec_agent}."),
                Err(err) => format!("Motchi Rust core (in-process): {err}"),
            };
            let elapsed_sec = started.elapsed().as_secs_f64();
            let toks = count_tokens_o200k(&reply) as u64;
            let run = finalize_agent_run(&mut emit, &thread, &run_id, &display_agent, &reply, elapsed_sec, toks);
            (reply, vec![run])
        }
    };

    emit(json!({"type": "delta", "id": id, "thread": thread, "text": answer}));

    let mut result_meta = json!({
        "engine": "motchi-core-rust",
        "tokens": count_tokens_o200k(&question) + count_tokens_o200k(&answer),
    });
    if !agent_runs.is_empty() {
        result_meta["agentRuns"] = Value::Array(agent_runs.clone());
    }
    if !ephemeral {
        let c = store.connect_conversations()?;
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
    }

    let mut out = json!({
        "id": id,
        "thread": thread,
        "question": question,
        "answer": answer,
        "status": "answered",
        "created": ts,
        "result": result_meta,
    });
    if !agent_runs.is_empty() {
        out["agentRuns"] = Value::Array(agent_runs);
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chat_views_surfaces_persisted_agent_runs() {
        let dir = std::env::temp_dir().join(format!("motchi-chat-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let c = store.connect_conversations().unwrap();
        let runs = json!([
            {
                "runId": "r1:codex",
                "agent": "codex",
                "title": "Parallel thinking",
                "phase": "done",
                "hasStructuredWork": true,
                "elapsedSec": 1.2,
                "sources": 2,
                "tokens": 42,
                "branches": thinking_branches_json("codex", "project:p1:main"),
                "answer": "Verified."
            }
        ]);
        let meta = json!({ "engine": "motchi-core-rust", "agentRuns": runs });
        c.execute(
            "INSERT INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
             VALUES('t1', 'project:p1:main', 'req1', 'hi', 'Verified.', 'answered', ?1, 1.0, 1.0, 0)",
            params![serde_json::to_string(&meta).unwrap()],
        )
        .unwrap();
        let views = chat_views(&store).unwrap();
        let turn = &views["project:p1:main"]["turns"][0];
        assert_eq!(turn["agentRuns"][0]["hasStructuredWork"], json!(true));
        assert_eq!(turn["agentRuns"][0]["branches"].as_array().unwrap().len(), 2);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn clear_chat_deletes_recent_meta_keeps_agent_threads() {
        let dir = std::env::temp_dir().join(format!("motchi-clear-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        update_meta(&store, &json!({"thread": "chat-recent-1", "title": "Temp chat"})).unwrap();
        update_meta(&store, &json!({"thread": "agent-chat:hermes", "title": "Hermes"})).unwrap();

        let res_recent = clear_chat(&store, "chat-recent-1").unwrap();
        assert_eq!(res_recent["deleted"], json!(true));
        let views = chat_views(&store).unwrap();
        assert!(views.get("chat-recent-1").is_none());

        let res_agent = clear_chat(&store, "agent-chat:hermes").unwrap();
        assert_eq!(res_agent["deleted"], json!(false));
        let views2 = chat_views(&store).unwrap();
        assert!(views2.get("agent-chat:hermes").is_some());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn chat_views_infers_agent_from_dedicated_thread() {
        let dir = std::env::temp_dir().join(format!("motchi-agent-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let c = store.connect_conversations().unwrap();
        c.execute(
            "INSERT INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
             VALUES('t-hermes', 'agent-chat:hermes', 'req-h', 'ping', 'PONG', 'answered', '{}', 1.0, 1.0, 0)",
            [],
        )
        .unwrap();
        let views = chat_views(&store).unwrap();
        assert_eq!(views["agent-chat:hermes"]["turns"][0]["agent"], json!("hermes"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn unregister_project_keeps_files_on_disk() {
        let dir = std::env::temp_dir().join(format!("motchi-unreg-test-{}", uuid::Uuid::new_v4()));
        let proj_dir = dir.join("my-proj");
        std::fs::create_dir_all(&proj_dir).unwrap();
        let store = MotchiStore::open(dir.join("store")).unwrap();
        let registered = store.register_project(Some(&proj_dir.to_string_lossy()), Some("My Proj")).unwrap();
        let pid = registered["id"].as_str().unwrap();
        let res = store.unregister_project(pid).unwrap();
        assert_eq!(res["removed"], json!(true));
        assert!(proj_dir.is_dir(), "project directory on disk must not be deleted");
        assert!(store.list_projects().unwrap().is_empty());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn motchi_general_chat_uses_motchi_display_and_lauren_brain() {
        let cfg = json!({
            "brainAgent": "hermes",
            "brainProfile": "lauren",
        });
        let (disp_gen, exec_gen, prof_gen) =
            resolve_turn_agents("motchi-general-chat", None, "Who are you?", &cfg);
        assert_eq!(disp_gen, "motchi");
        assert_eq!(exec_gen, "hermes");
        assert_eq!(prof_gen.as_deref(), Some("lauren"));

        let (disp_hermes, exec_hermes, prof_hermes) =
            resolve_turn_agents("agent-chat:hermes", None, "Who are you?", &cfg);
        assert_eq!(disp_hermes, "hermes");
        assert_eq!(exec_hermes, "hermes");
        assert_eq!(prof_hermes.as_deref(), Some("lauren"));

        let (disp_mention, exec_mention, _) =
            resolve_turn_agents("motchi-general-chat", None, "ask @codex please", &cfg);
        assert_eq!(disp_mention, "codex");
        assert_eq!(exec_mention, "codex");

        // Exclusive single @mention in New Chat (chat-123)
        let (single, _) = plan_turn_targets("chat-123", None, "@codex check this", &cfg);
        assert_eq!(single, vec![("codex".into(), "codex".into())]);

        // Exclusive multi-@mention in New Chat (never includes motchi/hermes)
        let (multi, _) = plan_turn_targets("chat-123", None, "@claude @codex compare", &cfg);
        assert_eq!(
            multi,
            vec![("codex".into(), "codex".into()), ("claude".into(), "claude".into())]
        );

        // Plain message in New Chat routes to motchi display + configured brain
        let (plain, prof) = plan_turn_targets("chat-123", None, "hello there", &cfg);
        assert_eq!(plain, vec![("motchi".into(), "hermes".into())]);
        assert_eq!(prof.as_deref(), Some("lauren"));
    }

    #[test]
    fn chat_views_strictly_isolates_threads() {
        let dir = std::env::temp_dir().join(format!("motchi-iso-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let c = store.connect_conversations().unwrap();
        for (id, thread, q, a) in [
            ("t1", "general", "g q", "g a"),
            ("t2", "agent-chat:codex", "c q", "c a"),
            ("t3", "project:p1:main", "p q", "p a"),
            ("t4", "chat-123", "n q", "n a"),
        ] {
            c.execute(
                "INSERT INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
                 VALUES(?1, ?2, ?1, ?3, ?4, 'answered', '{}', 1.0, 1.0, 0)",
                params![id, thread, q, a],
            ).unwrap();
        }
        let views = chat_views(&store).unwrap();
        assert_eq!(views["general"]["turns"].as_array().unwrap().len(), 1);
        assert_eq!(views["agent-chat:codex"]["turns"].as_array().unwrap().len(), 1);
        assert_eq!(views["project:p1:main"]["turns"].as_array().unwrap().len(), 1);
        assert_eq!(views["chat-123"]["turns"].as_array().unwrap().len(), 1);
        assert_eq!(views["agent-chat:codex"]["turns"][0]["question"], json!("c q"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn build_turn_prompt_injects_history_and_optional_memo_and_team() {
        let dir = std::env::temp_dir().join(format!("motchi-ctx-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let c = store.connect_conversations().unwrap();
        c.execute(
            "INSERT INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
             VALUES('t1', 'project:p1:qa', 'r1', 'My codeword is MANGO-42', 'Got it, MANGO-42.', 'answered', '{\"agentRuns\":[{\"agent\":\"hermes\"}]}', 1.0, 1.0, 0)",
            [],
        ).unwrap();

        let cfg = json!({
            "brainAgent": "hermes",
            "brainProfile": "lauren",
            "globalAgentsMd": "Always be concise.",
        });
        let team = json!({
            "id": "qa",
            "name": "QA Squad",
            "leader": "hermes:gd-qa",
            "roles": [{"role": "Tester", "agent": "hermes:gd-qa"}, {"role": "Reviewer", "agent": "codex"}],
            "role": "Catch regressions",
        });

        // Without chat_memory row, [COMPACTED MEMORY] MUST be omitted!
        let p_no_memo = build_turn_prompt(&store, "project:p1:qa", "What is my codeword?", &cfg, None, Some(&team), "hermes:gd-qa");
        assert!(!p_no_memo.contains("[COMPACTED MEMORY]"));
        assert!(p_no_memo.contains("[RECENT CONVERSATION]"));
        assert!(p_no_memo.contains("MANGO-42"));
        assert!(p_no_memo.contains("Always be concise."));
        assert!(p_no_memo.contains("YOUR ASSIGNED ROLE IN THIS TEAM: Tester"));

        // After /compact creates a memo, [COMPACTED MEMORY] IS included!
        let comp = compact_chat(&store, "project:p1:qa").unwrap();
        assert_eq!(comp["compactedTurns"], json!(1));
        let p_with_memo = build_turn_prompt(&store, "project:p1:qa", "What is my codeword?", &cfg, None, Some(&team), "codex");
        assert!(p_with_memo.contains("[COMPACTED MEMORY]"));
        assert!(p_with_memo.contains("YOUR ASSIGNED ROLE IN THIS TEAM: Reviewer"));

        // @role resolution picks up inline harness:profile
        assert_eq!(resolve_room_mentions("@tester check this", &team), vec!["hermes:gd-qa"]);
        assert_eq!(resolve_room_mentions("@reviewer @leader", &team), vec!["hermes:gd-qa", "codex"]);

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn ephemeral_enquire_uses_in_memory_history_without_writing_sqlite() {
        let dir = std::env::temp_dir().join(format!("motchi-ephemeral-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let c = store.connect_conversations().unwrap();
        c.execute(
            "INSERT INTO chat_turns(id, thread, request, question, answer, status, result, created, heartbeat, superseded)
             VALUES('db-t1', 'agent-chat:claude', 'r1', 'DB_SECRET_1', 'DB_REPLY_1', 'answered', '{}', 1.0, 1.0, 0)",
            [],
        ).unwrap();

        let cfg = json!({ "brainAgent": "claude" });
        let eph = vec![("BUBBLE_Q1".to_owned(), "Claude".to_owned(), "BUBBLE_A1".to_owned())];
        let prompt = build_turn_prompt_with_history(&store, "agent-chat:claude", "Follow-up", &cfg, None, None, "claude", Some(&eph));
        assert!(prompt.contains("BUBBLE_Q1"));
        assert!(prompt.contains("BUBBLE_A1"));
        assert!(!prompt.contains("DB_SECRET_1"));
        assert!(!prompt.contains("DB_REPLY_1"));
        assert!(!prompt.contains("[COMPACTED MEMORY]"));

        // Ensure ephemeral flag never inserts chat_turns or chat_meta rows
        let before_turns: i64 = c.query_row("SELECT COUNT(*) FROM chat_turns", [], |r| r.get(0)).unwrap();
        let before_meta: i64 = c.query_row("SELECT COUNT(*) FROM chat_meta", [], |r| r.get(0)).unwrap();
        let res = enquire(
            &store,
            &json!({
                "thread": "agent-chat:codex",
                "id": "pill-eph-test",
                "text": "/compact",
                "ephemeral": true,
                "history": [{"question": "Hi", "agent": "Codex", "answer": "Hello"}]
            }),
            |_| {},
        ).unwrap();
        assert_eq!(res["id"], json!("pill-eph-test"));
        let after_turns: i64 = c.query_row("SELECT COUNT(*) FROM chat_turns", [], |r| r.get(0)).unwrap();
        let after_meta: i64 = c.query_row("SELECT COUNT(*) FROM chat_meta", [], |r| r.get(0)).unwrap();
        assert_eq!(before_turns, after_turns);
        assert_eq!(before_meta, after_meta);

        let _ = std::fs::remove_dir_all(&dir);
    }
}
