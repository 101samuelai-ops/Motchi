//! Standalone native Rust `motchi-workbench` binary.
//! Replaces the frozen PyInstaller Python executable for external MCP clients (`--mcp`)
//! and CLI JSON-RPC callers.
use motchi_core::{default_store, dispatch, mcp};
use serde_json::{json, Value};
use std::io::{self, Read, Write};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let store = match default_store() {
        Ok(s) => s,
        Err(e) => {
            eprintln!("motchi-workbench store error: {e}");
            std::process::exit(1);
        }
    };

    if args.iter().any(|a| a == "--mcp") {
        if let Err(e) = mcp::serve_stdio(&store) {
            eprintln!("motchi-workbench MCP error: {e}");
            std::process::exit(1);
        }
        return;
    }

    let streaming = args.iter().any(|a| a == "--stream-enquiry");
    let mut input = String::new();
    if io::stdin().read_to_string(&mut input).is_err() {
        let _ = writeln!(io::stdout(), "{}", json!({"error": "Failed to read request"}));
        return;
    }
    let req: Value = match serde_json::from_str(input.trim()) {
        Ok(v) => v,
        Err(e) => {
            let _ = writeln!(io::stdout(), "{}", json!({"error": format!("Invalid JSON: {e}")}));
            return;
        }
    };
    let method = req["method"].as_str().unwrap_or("");
    let params = req.get("params").cloned().unwrap_or_else(|| json!({}));
    let stdout = io::stdout();
    let result = dispatch(&store, method, params, |event| {
        if streaming {
            let mut lock = stdout.lock();
            let _ = writeln!(lock, "{}", json!({"chatEvent": event}));
            let _ = lock.flush();
        }
    });
    let mut lock = stdout.lock();
    match result {
        Ok(val) => {
            let _ = writeln!(lock, "{}", json!({"result": val}));
        }
        Err(err) => {
            let _ = writeln!(lock, "{}", json!({"error": err}));
        }
    }
}
