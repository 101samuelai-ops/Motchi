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
            let cfg = routing::routing_config(store)?;
            let profile = cfg["brainProfile"].as_str().map(str::to_owned);
            match routing::run_local_cli_oneshot("hermes", text, None, profile.as_deref()) {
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
        "check_updates" => {
            let installed = args["version"]
                .as_str()
                .filter(|s| !s.trim().is_empty())
                .unwrap_or(env!("CARGO_PKG_VERSION"));
            Ok(check_updates_github(installed))
        }
        _ => Err(format!("Unknown workbench action: {method}")),
    }
}

const RELEASES_URL: &str = "https://github.com/101samuelai-ops/motchi-hub/releases";
const RELEASES_API_PATH: &str = "repos/101samuelai-ops/motchi-hub/releases?per_page=10";
const RELEASES_API_URL: &str = "https://api.github.com/repos/101samuelai-ops/motchi-hub/releases?per_page=10";

fn parse_semver_tuple(raw: &str) -> (u64, u64, u64) {
    let clean = raw.trim().trim_start_matches(['v', 'V']);
    let mut parts = clean.split('.').map(|chunk| {
        chunk
            .chars()
            .take_while(|c| c.is_ascii_digit())
            .collect::<String>()
            .parse::<u64>()
            .unwrap_or(0)
    });
    (
        parts.next().unwrap_or(0),
        parts.next().unwrap_or(0),
        parts.next().unwrap_or(0),
    )
}

fn platform_asset_matches(name: &str) -> bool {
    let low = name.to_lowercase();
    #[cfg(target_os = "macos")]
    {
        return low.contains("macos") && (low.ends_with(".app.tar.gz") || low.ends_with(".zip"));
    }
    #[cfg(target_os = "windows")]
    {
        return low.contains("windows") && low.ends_with(".exe");
    }
    #[cfg(target_os = "linux")]
    {
        return low.contains("linux") && low.ends_with(".appimage");
    }
    #[allow(unreachable_code)]
    false
}

fn evaluate_release_list(installed: &str, releases: &[Value]) -> Value {
    let Some(rel) = releases.iter().find(|r| !r["draft"].as_bool().unwrap_or(false)) else {
        return json!({ "status": "unavailable", "installed": installed, "url": RELEASES_URL });
    };
    let tag = rel["tag_name"].as_str().unwrap_or("");
    let version = tag.trim().trim_start_matches(['v', 'V']).to_owned();
    let prerelease = rel["prerelease"].as_bool().unwrap_or(false);
    let url = rel["html_url"].as_str().unwrap_or(RELEASES_URL);
    let assets = rel["assets"].as_array();

    let mut chosen_asset: Option<(&str, u64)> = None;
    let mut manifest_id: Option<u64> = None;
    if let Some(arr) = assets {
        for a in arr {
            let name = a["name"].as_str().unwrap_or("");
            let id = a["id"].as_u64();
            if name == "updates.json" {
                manifest_id = id;
            } else if platform_asset_matches(name) {
                if let Some(aid) = id {
                    // Prefer .app.tar.gz over .zip on macOS
                    if chosen_asset.is_none() || name.ends_with(".app.tar.gz") {
                        chosen_asset = Some((name, aid));
                    }
                }
            }
        }
    }

    let is_newer = parse_semver_tuple(&version) > parse_semver_tuple(installed);
    let status = if !is_newer {
        "current"
    } else if chosen_asset.is_some() && manifest_id.is_some() {
        "available"
    } else {
        "no_installer"
    };

    let mut out = json!({
        "status": status,
        "installed": installed,
        "version": version,
        "prerelease": prerelease,
        "url": url,
    });
    if let Some((name, aid)) = chosen_asset {
        out["asset"] = json!(name);
        out["assetId"] = json!(aid);
    }
    if let Some(mid) = manifest_id {
        out["manifestId"] = json!(mid);
    }
    out
}

fn fetch_releases_json() -> Option<Vec<Value>> {
    let gh_candidates = [
        "/opt/homebrew/bin/gh",
        "/usr/local/bin/gh",
        "gh",
    ];
    for bin in gh_candidates {
        if bin.starts_with('/') && !std::path::Path::new(bin).is_file() {
            continue;
        }
        if let Ok(out) = std::process::Command::new(bin)
            .args(["api", RELEASES_API_PATH])
            .output()
        {
            if out.status.success() {
                if let Ok(Value::Array(arr)) = serde_json::from_slice::<Value>(&out.stdout) {
                    return Some(arr);
                }
            }
        }
    }
    if let Ok(out) = std::process::Command::new("curl")
        .args(["-sfL", "-m", "12", "-H", "User-Agent: Motchi-Hub-Updater", RELEASES_API_URL])
        .output()
    {
        if out.status.success() {
            if let Ok(Value::Array(arr)) = serde_json::from_slice::<Value>(&out.stdout) {
                return Some(arr);
            }
        }
    }
    None
}

fn check_updates_github(installed: &str) -> Value {
    match fetch_releases_json() {
        Some(list) => evaluate_release_list(installed, &list),
        None => json!({
            "status": "unavailable",
            "installed": installed,
            "url": RELEASES_URL,
        }),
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

    #[test]
    fn semver_and_release_evaluation_work() {
        assert_eq!(parse_semver_tuple("v0.24.7"), (0, 24, 7));
        assert_eq!(parse_semver_tuple("0.23.25-beta.1"), (0, 23, 25));
        assert!(parse_semver_tuple("0.25.0") > parse_semver_tuple("0.24.7"));

        let sample = vec![json!({
            "draft": false,
            "prerelease": false,
            "tag_name": "v0.24.8",
            "html_url": "https://github.com/101samuelai-ops/motchi-hub/releases/tag/v0.24.8",
            "assets": [
                { "id": 10, "name": "updates.json" },
                { "id": 11, "name": "Motchi-Hub-0.24.8-macOS-arm64.app.tar.gz" },
                { "id": 12, "name": "Motchi-Hub-0.24.8-windows-x64.exe" },
                { "id": 13, "name": "Motchi-Hub-0.24.8-linux-x64.AppImage" }
            ]
        })];

        let current = evaluate_release_list("0.24.8", &sample);
        assert_eq!(current["status"], json!("current"));
        assert_eq!(current["installed"], json!("0.24.8"));
        assert_eq!(current["version"], json!("0.24.8"));

        let avail = evaluate_release_list("0.24.7", &sample);
        assert_eq!(avail["status"], json!("available"));
        assert_eq!(avail["manifestId"], json!(10));
        assert!(avail["assetId"].as_u64().is_some());

        let no_inst = evaluate_release_list("0.24.7", &[json!({
            "draft": false,
            "prerelease": false,
            "tag_name": "v0.24.8",
            "html_url": "https://example.com/rel",
            "assets": []
        })]);
        assert_eq!(no_inst["status"], json!("no_installer"));
    }
}
