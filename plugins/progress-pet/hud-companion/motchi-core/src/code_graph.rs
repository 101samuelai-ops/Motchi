//! Strictly per-project 3D Code Graph indexer in pure Rust.
//! Never links or reads files/nodes belonging to any other project.
use crate::store::MotchiStore;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::fs;
use std::path::Path;

const SKIP_DIRS: &[&str] = &[
    ".git",
    "node_modules",
    "target",
    "dist",
    "build",
    ".build",
    "__pycache__",
    ".pytest_cache",
    ".gradle",
    ".next",
    ".venv",
];

fn lang_for_ext(ext: &str) -> Option<&'static str> {
    match ext {
        "rs" => Some("rust"),
        "ts" | "tsx" => Some("typescript"),
        "js" | "jsx" | "mjs" | "cjs" => Some("javascript"),
        "css" => Some("css"),
        "py" => Some("python"),
        "swift" | "m" => Some("swift"),
        "java" | "kt" => Some("java"),
        "md" => Some("docs"),
        _ => None,
    }
}

fn walk_project(root: &Path, dir: &Path, depth: usize, out: &mut Vec<(String, String, u64)>) {
    if depth > 5 || out.len() >= 90 {
        return;
    }
    let Ok(entries) = fs::read_dir(dir) else { return; };
    let mut sorted: Vec<_> = entries.flatten().collect();
    sorted.sort_by_key(|e| e.file_name());
    for entry in sorted {
        if out.len() >= 90 {
            break;
        }
        let path = entry.path();
        let name = entry.file_name().to_string_lossy().to_string();
        if path.is_dir() {
            if !SKIP_DIRS.contains(&name.as_str()) && !name.starts_with('.') {
                walk_project(root, &path, depth + 1, out);
            }
        } else if let Some(ext) = path.extension().and_then(|e| e.to_str()) {
            if let Some(lang) = lang_for_ext(&ext.to_ascii_lowercase()) {
                if let Ok(rel) = path.strip_prefix(root) {
                    let size = entry.metadata().map(|m| m.len()).unwrap_or(0);
                    out.push((rel.to_string_lossy().replace('\\', "/"), lang.to_owned(), size));
                }
            }
        }
    }
}

/// Build a strictly project-scoped 3D neural code graph for `project_id`.
/// Returns an empty graph if `project_id` is omitted or unregistered — never leaks
/// files, nodes, or edges from any other project.
pub fn snapshot_for_project(store: &MotchiStore, project_id: Option<&str>) -> Result<Value, String> {
    let Some(pid) = project_id.map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(json!({
            "projectId": null,
            "projectName": null,
            "nodes": [],
            "edges": [],
            "isolated": true
        }));
    };
    let proj = store.get_project(pid)?;
    let proj_path = Path::new(proj["path"].as_str().unwrap_or(""));
    let proj_name = proj["name"].as_str().unwrap_or("Project");
    let mut files = Vec::new();
    if proj_path.is_dir() {
        walk_project(proj_path, proj_path, 0, &mut files);
    }

    let mut nodes = Vec::new();
    let mut edges = Vec::new();
    let mut dir_hubs: BTreeMap<String, String> = BTreeMap::new();

    for (idx, (rel, lang, size)) in files.iter().enumerate() {
        let node_id = format!("{pid}:f:{idx}");
        let label = rel.rsplit('/').next().unwrap_or(rel);
        let dir_key = rel.rsplit_once('/').map(|(d, _)| d.to_owned()).unwrap_or_else(|| "root".into());
        let hub_id = dir_hubs.entry(dir_key.clone()).or_insert_with(|| {
            let hid = format!("{pid}:d:{}", dir_key);
            nodes.push(json!({
                "id": hid,
                "projectId": pid,
                "label": dir_key,
                "kind": "dir",
                "lang": "dir",
                "size": 14,
            }));
            hid
        }).clone();

        nodes.push(json!({
            "id": node_id,
            "projectId": pid,
            "label": label,
            "path": rel,
            "kind": "file",
            "lang": lang,
            "size": ((*size as f64).log2().clamp(4.0, 12.0)) as u64,
        }));
        edges.push(json!({
            "from": hub_id,
            "to": node_id,
            "projectId": pid,
            "kind": "contains"
        }));
    }

    Ok(json!({
        "projectId": pid,
        "projectName": proj_name,
        "nodes": nodes,
        "edges": edges,
        "isolated": true
    }))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

    #[test]
    fn code_graph_is_strictly_isolated_per_project() {
        let dir = PathBuf::from(format!("/tmp/motchi-cg-{}", uuid::Uuid::new_v4().simple()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let p1_dir = dir.join("alpha");
        let p2_dir = dir.join("beta");
        fs::create_dir_all(&p1_dir).unwrap();
        fs::create_dir_all(&p2_dir).unwrap();
        fs::write(p1_dir.join("alpha_only.rs"), "fn alpha() {}").unwrap();
        fs::write(p2_dir.join("beta_only.ts"), "export const beta = 1;").unwrap();

        let p1 = store.register_project(Some(p1_dir.to_str().unwrap()), Some("Alpha")).unwrap();
        let p2 = store.register_project(Some(p2_dir.to_str().unwrap()), Some("Beta")).unwrap();
        let pid1 = p1["id"].as_str().unwrap();
        let pid2 = p2["id"].as_str().unwrap();

        let g1 = snapshot_for_project(&store, Some(pid1)).unwrap();
        let g2 = snapshot_for_project(&store, Some(pid2)).unwrap();
        let g_none = snapshot_for_project(&store, None).unwrap();

        let s1 = serde_json::to_string(&g1).unwrap();
        let s2 = serde_json::to_string(&g2).unwrap();
        assert!(s1.contains("alpha_only.rs") && !s1.contains("beta_only.ts"));
        assert!(s2.contains("beta_only.ts") && !s2.contains("alpha_only.rs"));
        assert!(g_none["nodes"].as_array().unwrap().is_empty());

        let _ = fs::remove_dir_all(dir);
    }
}
