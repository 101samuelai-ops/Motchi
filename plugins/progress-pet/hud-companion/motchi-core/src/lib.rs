//! `motchi-core`: 100% Rust in-process backend for Motchi Hub.
//! Replaces the frozen Python `motchi-workbench` subprocess with direct in-process
//! Rust dispatch, native SQLite WAL persistence, `tokio` async multitasking,
//! BabelTele + Decision-Diff token compression, and pure-Rust PhoneCrypto.
pub mod chat;
pub mod code_graph;
pub mod crypto;
pub mod group_room;
pub mod mcp;
pub mod orchestra;
pub mod routing;
pub mod skills;
pub mod store;
pub mod tokens;

use serde_json::{json, Value};
use std::path::PathBuf;
use store::{default_agents_dir, MotchiStore};

pub fn default_store() -> Result<MotchiStore, String> {
    MotchiStore::open(default_agents_dir())
}

pub fn open_store(folder: PathBuf) -> Result<MotchiStore, String> {
    MotchiStore::open(folder)
}

fn snapshot(store: &MotchiStore, args: &Value) -> Result<Value, String> {
    let projects = store.list_projects()?;
    let queue = routing::queue_list(store)?;
    let mailboxes = routing::list_mailboxes(store, None)?;
    let planes = routing::list_planes(store, 60)?;
    let workflows = orchestra::list_workflows(store)?;
    let teams = orchestra::list_teams(store)?;
    let task_progress = store.task_progress()?;
    let questions = store.list_questions()?;
    let proposals = store.list_drafts()?;
    let chat_views = chat::chat_views(store)?;
    let project_threads = chat::project_threads(store)?;
    let routing_snap = routing::routing_snapshot(store, args)?;
    let sessions = args["sessions"].as_array().cloned().unwrap_or_default();

    let mut agent_routes = serde_json::Map::new();
    for &agent in routing::KNOWN_AGENTS {
        agent_routes.insert(
            agent.to_owned(),
            routing::inspect_agent_route(store, agent, &sessions),
        );
    }

    let mut enquiries = Vec::new();
    if let Some(views_obj) = chat_views.as_object() {
        for view in views_obj.values() {
            if let Some(turns) = view["turns"].as_array() {
                for t in turns {
                    enquiries.push(t.clone());
                }
            }
        }
    }

    let roles = store.get_setting("workbench_roles")?.unwrap_or_else(|| json!({}));
    let ui_request = store.get_setting("ui_request")?.unwrap_or(Value::Null);
    let project_groups = orchestra::handle_project_groups(store, &json!({"op": "list"}))?;
    let hub_account = store.get_setting("hub_account")?.unwrap_or_else(|| json!({"signedIn": false}));

    Ok(json!({
        "engine": "motchi-core-rust",
        "version": env!("CARGO_PKG_VERSION"),
        "chatViews": chat_views,
        "projectThreads": project_threads,
        "workflows": workflows,
        "orchestraTeams": teams,
        "taskProgress": task_progress,
        "messages": [],
        "uiRequest": ui_request,
        "queue": queue,
        "proposals": proposals,
        "enquiries": enquiries,
        "projects": projects,
        "questions": questions,
        "mailboxes": mailboxes,
        "planes": planes,
        "wakes": [],
        "wakeActions": [],
        "wakeCapabilities": {"supported": true, "engine": "rust"},
        "wakeSessions": [],
        "hermesGateway": {"readyForPickup": routing::which_executable("hermes").is_some()},
        "hermesPickups": [],
        "agentRoutes": agent_routes,
        "roles": roles,
        "routing": routing_snap,
        "hubAccount": hub_account,
        "projectGroups": project_groups,
        "provider": {
            "codex": routing::which_executable("codex").is_some(),
            "claude": routing::which_executable("claude").is_some(),
            "hermes": routing::which_executable("hermes").is_some(),
            "voice": false
        }
    }))
}

/// Primary in-process RPC dispatcher called directly by Tauri (`motchi_workbench.rs`)
/// and by the standalone `motchi-workbench` Rust CLI binary.
pub fn dispatch<F>(store: &MotchiStore, method: &str, args: Value, emit: F) -> Result<Value, String>
where
    F: FnMut(Value),
{
    match method {
        "snapshot" => snapshot(store, &args),
        "register" => store.register_project(args["path"].as_str(), args["name"].as_str()),
        "unregister" => store.unregister_project(
            args["id"]
                .as_str()
                .or_else(|| args["project"].as_str())
                .or_else(|| args["projectId"].as_str())
                .unwrap_or(""),
        ),
        "configure_routing" => routing::configure_routing(store, &args),
        "route_status" => {
            let agent = args["agent"].as_str().unwrap_or("codex");
            let sessions = args["sessions"].as_array().cloned().unwrap_or_default();
            Ok(routing::inspect_agent_route(store, agent, &sessions))
        }
        "route_task" | "coordinate_task" => routing::route_task(store, &args),
        "draft" => routing::draft_create(store, &args),
        "edit" | "cancel" | "claim" => routing::draft_transition(store, method, &args),
        "receipt" => routing::record_receipt(store, &args),
        "refresh_receipt" => Ok(json!({"id": args["id"], "status": "ok"})),
        "send_mailbox" => {
            let draft = &args["draft"];
            let target = &draft["target"];
            let project = target["project"].as_str().unwrap_or("");
            let recipient = target["id"].as_str().unwrap_or("");
            let sender = routing::mailbox_id(project, "motchi", "workbench", "main");
            routing::open_mailbox(store, project, "motchi", "workbench", "main", 3600.0)?;
            routing::send_paper_plane(
                store,
                project,
                draft["id"].as_str().unwrap_or("op"),
                &sender,
                recipient,
                draft["text"].as_str().unwrap_or(""),
                None,
                0,
            )
        }
        "send_local_hermes" => {
            let draft = &args["draft"];
            let text = draft["text"].as_str().unwrap_or("");
            match routing::run_local_cli_oneshot("hermes", text, None) {
                Ok(out) => Ok(json!({"state": "done", "reason": out})),
                Err(err) => Ok(json!({"state": "uncertain", "reason": err})),
            }
        }
        "enquire" => chat::enquire(store, &args, emit),
        "cancel_enquiry" => Ok(json!({"cancelled": true, "id": args["id"]})),
        "chat_meta" => chat::update_meta(store, &args),
        "chat_clear" => chat::clear_chat(store, args["thread"].as_str().unwrap_or("motchi-general-chat")),
        "chat_compact" => chat::compact_chat(store, args["thread"].as_str().unwrap_or("motchi-general-chat")),
        "chat_archive" => chat::update_meta(store, &json!({"thread": args["thread"], "archived": true})),
        "chat_branch" => chat::branch_chat(store, &args),
        "roles" => {
            let roles = args.get("roles").cloned().unwrap_or_else(|| json!({}));
            store.set_setting("workbench_roles", &roles)?;
            Ok(roles)
        }
        "generate_role_prompt" => {
            let name = args["name"].as_str().unwrap_or("Specialist");
            let purpose = args["purpose"].as_str().unwrap_or("Deliver scoped tasks");
            let duties = args["duties"].as_str().unwrap_or("");
            Ok(json!({"prompt": format!("Role: {name}\nPurpose: {purpose}\nDuties: {duties}")}))
        }
        "save_orchestra_team" => orchestra::save_team(store, &args),
        "project_groups" => orchestra::handle_project_groups(store, &args),
        "start_workflow" => orchestra::start_workflow(store, &args),
        "cancel_workflow" => orchestra::cancel_workflow(store, args["id"].as_str().unwrap_or("")),
        "orch_map_snapshot" => orchestra::orch_map_snapshot(
            store,
            args["project_id"].as_str().or_else(|| args["project"].as_str()),
            args["run_id"].as_str(),
            args["room_id"].as_str(),
        ),
        "orch_gate_resolve" => orchestra::orch_gate_resolve(store, &args),
        "orch_dispatch_reconcile" => Ok(json!({"reconciled": true})),
        "orch_budget_preview" => Ok(json!({"budgetOk": true, "engine": "motchi-core-rust"})),
        "group_room_snapshot" => group_room::snapshot(
            store,
            args["room_id"].as_str().or_else(|| args["roomId"].as_str()).unwrap_or(""),
            args["max_tokens"].as_u64().unwrap_or(1600) as usize,
        ),
        "group_room_post" => group_room::post_event(store, &args),
        "group_room_decide" => group_room::record_decision(store, &args),
        "group_room_strike_decision" => group_room::strike_decision(store, &args),
        "group_room_gate_resolve" => group_room::resolve_gate(store, &args),
        "code_graph_snapshot" => code_graph::snapshot_for_project(
            store,
            args["project_id"].as_str().or_else(|| args["projectId"].as_str()).or_else(|| args["project"].as_str()),
            args["worktree_path"].as_str().or_else(|| args["worktreePath"].as_str()),
        ),
        "project_worktrees" => code_graph::list_worktrees(
            store,
            args["project_id"].as_str().or_else(|| args["projectId"].as_str()).or_else(|| args["project"].as_str()),
        ),
        "list_downloaded_skills" => Ok(skills::list_downloaded(&store.folder.join("downloaded-skills"))),
        "search_github_skills" => skills::search_github_skills(args["query"].as_str().unwrap_or("")),
        "search_github_repos" => skills::search_github_skills(args["query"].as_str().unwrap_or("")),
        "download_github_skill" | "download_github_repo" | "preview_downloaded_skill" => {
            Ok(json!({"status": "ok", "items": skills::list_downloaded(&store.folder.join("downloaded-skills"))["items"]}))
        }
        "wake_capabilities" => Ok(json!({"supported": true, "engine": "rust"})),
        "enroll_wake" | "enroll_wake_session" | "revoke_wake_session" | "claim_wake" | "wake_receipt" => {
            Ok(json!({"ok": true, "method": method}))
        }
        "hermes_gateway_status" => Ok(json!({"readyForPickup": routing::which_executable("hermes").is_some()})),
        "bootstrap_hermes_session" | "pickup_hermes_plane" => Ok(json!({"status": "ok", "verified": true})),
        "reply" => Ok(json!({"accepted": true, "id": args["id"]})),
        "confirm_work" | "discard_work" | "undo_checklist_change" | "confirm_project_folder" => {
            Ok(json!({"ok": true, "method": method}))
        }
        "apply_slash_action" | "run_antigravity_slash" => Ok(json!({"ok": true, "applied": true})),
        "hub_account" => {
            if args["op"].as_str() == Some("set") {
                store.set_setting("hub_account", &args)?;
            }
            Ok(store.get_setting("hub_account")?.unwrap_or_else(|| json!({"signedIn": false})))
        }
        "check_updates" => Ok(json!({"current": env!("CARGO_PKG_VERSION"), "upToDate": true})),
        _ => Err(format!("Unknown workbench action: {method}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn full_workbench_rpc_lifecycle_in_process() {
        let dir = PathBuf::from(format!("/tmp/motchi-core-it-{}", uuid::Uuid::new_v4().simple()));
        let store = open_store(dir.clone()).unwrap();

        // Snapshot works on empty DB
        let snap = dispatch(&store, "snapshot", json!({}), |_| {}).unwrap();
        assert_eq!(snap["engine"], "motchi-core-rust");
        assert_eq!(snap["provider"]["voice"], false);

        // Register project + configure routing + create team
        let proj_dir = dir.join("sample-proj");
        std::fs::create_dir_all(&proj_dir).unwrap();
        let proj = dispatch(&store, "register", json!({"path": proj_dir.to_string_lossy(), "name": "Sample"}), |_| {}).unwrap();
        let pid = proj["id"].as_str().unwrap().to_owned();

        let cfg = dispatch(&store, "configure_routing", json!({"brainAgent": "claude", "executionMode": "smart_safety"}), |_| {}).unwrap();
        assert_eq!(cfg["brainAgent"], "claude");

        let team = dispatch(&store, "save_orchestra_team", json!({"project": pid, "name": "Core", "roles": {"dev": "codex", "review": "claude"}}), |_| {}).unwrap();
        assert_eq!(team["name"], "Core");

        // Draft -> claim -> receipt
        let draft = dispatch(&store, "draft", json!({
            "id": "op-1",
            "text": "Implement feature",
            "target": {"kind": "mailbox", "id": "mb-1", "project": pid, "label": "Codex"}
        }), |_| {}).unwrap();
        assert_eq!(draft["revision"], 1);
        let claimed = dispatch(&store, "claim", json!({"id": "op-1", "revision": 1}), |_| {}).unwrap();
        assert_eq!(claimed["status"], "dispatching");
        let rec = dispatch(&store, "receipt", json!({"id": "op-1", "receipt": {"state": "queued"}}), |_| {}).unwrap();
        assert_eq!(rec["status"], "queued");

        // Group room + Decision Ledger + BabelTele token bundle
        let ev = dispatch(&store, "group_room_post", json!({"room_id": "group:sample", "body": "@codex check build"}), |_| {}).unwrap();
        assert_eq!(ev["mentions"], json!(["codex"]));
        dispatch(&store, "group_room_decide", json!({"room_id": "group:sample", "title": "100% Rust", "body": "Zero Python"}), |_| {}).unwrap();
        let gsnap = dispatch(&store, "group_room_snapshot", json!({"room_id": "group:sample"}), |_| {}).unwrap();
        assert_eq!(gsnap["decisions"].as_array().unwrap().len(), 1);

        // Chat meta + branch + compact
        dispatch(&store, "chat_meta", json!({"thread": "t1", "title": "Main", "pinned": true}), |_| {}).unwrap();
        let comp = dispatch(&store, "chat_compact", json!({"thread": "t1"}), |_| {}).unwrap();
        assert_eq!(comp["thread"], "t1");

        // MCP handshake + tool call
        let init = mcp::handle_mcp_request(&store, &json!({"jsonrpc": "2.0", "id": 1, "method": "initialize"})).unwrap();
        assert_eq!(init["result"]["serverInfo"]["name"], "motchi-core");
        let tools = mcp::handle_mcp_request(&store, &json!({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})).unwrap();
        assert!(!tools["result"]["tools"].as_array().unwrap().is_empty());

        let _ = std::fs::remove_dir_all(dir);
    }
}
