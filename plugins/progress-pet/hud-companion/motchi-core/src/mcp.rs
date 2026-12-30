//! Native Rust stdio MCP server (`motchi-workbench --mcp`).
//! Zero Python, zero PyInstaller, instant startup.
use crate::group_room;
use crate::orchestra;
use crate::routing;
use crate::store::MotchiStore;
use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};

fn tool_definitions() -> Value {
    json!([
        {"name": "list_projects", "description": "List registered Motchi projects.", "inputSchema": {"type": "object", "properties": {}}},
        {"name": "open_mailbox", "description": "Open or renew a Paper Plane mailbox lease.", "inputSchema": {"type": "object", "properties": {"project": {"type": "string"}, "agent": {"type": "string"}, "conversation": {"type": "string"}, "run": {"type": "string"}}, "required": ["project", "agent"]}},
        {"name": "list_mailboxes", "description": "List active Paper Plane mailboxes.", "inputSchema": {"type": "object", "properties": {"project": {"type": "string"}}}},
        {"name": "send_paper_plane", "description": "Send a durable Paper Plane message.", "inputSchema": {"type": "object", "properties": {"project": {"type": "string"}, "operation": {"type": "string"}, "sender": {"type": "string"}, "recipient": {"type": "string"}, "body": {"type": "string"}, "reply_to": {"type": "string"}}, "required": ["project", "operation", "sender", "recipient", "body"]}},
        {"name": "group_room_snapshot", "description": "Fetch Group Chat room events, Decision Ledger, and BabelTele token-saving context bundle.", "inputSchema": {"type": "object", "properties": {"room_id": {"type": "string"}, "max_tokens": {"type": "integer"}}, "required": ["room_id"]}},
        {"name": "group_room_post", "description": "Append an event to a Group Chat room.", "inputSchema": {"type": "object", "properties": {"room_id": {"type": "string"}, "speaker": {"type": "string"}, "body": {"type": "string"}, "hop": {"type": "integer"}}, "required": ["room_id", "body"]}},
        {"name": "group_room_decide", "description": "Record or finalize a Decision Ledger entry.", "inputSchema": {"type": "object", "properties": {"room_id": {"type": "string"}, "title": {"type": "string"}, "body": {"type": "string"}, "status": {"type": "string"}}, "required": ["room_id", "title"]}},
        {"name": "orch_map_snapshot", "description": "Read MRT Agent Map snapshot for a project run.", "inputSchema": {"type": "object", "properties": {"project_id": {"type": "string"}, "run_id": {"type": "string"}, "room_id": {"type": "string"}}}}
    ])
}

pub fn handle_mcp_request(store: &MotchiStore, req: &Value) -> Option<Value> {
    let id = req.get("id").cloned();
    let method = req["method"].as_str().unwrap_or("");
    if method.starts_with("notifications/") {
        return None;
    }
    let result: Result<Value, String> = match method {
        "initialize" => Ok(json!({
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "motchi-core", "version": env!("CARGO_PKG_VERSION")},
        })),
        "ping" => Ok(json!({})),
        "tools/list" => Ok(json!({"tools": tool_definitions()})),
        "resources/list" => Ok(json!({"resources": []})),
        "tools/call" => {
            let name = req["params"]["name"].as_str().unwrap_or("");
            let args = req["params"].get("arguments").cloned().unwrap_or_else(|| json!({}));
            let tool_res = match name {
                "list_projects" => store.list_projects().map(|p| json!({"projects": p})),
                "open_mailbox" => routing::open_mailbox(
                    store,
                    args["project"].as_str().unwrap_or(""),
                    args["agent"].as_str().unwrap_or(""),
                    args["conversation"].as_str().unwrap_or("default"),
                    args["run"].as_str().unwrap_or("main"),
                    args["ttl"].as_f64().unwrap_or(900.0),
                ),
                "list_mailboxes" => routing::list_mailboxes(store, args["project"].as_str()).map(|m| json!({"mailboxes": m})),
                "send_paper_plane" => routing::send_paper_plane(
                    store,
                    args["project"].as_str().unwrap_or(""),
                    args["operation"].as_str().unwrap_or(""),
                    args["sender"].as_str().unwrap_or(""),
                    args["recipient"].as_str().unwrap_or(""),
                    args["body"].as_str().unwrap_or(""),
                    args["reply_to"].as_str(),
                    args["depth"].as_i64().unwrap_or(0),
                ),
                "group_room_snapshot" => group_room::snapshot(
                    store,
                    args["room_id"].as_str().unwrap_or(""),
                    args["max_tokens"].as_u64().unwrap_or(1600) as usize,
                ),
                "group_room_post" => group_room::post_event(store, &args),
                "group_room_decide" => group_room::record_decision(store, &args),
                "orch_map_snapshot" => orchestra::orch_map_snapshot(
                    store,
                    args["project_id"].as_str(),
                    args["run_id"].as_str(),
                    args["room_id"].as_str(),
                ),
                _ => Err(format!("Unknown MCP tool: {name}")),
            };
            match tool_res {
                Ok(v) => Ok(json!({"content": [{"type": "text", "text": serde_json::to_string(&v).unwrap_or_default()}]})),
                Err(e) => Ok(json!({"isError": true, "content": [{"type": "text", "text": e}]})),
            }
        }
        _ => Err(format!("Unsupported MCP method: {method}")),
    };
    let Some(req_id) = id else { return None; };
    Some(match result {
        Ok(res) => json!({"jsonrpc": "2.0", "id": req_id, "result": res}),
        Err(msg) => json!({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": msg}}),
    })
}

pub fn serve_stdio(store: &MotchiStore) -> Result<(), String> {
    let stdin = std::io::stdin();
    let stdout = std::io::stdout();
    let mut out = stdout.lock();
    for line in BufReader::new(stdin.lock()).lines() {
        let line = line.map_err(|e| e.to_string())?;
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        if let Ok(req) = serde_json::from_str::<Value>(trimmed) {
            if let Some(resp) = handle_mcp_request(store, &req) {
                let encoded = serde_json::to_string(&resp).map_err(|e| e.to_string())?;
                writeln!(out, "{encoded}").map_err(|e| e.to_string())?;
                out.flush().map_err(|e| e.to_string())?;
            }
        }
    }
    Ok(())
}
