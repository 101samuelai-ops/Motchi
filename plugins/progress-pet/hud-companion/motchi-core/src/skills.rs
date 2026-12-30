//! Runtime skill delivery and GitHub SKILL.md search/download in pure Rust.
use crate::routing::which_executable;
use serde_json::{json, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

pub fn strip_frontmatter(body: &str) -> &str {
    if let Some(rest) = body.strip_prefix("---") {
        if let Some(idx) = rest.find("\n---") {
            let after = &rest[idx + 4..];
            return after.trim_start_matches(['\r', '\n']);
        }
    }
    body
}

pub fn resolve_skills(
    names: &[String],
    downloaded_dir: &Path,
    project_path: Option<&Path>,
    max_per_skill: usize,
    max_total: usize,
) -> Vec<(String, String)> {
    let mut search_roots: Vec<PathBuf> = vec![downloaded_dir.to_path_buf()];
    if let Some(proj) = project_path {
        search_roots.push(proj.join(".agents/skills"));
        search_roots.push(proj.join(".claude/skills"));
    }
    if let Some(home) = dirs::home_dir() {
        search_roots.push(home.join(".agents/skills"));
        search_roots.push(home.join(".gemini/config/skills"));
    }

    let mut out = Vec::new();
    let mut total_chars = 0usize;
    for name in names {
        let safe = name.trim();
        if safe.is_empty() || safe.contains("..") || safe.contains('/') {
            continue;
        }
        let mut found_body = None;
        for root in &search_roots {
            let direct = root.join(safe).join("SKILL.md");
            if direct.is_file() {
                if let Ok(raw) = fs::read_to_string(&direct) {
                    found_body = Some(raw);
                    break;
                }
            }
            let flat = root.join(format!("{safe}.md"));
            if flat.is_file() {
                if let Ok(raw) = fs::read_to_string(&flat) {
                    found_body = Some(raw);
                    break;
                }
            }
        }
        if let Some(raw) = found_body {
            let clean = strip_frontmatter(&raw).trim();
            let remaining = max_total.saturating_sub(total_chars);
            if remaining == 0 {
                break;
            }
            let cap = max_per_skill.min(remaining);
            let snippet: String = clean.chars().take(cap).collect();
            total_chars += snippet.chars().count();
            out.push((safe.to_owned(), snippet));
        }
    }
    out
}

pub fn format_skills_prompt(resolved: &[(String, String)]) -> String {
    if resolved.is_empty() {
        return String::new();
    }
    let mut blocks = Vec::new();
    for (name, body) in resolved {
        blocks.push(format!("<skill name=\"{name}\">\n{body}\n</skill>"));
    }
    blocks.join("\n\n")
}

pub fn list_downloaded(library: &Path) -> Value {
    let mut items = Vec::new();
    if let Ok(entries) = fs::read_dir(library) {
        for entry in entries.flatten() {
            let path = entry.path();
            if path.is_dir() && path.join("SKILL.md").is_file() {
                if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
                    items.push(json!({"name": name, "path": path.join("SKILL.md").to_string_lossy()}));
                }
            }
        }
    }
    json!({"items": items})
}

pub fn search_github_skills(query: &str) -> Result<Value, String> {
    let q = query.trim();
    if q.is_empty() {
        return Ok(json!({"items": []}));
    }
    let gh = which_executable("gh").ok_or("GitHub CLI (`gh`) is not installed on PATH.")?;
    let out = Command::new(gh)
        .args(["search", "code", &format!("{q} filename:SKILL.md"), "--limit", "15", "--json", "path,repository,url"])
        .output()
        .map_err(|e| format!("gh search failed: {e}"))?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).trim().to_owned());
    }
    let items: Value = serde_json::from_slice(&out.stdout).unwrap_or_else(|_| json!([]));
    Ok(json!({"items": items}))
}
