//! Strictly per-project 3D Neural Code Field indexer & git worktree resolver in pure Rust.
//! Never links or reads files/nodes/worktrees belonging to any other project.
use crate::store::MotchiStore;
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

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
    if depth > 5 || out.len() >= 96 {
        return;
    }
    let Ok(entries) = fs::read_dir(dir) else { return; };
    let mut sorted: Vec<_> = entries.flatten().collect();
    sorted.sort_by_key(|e| e.file_name());
    for entry in sorted {
        if out.len() >= 96 {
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

fn parse_git_worktrees(proj_path: &Path) -> Vec<Value> {
    let fallback = vec![json!({
        "path": proj_path.to_string_lossy(),
        "branch": "main",
        "head": "",
        "isMain": true,
    })];
    if !proj_path.is_dir() {
        return fallback;
    }
    let Ok(out) = Command::new("git")
        .arg("-C")
        .arg(proj_path)
        .args(["worktree", "list", "--porcelain"])
        .output()
    else {
        return fallback;
    };
    if !out.status.success() {
        return fallback;
    }
    let text = String::from_utf8_lossy(&out.stdout);
    let mut items = Vec::new();
    let mut cur_path: Option<String> = None;
    let mut cur_head = String::new();
    let mut cur_branch = String::new();
    let mut idx = 0usize;
    for line in text.lines().chain(std::iter::once("")) {
        if line.trim().is_empty() {
            if let Some(p) = cur_path.take() {
                let branch = if cur_branch.is_empty() { "detached".into() } else { cur_branch.clone() };
                items.push(json!({
                    "path": p,
                    "branch": branch,
                    "head": cur_head.chars().take(7).collect::<String>(),
                    "isMain": idx == 0,
                }));
                idx += 1;
            }
            cur_head.clear();
            cur_branch.clear();
        } else if let Some(rest) = line.strip_prefix("worktree ") {
            cur_path = Some(rest.trim().to_owned());
        } else if let Some(rest) = line.strip_prefix("HEAD ") {
            cur_head = rest.trim().to_owned();
        } else if let Some(rest) = line.strip_prefix("branch ") {
            cur_branch = rest.trim().strip_prefix("refs/heads/").unwrap_or(rest.trim()).to_owned();
        }
    }
    if items.is_empty() { fallback } else { items }
}

/// List git worktrees strictly scoped to `project_id`.
pub fn list_worktrees(store: &MotchiStore, project_id: Option<&str>) -> Result<Value, String> {
    let Some(pid) = project_id.map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(json!({ "projectId": null, "worktrees": [], "isolated": true }));
    };
    let proj = store.get_project(pid)?;
    let proj_path = Path::new(proj["path"].as_str().unwrap_or(""));
    let worktrees = parse_git_worktrees(proj_path);
    Ok(json!({
        "projectId": pid,
        "projectName": proj["name"].as_str().unwrap_or("Project"),
        "activePath": proj_path.to_string_lossy(),
        "worktrees": worktrees,
        "isolated": true,
    }))
}

fn extract_import_targets(content: &str) -> Vec<String> {
    let mut targets = Vec::new();
    for line in content.lines().take(60) {
        let trimmed = line.trim();
        if let Some(idx) = trimmed.find("from ") {
            let after = trimmed[idx + 5..].trim();
            if let Some(q) = after.chars().next().filter(|&c| c == '"' || c == '\'') {
                if let Some(end) = after[1..].find(q) {
                    let spec = &after[1..1 + end];
                    if spec.starts_with('.') {
                        if let Some(stem) = spec.rsplit('/').next() {
                            targets.push(stem.trim_end_matches(".ts").trim_end_matches(".tsx").trim_end_matches(".js").to_owned());
                        }
                    }
                }
            }
        } else if let Some(rest) = trimmed.strip_prefix("use crate::").or_else(|| trimmed.strip_prefix("mod ")) {
            let ident: String = rest.chars().take_while(|c| c.is_alphanumeric() || *c == '_').collect();
            if !ident.is_empty() {
                targets.push(ident);
            }
        }
    }
    targets
}

/// Build a strictly project-scoped 3D neural code field for `project_id` (and optional verified `worktree_path`).
/// Returns an empty graph if `project_id` is omitted or unregistered — never leaks
/// files, nodes, or edges from any other project.
pub fn snapshot_for_project(
    store: &MotchiStore,
    project_id: Option<&str>,
    worktree_path: Option<&str>,
) -> Result<Value, String> {
    let Some(pid) = project_id.map(str::trim).filter(|s| !s.is_empty()) else {
        return Ok(json!({
            "projectId": null,
            "projectName": null,
            "worktreePath": null,
            "nodes": [],
            "edges": [],
            "isolated": true
        }));
    };
    let proj = store.get_project(pid)?;
    let base_path = PathBuf::from(proj["path"].as_str().unwrap_or(""));
    let worktrees = parse_git_worktrees(&base_path);
    // Only allow worktree_path if it matches a verified worktree of this exact project.
    let active_root = worktree_path
        .map(str::trim)
        .filter(|wt| !wt.is_empty() && worktrees.iter().any(|w| w["path"].as_str() == Some(*wt)))
        .map(PathBuf::from)
        .unwrap_or(base_path);
    let proj_name = proj["name"].as_str().unwrap_or("Project");
    let mut files = Vec::new();
    if active_root.is_dir() {
        walk_project(&active_root, &active_root, 0, &mut files);
    }

    let mut nodes = Vec::new();
    let mut edges = Vec::new();
    let mut dir_hubs: BTreeMap<String, String> = BTreeMap::new();
    let mut stem_to_id: HashMap<String, String> = HashMap::new();
    let mut file_records: Vec<(String, String)> = Vec::new();

    for (idx, (rel, lang, size)) in files.iter().enumerate() {
        let node_id = format!("{pid}:f:{idx}");
        let label = rel.rsplit('/').next().unwrap_or(rel);
        let stem = label.split('.').next().unwrap_or(label).to_owned();
        stem_to_id.entry(stem).or_insert_with(|| node_id.clone());
        let dir_key = rel.rsplit_once('/').map(|(d, _)| d.to_owned()).unwrap_or_else(|| "root".into());
        let hub_id = dir_hubs.entry(dir_key.clone()).or_insert_with(|| {
            let hid = format!("{pid}:d:{}", dir_key);
            nodes.push(json!({
                "id": hid,
                "projectId": pid,
                "label": dir_key,
                "kind": "dir",
                "lang": "dir",
                "cluster": dir_key,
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
            "cluster": dir_key,
            "bytes": *size,
            "size": ((*size as f64).log2().clamp(4.0, 12.0)) as u64,
        }));
        edges.push(json!({
            "from": hub_id,
            "to": node_id,
            "projectId": pid,
            "kind": "contains"
        }));
        file_records.push((node_id, rel.clone()));
    }

    // Extract lightweight cross-file import/synaptic edges strictly within this project's files.
    for (node_id, rel) in &file_records {
        let full = active_root.join(rel);
        if let Ok(content) = fs::read_to_string(&full) {
            for target_stem in extract_import_targets(&content) {
                if let Some(target_id) = stem_to_id.get(&target_stem) {
                    if target_id != node_id {
                        edges.push(json!({
                            "from": node_id,
                            "to": target_id,
                            "projectId": pid,
                            "kind": "import"
                        }));
                    }
                }
            }
        }
    }

    Ok(json!({
        "projectId": pid,
        "projectName": proj_name,
        "worktreePath": active_root.to_string_lossy(),
        "nodes": nodes,
        "edges": edges,
        "isolated": true
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn code_graph_is_strictly_isolated_per_project() {
        let dir = PathBuf::from(format!("/tmp/motchi-cg-{}", uuid::Uuid::new_v4().simple()));
        let store = MotchiStore::open(dir.clone()).unwrap();
        let p1_dir = dir.join("alpha");
        let p2_dir = dir.join("beta");
        fs::create_dir_all(&p1_dir).unwrap();
        fs::create_dir_all(&p2_dir).unwrap();
        fs::write(p1_dir.join("alpha_only.rs"), "use crate::helper;\nfn alpha() {}").unwrap();
        fs::write(p1_dir.join("helper.rs"), "pub fn h() {}").unwrap();
        fs::write(p2_dir.join("beta_only.ts"), "export const beta = 1;").unwrap();

        let p1 = store.register_project(Some(p1_dir.to_str().unwrap()), Some("Alpha")).unwrap();
        let p2 = store.register_project(Some(p2_dir.to_str().unwrap()), Some("Beta")).unwrap();
        let pid1 = p1["id"].as_str().unwrap();
        let pid2 = p2["id"].as_str().unwrap();

        // Attempting to pass p2's path as worktree_path for p1 must be ignored (never leak p2).
        let g1 = snapshot_for_project(&store, Some(pid1), p2_dir.to_str()).unwrap();
        let g2 = snapshot_for_project(&store, Some(pid2), None).unwrap();
        let g_none = snapshot_for_project(&store, None, None).unwrap();

        let s1 = serde_json::to_string(&g1).unwrap();
        let s2 = serde_json::to_string(&g2).unwrap();
        assert!(s1.contains("alpha_only.rs") && !s1.contains("beta_only.ts"));
        assert!(s1.contains("\"kind\":\"import\""));
        assert!(s2.contains("beta_only.ts") && !s2.contains("alpha_only.rs"));
        assert!(g_none["nodes"].as_array().unwrap().is_empty());

        let wts = list_worktrees(&store, Some(pid1)).unwrap();
        assert_eq!(wts["worktrees"].as_array().unwrap().len(), 1);

        let _ = fs::remove_dir_all(dir);
    }
}
