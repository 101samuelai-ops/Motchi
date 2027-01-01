//! Orchestra teams, 2-way project_groups sync, workflow state, and MRT Agent Map snapshot.
use crate::group_room;
use crate::store::{now_secs, validate_text, MotchiStore};
use rusqlite::{params, OptionalExtension};
use serde_json::{json, Value};

pub fn default_project_teams() -> Value {
    json!([
        {
            "id": "coding",
            "name": "Coding",
            "leader": "claude",
            "roles": [
                {"role": "Planner", "agent": "claude"},
                {"role": "Developer", "agent": "codex"}
            ],
            "agents": ["claude", "codex"]
        },
        {
            "id": "design",
            "name": "Design",
            "leader": "hermes",
            "roles": [
                {"role": "Designer", "agent": "hermes"}
            ],
            "agents": ["hermes"]
        },
        {
            "id": "reviewer",
            "name": "Reviewer",
            "leader": "codex",
            "roles": [
                {"role": "Reviewer", "agent": "codex"}
            ],
            "agents": ["codex"]
        }
    ])
}

fn derive_team_agents(leader: &str, roles: &Value, explicit_agents: &Value) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let push_unique = |list: &mut Vec<String>, s: &str| {
        let clean = s.trim();
        if !clean.is_empty() && !list.iter().any(|x| x == clean) {
            list.push(clean.to_owned());
        }
    };
    push_unique(&mut out, leader);
    if let Some(arr) = roles.as_array() {
        for r in arr {
            if let Some(ag) = r["agent"].as_str() {
                push_unique(&mut out, ag);
            }
        }
    }
    if let Some(arr) = explicit_agents.as_array() {
        for a in arr {
            if let Some(ag) = a.as_str() {
                push_unique(&mut out, ag);
            }
        }
    }
    out
}

fn normalize_team_roles(raw: Option<&Value>) -> Value {
    let mut out = Vec::new();
    if let Some(arr) = raw.and_then(Value::as_array) {
        for item in arr {
            let role = item["role"].as_str().unwrap_or("").trim();
            let agent = item["agent"].as_str().unwrap_or("").trim();
            if !role.is_empty() && !agent.is_empty() {
                out.push(json!({"role": role, "agent": agent}));
            }
        }
    }
    Value::Array(out)
}

pub fn list_teams(store: &MotchiStore) -> Result<Vec<Value>, String> {
    let c = store.connect_projects()?;
    let mut stmt = c
        .prepare("SELECT data FROM orchestra_teams ORDER BY project, id")
        .map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    for r in stmt
        .query_map([], |row| {
            let raw: String = row.get(0)?;
            Ok(serde_json::from_str::<Value>(&raw).unwrap_or_else(|_| json!({})))
        })
        .map_err(|e| e.to_string())?
    {
        out.push(r.map_err(|e| e.to_string())?);
    }
    Ok(out)
}

pub fn save_team(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let project = validate_text(args.get("project"), "project", 200)?;
    let name = validate_text(args.get("name"), "name", 120)?;
    let id = args["id"]
        .as_str()
        .filter(|s| !s.trim().is_empty())
        .map(str::to_owned)
        .unwrap_or_else(|| format!("team-{}", &uuid::Uuid::new_v4().simple().to_string()[..10]));
    let roles = args.get("roles").cloned().unwrap_or_else(|| json!({}));
    let team = json!({
        "id": id,
        "project": project,
        "name": name,
        "roles": roles,
        "updated": now_secs(),
    });
    let data = serde_json::to_string(&team).map_err(|e| e.to_string())?;
    let c = store.connect_projects()?;
    c.execute(
        "INSERT INTO orchestra_teams(project, id, data) VALUES(?1, ?2, ?3)
         ON CONFLICT(project, id) DO UPDATE SET data=excluded.data",
        params![project, id, data],
    )
    .map_err(|e| e.to_string())?;

    // 2-way sync into project_groups so Project Group Chat tabs stay aligned.
    let mut groups = store
        .get_setting("project_groups")?
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();
    let mut current = groups
        .get(&project)
        .and_then(|v| v.as_array().cloned())
        .unwrap_or_else(|| default_project_teams().as_array().cloned().unwrap_or_default());
    let mut role_agents: Vec<String> = Vec::new();
    if let Some(rmap) = roles.as_object() {
        for v in rmap.values() {
            if let Some(a) = v.as_str().filter(|s| !s.is_empty()) {
                if !role_agents.iter().any(|x| x == a) {
                    role_agents.push(a.to_owned());
                }
            }
        }
    }
    if let Some(existing) = current.iter_mut().find(|item| item["id"].as_str() == Some(&id)) {
        existing["name"] = json!(name);
        existing["agents"] = json!(role_agents);
    } else {
        current.push(json!({"id": id, "name": name, "agents": role_agents}));
    }
    current.truncate(16);
    groups.insert(project, Value::Array(current));
    store.set_setting("project_groups", &Value::Object(groups))?;
    Ok(team)
}

pub fn handle_project_groups(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let op = args["op"].as_str().unwrap_or("list").trim().to_ascii_lowercase();
    let mut groups = store
        .get_setting("project_groups")?
        .and_then(|v| v.as_object().cloned())
        .unwrap_or_default();
    if op == "list" {
        return Ok(Value::Object(groups));
    }
    let project = validate_text(args.get("project").or_else(|| args.get("projectId")), "project", 200)?;
    let mut current = groups
        .get(&project)
        .and_then(|v| v.as_array().cloned())
        .unwrap_or_else(|| default_project_teams().as_array().cloned().unwrap_or_default());
    if op == "create" {
        let name = validate_text(args.get("name"), "name", 80)?;
        let id = args["id"]
            .as_str()
            .filter(|s| !s.is_empty())
            .map(str::to_owned)
            .unwrap_or_else(|| format!("grp-{}", &uuid::Uuid::new_v4().simple().to_string()[..8]));
        let leader = args["leader"].as_str().unwrap_or("").trim().to_owned();
        let roles = normalize_team_roles(args.get("roles"));
        let explicit_agents = args.get("agents").cloned().unwrap_or_else(|| json!([]));
        let agents = derive_team_agents(&leader, &roles, &explicit_agents);
        let role = args["role"].as_str().unwrap_or("").trim().to_owned();
        let mut entry = json!({"id": id, "name": name, "agents": agents, "roles": roles});
        if !leader.is_empty() {
            entry["leader"] = json!(leader);
        }
        if !role.is_empty() {
            entry["role"] = json!(role);
        }
        current.push(entry);
        current.truncate(16);
        groups.insert(project, Value::Array(current));
        let val = Value::Object(groups);
        store.set_setting("project_groups", &val)?;
        return Ok(val);
    }
    if op == "update" {
        let id = validate_text(args.get("id"), "id", 120)?;
        let name = if id == "main" {
            args["name"]
                .as_str()
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .unwrap_or("Main Group")
                .to_owned()
        } else {
            validate_text(args.get("name"), "name", 80)?
        };
        let leader = args["leader"].as_str().unwrap_or("").trim().to_owned();
        let roles = normalize_team_roles(args.get("roles"));
        let explicit_agents = args.get("agents").cloned().unwrap_or_else(|| json!([]));
        let agents = derive_team_agents(&leader, &roles, &explicit_agents);
        let role = args["role"].as_str().unwrap_or("").trim().to_owned();
        if let Some(existing) = current.iter_mut().find(|item| item["id"].as_str() == Some(&id)) {
            existing["name"] = json!(name);
            existing["agents"] = json!(agents);
            existing["roles"] = roles;
            if leader.is_empty() {
                if let Some(obj) = existing.as_object_mut() {
                    obj.remove("leader");
                }
            } else {
                existing["leader"] = json!(leader);
            }
            if role.is_empty() {
                if let Some(obj) = existing.as_object_mut() {
                    obj.remove("role");
                }
            } else {
                existing["role"] = json!(role);
            }
        } else {
            let mut entry = json!({"id": id, "name": name, "agents": agents, "roles": roles});
            if !leader.is_empty() {
                entry["leader"] = json!(leader);
            }
            if !role.is_empty() {
                entry["role"] = json!(role);
            }
            current.push(entry);
        }
        groups.insert(project, Value::Array(current));
        let val = Value::Object(groups);
        store.set_setting("project_groups", &val)?;
        return Ok(val);
    }
    if op == "delete" {
        let id = validate_text(args.get("id"), "id", 120)?;
        if id == "main" {
            return Err("Main Group cannot be deleted.".into());
        }
        current.retain(|item| item["id"].as_str() != Some(&id));
        groups.insert(project, Value::Array(current));
        let val = Value::Object(groups);
        store.set_setting("project_groups", &val)?;
        return Ok(val);
    }
    Ok(Value::Object(groups))
}

pub fn list_workflows(store: &MotchiStore) -> Result<Vec<Value>, String> {
    let c = store.connect_projects()?;
    let mut stmt = c
        .prepare("SELECT id, project, request, data, updated FROM hub_workflows ORDER BY updated DESC LIMIT 50")
        .map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    for r in stmt
        .query_map([], |row| {
            let mut v: Value = serde_json::from_str(&row.get::<_, String>(3)?).unwrap_or_else(|_| json!({}));
            if let Some(obj) = v.as_object_mut() {
                obj.entry("id").or_insert_with(|| json!(row.get::<_, String>(0).unwrap_or_default()));
                obj.entry("project").or_insert_with(|| json!(row.get::<_, String>(1).unwrap_or_default()));
                obj.entry("request").or_insert_with(|| json!(row.get::<_, String>(2).unwrap_or_default()));
                obj.entry("updated").or_insert_with(|| json!(row.get::<_, f64>(4).unwrap_or(0.0)));
            }
            Ok(v)
        })
        .map_err(|e| e.to_string())?
    {
        out.push(r.map_err(|e| e.to_string())?);
    }
    Ok(out)
}

pub fn start_workflow(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let project = validate_text(args.get("project"), "project", 200)?;
    let request = validate_text(args.get("text").or_else(|| args.get("request")), "request", 8000)?;
    let id = format!("wf-{}", &uuid::Uuid::new_v4().simple().to_string()[..12]);
    let ts = now_secs();
    let data = json!({
        "id": id,
        "project": project,
        "request": request,
        "status": "running",
        "orchestra": args.get("orchestra").cloned().unwrap_or(Value::Null),
        "updated": ts,
    });
    let encoded = serde_json::to_string(&data).map_err(|e| e.to_string())?;
    let c = store.connect_projects()?;
    c.execute(
        "INSERT INTO hub_workflows(id, project, request, data, updated) VALUES(?1, ?2, ?3, ?4, ?5)",
        params![id, project, request, encoded, ts],
    )
    .map_err(|e| e.to_string())?;
    Ok(data)
}

pub fn cancel_workflow(store: &MotchiStore, id: &str) -> Result<Value, String> {
    let c = store.connect_projects()?;
    let raw: Option<String> = c
        .query_row("SELECT data FROM hub_workflows WHERE id=?1", [id], |r| r.get(0))
        .optional()
        .map_err(|e| e.to_string())?;
    let mut data: Value = raw
        .as_deref()
        .and_then(|s| serde_json::from_str(s).ok())
        .ok_or("Unknown workflow.")?;
    data["status"] = json!("cancelled");
    data["updated"] = json!(now_secs());
    let encoded = serde_json::to_string(&data).map_err(|e| e.to_string())?;
    c.execute(
        "UPDATE hub_workflows SET data=?1, updated=?2 WHERE id=?3",
        params![encoded, now_secs(), id],
    )
    .map_err(|e| e.to_string())?;
    Ok(data)
}

pub fn orch_map_snapshot(
    store: &MotchiStore,
    project_id: Option<&str>,
    run_id: Option<&str>,
    room_id: Option<&str>,
) -> Result<Value, String> {
    let c = store.connect_projects()?;
    let mut runs = Vec::new();
    if let Some(pid) = project_id.filter(|s| !s.is_empty()) {
        let mut stmt = c
            .prepare("SELECT run_id, project_id, chat_id, objective, created_at, status FROM orch_runs WHERE project_id=?1 ORDER BY seq DESC LIMIT 10")
            .map_err(|e| e.to_string())?;
        for r in stmt
            .query_map([pid], |row| {
                Ok(json!({
                    "run_id": row.get::<_, String>(0)?,
                    "project_id": row.get::<_, String>(1)?,
                    "chat_id": row.get::<_, String>(2)?,
                    "objective": row.get::<_, String>(3)?,
                    "created_at": row.get::<_, f64>(4)?,
                    "status": row.get::<_, String>(5)?,
                }))
            })
            .map_err(|e| e.to_string())?
        {
            runs.push(r.map_err(|e| e.to_string())?);
        }
    }
    let active_run = run_id
        .filter(|rid| runs.iter().any(|r| r["run_id"].as_str() == Some(*rid)))
        .map(str::to_owned)
        .or_else(|| runs.first().and_then(|r| r["run_id"].as_str().map(str::to_owned)));

    let scoped_room = room_id
        .filter(|s| !s.is_empty())
        .filter(|rid| {
            project_id
                .filter(|p| !p.is_empty())
                .map(|pid| rid.contains(pid))
                .unwrap_or(true)
        });
    let group_room_val = scoped_room
        .and_then(|rid| group_room::snapshot(store, rid, 1600).ok())
        .unwrap_or(Value::Null);

    let Some(active_run_id) = active_run else {
        return Ok(json!({
            "project_id": project_id,
            "runs": [],
            "tasks": [],
            "dispatches": [],
            "gates": [],
            "receipts": [],
            "leases": [],
            "evidence": [],
            "groupRoom": group_room_val,
        }));
    };

    let mut tasks = Vec::new();
    let mut stmt = c
        .prepare("SELECT task_id, run_id, title, spec, status, active_dispatch_id, worktree_mode FROM orch_tasks WHERE run_id=?1 ORDER BY seq ASC LIMIT 50")
        .map_err(|e| e.to_string())?;
    for r in stmt
        .query_map([&active_run_id], |row| {
            Ok(json!({
                "task_id": row.get::<_, String>(0)?,
                "run_id": row.get::<_, String>(1)?,
                "title": row.get::<_, String>(2)?,
                "spec": row.get::<_, String>(3)?,
                "status": row.get::<_, String>(4)?,
                "active_dispatch_id": row.get::<_, Option<String>>(5)?,
                "worktree_mode": row.get::<_, String>(6)?,
            }))
        })
        .map_err(|e| e.to_string())?
    {
        tasks.push(r.map_err(|e| e.to_string())?);
    }

    let mut dispatches = Vec::new();
    let mut stmt = c
        .prepare("SELECT dispatch_id, task_id, run_id, agent_id, role, status, operation_id FROM orch_dispatches WHERE run_id=?1 ORDER BY created_at ASC LIMIT 50")
        .map_err(|e| e.to_string())?;
    for r in stmt
        .query_map([&active_run_id], |row| {
            Ok(json!({
                "dispatch_id": row.get::<_, String>(0)?,
                "task_id": row.get::<_, String>(1)?,
                "run_id": row.get::<_, String>(2)?,
                "agent_id": row.get::<_, String>(3)?,
                "role": row.get::<_, String>(4)?,
                "status": row.get::<_, String>(5)?,
                "operation_id": row.get::<_, String>(6)?,
            }))
        })
        .map_err(|e| e.to_string())?
    {
        dispatches.push(r.map_err(|e| e.to_string())?);
    }

    let mut gates = Vec::new();
    let mut stmt = c
        .prepare("SELECT gate_id, run_id, question, options_json, status, resolved_answer FROM orch_gates WHERE run_id=?1 ORDER BY created_at ASC LIMIT 20")
        .map_err(|e| e.to_string())?;
    for r in stmt
        .query_map([&active_run_id], |row| {
            let options: Value = serde_json::from_str(&row.get::<_, String>(3)?).unwrap_or_else(|_| json!([]));
            Ok(json!({
                "gate_id": row.get::<_, String>(0)?,
                "run_id": row.get::<_, String>(1)?,
                "question": row.get::<_, String>(2)?,
                "options": options,
                "status": row.get::<_, String>(4)?,
                "resolved_answer": row.get::<_, Option<String>>(5)?,
            }))
        })
        .map_err(|e| e.to_string())?
    {
        gates.push(r.map_err(|e| e.to_string())?);
    }

    Ok(json!({
        "project_id": project_id,
        "runs": runs,
        "tasks": tasks,
        "dispatches": dispatches,
        "gates": gates,
        "receipts": [],
        "leases": [],
        "evidence": [],
        "groupRoom": group_room_val,
    }))
}

pub fn orch_gate_resolve(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let gate_id = validate_text(args.get("gate_id"), "gate_id", 120)?;
    let answer = validate_text(args.get("answer"), "answer", 2000)?;
    let ts = now_secs();
    let c = store.connect_projects()?;
    let n = c
        .execute(
            "UPDATE orch_gates SET status='resolved', resolved_answer=?1, resolved_by='workbench-user', resolved_at=?2 WHERE gate_id=?3",
            params![answer, ts, gate_id],
        )
        .map_err(|e| e.to_string())?;
    if n == 0 {
        return Err("Unknown gate_id.".into());
    }
    Ok(json!({"gate_id": gate_id, "status": "resolved", "resolved_answer": answer}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn project_groups_create_update_delete_including_defaults() {
        let dir = std::env::temp_dir().join(format!("motchi-orch-test-{}", uuid::Uuid::new_v4()));
        let store = MotchiStore::open(dir.clone()).unwrap();

        let created = handle_project_groups(&store, &json!({
            "op": "create",
            "project": "p1",
            "id": "qa",
            "name": "QA Squad",
            "leader": "hermes:gd-qa",
            "roles": [{"role": "Tester", "agent": "hermes:gd-qa"}, {"role": "Reviewer", "agent": "codex"}],
            "role": "Verify every change",
        })).unwrap();
        let list = created["p1"].as_array().unwrap();
        assert!(list.iter().any(|t| t["id"] == "qa" && t["leader"] == "hermes:gd-qa" && t["role"] == "Verify every change" && t["agents"] == json!(["hermes:gd-qa", "codex"])));

        // Edit Main Group leader & roles (and confirm Main Group cannot be deleted)
        let main_upd = handle_project_groups(&store, &json!({
            "op": "update",
            "project": "p1",
            "id": "main",
            "leader": "hermes:lauren",
            "roles": [{"role": "Planner", "agent": "claude"}],
        })).unwrap();
        assert!(main_upd["p1"].as_array().unwrap().iter().any(|t| t["id"] == "main" && t["leader"] == "hermes:lauren"));
        assert!(handle_project_groups(&store, &json!({
            "op": "delete",
            "project": "p1",
            "id": "main",
        })).is_err());

        // Edit a default team
        let updated = handle_project_groups(&store, &json!({
            "op": "update",
            "project": "p1",
            "id": "coding",
            "name": "Core Eng",
            "leader": "codex",
            "agents": ["claude", "codex"],
            "role": "Ship features",
        })).unwrap();
        assert!(updated["p1"].as_array().unwrap().iter().any(|t| t["id"] == "coding" && t["name"] == "Core Eng" && t["leader"] == "codex"));

        // Delete a default team
        let deleted = handle_project_groups(&store, &json!({
            "op": "delete",
            "project": "p1",
            "id": "design",
        })).unwrap();
        assert!(!deleted["p1"].as_array().unwrap().iter().any(|t| t["id"] == "design"));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
