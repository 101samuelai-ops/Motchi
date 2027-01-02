"""Prepare the pinned complete Agent HUD source with a narrow Motchi overlay.

Only writes a new build directory. Never changes agent settings or starts capture.
Upstream remains pinned; generated dependencies and binaries stay out of Git.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / 'upstream.lock.json').read_text(encoding="utf-8"))


def replace(path, old, new):
    source = path.read_text(encoding="utf-8")
    if source.count(old) != 1:
        raise ValueError(f'Upstream patch no longer applies exactly: {path.name}')
    path.write_text(source.replace(old, new), encoding="utf-8", newline="\n")


def apply_overlay_patch(destination, name):
    # A Windows checkout may convert the patch to CRLF. The upstream archive uses LF.
    patch = (HERE / 'upstream-overlay' / name).read_bytes().replace(b'\r\n', b'\n')
    subprocess.run(['git', 'apply', '--whitespace=nowarn', '-'], input=patch,
                   cwd=destination, check=True,
                   env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(destination.parent)))


def bundled_skill_library(app):
    """Build the desktop catalog from the skill documents shipped with Motchi."""
    root = HERE.parents[2]
    documents = (
        ('motchi-hub/SKILL.md', 'Runtime'),
        ('motchi-hub/skills/orchestra/SKILL.md', 'Runtime'),
        ('plugins/progress-pet/skills/motchi/SKILL.md', 'Runtime'),
        ('plugins/progress-pet/skills/completion-pet/SKILL.md', 'Runtime'),
        ('motchi-companion/SKILL.md', 'Packages'),
        ('plugins/progress-pet/skills/progress-pet/SKILL.md', 'Verification'),
    )
    catalog = []
    for path, category in documents:
        body = (root / path).read_text(encoding='utf-8')
        frontmatter = body.split('---', 2)[1]
        name = re.search(r'^name: (.+)$', frontmatter, re.M)[1]
        description = re.search(r'^description: (.+)$', frontmatter, re.M)[1]
        version = re.search(r'^  version: "([^"]+)"$', frontmatter, re.M)
        preview = re.split(r'(?<=[.!?])\s+', description, maxsplit=1)[0]
        catalog.append(dict(name=name, description=description, preview=preview, category=category,
                            version=version[1] if version else None, body=body))
    (app / 'bundled-skills.json').write_text(json.dumps(catalog, ensure_ascii=False), encoding='utf-8')


def settings_assets(destination):
    """Bundle the existing settings view, with scripts externalized for CSP."""
    scripts = HERE.parent / 'skills/completion-pet/scripts'
    target = destination / 'src/apps/desktop/public/motchi'
    target.mkdir(parents=True, exist_ok=True)
    html = (scripts / 'dialog.html').read_text(encoding="utf-8")
    inline = re.search(r'<script>([\s\S]*?)</script>', html)
    if not inline: raise ValueError('Settings script is missing')
    (target / 'settings-runtime.js').write_text(inline.group(1), encoding="utf-8")
    html = html[:inline.start()] + '<script src="settings-runtime.js"></script>' + html[inline.end():]
    html = html.replace('<head>', '<head><script src="settings-embed.js"></script>')
    html = html.replace('</head>', '<link rel="stylesheet" href="motchi-palette.css"><link rel="stylesheet" href="settings-embed.css"></head>')
    (target / 'settings.html').write_text(html, encoding="utf-8")
    shutil.copy2(HERE / 'motion/motchi-pet.js', target / 'motchi-pet.js')
    for name in ('characters.js', 'planning-ui.js', 'hud-surface.js', 'agent-hud-theme.css', 'agent-hud-settings.css', 'motchi-ui.css'):
        shutil.copy2(scripts / name, target / name)
    # HUD code is not loaded in this settings-only surface.
    (target / 'hud.js').write_text('/* Settings window: no conversation island. */\n', encoding="utf-8")
    for name in ('settings-embed.js', 'settings-embed.css', 'motchi-palette.css'):
        shutil.copy2(HERE / 'upstream-overlay' / name, target / name)


def codex_question_receipts(destination):
    """Adapt only ordinary-question acknowledgments; retain exact owner/turn checks."""
    client = destination / 'src/crates/platform/src/clients/codex'
    module = client / 'desktop.rs'
    source = module.read_text(encoding="utf-8")
    if 'mod question_receipt;' not in source:
        replace(module, 'mod reply;\n', 'mod reply;\nmod question_receipt;\n')
    shutil.copy2(HERE / 'upstream-overlay/codex_question_receipt.rs', client / 'desktop/question_receipt.rs')
    shutil.copy2(HERE / 'upstream-overlay/codex_question_delivery_tests.rs', client / 'desktop/question_delivery_tests.rs')
    tests = client / 'desktop/tests.rs'
    include = '\ninclude!("question_delivery_tests.rs");\n'
    if include not in tests.read_text(encoding="utf-8"):
        with tests.open('a', encoding="utf-8") as out: out.write(include)
    reply = client / 'desktop/reply.rs'
    old = 'if receipt["handledByClientId"] != item.owner || receipt["result"]["method"] != method {'
    new = 'if receipt["handledByClientId"] != item.owner || (method != pending::QUESTION_METHOD && receipt["result"]["method"] != method) {'
    if old in reply.read_text(encoding="utf-8"): replace(reply, old, new)
    elif new not in reply.read_text(encoding="utf-8"): raise ValueError('Unexpected Codex reply identity check')
    old = '''} else if receipt["result"]["result"]["result"]["turnId"]
            != item.turn_id.as_deref().unwrap_or("")
        {'''
    new = '} else if !super::question_receipt::confirms(&receipt, &item.owner, item.turn_id.as_deref()) {'
    if old in reply.read_text(encoding="utf-8"): replace(reply, old, new)
    elif new not in reply.read_text(encoding="utf-8"): raise ValueError('Unexpected Codex question turn check')



def idle_wake_delivery_guards(destination):
    """Preserve existing cascade models, treat unknown session state safely, and enforce requireIdle."""
    snapshot_rs = destination / 'src/crates/messaging/src/snapshot.rs'
    replace(snapshot_rs, '''pub(crate) fn state(session: &Value) -> &'static str {
    match session["state"].as_str() {
        Some("running") => "running",
        Some("waiting" | "waitingForApproval") => "waitingForApproval",
        _ => "idle",
    }
}''', '''pub(crate) fn state(session: &Value) -> &'static str {
    match session["state"].as_str() {
        Some("idle") => "idle",
        Some("running") => "running",
        Some("waiting" | "waitingForApproval") => "waitingForApproval",
        _ => "unknown",
    }
}''')

    send_rs = destination / 'src/crates/messaging/src/send.rs'
    replace(send_rs, '''        if !target["parentId"].is_null() {
            return Ok(refused(&words::child(zh)));
        }
        let sender = party(host.snapshot, &caller.client, &caller.session_id);''', '''        if !target["parentId"].is_null() {
            return Ok(refused(&words::child(zh)));
        }
        if arguments["requireIdle"].as_bool() == Some(true) {
            let has_approval = host.snapshot["approvals"]
                .as_array()
                .into_iter()
                .flatten()
                .any(|card| {
                    let kind = card["kind"].as_str().unwrap_or("");
                    (kind.is_empty()
                        || matches!(kind, "permission" | "approval" | "question" | "elicitation"))
                        && ["sessionId", "session_id", "cascadeId"].into_iter().any(|k| {
                            card[k]
                                .as_str()
                                .is_some_and(|sid| same_session(sid, to))
                        })
                });
            if has_approval {
                return Ok(refused(
                    "Target session is waiting on a native approval or user question.",
                ));
            }
            match state(target) {
                "idle" => {}
                "waitingForApproval" => {
                    return Ok(refused(
                        "Target session is waiting on a native approval or user question.",
                    ));
                }
                "running" => {
                    return Ok(refused(
                        "Target session is no longer idle; wake withheld without interrupting.",
                    ));
                }
                _ => {
                    return Ok(refused(
                        "Target session status is unknown; idle wake withheld.",
                    ));
                }
            }
        }
        let sender = party(host.snapshot, &caller.client, &caller.session_id);''')

    agy_reducer = destination / 'src/crates/agents/src/antigravity/reducer.rs'
    replace(agy_reducer, '''        if kind != "PLANNER_RESPONSE" {
            return;
        }''', '''        if kind != "PLANNER_RESPONSE" {
            return;
        }
        if let Some(model) = text(&v["model"]) {
            self.model = model.to_owned();
        }''')

    agy_mod = destination / 'src/crates/platform/src/delivery/antigravity/mod.rs'
    replace(agy_mod, '''fn message_body(cascade_id: &str, text: &str, strategy: &str, existing: bool) -> Value {
    message_body_with_config(
        cascade_id,
        text,
        strategy,
        resolve_cascade_config(existing.then_some(cascade_id)),
    )
}''', '''fn message_body(cascade_id: &str, text: &str, strategy: &str, _existing: bool) -> Value {
    message_body_with_config(cascade_id, text, strategy, resolve_cascade_config(None))
}''')

    agy_unix = destination / 'src/crates/platform/src/delivery/antigravity/unix.rs'
    replace(agy_unix, '''pub(super) fn send(cascade_id: &str, text: &str, strategy: &str) -> Result<()> {
    call(
        "SendUserCascadeMessage",
        message_body(cascade_id, text, strategy, true),
    )?;
    Ok(())
}''', '''fn send_with_bound_endpoint<L, S, T, R, W>(
    endpoints: &[usize],
    cascade_id: &str,
    text: &str,
    strategy: &str,
    mut list_summaries: L,
    mut get_status: S,
    mut get_trajectory: T,
    resolve_config: R,
    mut send_once: W,
) -> Result<()>
where
    L: FnMut(usize) -> std::result::Result<Value, String>,
    S: FnMut(usize) -> std::result::Result<Value, String>,
    T: FnMut(usize) -> std::result::Result<Value, String>,
    R: FnOnce(Option<&Value>, &Value) -> std::result::Result<Value, String>,
    W: FnMut(usize, &Value) -> std::result::Result<Value, String>,
{
    let mut matches = endpoints.iter().copied().filter_map(|idx| {
        let summaries = list_summaries(idx).ok()?;
        let summary = summaries["trajectorySummaries"].get(cascade_id)?.clone();
        Some((idx, summary))
    });
    let (owner_idx, summary) = matches.next().ok_or_else(|| {
        Failure::Unavailable(
            "Antigravity session is not open on any running local service".into(),
        )
    })?;
    if matches.next().is_some() {
        return Err(Failure::Unavailable(
            "Multiple running Antigravity services claim this exact session".into(),
        ));
    }
    if matches!(
        strategy,
        "MESSAGE_DELIVERY_STRATEGY_WHEN_IDLE" | "MESSAGE_DELIVERY_STRATEGY_UNSPECIFIED"
    ) && summary["status"].as_str() != Some("CASCADE_RUN_STATUS_IDLE")
    {
        return Err(Failure::Rejected(
            "Antigravity session live handler is not idle; wake withheld without sending.".into(),
        ));
    }
    let status = get_status(owner_idx).map_err(Failure::Unavailable)?;
    let trajectory = get_trajectory(owner_idx).ok();
    let config = resolve_config(trajectory.as_ref(), &status).map_err(Failure::Rejected)?;
    send_once(
        owner_idx,
        &message_body_with_config(cascade_id, text, strategy, Some(config)),
    )
    .map(|_| ())
    .map_err(|_| Failure::AcceptanceUncertain)
}

pub(super) fn send(cascade_id: &str, text: &str, strategy: &str) -> Result<()> {
    let endpoints =
        crate::clients::antigravity::service::endpoints(true).map_err(Failure::Unavailable)?;
    let indices: Vec<usize> = (0..endpoints.len()).collect();
    send_with_bound_endpoint(
        &indices,
        cascade_id,
        text,
        strategy,
        |idx| endpoints[idx].call("GetAllCascadeTrajectories", &json!({})),
        |idx| endpoints[idx].call("GetUserStatus", &json!({ "metadata": metadata() })),
        |idx| endpoints[idx].call("GetCascadeTrajectory", &json!({ "cascadeId": cascade_id })),
        |trajectory, status| {
            super::cascade_config::resolve_existing_cascade_config(cascade_id, trajectory, status)
        },
        |idx, body| endpoints[idx].call("SendUserCascadeMessage", body),
    )
}

#[cfg(test)]
mod motchi_unix_once_tests {
    use super::*;
    use std::cell::RefCell;

    #[test]
    fn binds_exact_open_endpoint_checks_idle_and_never_retries_uncertain_write() {
        let id = "11111111-1111-4111-8111-111111111111";
        let status_body = json!({
            "userStatus": {
                "cascadeModelConfigData": {
                    "clientModelConfigs": [
                        {
                            "label": "Gemini 4 Hydrogen (High)",
                            "modelOrAlias": { "model": "MODEL_PLACEHOLDER_M525" }
                        }
                    ]
                }
            }
        });
        let config = json!({
            "plannerConfig": {
                "requestedModel": { "model": "MODEL_PLACEHOLDER_M525" }
            }
        });

        let sends = RefCell::new(Vec::<(usize, Value)>::new());
        let ok = send_with_bound_endpoint(
            &[0, 1],
            id,
            "Read mailbox",
            "MESSAGE_DELIVERY_STRATEGY_WHEN_IDLE",
            |idx| {
                if idx == 1 {
                    Ok(json!({ "trajectorySummaries": { id: { "status": "CASCADE_RUN_STATUS_IDLE" } } }))
                } else {
                    Ok(json!({ "trajectorySummaries": {} }))
                }
            },
            |idx| {
                assert_eq!(idx, 1);
                Ok(status_body.clone())
            },
            |idx| {
                assert_eq!(idx, 1);
                Ok(json!({ "trajectory": { "steps": [] } }))
            },
            |_, status| {
                assert_eq!(status, &status_body);
                Ok(config.clone())
            },
            |idx, body| {
                sends.borrow_mut().push((idx, body.clone()));
                Ok(json!({}))
            },
        );
        assert!(ok.is_ok());
        assert_eq!(sends.borrow().len(), 1);
        assert_eq!(sends.borrow()[0].0, 1);
        assert_eq!(
            sends.borrow()[0].1["cascadeConfig"]["plannerConfig"]["requestedModel"],
            json!({ "model": "MODEL_PLACEHOLDER_M525" })
        );

        // Busy live handler state must refuse without writing.
        let sends_busy = RefCell::new(0usize);
        let busy = send_with_bound_endpoint(
            &[0],
            id,
            "Read mailbox",
            "MESSAGE_DELIVERY_STRATEGY_WHEN_IDLE",
            |_| Ok(json!({ "trajectorySummaries": { id: { "status": "CASCADE_RUN_STATUS_RUNNING" } } })),
            |_| Ok(status_body.clone()),
            |_| Ok(json!({})),
            |_, _| Ok(config.clone()),
            |_, _| {
                *sends_busy.borrow_mut() += 1;
                Ok(json!({}))
            },
        );
        assert!(matches!(busy, Err(Failure::Rejected(_))));
        assert_eq!(*sends_busy.borrow(), 0);

        // Multiple endpoints claiming the same session must refuse before reading or writing.
        let sends_dup = RefCell::new(0usize);
        let dup = send_with_bound_endpoint(
            &[0, 1],
            id,
            "Read mailbox",
            "MESSAGE_DELIVERY_STRATEGY_WHEN_IDLE",
            |_| Ok(json!({ "trajectorySummaries": { id: { "status": "CASCADE_RUN_STATUS_IDLE" } } })),
            |_| Ok(status_body.clone()),
            |_| Ok(json!({})),
            |_, _| Ok(config.clone()),
            |_, _| {
                *sends_dup.borrow_mut() += 1;
                Ok(json!({}))
            },
        );
        assert!(matches!(dup, Err(Failure::Unavailable(_))));
        assert_eq!(*sends_dup.borrow(), 0);

        // Post-write failure on bound endpoint must return AcceptanceUncertain and never failover/retry.
        let sends_err = RefCell::new(Vec::<usize>::new());
        let err = send_with_bound_endpoint(
            &[0, 1],
            id,
            "Read mailbox",
            "MESSAGE_DELIVERY_STRATEGY_WHEN_IDLE",
            |idx| {
                if idx == 1 {
                    Ok(json!({ "trajectorySummaries": { id: { "status": "CASCADE_RUN_STATUS_IDLE" } } }))
                } else {
                    Ok(json!({ "trajectorySummaries": {} }))
                }
            },
            |_| Ok(status_body.clone()),
            |_| Ok(json!({})),
            |_, _| Ok(config.clone()),
            |idx, _| {
                sends_err.borrow_mut().push(idx);
                Err("connection reset".into())
            },
        );
        assert!(matches!(err, Err(Failure::AcceptanceUncertain)));
        assert_eq!(&*sends_err.borrow(), &[1]);
    }
}''')

    agy_win = destination / 'src/crates/platform/src/delivery/antigravity/windows.rs'
    replace(agy_win, '''use super::cascade_config::{default_cascade_config_from_status, trajectory_cascade_config};
use super::*;''', '''use super::cascade_config::resolve_existing_cascade_config;
use super::*;''')
    replace(agy_win, '''    let config = session
        .trajectory()
        .ok()
        .as_ref()
        .and_then(trajectory_cascade_config)
        .or_else(|| {
            session
                .user_status()
                .ok()
                .as_ref()
                .and_then(default_cascade_config_from_status)
        });
    session
        .send(&message_body_with_config(
            cascade_id, text, strategy, config,
        ))''', '''    let trajectory = session.trajectory().ok();
    let status = session.user_status().map_err(windows_message_error)?;
    let config = resolve_existing_cascade_config(cascade_id, trajectory.as_ref(), &status)
        .map_err(Failure::Rejected)?;
    session
        .send(&message_body_with_config(
            cascade_id,
            text,
            strategy,
            Some(config),
        ))''')

    cascade_cfg = destination / 'src/crates/platform/src/delivery/antigravity/cascade_config.rs'
    with cascade_cfg.open('a', encoding='utf-8') as out:
        out.write('''
#[derive(Debug, Clone, PartialEq, Eq)]
enum TranscriptModelSignal {
    ModelId(String),
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum SessionModelSignal {
    ModelId(String),
    Planner(Value),
}

fn transcript_roots() -> Vec<PathBuf> {
    let mut roots = Vec::new();
    if let Some(gemini_cli_home) = std::env::var_os("GEMINI_CLI_HOME").filter(|v| !v.is_empty()) {
        roots.push(PathBuf::from(gemini_cli_home).join(".gemini"));
    }
    if let Some(home) = std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .filter(|v| !v.is_empty())
    {
        let base = PathBuf::from(home).join(".gemini");
        if !roots.contains(&base) {
            roots.push(base);
        }
    }
    roots
}

fn transcript_paths(cascade_id: &str) -> Vec<PathBuf> {
    let mut paths = Vec::new();
    for root in transcript_roots() {
        for app in ["antigravity", "antigravity-ide", "antigravity-cli"] {
            let path = root
                .join(app)
                .join("brain")
                .join(cascade_id)
                .join(".system_generated/logs/transcript.jsonl");
            if path.is_file() {
                paths.push(path);
            }
        }
    }
    paths
}

/// Only structured `PLANNER_RESPONSE.model` fields recorded by the model runner
/// count as authoritative transcript signals. Unstructured `USER_INPUT` prompt
/// text is never parsed for model/settings selection.
fn read_transcript_model_signal_from_path(path: &Path) -> Option<(u64, TranscriptModelSignal)> {
    use std::io::BufRead;
    let file = std::fs::File::open(path).ok()?;
    let reader = std::io::BufReader::new(file);
    let mut latest: Option<(u64, usize, TranscriptModelSignal)> = None;
    for (idx, line) in reader.lines().enumerate() {
        let Ok(line) = line else {
            continue;
        };
        if !line.contains("PLANNER_RESPONSE") {
            continue;
        }
        let Ok(value) = serde_json::from_str::<Value>(&line) else {
            continue;
        };
        if value["type"].as_str() != Some("PLANNER_RESPONSE") {
            continue;
        }
        if matches!(value["source"].as_str(), Some(source) if source != "MODEL") {
            continue;
        }
        let step = value["step_index"].as_u64().unwrap_or(idx as u64);
        let Some(model) = value["model"]
            .as_str()
            .map(str::trim)
            .filter(|model| !model.is_empty())
        else {
            continue;
        };
        let signal = TranscriptModelSignal::ModelId(model.to_owned());
        let replace_latest = latest
            .as_ref()
            .is_none_or(|(best_step, best_idx, _)| (step, idx) >= (*best_step, *best_idx));
        if replace_latest {
            latest = Some((step, idx, signal));
        }
    }
    latest.map(|(step, _, signal)| (step, signal))
}

fn latest_transcript_model_signal(cascade_id: &str) -> Option<(u64, TranscriptModelSignal)> {
    let mut best: Option<(u64, TranscriptModelSignal)> = None;
    for path in transcript_paths(cascade_id) {
        if let Some((step, signal)) = read_transcript_model_signal_from_path(&path) {
            if best
                .as_ref()
                .is_none_or(|(best_step, _)| step >= *best_step)
            {
                best = Some((step, signal));
            }
        }
    }
    best
}

fn trajectory_step_planner_config(body: &Value) -> Option<(u64, Value)> {
    let steps = body["trajectory"]["steps"].as_array()?;
    for (idx, step) in steps.iter().enumerate().rev() {
        let input = &step["userInput"];
        for key in ["userConfig", "lastUserConfig"] {
            let config = &input[key];
            if has_valid_planner_model(&config["plannerConfig"]) {
                let step_no = step["stepIndex"]
                    .as_u64()
                    .or_else(|| step["step_index"].as_u64())
                    .unwrap_or(idx as u64);
                return Some((step_no, config["plannerConfig"].clone()));
            }
        }
    }
    None
}

fn canonical_tokens(raw: &str) -> Vec<String> {
    raw.split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|part| !part.is_empty())
        .map(str::to_ascii_lowercase)
        .collect()
}

fn same_canonical(a: &str, b: &str) -> bool {
    let ta = canonical_tokens(a);
    let tb = canonical_tokens(b);
    !ta.is_empty() && ta == tb
}

fn same_model_or_alias(a: &Value, b: &Value) -> bool {
    let ma = a["model"].as_str().map(str::trim).filter(|v| !v.is_empty());
    let mb = b["model"].as_str().map(str::trim).filter(|v| !v.is_empty());
    let aa = a["alias"].as_str().map(str::trim).filter(|v| !v.is_empty());
    let ab = b["alias"].as_str().map(str::trim).filter(|v| !v.is_empty());
    (ma.is_some() && ma == mb) || (aa.is_some() && aa == ab)
}

fn match_client_model_item(item: &Value, signal: &SessionModelSignal) -> bool {
    match signal {
        SessionModelSignal::ModelId(model_id) => {
            let target = model_id.trim();
            item["modelOrAlias"]["model"]
                .as_str()
                .is_some_and(|m| m.trim().eq_ignore_ascii_case(target))
                || item["modelOrAlias"]["alias"]
                    .as_str()
                    .is_some_and(|a| a.trim().eq_ignore_ascii_case(target))
                || item["model"]
                    .as_str()
                    .is_some_and(|m| m.trim().eq_ignore_ascii_case(target))
                || item["label"]
                    .as_str()
                    .is_some_and(|item_label| same_canonical(item_label, target))
        }
        SessionModelSignal::Planner(planner) => {
            if valid_model_or_alias(&planner["requestedModel"]) {
                return same_model_or_alias(&item["modelOrAlias"], &planner["requestedModel"]);
            }
            if let Some(plan_model) = planner["planModel"]
                .as_str()
                .map(str::trim)
                .filter(|v| valid_enum_value(v))
            {
                return item["modelOrAlias"]["model"]
                    .as_str()
                    .is_some_and(|m| m.trim().eq_ignore_ascii_case(plan_model))
                    || item["modelOrAlias"]["alias"]
                        .as_str()
                        .is_some_and(|a| a.trim().eq_ignore_ascii_case(plan_model))
                    || item["label"]
                        .as_str()
                        .is_some_and(|item_label| same_canonical(item_label, plan_model));
            }
            false
        }
    }
}

fn match_active_requested_model(
    status: &Value,
    signal: &SessionModelSignal,
) -> std::result::Result<Value, String> {
    let data = if status["userStatus"]["cascadeModelConfigData"].is_object() {
        &status["userStatus"]["cascadeModelConfigData"]
    } else {
        &status["cascadeModelConfigData"]
    };
    let configs = data["clientModelConfigs"]
        .as_array()
        .ok_or_else(|| "Antigravity GetUserStatus omitted clientModelConfigs".to_owned())?;
    let mut matched_active: Option<Value> = None;
    let mut saw_disabled = false;
    for item in configs {
        if !match_client_model_item(item, signal) {
            continue;
        }
        if item["disabled"].as_bool() == Some(true) {
            saw_disabled = true;
            continue;
        }
        if !valid_model_or_alias(&item["modelOrAlias"]) {
            continue;
        }
        match &matched_active {
            None => matched_active = Some(item["modelOrAlias"].clone()),
            Some(existing) if same_model_or_alias(existing, &item["modelOrAlias"]) => {}
            Some(_) => {
                return Err(
                    "Antigravity session model matched multiple active clientModelConfigs entries"
                        .to_owned(),
                );
            }
        }
    }
    if let Some(model_or_alias) = matched_active {
        return Ok(json!({
            "plannerConfig": {
                "requestedModel": model_or_alias,
            }
        }));
    }
    if saw_disabled {
        return Err(
            "Antigravity session model is disabled in active clientModelConfigs; wake withheld"
                .to_owned(),
        );
    }
    Err(
        "Antigravity session model and effort could not be matched to an active clientModelConfigs entry; wake withheld"
            .to_owned(),
    )
}

fn resolve_existing_cascade_config_from_sources(
    trajectory: Option<&Value>,
    transcript: Option<(u64, TranscriptModelSignal)>,
    status: &Value,
) -> std::result::Result<Value, String> {
    let trajectory_sig = trajectory.and_then(trajectory_step_planner_config);
    let chosen = match (transcript, trajectory_sig) {
        (Some((tr_step, TranscriptModelSignal::ModelId(id))), Some((tx_step, tx_planner))) => {
            if tr_step >= tx_step {
                SessionModelSignal::ModelId(id)
            } else {
                SessionModelSignal::Planner(tx_planner)
            }
        }
        (Some((_, TranscriptModelSignal::ModelId(id))), None) => SessionModelSignal::ModelId(id),
        (None, Some((_, tx_planner))) => SessionModelSignal::Planner(tx_planner),
        (None, None) => {
            return Err(
                "Target Antigravity session model could not be confirmed from transcript or trajectory; wake withheld"
                    .to_owned(),
            );
        }
    };
    match_active_requested_model(status, &chosen)
}

pub(super) fn resolve_existing_cascade_config(
    cascade_id: &str,
    trajectory: Option<&Value>,
    status: &Value,
) -> std::result::Result<Value, String> {
    if !super::valid_uuid(cascade_id) {
        return Err("Antigravity session identity is invalid".to_owned());
    }
    let transcript = latest_transcript_model_signal(cascade_id);
    resolve_existing_cascade_config_from_sources(trajectory, transcript, status)
}

#[cfg(test)]
mod motchi_preserve_model_tests {
    use super::*;

    fn status_with_efforts() -> Value {
        json!({
            "userStatus": {
                "cascadeModelConfigData": {
                    "defaultOverrideModelConfig": {
                        "modelOrAlias": { "model": "MODEL_PLACEHOLDER_M532" }
                    },
                    "clientModelConfigs": [
                        {
                            "label": "Gemini 4 Neon (High)",
                            "modelOrAlias": { "model": "MODEL_PLACEHOLDER_M532" }
                        },
                        {
                            "label": "Gemini 4 Hydrogen (Medium)",
                            "modelOrAlias": { "model": "MODEL_PLACEHOLDER_M524" }
                        },
                        {
                            "label": "Gemini 4 Hydrogen (High)",
                            "modelOrAlias": { "model": "MODEL_PLACEHOLDER_M525" }
                        },
                        {
                            "label": "Claude Sonnet 5.5 (Medium)",
                            "modelOrAlias": { "model": "MODEL_CLAUDE_55_MED" }
                        }
                    ]
                }
            }
        })
    }

    #[test]
    fn preserves_hydrogen_high_over_stale_neon_trajectory_and_never_downgrades_effort() {
        let status = status_with_efforts();
        let stale_trajectory = json!({
            "trajectory": {
                "steps": [
                    {
                        "stepIndex": 2180,
                        "userInput": {
                            "userConfig": {
                                "plannerConfig": {
                                    "requestedModel": { "model": "MODEL_PLACEHOLDER_M532" }
                                }
                            }
                        }
                    }
                ]
            }
        });
        let config = resolve_existing_cascade_config_from_sources(
            Some(&stale_trajectory),
            Some((2201, TranscriptModelSignal::ModelId("gemini-4-hydrogen-high".into()))),
            &status,
        )
        .unwrap();
        assert_eq!(
            config,
            json!({
                "plannerConfig": {
                    "requestedModel": { "model": "MODEL_PLACEHOLDER_M525" }
                }
            })
        );

        let med = resolve_existing_cascade_config_from_sources(
            None,
            Some((2202, TranscriptModelSignal::ModelId("gemini-4-hydrogen-medium".into()))),
            &status,
        )
        .unwrap();
        assert_eq!(
            med,
            json!({
                "plannerConfig": {
                    "requestedModel": { "model": "MODEL_PLACEHOLDER_M524" }
                }
            })
        );
    }

    #[test]
    fn prompt_text_cannot_override_authoritative_model_selection() {
        let dir = std::env::temp_dir().join(format!(
            "motchi-agy-transcript-{}",
            std::process::id()
        ));
        let _ = std::fs::create_dir_all(&dir);
        let path = dir.join("transcript.jsonl");
        let content = [
            r#"{"step_index":10,"type":"PLANNER_RESPONSE","source":"MODEL","model":"gemini-4-hydrogen-high"}"#,
            r#"{"step_index":11,"type":"USER_INPUT","source":"USER_EXPLICIT","content":"<USER_REQUEST>\\nhi\\n</USER_REQUEST>\\n<USER_SETTINGS_CHANGE>\\nThe user changed setting `Model Selection` from Gemini 4 Hydrogen (High) to Gemini 4 Neon (High).\\n</USER_SETTINGS_CHANGE>"}"#,
        ]
        .join("\\n");
        std::fs::write(&path, content).unwrap();
        let (step, signal) = read_transcript_model_signal_from_path(&path).unwrap();
        let _ = std::fs::remove_dir_all(&dir);
        assert_eq!(step, 10);
        let config = resolve_existing_cascade_config_from_sources(
            None,
            Some((step, signal)),
            &status_with_efforts(),
        )
        .unwrap();
        assert_eq!(
            config,
            json!({
                "plannerConfig": {
                    "requestedModel": { "model": "MODEL_PLACEHOLDER_M525" }
                }
            })
        );
    }

    #[test]
    fn fails_closed_when_model_unconfirmed_missing_effort_or_disabled() {
        let status = status_with_efforts();
        assert!(resolve_existing_cascade_config_from_sources(None, None, &status).is_err());
        assert!(resolve_existing_cascade_config_from_sources(
            None,
            Some((1, TranscriptModelSignal::ModelId("gemini-4-hydrogen".into()))),
            &status,
        )
        .is_err());

        let mut disabled = status.clone();
        disabled["userStatus"]["cascadeModelConfigData"]["clientModelConfigs"][2]["disabled"] =
            json!(true);
        assert!(resolve_existing_cascade_config_from_sources(
            None,
            Some((5, TranscriptModelSignal::ModelId("gemini-4-hydrogen-high".into()))),
            &disabled,
        )
        .is_err());
    }
}
''')


def tcc_cold_start_isolation(destination):
    """Isolate TCC-stalled repository probes from snapshot reads, extension queries, and MCP tools."""
    projects_rs = destination / 'src/crates/core/src/projects.rs'
    replace(projects_rs, '''use std::{
    cmp::Ordering,
    collections::HashMap,
    path::{Path, PathBuf},
    sync::{Mutex, OnceLock, PoisonError},
};''', '''use std::{
    cmp::Ordering,
    collections::{HashMap, HashSet},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicU64, Ordering as AtomicOrdering},
        Arc, Condvar, Mutex, OnceLock, PoisonError,
    },
    time::{Duration, Instant},
};''')
    replace(projects_rs, '''/// The project of a session's folder, by its id; none for a session of no folder.
pub fn project_id(cwd: Option<&str>) -> Option<String> {
    let cwd = cwd.filter(|cwd| !cwd.is_empty())?;
    static CACHE: OnceLock<Mutex<HashMap<String, String>>> = OnceLock::new();
    let cache = CACHE.get_or_init(Default::default);
    if let Some(id) = cache
        .lock()
        .unwrap_or_else(PoisonError::into_inner)
        .get(cwd)
        .cloned()
    {
        return Some(id);
    }
    let id = abbreviate(&repository(&expand(cwd)));
    cache
        .lock()
        .unwrap_or_else(PoisonError::into_inner)
        .insert(cwd.to_owned(), id.clone());
    Some(id)
}''', '''const PROJECT_PROBE_TIMEOUT: Duration = Duration::from_millis(150);
const MAX_STALLED_PROJECT_PROBES: usize = 16;

static CACHE: OnceLock<Mutex<HashMap<String, String>>> = OnceLock::new();
static IN_FLIGHT: OnceLock<Mutex<HashSet<String>>> = OnceLock::new();
static PROJECTS_REVISION: AtomicU64 = AtomicU64::new(0);
static WAKE: OnceLock<Mutex<Option<Arc<dyn Fn() + Send + Sync>>>> = OnceLock::new();

/// Register a callback fired when a delayed repository probe resolves after timing out.
pub fn set_wake(wake: Option<Arc<dyn Fn() + Send + Sync>>) {
    let slot = WAKE.get_or_init(Default::default);
    *slot.lock().unwrap_or_else(PoisonError::into_inner) = wake;
}

/// Monotonically incremented whenever a stalled background repository probe resolves.
pub fn revision() -> u64 {
    PROJECTS_REVISION.load(AtomicOrdering::Acquire)
}

fn cache() -> &'static Mutex<HashMap<String, String>> {
    CACHE.get_or_init(Default::default)
}

fn in_flight() -> &'static Mutex<HashSet<String>> {
    IN_FLIGHT.get_or_init(Default::default)
}

fn resolve_project_id_bounded<F>(cwd: &str, timeout: Duration, probe: F) -> String
where
    F: FnOnce(&Path) -> PathBuf + Send + 'static,
{
    if let Some(id) = cache()
        .lock()
        .unwrap_or_else(PoisonError::into_inner)
        .get(cwd)
        .cloned()
    {
        return id;
    }
    let expanded = expand(cwd);
    let fallback = abbreviate(&expanded);
    {
        let mut active = in_flight().lock().unwrap_or_else(PoisonError::into_inner);
        if active.contains(cwd) || active.len() >= MAX_STALLED_PROJECT_PROBES {
            return fallback;
        }
        active.insert(cwd.to_owned());
    }
    let key = cwd.to_owned();
    let probe_path = expanded.clone();
    let pair = Arc::new((Mutex::new((false, None::<String>)), Condvar::new()));
    let worker_pair = Arc::clone(&pair);
    let spawned = std::thread::Builder::new()
        .name("agenthud-project-probe".into())
        .spawn(move || {
            let resolved = abbreviate(&probe(&probe_path));
            cache()
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .insert(key.clone(), resolved.clone());
            in_flight()
                .lock()
                .unwrap_or_else(PoisonError::into_inner)
                .remove(&key);
            let gave_up = {
                let mut state = worker_pair.0.lock().unwrap_or_else(PoisonError::into_inner);
                state.1 = Some(resolved);
                worker_pair.1.notify_one();
                state.0
            };
            if gave_up {
                PROJECTS_REVISION.fetch_add(1, AtomicOrdering::Release);
                let cb = WAKE
                    .get_or_init(Default::default)
                    .lock()
                    .unwrap_or_else(PoisonError::into_inner)
                    .clone();
                if let Some(wake) = cb {
                    wake();
                }
            }
        });
    if spawned.is_err() {
        in_flight()
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .remove(cwd);
        return fallback;
    }
    let deadline = Instant::now() + timeout;
    let mut state = pair.0.lock().unwrap_or_else(PoisonError::into_inner);
    loop {
        if let Some(resolved) = state.1.take() {
            return resolved;
        }
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            state.0 = true;
            return fallback;
        }
        let (next, wait_res) = pair
            .1
            .wait_timeout(state, remaining)
            .unwrap_or_else(PoisonError::into_inner);
        state = next;
        if let Some(resolved) = state.1.take() {
            return resolved;
        }
        if wait_res.timed_out() {
            state.0 = true;
            return fallback;
        }
    }
}

/// The project of a session's folder, by its id; none for a session of no folder.
pub fn project_id(cwd: Option<&str>) -> Option<String> {
    let cwd = cwd.filter(|cwd| !cwd.is_empty())?;
    Some(resolve_project_id_bounded(cwd, PROJECT_PROBE_TIMEOUT, |path| repository(path)))
}''')
    with projects_rs.open('a', encoding='utf-8') as out:
        out.write('''
#[cfg(test)]
mod motchi_tcc_isolation_tests {
    use super::*;
    use std::sync::{atomic::AtomicUsize, mpsc};

    #[test]
    fn stalled_repository_probe_returns_promptly_and_converges_after_unblock() {
        let root = tempfile::tempdir().unwrap();
        let repo = root.path().join("tcc-docs-repo");
        let nested = repo.join("sub/folder");
        std::fs::create_dir_all(&nested).unwrap();
        let key = nested.to_string_lossy().into_owned();
        let fallback = abbreviate(&nested);
        let canonical = abbreviate(&repo);

        let rev_before = revision();
        let woke = Arc::new(AtomicUsize::new(0));
        let woke_cb = Arc::clone(&woke);
        set_wake(Some(Arc::new(move || {
            woke_cb.fetch_add(1, AtomicOrdering::SeqCst);
        })));

        let (release_tx, release_rx) = mpsc::channel::<()>();
        let started = Instant::now();
        let first = resolve_project_id_bounded(&key, Duration::from_millis(30), {
            let repo_out = repo.clone();
            move |_| {
                let _ = release_rx.recv();
                repo_out
            }
        });
        assert!(started.elapsed() < Duration::from_millis(250));
        assert_eq!(first, fallback);

        let calls = Arc::new(AtomicUsize::new(0));
        let dup = resolve_project_id_bounded(&key, Duration::from_millis(30), {
            let calls = Arc::clone(&calls);
            move |p| {
                calls.fetch_add(1, AtomicOrdering::SeqCst);
                p.to_path_buf()
            }
        });
        assert_eq!(dup, fallback);
        assert_eq!(calls.load(AtomicOrdering::SeqCst), 0);

        release_tx.send(()).unwrap();
        let wait_start = Instant::now();
        while revision() == rev_before && wait_start.elapsed() < Duration::from_secs(2) {
            std::thread::sleep(Duration::from_millis(10));
        }
        assert!(revision() > rev_before);
        assert!(woke.load(AtomicOrdering::SeqCst) >= 1);
        set_wake(None);

        let resolved = resolve_project_id_bounded(&key, Duration::from_millis(30), |p| {
            p.to_path_buf()
        });
        assert_eq!(resolved, canonical);
    }
}
''')

    core_lib = destination / 'src/crates/core/src/lib.rs'
    replace(core_lib, '    sessions_checked: Option<((u64, u64, u64, u64), i64)>,',
            '    sessions_checked: Option<((u64, u64, u64, u64, u64), i64)>,')

    sessions_rs = destination / 'src/crates/core/src/sessions.rs'
    replace(sessions_rs, '''        let inputs = (
            self.statistics.revision,
            self.requests.revision(),
            self.hook_events.clock_fingerprint(now),
            self.claude_desktop.processes.revision(),
        );''', '''        let inputs = (
            self.statistics.revision,
            self.requests.revision(),
            self.hook_events.clock_fingerprint(now),
            self.claude_desktop.processes.revision(),
            crate::projects::revision(),
        );''')
    replace(sessions_rs, '''        self.requests.revision().hash(&mut hash);
        self.hook_events.clock_fingerprint(now).hash(&mut hash);''', '''        self.requests.revision().hash(&mut hash);
        crate::projects::revision().hash(&mut hash);
        self.hook_events.clock_fingerprint(now).hash(&mut hash);''')

    session_rows_rs = destination / 'src/crates/core/src/snapshot/session_rows.rs'
    replace(session_rows_rs, '''            (
                self.sessions_revision,
                self.statistics.revision,
                self.projection_sources,
                self.hook_events.revision(),
                self.requests.revision(),
                &currency,
            )''', '''            (
                self.sessions_revision,
                self.statistics.revision,
                self.projection_sources,
                crate::projects::revision(),
                self.hook_events.revision(),
                self.requests.revision(),
                &currency,
            )''')

    backend_rs = destination / 'src/crates/host/src/backend.rs'
    replace(backend_rs, 'use std::sync::{Arc, PoisonError};',
            'use std::sync::{Arc, Mutex, PoisonError};')
    replace(backend_rs, '''pub(crate) struct Backend {
    pub(crate) runtime: Runtime,
    pub(crate) snapshot: Option<Arc<Value>>,''', '''#[derive(Default)]
pub(crate) struct PublishedState {
    pub(crate) snapshot: Option<Arc<Value>>,
    pub(crate) error: Option<String>,
}

pub(crate) type PublishedSnapshot = Arc<Mutex<PublishedState>>;

pub(crate) struct Backend {
    pub(crate) runtime: Runtime,
    pub(crate) snapshot: Option<Arc<Value>>,
    pub(crate) published: PublishedSnapshot,''')
    replace(backend_rs, '''        self.snapshot = Some(Arc::new(value));
        if changed || recovered {''', '''        self.snapshot = Some(Arc::new(value));
        self.sync_published();
        if changed || recovered {''')
    replace(backend_rs, '''    pub(crate) fn keep_snapshot(&mut self, app: &tauri::AppHandle) {
        if self.error.take().is_some() {
            self.publish_snapshot(app);''', '''    pub(crate) fn keep_snapshot(&mut self, app: &tauri::AppHandle) {
        if self.error.take().is_some() {
            self.sync_published();
            self.publish_snapshot(app);''')
    replace(backend_rs, '''    pub(crate) fn publish_snapshot(&self, app: &tauri::AppHandle) {
        if let Some(snapshot) = &self.snapshot {''', '''    pub(crate) fn sync_published(&self) {
        let mut published = self.published.lock().unwrap_or_else(PoisonError::into_inner);
        published.snapshot = self.snapshot.clone();
        published.error = self.error.clone();
    }

    pub(crate) fn publish_snapshot(&self, app: &tauri::AppHandle) {
        self.sync_published();
        if let Some(snapshot) = &self.snapshot {''')
    replace(backend_rs, '''                if matches!(method, "snapshot" | "request_snapshot" | "refresh")
                    && self.error.as_ref() != Some(&error)
                {
                    self.error = Some(error.clone());
                    activity::publish(app, "hud:snapshot-error", &Value::String(error.clone()));
                }''', '''                if matches!(method, "snapshot" | "request_snapshot" | "refresh")
                    && self.error.as_ref() != Some(&error)
                {
                    self.error = Some(error.clone());
                    self.sync_published();
                    activity::publish(app, "hud:snapshot-error", &Value::String(error.clone()));
                }''')
    replace(backend_rs, '''#[tauri::command]
pub(crate) async fn cached_snapshot(
    service: tauri::State<'_, Service>,
) -> Result<CachedSnapshot, String> {
    let backend = Arc::clone(&service.backend);
    tauri::async_runtime::spawn_blocking(move || {
        let backend = backend.lock().unwrap_or_else(PoisonError::into_inner);
        CachedSnapshot {
            snapshot: backend.snapshot.clone(),
            error: backend.error.clone(),
        }
    })
    .await
    .map_err(|error| format!("Snapshot reader failed: {error}"))
}''', '''pub(crate) fn read_published(published: &PublishedSnapshot) -> CachedSnapshot {
    let published = published.lock().unwrap_or_else(PoisonError::into_inner);
    CachedSnapshot {
        snapshot: published.snapshot.clone(),
        error: published.error.clone(),
    }
}

#[tauri::command]
pub(crate) async fn cached_snapshot(
    service: tauri::State<'_, Service>,
) -> Result<CachedSnapshot, String> {
    let published = Arc::clone(&service.published);
    tauri::async_runtime::spawn_blocking(move || read_published(&published))
        .await
        .map_err(|error| format!("Snapshot reader failed: {error}"))
}

#[cfg(test)]
mod motchi_published_snapshot_tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn published_snapshot_stays_readable_while_collector_mutex_is_stalled() {
        let stalled_backend = Arc::new(Mutex::new(()));
        let published: PublishedSnapshot = Arc::new(Mutex::new(PublishedState {
            snapshot: Some(Arc::new(json!({ "schemaVersion": 1, "sessions": [] }))),
            error: None,
        }));
        let _collector_guard = stalled_backend.lock().unwrap();
        let cached = read_published(&published);
        assert!(cached.error.is_none());
        assert_eq!(cached.snapshot.unwrap()["schemaVersion"], json!(1));
    }
}''')

    messages_rs = destination / 'src/crates/host/src/messages.rs'
    replace(messages_rs, '''pub(crate) struct AgentMessages {
    messaging: Mutex<Messaging>,
    conversations: Option<Arc<dyn Turns>>,
    own: Option<Arc<Own>>,
    backend: Weak<Mutex<Backend>>,
    looks: Mutex<Option<(mpsc::Sender<()>, JoinHandle<()>)>>,
}''', '''pub(crate) struct AgentMessages {
    messaging: Mutex<Messaging>,
    conversations: Option<Arc<dyn Turns>>,
    own: Option<Arc<Own>>,
    backend: Weak<Mutex<Backend>>,
    published: crate::backend::PublishedSnapshot,
    looks: Mutex<Option<(mpsc::Sender<()>, JoinHandle<()>)>>,
}''')
    replace(messages_rs, '''    pub(crate) fn start(
        app: &tauri::AppHandle,
        backend: Weak<Mutex<Backend>>,
        product: Option<Delivery>,
        data: PathBuf,
    ) -> Result<Arc<Self>, String> {''', '''    pub(crate) fn start(
        app: &tauri::AppHandle,
        backend: Weak<Mutex<Backend>>,
        published: crate::backend::PublishedSnapshot,
        product: Option<Delivery>,
        data: PathBuf,
    ) -> Result<Arc<Self>, String> {''')
    replace(messages_rs, '''        let owner = Arc::new(Self {
            messaging: Mutex::new(messaging),
            conversations: delivery.conversations,
            own,
            backend,
            looks: Mutex::new(None),
        });''', '''        let owner = Arc::new(Self {
            messaging: Mutex::new(messaging),
            conversations: delivery.conversations,
            own,
            backend,
            published,
            looks: Mutex::new(None),
        });''')
    replace(messages_rs, '''    fn snapshot(&self) -> Result<Arc<Value>, String> {
        let backend = self
            .backend
            .upgrade()
            .ok_or("The application is stopping")?;
        let backend = backend.lock().unwrap_or_else(PoisonError::into_inner);
        backend
            .snapshot
            .clone()
            .ok_or_else(|| "Application data is loading".into())
    }''', '''    fn snapshot(&self) -> Result<Arc<Value>, String> {
        let _backend = self
            .backend
            .upgrade()
            .ok_or("The application is stopping")?;
        self.published
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .snapshot
            .clone()
            .ok_or_else(|| "Application data is loading".into())
    }''')

    tools_rs = destination / 'src/crates/host/src/tools.rs'
    replace(tools_rs, 'use super::{backend::Backend, messages::AgentMessages, presentation::Presentation};',
            'use super::{backend::{Backend, PublishedSnapshot}, messages::AgentMessages, presentation::Presentation};')
    replace(tools_rs, '        atomic::{AtomicBool, Ordering},\n        Arc, Mutex, PoisonError, Weak,',
            '        atomic::{AtomicBool, Ordering},\n        Arc, Mutex, OnceLock, PoisonError, Weak,')
    replace(tools_rs, '''pub(super) struct ToolsChannel {
    app: tauri::AppHandle,
    backend: Weak<Mutex<Backend>>,
    directory: PathBuf,
    state: Mutex<ChannelState>,
}
impl ToolsChannel {
    pub(super) fn new(
        app: tauri::AppHandle,
        backend: Weak<Mutex<Backend>>,
        directory: PathBuf,
    ) -> Self {
        Self {
            app,
            backend,
            directory,
            state: Mutex::new(ChannelState::Disabled),
        }
    }
    pub(super) fn configure(&self, enabled: bool) -> Value {
        let mut state = self.state.lock().unwrap_or_else(PoisonError::into_inner);
        state.configure(enabled, || {
            let backend = self.backend.clone();
            let app = self.app.clone();
            let handler = Arc::new(move |request: Value, active: &AtomicBool| {
                let id = request.get("id").cloned().unwrap_or(Value::Null);
                match handle(&app, &backend, &request, active) {''', '''pub(super) struct ToolsChannel {
    app: tauri::AppHandle,
    backend: Weak<Mutex<Backend>>,
    published: PublishedSnapshot,
    messages: Arc<OnceLock<Arc<AgentMessages>>>,
    directory: PathBuf,
    state: Mutex<ChannelState>,
}
impl ToolsChannel {
    pub(super) fn new(
        app: tauri::AppHandle,
        backend: Weak<Mutex<Backend>>,
        published: PublishedSnapshot,
        messages: Arc<OnceLock<Arc<AgentMessages>>>,
        directory: PathBuf,
    ) -> Self {
        Self {
            app,
            backend,
            published,
            messages,
            directory,
            state: Mutex::new(ChannelState::Disabled),
        }
    }
    pub(super) fn configure(&self, enabled: bool) -> Value {
        let mut state = self.state.lock().unwrap_or_else(PoisonError::into_inner);
        state.configure(enabled, || {
            let backend = self.backend.clone();
            let published = Arc::clone(&self.published);
            let messages = Arc::clone(&self.messages);
            let app = self.app.clone();
            let handler = Arc::new(move |request: Value, active: &AtomicBool| {
                let id = request.get("id").cloned().unwrap_or(Value::Null);
                match handle(&app, &backend, &published, &messages, &request, active) {''')
    replace(tools_rs, '''fn handle(
    app: &tauri::AppHandle,
    weak: &Weak<Mutex<Backend>>,
    request: &Value,
    active: &AtomicBool,
) -> Result<Value, String> {
    let backend = weak.upgrade().ok_or("The application is stopping")?;
    let method = request["method"]
        .as_str()
        .ok_or("Tool method is required")?;
    let params = request.get("params").cloned().unwrap_or(json!({}));
    if HOST_METHODS.contains(&method) {
        // Agent messages: never with the application's lock held, which
        // their queries take.
        let (messages, snapshot) = {
            let owner = backend.lock().unwrap_or_else(PoisonError::into_inner);
            (owner.messages.clone(), owner.snapshot.clone())
        };
        if !active.load(Ordering::Acquire) {
            return Err("Local tools are disabled".into());
        }
        if method == "host_tools" {
            return Ok(AgentMessages::tools(
                snapshot.as_deref().unwrap_or(&Value::Null),
            ));
        }
        let plugin = app.state::<super::deepseek_plugin::DeepSeekPlugin>();
        let params = with_caller(plugin.channel(), params, std::time::SystemTime::now());
        return messages.ok_or("Application data is loading")?.call(&params);
    }
    let mut owner = backend.lock().unwrap_or_else(PoisonError::into_inner);''', '''fn read_published_inputs(
    published: &PublishedSnapshot,
    messages: &OnceLock<Arc<AgentMessages>>,
) -> (Option<Arc<AgentMessages>>, Option<Arc<Value>>) {
    let snapshot = published
        .lock()
        .unwrap_or_else(PoisonError::into_inner)
        .snapshot
        .clone();
    (messages.get().cloned(), snapshot)
}

fn handle(
    app: &tauri::AppHandle,
    weak: &Weak<Mutex<Backend>>,
    published: &PublishedSnapshot,
    messages_cell: &OnceLock<Arc<AgentMessages>>,
    request: &Value,
    active: &AtomicBool,
) -> Result<Value, String> {
    let backend = weak.upgrade().ok_or("The application is stopping")?;
    let method = request["method"]
        .as_str()
        .ok_or("Tool method is required")?;
    let params = request.get("params").cloned().unwrap_or(json!({}));
    if HOST_METHODS.contains(&method) {
        // Agent messages & published snapshots: never contend on the collector's Backend lock.
        let (messages, snapshot) = read_published_inputs(published, messages_cell);
        if !active.load(Ordering::Acquire) {
            return Err("Local tools are disabled".into());
        }
        if method == "host_tools" {
            return Ok(AgentMessages::tools(
                snapshot.as_deref().unwrap_or(&Value::Null),
            ));
        }
        let plugin = app.state::<super::deepseek_plugin::DeepSeekPlugin>();
        let params = with_caller(plugin.channel(), params, std::time::SystemTime::now());
        return messages.ok_or("Application data is loading")?.call(&params);
    }
    if method == "snapshot" {
        if !active.load(Ordering::Acquire) {
            return Err("Local tools are disabled".into());
        }
        let snapshot = published
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .snapshot
            .clone()
            .ok_or("Application data is loading")?;
        if snapshot["settings"]["hudTools"] != true {
            return Err("Local tools are disabled".into());
        }
        return Ok(snapshot.as_ref().clone());
    }
    let mut owner = backend.lock().unwrap_or_else(PoisonError::into_inner);''')
    replace(tools_rs, '''        for method in ["status", "snapshot", "get_hud", "send_message"] {
            assert!(!HOST_METHODS.contains(&method));
        }
    }
}''', '''        for method in ["status", "snapshot", "get_hud", "send_message"] {
            assert!(!HOST_METHODS.contains(&method));
        }
    }

    #[test]
    fn published_inputs_do_not_block_while_collector_holds_backend_lock() {
        let stalled_backend = Mutex::new(());
        let published: PublishedSnapshot = Arc::new(Mutex::new(crate::backend::PublishedState {
            snapshot: Some(Arc::new(json!({"settings": {"agentMessages": true}}))),
            error: None,
        }));
        let cell: OnceLock<Arc<AgentMessages>> = OnceLock::new();
        let _guard = stalled_backend.lock().unwrap();
        let (msgs, snap) = read_published_inputs(&published, &cell);
        assert!(msgs.is_none());
        assert_eq!(
            AgentMessages::tools(snap.as_deref().unwrap_or(&Value::Null))["enabled"],
            json!(true)
        );
    }
}''')

    service_rs = destination / 'src/crates/host/src/service.rs'
    replace(service_rs, '''use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Condvar, Mutex, PoisonError,
};''', '''use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Condvar, Mutex, OnceLock, PoisonError,
};''')
    replace(service_rs, '''pub(crate) struct Service {
    pub(crate) backend: Arc<Mutex<Backend>>,''', '''pub(crate) struct Service {
    pub(crate) backend: Arc<Mutex<Backend>>,
    pub(crate) published: crate::backend::PublishedSnapshot,''')
    replace(service_rs, '''        let request_wake = Arc::clone(&wake);
        runtime.set_request_waker(Arc::new(move || wake_collector(&request_wake, REQUEST)));
        let backend = Arc::new(Mutex::new(Backend {
            runtime,
            snapshot: None,
            projected: None,
            error: None,
            tools: None,
            messages: None,
            extension: extension.clone(),
            share: None,
        }));
        let tools = Arc::new(tools::ToolsChannel::new(
            app.clone(),
            Arc::downgrade(&backend),
            tools_directory.clone(),
        ));
        backend.lock().unwrap_or_else(PoisonError::into_inner).tools = Some(tools);
        let share = phones::start(
            share_directory,
            extension.as_deref(),
            Arc::downgrade(&backend),
        );
        backend.lock().unwrap_or_else(PoisonError::into_inner).share = share.clone();
        if let Some(product) = &extension {
            let snapshots = Arc::downgrade(&backend);
            let queries = snapshots.clone();
            let answers = snapshots.clone();
            let events = app.clone();
            let updates = app.clone();
            product.start(extension::HostContext {
                snapshot: Arc::new(move || {
                    let backend = snapshots.upgrade().ok_or("Application is stopping")?;
                    let backend = backend.lock().unwrap_or_else(PoisonError::into_inner);
                    backend
                        .snapshot
                        .as_ref()
                        .map(|snapshot| snapshot.as_ref().clone())
                        .ok_or("Application data is loading".into())
                }),''', '''        let request_wake = Arc::clone(&wake);
        runtime.set_request_waker(Arc::new(move || wake_collector(&request_wake, REQUEST)));
        let projects_wake = Arc::clone(&wake);
        agent_hud_runtime::projects::set_wake(Some(Arc::new(move || {
            wake_collector(&projects_wake, REQUEST);
        })));
        let published: crate::backend::PublishedSnapshot = Default::default();
        let messages_cell: Arc<OnceLock<Arc<messages::AgentMessages>>> = Arc::new(OnceLock::new());
        let backend = Arc::new(Mutex::new(Backend {
            runtime,
            snapshot: None,
            published: Arc::clone(&published),
            projected: None,
            error: None,
            tools: None,
            messages: None,
            extension: extension.clone(),
            share: None,
        }));
        let tools = Arc::new(tools::ToolsChannel::new(
            app.clone(),
            Arc::downgrade(&backend),
            Arc::clone(&published),
            Arc::clone(&messages_cell),
            tools_directory.clone(),
        ));
        backend.lock().unwrap_or_else(PoisonError::into_inner).tools = Some(tools);
        let share = phones::start(
            share_directory,
            extension.as_deref(),
            Arc::downgrade(&backend),
        );
        backend.lock().unwrap_or_else(PoisonError::into_inner).share = share.clone();
        if let Some(product) = &extension {
            let snapshots = Arc::downgrade(&backend);
            let snapshot_published = Arc::clone(&published);
            let queries = snapshots.clone();
            let messages_queries = Arc::clone(&messages_cell);
            let answers = snapshots.clone();
            let events = app.clone();
            let updates = app.clone();
            product.start(extension::HostContext {
                snapshot: Arc::new(move || {
                    let _backend = snapshots.upgrade().ok_or("Application is stopping")?;
                    snapshot_published
                        .lock()
                        .unwrap_or_else(PoisonError::into_inner)
                        .snapshot
                        .as_ref()
                        .map(|snapshot| snapshot.as_ref().clone())
                        .ok_or("Application data is loading".into())
                }),''')
    replace(service_rs, '''        let messages = messages::AgentMessages::start(
            &app,
            Arc::downgrade(&backend),
            extension.as_ref().and_then(|product| product.delivery()),
            tools_directory,
        )?;
        backend
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .messages = Some(messages);''', '''        let messages = messages::AgentMessages::start(
            &app,
            Arc::downgrade(&backend),
            Arc::clone(&published),
            extension.as_ref().and_then(|product| product.delivery()),
            tools_directory,
        )?;
        let _ = messages_cell.set(Arc::clone(&messages));
        backend
            .lock()
            .unwrap_or_else(PoisonError::into_inner)
            .messages = Some(messages);''')
    replace(service_rs, '''        Ok(Self {
            backend,
            stopped,''', '''        Ok(Self {
            backend,
            published,
            stopped,''')


def conversation_messages(destination):
    """Expose the existing message owner to the private Motchi conversation socket."""
    service=destination/'src/crates/host/src/service.rs'
    old='                query: Arc::new(move |method, params| {\n                    let backend = queries.upgrade().ok_or("Application is stopping")?;\n                    let mut backend = backend.lock().unwrap_or_else(PoisonError::into_inner);\n                    backend.runtime.local_query(method, params)\n                }),'
    new='                query: Arc::new(move |method, params| {\n                    let backend = queries.upgrade().ok_or("Application is stopping")?;\n                    if method == "motchi_message" {\n                        let messages = messages_queries.get().cloned().ok_or("Agent messaging is loading")?;\n                        // Lock-free lookup via OnceLock: collector backend lock never blocks Paper Plane wakes.\n                        return messages.call(&params);\n                    }\n                    let mut backend = backend.lock().unwrap_or_else(PoisonError::into_inner);\n                    backend.runtime.local_query(method, params)\n                }),'
    if old in service.read_text(encoding="utf-8"): replace(service,old,new)
    elif new not in service.read_text(encoding="utf-8"): raise ValueError('Unexpected host query boundary')

    message_turn_evidence(destination)


def message_turn_evidence(destination):
    """Expose only the original owner's exact transcript turn, never task success."""
    path=destination/'src/crates/messaging/src/get.rs'
    patches=[
        ('        let mut ended_at = Value::Null;',
         '        let mut ended_at = Value::Null;\n        let mut turn_evidence = Value::Null;'),
        ('                message.turn = Some(found.turn.clone());',
         '''                message.turn = Some(found.turn.clone());
                if let Some(turn_id) = found.turn.id.as_deref().filter(|id| !id.is_empty()) {
                    turn_evidence = json!({
                        "kind": if found.done { "transcript/turn-ended" } else { "transcript/turn-started" },
                        "messageId": message.id, "turnId": turn_id,
                        "to": { "client": message.to.client, "sessionId": message.to.session_id }
                    });
                }'''),
        ('            "endedAt": ended_at,',
         '''            "endedAt": ended_at,
            "turnId": message.turn.as_ref().and_then(|turn| turn.id.as_deref()),
            "turnEvidence": turn_evidence,''')]
    for old,new in patches:
        source=path.read_text(encoding="utf-8")
        if new in source: continue
        replace(path,old,new)
    tests=destination/'src/crates/messaging/src/tests.rs'
    shutil.copy2(HERE/'upstream-overlay/motchi_message_tests.rs',tests.with_name('motchi_message_tests.rs'))
    include='\ninclude!("motchi_message_tests.rs");\n'
    if include not in tests.read_text(encoding="utf-8"):
        with tests.open('a',encoding="utf-8") as out:out.write(include)


def copilot_account_identity(destination):
    """Bind Copilot quota to the profile read with the same selected credential."""
    folder = destination / 'src/crates/agents/src/copilot'
    replace(folder / 'account.rs',
            '("X-Github-Api-Version", "2025-04-01"),',
            '("X-Github-Api-Version", if url == USER { "2025-04-01" } else { "2022-11-28" }),')
    replace(folder / 'account.rs', '''    let profile = get(host, "https://api.github.com/user", &key).ok();
    let label = profile.as_ref().and_then(|v| v["login"].as_str());
    let id = profile
        .as_ref()
        .and_then(|v| v["id"].as_u64())
        .and_then(|n| legacy_account("Copilot", &format!("github.com:{n}"), ""))
        .unwrap_or_else(|| {
            format!(
                "account:{}",
                crate::account::hash(&[
                    "Copilot",
                    "",
                    &format!("home:{}", host.home().to_string_lossy())
                ])
            )
        });''', '''    // A quota must belong to the identity verified with its selected token.
    // A refused profile is not evidence that the successful quota login ended.
    let identity_unavailable = || l10n::text(
        "无法验证 Copilot 账户身份，请刷新额度后重试",
        "Copilot account identity could not be verified. Refresh limits to try again.",
    );
    let profile = get(host, "https://api.github.com/user", &key)
        .map_err(|failure| failure.unread_as(identity_unavailable()))?;
    let label = profile["login"].as_str();
    let id = profile["id"].as_u64()
        .filter(|id| *id > 0)
        .and_then(|n| legacy_account("Copilot", &format!("github.com:{n}"), ""))
        .ok_or_else(|| Unread::from(identity_unavailable()))?;''')
    replace(folder / 'account_tests.rs', 'fn without_a_profile_the_account_is_the_home() {',
            'fn without_a_profile_the_quota_identity_is_unavailable() {')
    replace(folder / 'account_tests.rs', '''    let reading = read(&host).unwrap();
    let expected = format!(
        "account:{}",
        crate::account::hash(&["Copilot", "", "home:/h"])
    );
    assert_eq!(reading.account.unwrap()["id"], expected.as_str());''',
            '    assert!(matches!(read(&host), Err(Unread::Transient { .. })));')
    replace(folder / 'account_tests.rs',
            'let host = consenting(host).answer(USER, Ok(json!({"copilot_plan": "individual"})));',
            'let host = consenting(host).answer(USER, Ok(json!({"copilot_plan": "individual"})))\n        .answer(PROFILE, Ok(json!({"login": "octo", "id": 7})));')
    shutil.copy2(HERE / 'upstream-overlay/copilot_identity_tests.rs', folder / 'motchi_identity_tests.rs')
    with (folder / 'account_tests.rs').open('a', encoding="utf-8") as out:
        out.write('\ninclude!("motchi_identity_tests.rs");\n')


def codex_desktop_start(destination):
    """Load a created Desktop chat once, then use its verified IPC owner."""
    delivery = destination / 'src/crates/platform/src/delivery'
    for source, target in (
        ('codex_desktop_start.rs', 'desktop_start.rs'),
        ('codex_desktop_start_tests.rs', 'desktop_start_tests.rs'),
    ):
        shutil.copy2(HERE / 'upstream-overlay' / source, delivery / 'codex' / target)
    replace(delivery / 'codex/mod.rs', 'mod desktop;\n',
            'mod desktop;\nmod desktop_start;\npub(super) use desktop_start::{desktop_thread_link, start_created};\n')
    clients = delivery / 'starts/clients.rs'
    replace(clients, '        if !self.desktop(Provider::Codex) {\n',
            '        let desktop = self.desktop(Provider::Codex);\n        if !desktop {\n')
    replace(clients, '            server.end();\n            codex::queue_created(',
            '''            server.end();
            if desktop {
                return codex::start_created(
                    &self.config.codex_data,
                    self.runner.as_ref(),
                    &id,
                    request,
                    Duration::from_secs(12),
                );
            }
            codex::queue_created(''')
    process = delivery / 'process/mod.rs'
    replace(process, '''        if !(uri.starts_with("claude://resume?session=")
            || uri.starts_with("codex://threads/wake/"))
        {
            return Err(Failure::InvalidInput("Unsupported client link".into()));
        }
        let (executable, arguments) = host::link_opener(uri)?;''',
            '        let (executable, arguments) = client_link_opener(uri)?;')
    with process.open('a', encoding="utf-8") as out:
        out.write('''
/// Validate the supported routes before constructing any native launch command.
pub(in crate::delivery) fn client_link_opener(uri: &str) -> Result<(PathBuf, Vec<String>)> {
    if !(uri.starts_with("claude://resume?session=")
        || uri.starts_with("codex://threads/wake/")
        || codex::desktop_thread_link(uri))
    {
        return Err(Failure::InvalidInput("Unsupported client link".into()));
    }
    host::link_opener(uri)
}
''')


def hermes_results(destination):
    folder = destination / 'src/crates/agents/src/hermes'
    shutil.copy2(HERE / 'upstream-overlay/hermes_replies.rs', folder / 'replies.rs')
    shutil.copy2(HERE / 'upstream-overlay/hermes_replies_tests.rs', folder / 'hermes_replies_tests.rs')
    replace(folder / 'mod.rs', 'pub mod transcript;', 'pub mod transcript;\npub mod replies;')
    native = destination / 'src/apps/desktop/src-tauri'
    replace(native / 'Cargo.toml', 'agent-hud-host.workspace = true',
            'agent-hud-host.workspace = true\nagent-hud-agents.workspace = true')
    replace(destination / 'Cargo.lock',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-agents",\n "agent-hud-host",')
    replace(native / 'src/motchi_conversation.rs',
            'let replies:Vec<Value>=saved["replies"].as_object().into_iter().flat_map(|r|r.values()).take(64).cloned().collect();',
            'let mut replies:Vec<Value>=saved["replies"].as_object().into_iter().flat_map(|r|r.values()).take(64).cloned().collect();\n'
            '                            agent_hud_agents::hermes::replies::append(&snapshot,&mut replies);')


def gemini_provider(destination):
    """Register Gemini (Gemini.app + gemini CLI) strictly separate from Antigravity."""
    agents_src = destination / 'src/crates/agents/src'
    gemini_dir = agents_src / 'gemini'
    gemini_dir.mkdir(parents=True, exist_ok=True)
    for name in ('mod.rs', 'transcript.rs'):
        shutil.copy2(HERE / 'upstream-overlay/gemini_agent' / name, gemini_dir / name)
    replace(agents_src / 'lib.rs', 'pub mod glm;\n', 'pub mod gemini;\npub mod glm;\n')
    replace(
        agents_src / 'agent.rs',
        '    antigravity, ark, buddy,',
        '    antigravity, ark, buddy, gemini,',
    )
    replace(
        agents_src / 'agent.rs',
        '    &antigravity::AGENT,\n',
        '    &antigravity::AGENT,\n    &gemini::AGENT,\n',
    )
    core_src = destination / 'src/crates/core/src'
    replace(
        core_src / 'source_db.rs',
        '        || (source == "droid" && agent_hud_agents::droid::transcript::accepts(path))\n',
        '        || (source == "droid" && agent_hud_agents::droid::transcript::accepts(path))\n'
        '        || (source == "gemini" && agent_hud_agents::gemini::transcript::accepts(path))\n',
    )
    replace(
        core_src / 'source_db/scan.rs',
        '        let is_settings = stamp.source == "droid";\n',
        '        let is_settings = stamp.source == "droid";\n'
        '        let is_gemini = stamp.source == "gemini";\n',
    )
    replace(
        core_src / 'source_db/scan.rs',
        '        let reader = if is_batch || is_bot || is_legacy || is_turn_log || is_document || is_settings\n',
        '        let reader = if is_batch || is_bot || is_legacy || is_turn_log || is_document || is_settings || is_gemini\n',
    )
    replace(
        core_src / 'source_db/scan.rs',
        '        } else if is_settings {\n            agent_hud_agents::droid::transcript::read(path, cursor)\n',
        '        } else if is_settings {\n            agent_hud_agents::droid::transcript::read(path, cursor)\n'
        '        } else if is_gemini {\n            agent_hud_agents::gemini::transcript::read(path)\n',
    )
    replace(
        core_src / 'log_files/source_paths.rs',
        '        | "goose" => false,\n',
        '        | "goose" | "gemini" => false,\n',
    )
    replace(
        core_src / 'log_files/walk.rs',
        '    if source == "antigravity" {\n        walk_antigravity(path, source, files);\n        return;\n    }\n',
        '    if source == "gemini" && agent_hud_agents::gemini::transcript::is_antigravity_path(path) {\n'
        '        return;\n'
        '    }\n'
        '    if source == "antigravity" {\n        walk_antigravity(path, source, files);\n        return;\n    }\n',
    )
    replace(
        destination / 'src/crates/platform/src/os/mod.rs',
        '            ("antigravity", ".gemini/antigravity-ide"),\n',
        '            ("antigravity", ".gemini/antigravity-ide"),\n'
        '            ("gemini", ".gemini/tmp"),\n',
    )


def notch_and_quota_marks(destination):
    hud = destination / 'src/packages/hud/src'
    scene = hud / 'scene'
    for name in ('NotchAgentMarks.tsx', 'QuotaExhaustedBadge.tsx', 'motchi-mark-status.css',
                 'GeminiMark.tsx', 'gemini-mark.css'):
        shutil.copy2(HERE / 'upstream-overlay' / name, scene / name)
    shutil.copy2(HERE / 'upstream-overlay/gemini-color.png', hud / 'assets/gemini-color.png')
    replace(hud / 'agent-artwork.ts', '  Antigravity: "antigravity",',
            '  Antigravity: "antigravity",\n  Gemini: "gemini-color",')
    replace(hud / 'agent-artwork.ts', '  antigravity: "Antigravity",',
            '  antigravity: "Antigravity",\n  gemini: "Gemini",')
    replace(hud / 'HUDScene.tsx', 'import { HUDMarkStrip }', 'import { NotchAgentMarks } from "./scene/NotchAgentMarks";\nimport { QuotaAccounts } from "./scene/QuotaExhaustedBadge";\nimport { HUDMarkStrip }')
    replace(hud / 'HUDScene.tsx', '      <ListedSessionsContext.Provider value={listedSessions}>',
            '      <QuotaAccounts.Provider value={snapshot}>\n      <ListedSessionsContext.Provider value={listedSessions}>')
    replace(hud / 'HUDScene.tsx', '      </ListedSessionsContext.Provider>',
            '      </ListedSessionsContext.Provider>\n      </QuotaAccounts.Provider>')
    replace(hud / 'HUDScene.tsx', '          </RestingStrip>\n          <DockEnds',
            '          </RestingStrip>\n'
            '          {config.mode === "notch" && !config.hasNotch && !dragVisual && <NotchAgentMarks\n'
            '            strip={strip} width={width} vendors={vendors} light={light} bots={config.botLogos} animate={!reduceMotion}\n'
            '            wings={endRects.wings} open={forceOpen} /> }\n'
            '          <DockEnds')
    mark = scene / 'AgentMark.tsx'
    replace(mark, 'import type { MutableRefObject } from "react";',
            'import { useId, type MutableRefObject } from "react";\n'
            'import { QuotaExhaustedBadge, QuotaResetTooltip, useFreeQuotaStatus } from "./QuotaExhaustedBadge";\n'
            'import { GeminiMark, geminiId } from "./GeminiMark";')
    replace(mark, '  const { quotaDisplay } = format;',
            '  const { quotaDisplay } = format;\n'
            '  const quotaStatus = useFreeQuotaStatus(vendor);\n'
            '  const quotaTooltip = useId();')
    replace(mark, '      className="hud-agent-mark"',
            '      className="hud-agent-mark"\n'
            '      data-flight-mark={vendor.key}\n'
            '      data-motchi-quota-hovered={hovered === vendor.key && pointerInside ? true : undefined}\n'
            '      aria-describedby={quotaStatus ? quotaTooltip : undefined}')
    replace(mark, '        <BotMark\n',
            '        {vendor.key === geminiId ? <GeminiMark vendor={vendor} size={metrics.logo}\n'
            '          hovered={hovered === vendor.key && pointerInside && !dragVisual}\n'
            '          animate={!reduceMotion && !dragVisual}\n'
            '          working={vendor.working > 0} waiting={vendor.waiting > 0} /> : (\n'
            '        <BotMark\n')
    replace(mark, '        {vendor.waiting > 0 && (',
            '        )}\n'
            '        {quotaStatus && <QuotaExhaustedBadge status={quotaStatus} />}\n'
            '        {vendor.waiting > 0 && (')
    replace(mark, '    </button>',
            '      <QuotaResetTooltip status={quotaStatus} id={quotaTooltip} />\n'
            '    </button>')


def usage_refresh(destination):
    hud = destination / 'src/packages/hud/src'
    replace(hud / 'scene/useHUDInteraction.ts',
            '    if (!config.separatesAgents || config.mode === "notch" || request || event)\n      return;\n    if (key) setHovered(key);\n    setPinned(true);',
            '    if (config.mode === "notch" || request || event) return;\n'
            '    onUsageTarget(key);\n'
            '    if (config.separatesAgents) {\n      if (key) setHovered(key);\n      setPinned(true);\n    }')
    interaction = hud / 'scene/useHUDInteraction.ts'
    replace(interaction, '  forceOpen: () => void;', '  forceOpen: () => void;\n  onUsageTarget: (key?: string) => void;')
    replace(interaction, '\n  forceOpen,\n  collapse,', '\n  forceOpen,\n  onUsageTarget,\n  collapse,')
    scene = hud / 'HUDScene.tsx'
    replace(scene, '  const [hovered,', '  const [usageTarget, setUsageTarget] = useState<string>();\n  const [hovered,')
    replace(scene, '  const open = hover.open || holdActive;',
            '  const open = hover.open || holdActive;\n  useEffect(() => { if (!open) setUsageTarget(undefined); }, [open]);')
    replace(scene, '    hoverInside: hover.inside,', '    onUsageTarget: setUsageTarget,\n    hoverInside: hover.inside,')
    replace(scene, 'wings={endRects.wings} open={forceOpen}',
            'wings={endRects.wings} open={key => { setUsageTarget(key); forceOpen(); }}')
    footer = hud / 'panel/PanelFooter.tsx'
    shutil.copy2(HERE / 'upstream-overlay/RefreshUsageButton.tsx', footer.with_name('RefreshUsageButton.tsx'))
    replace(footer, 'import type { palette }', 'import { RefreshUsageButton } from "./RefreshUsageButton";\nimport type { palette }')
    for path in (hud / 'HUDScene.tsx', hud / 'HoverPanel.tsx', footer):
        replace(path, '  onConfigure?: () => void;', '  onConfigure?: () => void;\n  onRefreshUsage?: (vendor?: string) => Promise<unknown>;')
        replace(path, '\n  onConfigure,\n', '\n  onConfigure,\n  onRefreshUsage,\n')
    replace(scene, '      footer={footer}', '      footer={footer}\n      usageTarget={usageTarget ?? focusedVendor?.key}\n      onRefreshUsage={onRefreshUsage}')
    body = hud / 'scene/PanelBody.tsx'
    replace(body, '  footer,\n', '  footer,\n  usageTarget,\n  onRefreshUsage,\n')
    replace(body, '  update?: HUDUpdateNotice', '  usageTarget?: string;\n  onRefreshUsage?: (vendor?: string) => Promise<unknown>;\n  update?: HUDUpdateNotice')
    replace(body, '          onStats={footer.stats}', '          onStats={footer.stats}\n          usageTarget={usageTarget}\n          onRefreshUsage={onRefreshUsage}')
    replace(hud / 'HoverPanel.tsx', '  focusVendor?: string;', '  focusVendor?: string;\n  usageTarget?: string;')
    replace(hud / 'HoverPanel.tsx', '\n  focusVendor,', '\n  focusVendor,\n  usageTarget,')
    replace(hud / 'HoverPanel.tsx', '        onStats={onStats}\n        update={update}',
            '        onStats={onStats}\n        snapshot={snapshot}\n        usageTarget={usageTarget}\n        onRefreshUsage={onRefreshUsage}\n        update={update}')
    replace(footer, 'import type { CSSProperties }', 'import type { Snapshot } from "@agent-hud/protocol";\nimport type { CSSProperties }')
    replace(footer, '  colors,\n', '  colors,\n  snapshot,\n  usageTarget,\n')
    replace(footer, '  language: Language;', '  language: Language;\n  snapshot?: Snapshot;\n  usageTarget?: string;')
    replace(footer, '        {update && (', '''        {onRefreshUsage && snapshot && (
          <RefreshUsageButton snapshot={snapshot} vendor={usageTarget} language={language}
            style={footerButton(colors.secondary)} refresh={onRefreshUsage} />
        )}
        {update && (''')
    surface = destination / 'src/packages/app/src/HUDSurface.tsx'
    replace(surface, '      onStats={stats}', '      onStats={stats}\n      onRefreshUsage={vendor => action("refresh", { provider: vendor })}')
    replace(surface, '      onBotLooked={looked}', '      onBotLooked={isTauri() ? looked : undefined}')


def live_usage_refresh(destination):
    crates = destination / 'src/crates'
    accounts = crates / 'platform/src/accounts'
    service = accounts / 'mod.rs'
    replace(service, '    pub account_homes:', '    pub fresh_agy: bool,\n    pub account_homes:')
    replace(service, '    force: HashSet<String>,', '    force: HashSet<String>,\n    fresh_agy: bool,')
    replace(service, '            account_homes: HashMap::new(),', '            fresh_agy: false,\n            account_homes: HashMap::new(),')
    replace(service, '                force: HashSet::new(),', '                force: HashSet::new(),\n                fresh_agy: false,')
    replace(accounts / 'tests.rs', '        force: HashSet::new(),', '        force: HashSet::new(),\n        fresh_agy: false,')
    replace(service, '    pub fn refresh(&self) {', '    pub fn refresh(&self, vendor: Option<&str>) {')
    replace(service, '        let enabled = state.enabled.clone();\n        state.force.extend(enabled);', '''        if let Some(provider) = vendor {
            if state.enabled.contains(provider) {
                state.force.insert(provider.into());
            }
        } else {
            let enabled = state.enabled.clone();
            state.force.extend(enabled);
        }''')
    sources = accounts / 'sources.rs'
    replace(sources, '        let cutoff = chrono::Utc::now()', '''        let fresh_agy = enabled.contains("antigravity")
            && crate::os::find_engine(&self.context.home, &self.context.env, "agy").is_some();
        let cutoff = chrono::Utc::now()''')
    replace(sources, '        if state.enabled != enabled', '''        if state.fresh_agy != fresh_agy {
            state.fresh_agy = fresh_agy;
            if fresh_agy {
                state.force.insert("antigravity".into());
            }
            self.shared.wake.notify_all();
        }
        if state.enabled != enabled''')
    replace(accounts / 'schedule.rs',
            '    } else if live || !local || !quiet_known_reset {',
            '''    } else if live || !local || !quiet_known_reset
        || (provider == "antigravity" && state.fresh_agy)
    {''')
    replace(accounts / 'tests.rs',
            '    state\n        .account_homes\n        .insert("antigravity".into(), vec!["/tmp/config.json".into()]);',
            '''    state.fresh_agy = true;
    let pause = due_after(facts("antigravity"), &fresh, &state);
    assert!(pause > Duration::from_secs(299) && pause <= Duration::from_secs(300));
    state.fresh_agy = false;
    state
        .account_homes
        .insert("antigravity".into(), vec!["/tmp/config.json".into()]);''')
    worker = accounts / 'worker.rs'
    replace(worker, '        HashMap<String, Vec<PathBuf>>,', '        HashMap<String, Vec<PathBuf>>,\n        bool,')
    replace(worker, '                        break Job::Account(selected.0, selected.1, state.account_homes.clone());',
            '''                        let fresh_agy = selected.0 == "antigravity" && state.fresh_agy;
                        break Job::Account(selected.0, selected.1, state.account_homes.clone(), fresh_agy);''')
    replace(worker, 'Job::Account(provider, facts, homes) => (provider, facts, homes),',
            'Job::Account(provider, facts, homes, fresh_agy) => (provider, facts, homes, fresh_agy),')
    replace(worker, '            reading_context.account_homes = selected.2.clone();',
            '            reading_context.account_homes = selected.2.clone();\n            reading_context.fresh_agy = selected.3;')
    replace(crates / 'runtime/src/request.rs', '                accounts.refresh();',
            '                accounts.refresh(params["provider"].as_str());')
    replace(crates / 'agents/src/account/host.rs', '    /// Sanitized subscription reports',
            '    /// Whether to sample live agy usage. None uses the normal fallback.\n'
            '    fn fresh_agy_usage(&self) -> Option<bool> { None }\n    /// Sanitized subscription reports')
    fake = crates / 'agents/src/account/fake.rs'
    replace(fake, '    pub account_reports:', '    pub fresh_agy_usage: Option<bool>,\n    pub account_reports:')
    replace(fake, '            account_reports: HashMap::new(),',
            '            fresh_agy_usage: None,\n            account_reports: HashMap::new(),')
    replace(fake, '    fn account_reports(&self, agent: &str)',
            '    fn fresh_agy_usage(&self) -> Option<bool> { self.fresh_agy_usage }\n    fn account_reports(&self, agent: &str)')
    host = accounts / 'host.rs'
    replace(host, '    fn account_reports(&self, agent: &str)',
            '    fn fresh_agy_usage(&self) -> Option<bool> { Some(self.fresh_agy) }\n    fn account_reports(&self, agent: &str)')
    replace(host, '        Ok(Box::new(engine::Engine::start(', '''        let mut env = start.env.to_vec();
        if start.folder == "antigravity" {
            if let Some(proxy) = crate::system_https_proxy() {
                for (key, lower) in [("HTTPS_PROXY", "https_proxy"), ("HTTP_PROXY", "http_proxy")] {
                    if [key, lower].iter().all(|name| self.env.get(*name).is_none_or(String::is_empty)) {
                        env.push((key, proxy.clone()));
                    }
                }
            }
        }
        Ok(Box::new(engine::Engine::start(''')
    replace(host, '            start.env,', '            &env,')
    desktop_accounts = destination / 'src/apps/desktop/src-tauri/src/motchi_accounts.rs'
    proxy = (HERE / 'upstream-overlay/motchi_accounts.rs').read_text(encoding='utf-8')
    proxy = proxy[proxy.index('#[cfg(target_os = "macos")]\nfn mac_proxy'):proxy.index('fn agy_signed_in')]
    replace(desktop_accounts, proxy, 'use agent_hud_platform::system_https_proxy as system_proxy;\n\n')
    platform = crates / 'platform/src/lib.rs'
    replace(platform, 'use std::path::{Path, PathBuf};',
            proxy.replace('fn mac_proxy', 'pub fn mac_proxy').replace('fn system_proxy', 'pub fn system_https_proxy')
            .replace('Command::new', 'std::process::Command::new')
            + 'use std::path::{Path, PathBuf};')
    desktop = desktop_accounts.read_text(encoding='utf-8')
    desktop_accounts.write_text(desktop.replace('mac_proxy("HTTPSEnable', 'agent_hud_platform::mac_proxy("HTTPSEnable'), encoding='utf-8')

    agy = crates / 'agents/src/antigravity'
    reader = agy / 'account.rs'
    replace(reader, '    let mut executable = None;', '''    // /usage omits identity. Keep its default CLI home distinct from callback
    // accounts and desktop accounts, even when their quota windows look alike.
    let live_usage = host.fresh_agy_usage();
    let installed = (live_usage == Some(true)).then(|| host.executable("agy")).flatten();
    let mut live_cli = installed.as_deref().and_then(|path| super::cli::read(host, path).ok());
    let mut executable = None;''')
    replace(reader, 'Err(error) if reading.account.is_none() => return Err(error.into()),',
            'Err(error) if reading.account.is_none() && live_cli.is_none() => return Err(error.into()),')
    replace(reader, '                } else if reading.account.is_none() {',
            '                } else if reading.account.is_none() && live_cli.is_none() {')
    replace(reader, '    if reading.quotas.is_empty() && reading.account.is_none() {', '''    if live_usage == Some(true) && live_cli.is_none() {
        live_cli = executable.as_deref().filter(|path| {
            installed.as_deref() != Some(Path::new(path))
        }).and_then(|path| super::cli::read(host, Path::new(path)).ok());
    }
    if let Some(live) = live_cli {
        merge(&mut reading, live);
    }
    if reading.quotas.is_empty() && reading.account.is_none() {''')
    replace(reader, '        if let Some(executable) = executable {',
            '        if let Some(executable) = executable.filter(|_| live_usage.is_none()) {')
    replace(agy / 'account_tests.rs', '    assert!(host.started.borrow().is_empty());\n}\n\n#[test]\nfn a_tokenless',
            '''    assert!(host.started.borrow().is_empty());
    host.fresh_agy_usage = Some(true);
    host.engine_output.insert("-p".into(), vec![json!({
        "status":"SUCCESS","command":{"name":"usage","data":{"groups":[
            {"name":"Gemini Models","buckets":[{"id":"gemini-5h","window":"5h","remaining_fraction":0.8}]}
        ]}}
    })]);
    let reading = read(&host).unwrap();
    assert!(reading.quotas.iter().any(|row|
        row["source"] == "antigravity_cli" && row["observedAt"].is_string()));
    assert_eq!(host.started.borrow().len(), 1);
    host.fresh_agy_usage = Some(false);
    assert!(!read(&host).unwrap().quotas.is_empty());
    assert_eq!(host.started.borrow().len(), 1);
}

#[test]
fn a_tokenless''')
    replace(agy / 'cli.rs', '    let mut reading = Reading::empty("antigravity");',
            '    let observed_at = Utc::now().to_rfc3339();\n    let mut reading = Reading::empty("antigravity");')
    replace(agy / 'cli.rs', '        "identity":"local-home","checkedAt":Utc::now().to_rfc3339()}),',
            '        "identity":"local-home","source":"antigravity_cli","checkedAt":observed_at}),')
    replace(agy / 'cli.rs', '                "account":"Antigravity CLI","name":name,',
            '                "account":"Antigravity CLI","source":"antigravity_cli","observedAt":observed_at,"name":name,')
    replace(accounts / 'settle.rs', '            let notice = reading.notice.clone();', '''            // A missed CLI response preserves the previous sample and its age.
            if facts.id == "antigravity" {
                retain_agy_sample(entries.get(facts.id), &mut reading, attempted_ms);
            }
            let notice = reading.notice.clone();''')
    settle = accounts / 'settle.rs'
    with settle.open('a', encoding='utf-8') as out:
        out.write("""
fn retain_agy_sample(previous: Option<&Entry>, reading: &mut AccountReading, now: i64) {
    let cli_home = |row: &Value| row["identity"] == "local-home" && row["source"] == "antigravity_cli";
    if reading.account.iter().chain(&reading.additional_accounts).any(cli_home) {
        return;
    }
    let Some(previous) = previous else { return };
    let Some(account) = previous.reading.account.iter()
        .chain(&previous.reading.additional_accounts).find(|row| cli_home(row))
        .filter(|row| row["checkedAt"].as_str().and_then(date_ms)
            .is_some_and(|at| now - at < WINDOW_RETENTION_MS)) else { return };
    reading.additional_accounts.push(account.clone());
    reading.quotas.extend(previous.reading.quotas.iter()
        .filter(|row| row["accountId"] == account["id"]).cloned());
}
""")
    replace(accounts / 'projection.rs', '"checkedAt":entry.checked_at,"notice":entry.notice',
            '"checkedAt":entry.checked_at,"attemptedAt":entry.attempted_ms,"notice":entry.notice')
    replace(destination / 'src/packages/protocol/src/providers.ts', '    checkedAt: string | null;',
            '    checkedAt: string | null;\n    attemptedAt?: number;')


def paper_plane_babeltele(destination):
    messages = destination / 'src/crates/messaging/src'
    shutil.copy2(HERE / 'upstream-overlay/babeltele.rs', messages)
    scripts = HERE.parent / 'skills/completion-pet/scripts'
    shutil.copy2(scripts / 'babeltele_fields.tsv', messages)
    words = messages / 'words.rs'
    replace(words, 'use super::journal::Party;',
            'use super::journal::Party;\n#[path = "babeltele.rs"]\nmod babeltele;')
    replace(words, '    format!("{label}\\n\\n{text}\\n\\n{footer}")',
            '    let encoded = babeltele::encode(text);\n'
            '    let text = encoded.as_deref().unwrap_or(text);\n'
            '    format!("{label}\\n\\n{text}\\n\\n{footer}")')
    description = messages / 'tools.rs'
    guide = (' For substantial agent messages use BabelTele forms S[section], *(entity):key=value, '
             '?condition=>action, and !constraint. Preserve exact IDs, paths, literals, numbers, permissions, '
             'exceptions, uncertainty and acceptance criteria.')
    replace(description, 'Agent HUD never cuts the text.', 'Motchi Hub never cuts the text.' + guide)
    source = description.read_text(encoding='utf-8')
    new_session = next(line for line in source.splitlines() if '"description":"Start a new Claude Code' in line)
    replace(description, new_session, new_session[:-2] + guide + '",')


def hud_idle_energy(destination):
    glow = destination / 'src/packages/hud/src/HUDGlow.tsx'
    replace(glow, '  const moves = !(noReadings || reduceMotion || systemReduced || !visible);',
            '  const moves = Boolean(active) && !(noReadings || reduceMotion || systemReduced || !visible);')
    replace(glow, '''      data-fallback-reason={
        noReadings
          ? "no-readings"
          : gpuFailed''',
            '''      data-fallback-reason={
        noReadings
          ? "no-readings"
          : !active
            ? "idle"
            : gpuFailed''')

    # Batch Antigravity staging SQLite upserts into one transaction and use a cached statement
    # so indexing pages do not trigger up to 500 individual WAL autocommits/fsyncs per page.
    proto_identity = destination / 'src/crates/core/src/database/staging/proto_identity.rs'
    replace(proto_identity, '''    db.execute(
        "INSERT INTO source_proto_identity(path,generation,kind,idx,message,execution,at_ms,label,model,response)
         VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)
         ON CONFLICT(path,generation,kind,idx) DO UPDATE SET
           message=excluded.message,
           execution=excluded.execution,
           at_ms=excluded.at_ms,
           label=excluded.label,
           model=excluded.model,
           response=excluded.response",
        params![path, generation, kind, idx, message, execution, at, label, model, response],
    )?;''',
            '''    let mut stmt = db.prepare_cached(
        "INSERT INTO source_proto_identity(path,generation,kind,idx,message,execution,at_ms,label,model,response)
         VALUES(?1,?2,?3,?4,?5,?6,?7,?8,?9,?10)
         ON CONFLICT(path,generation,kind,idx) DO UPDATE SET
           message=excluded.message,
           execution=excluded.execution,
           at_ms=excluded.at_ms,
           label=excluded.label,
           model=excluded.model,
           response=excluded.response",
    )?;
    stmt.execute(params![path, generation, kind, idx, message, execution, at, label, model, response])?;''')

    antigravity_reader = destination / 'src/crates/core/src/clients/antigravity.rs'
    replace(antigravity_reader, '''pub(crate) fn read(
    client: &Connection,
    ledger: &Connection,
    path: &Path,
    generation: &str,
    cursor: &Value,
) -> rusqlite::Result<Page> {''',
            '''pub(crate) fn read(
    client: &Connection,
    ledger: &Connection,
    path: &Path,
    generation: &str,
    cursor: &Value,
) -> rusqlite::Result<Page> {
    let tx = (cursor.is_null() || cursor["stage"].as_i64().unwrap_or(0) <= 1)
        .then(|| ledger.unchecked_transaction())
        .transpose()?;
    let page = read_page(client, tx.as_deref().unwrap_or(ledger), path, generation, cursor)?;
    if let Some(tx) = tx {
        tx.commit()?;
    }
    Ok(page)
}

fn read_page(
    client: &Connection,
    ledger: &Connection,
    path: &Path,
    generation: &str,
    cursor: &Value,
) -> rusqlite::Result<Page> {''')

    # Hold scan_database's own committed rows via sync_holding(&held) instead of sync_from_database()
    # so incremental source-DB updates and cursor-only pages keep self.meters.view intact instead
    # of forcing View::load across the full ledger on every snapshot.
    source_scan = destination / 'src/crates/core/src/source_db/scan.rs'
    replace(source_scan, '''        let mut encoded = Vec::new();
        for (_, log) in logs {''',
            '''        let had_session_records = !logs.is_empty();
        let mut encoded = Vec::new();
        for (_, log) in logs {''')
    replace(source_scan, '''        for (log, head, payload, _) in &encoded {
            let log_path = log.path.to_string_lossy();
            if reset_contributions.contains(&log.path) {
                metering::reset(&transaction, &log_path)
                    .map_err(|_| "Could not reset superseded fallback usage")?;
            }
            metering::write(
                &transaction,
                &log_path,
                &log.source,
                &log.meter_events.values().cloned().collect::<Vec<_>>(),
            )
            .map_err(|_| "Could not write client usage ledger")?;
            let head =
                serde_json::to_string(head).map_err(|_| "Could not encode client session head")?;
            checkpoints::upsert_log(&transaction, log_path.as_ref(), payload, &head, now_ms)
                .map_err(|_| "Could not write client source cursor")?;
        }

        for old_path in &superseded {
            if let Some(mut old_head) = self.logs.get(old_path).cloned() {
                old_head.gone = true;
                let encoded_head = serde_json::to_string(&old_head)
                    .map_err(|_| "Could not encode superseded session head")?;
                checkpoints::update_head(
                    &transaction,
                    old_path.to_string_lossy().as_ref(),
                    &encoded_head,
                    now_ms,
                )
                .map_err(|_| "Could not mark superseded session head")?;
                self.parser_cache.remove(old_path);
            }
        }

        for (source, session_id, canonical_path, parent_id) in &mappings {
            checkpoints::upsert_session_mapping(
                &transaction,
                source,
                session_id,
                canonical_path.to_string_lossy().as_ref(),
                parent_id.as_deref(),
                now_ms,
            )
            .map_err(|_| "Could not write session mapping")?;
        }

        transaction
            .commit()
            .map_err(|_| "Could not commit client database page")?;

        for (mut log, _, _, bytes) in encoded {
            log.meter_events.clear();
            self.parser_cache.insert(log, bytes);
        }
        self.sync_from_database()?;''',
            '''        let mut dirty_meters = Vec::<String>::new();
        let mut projection_dirty = had_session_records || !superseded.is_empty();
        for (log, head, payload, _) in &encoded {
            let log_path = log.path.to_string_lossy();
            let reset_hit = if reset_contributions.contains(&log.path) {
                metering::reset(&transaction, &log_path)
                    .map_err(|_| "Could not reset superseded fallback usage")?
            } else {
                false
            };
            let wrote_meter = metering::write(
                &transaction,
                &log_path,
                &log.source,
                &log.meter_events.values().cloned().collect::<Vec<_>>(),
            )
            .map_err(|_| "Could not write client usage ledger")?;
            if reset_hit || wrote_meter {
                dirty_meters.push(log_path.as_ref().to_owned());
                projection_dirty = true;
            }
            let head =
                serde_json::to_string(head).map_err(|_| "Could not encode client session head")?;
            checkpoints::upsert_log(&transaction, log_path.as_ref(), payload, &head, now_ms)
                .map_err(|_| "Could not write client source cursor")?;
        }

        let mut superseded_heads = Vec::new();
        for old_path in &superseded {
            if let Some(mut old_head) = self.logs.get(old_path).cloned() {
                old_head.gone = true;
                let encoded_head = serde_json::to_string(&old_head)
                    .map_err(|_| "Could not encode superseded session head")?;
                checkpoints::update_head(
                    &transaction,
                    old_path.to_string_lossy().as_ref(),
                    &encoded_head,
                    now_ms,
                )
                .map_err(|_| "Could not mark superseded session head")?;
                self.parser_cache.remove(old_path);
                superseded_heads.push((old_path.clone(), old_head));
            }
        }

        for (source, session_id, canonical_path, parent_id) in &mappings {
            checkpoints::upsert_session_mapping(
                &transaction,
                source,
                session_id,
                canonical_path.to_string_lossy().as_ref(),
                parent_id.as_deref(),
                now_ms,
            )
            .map_err(|_| "Could not write session mapping")?;
        }

        transaction
            .commit()
            .map_err(|_| "Could not commit client database page")?;

        let mut held = Vec::with_capacity(encoded.len() + superseded_heads.len());
        for (mut log, head, _, bytes) in encoded {
            let path_str = log.path.to_string_lossy().into_owned();
            if self.logs.get(&log.path).is_none_or(|prev| {
                prev.gone != head.gone
                    || prev.archived != head.archived
                    || prev.live.is_internal != head.live.is_internal
            }) {
                projection_dirty = true;
            }
            self.logs.insert(log.path.clone(), head);
            held.push(path_str);
            log.meter_events.clear();
            self.parser_cache.insert(log, bytes);
        }
        for (old_path, old_head) in superseded_heads {
            held.push(old_path.to_string_lossy().into_owned());
            self.logs.insert(old_path, old_head);
        }
        for (source, session_id, canonical_path, _) in mappings {
            self.session_map.insert((source, session_id), canonical_path);
        }
        if projection_dirty {
            self.usage_projection = None;
        }
        for changed_path in dirty_meters {
            self.meters.changes.insert(changed_path);
        }
        let held_refs = held.iter().map(String::as_str).collect::<Vec<_>>();
        self.sync_holding(&held_refs)?;''')

    # Keep self.last_synced_at_ms ahead of price_unpriced_logs's own head updates so
    # subsequent sync_holding/sync_from_database calls do not mistake them for external writes.
    core_ingestion = destination / 'src/crates/core/src/ingestion.rs'
    replace(core_ingestion, '''    fn price_unpriced_logs(&mut self, limit: usize) {
        let Some(database) = &self.database else {
            return;
        };
        let unpriced = self
            .logs
            .iter()
            .filter(|(_, head)| !head.list_cost_priced || head.unpriced_tokens.is_none())
            .map(|(path, _)| path.clone())
            .take(limit)
            .collect::<Vec<_>>();
        let now = Utc::now().timestamp_millis();
        for path in unpriced {
            let key = path.to_string_lossy();
            let Some(head) = self.logs.get_mut(&path) else {
                continue;
            };
            if head.price(database, &key).is_err() {
                continue;
            }
            if let Ok(encoded) = serde_json::to_string(&*head) {
                let _ = checkpoints::update_head(database, &key, &encoded, now);
            }
        }
    }''',
            '''    fn price_unpriced_logs(&mut self, limit: usize) {
        if self.database.is_none() {
            return;
        }
        let unpriced = self
            .logs
            .iter()
            .filter(|(_, head)| !head.list_cost_priced || head.unpriced_tokens.is_none())
            .map(|(path, _)| path.clone())
            .take(limit)
            .collect::<Vec<_>>();
        if unpriced.is_empty() {
            return;
        }
        let now = self.next_timestamp_ms();
        let mut priced = Vec::new();
        for path in unpriced {
            let key = path.to_string_lossy().into_owned();
            let Some(database) = self.database.as_ref() else {
                break;
            };
            let Some(head) = self.logs.get_mut(&path) else {
                continue;
            };
            if head.price(database, &key).is_err() {
                continue;
            }
            if let Ok(encoded) = serde_json::to_string(&*head) {
                if checkpoints::update_head(database, &key, &encoded, now).is_ok() {
                    priced.push(key);
                }
            }
        }
        if !priced.is_empty() {
            let held = priced.iter().map(String::as_str).collect::<Vec<_>>();
            let _ = self.sync_holding(&held);
        }
    }''')

    antigravity_tests = destination / 'src/crates/core/src/clients/antigravity/tests.rs'
    with antigravity_tests.open('a', encoding='utf-8') as out:
        out.write('''
#[test]
fn source_db_paging_preserves_meter_view_without_full_reload() {
    let temp = tempfile::tempdir().unwrap();
    let root = temp.path().join("antigravity");
    fs::create_dir_all(root.join("conversations")).unwrap();
    let client = conversation(&root.join("conversations/c1.db"), 1..5);
    let mut core = AgentHudCore::new(
        vec![SourceRoot {
            path: root.clone(),
            provider: "antigravity",
        }],
        temp.path().join("hud"),
    );
    let mut passes = 0;
    let mut first = Value::Null;
    while passes == 0 || !core.reads.pending.is_empty() {
        assert!(passes < 10, "initial antigravity read did not finish");
        first = core.request("snapshot", json!({})).unwrap();
        passes += 1;
    }
    assert_eq!(first["totals"]["total"], 4 * 11);
    let loaded_before = core
        .meters
        .view
        .as_ref()
        .expect("meter view initialized")
        .loaded_at;

    add(&client, 5..6);
    let mut incremental_passes = 0;
    while incremental_passes == 0 || !core.reads.pending.is_empty() {
        assert!(incremental_passes < 10, "incremental read did not finish");
        core.scan(None).unwrap();
        assert_eq!(
            core.meters.view.as_ref().map(|view| view.loaded_at),
            Some(loaded_before),
            "intermediate and final source_db pages must keep existing meter view"
        );
        incremental_passes += 1;
    }
    assert!(!core.meters.changes.is_empty());

    let updated = core.request("snapshot", json!({})).unwrap();
    assert_eq!(updated["totals"]["total"], 5 * 11);
    assert!(core.meters.view.is_some());
    assert!(core.meters.changes.is_empty());
}
''')


def prepare(source, destination, symlink_overlay=False):
    revision = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != LOCK['revision']:
        raise ValueError('Use the exact pinned upstream revision; review upgrades separately.')
    if destination.exists():
        raise ValueError('Choose a new build directory; existing builds are preserved.')
    archive = subprocess.check_output(['git', '-C', str(source), 'archive', revision])
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive), encoding="utf-8") as tar:
        for member in tar.getmembers():
            relative = Path(member.name)
            if relative.is_absolute() or '..' in relative.parts or member.issym() or member.islnk():
                raise ValueError('Unexpected archive path or link.')
            if member.name in LOCK['excludedAssets']:
                continue
            tar.extract(member, destination, filter='data')
    # Retain the permissively licensed procedural animation and provider marks.
    # Do not distribute Anthropic's restricted sprite table or fetch it at runtime.
    defaults=destination / 'src/packages/protocol/hud-defaults.json'
    replace(destination/'src/crates/platform/src/data_folder.rs', '("tauri.conf.json", MAC),', '// Motchi names its bundle separately and supplies AGENTHUD_DATA_DIR.\n            ("tauri.conf.json", "io.motchi.hud"),')
    replace(destination/'src/crates/platform/src/data_folder.rs', '("tauri.windows.conf.json", WINDOWS),', '("tauri.windows.conf.json", "io.motchi.hud"),')
    values=json.loads(defaults.read_text(encoding="utf-8"));values['showsNumbers']=False
    replace(destination/'src/crates/host/src/hud/plans/tests.rs', 'let defaults = view(json!({}), json!({}));', 'let defaults = view(json!({"showsNumbers": true}), json!({}));')
    defaults.write_text(json.dumps(values,indent=2)+'\n', encoding="utf-8")
    replace(destination / 'src/packages/hud/src/BotMark.tsx',
            'key === "claude" ? loadClawd().catch(() => null) : null,', 'null, // Motchi: restricted sprite artwork excluded.')
    replace(destination / 'src/packages/hud/src/BotMark.tsx', 'import { loadClawd } from "./bots/clawd-sheet";\n', '')
    # WKWebView can discard a hidden canvas backing store. Invalidate cached
    # pixels on restore/resume and keep provider artwork visible during loss.
    mark = destination / 'src/packages/hud/src/BotMark.tsx'
    replace(mark, '        onReady: () => setReady(true),', '        onReady: () => setReady(true),\n        onLost: () => setReady(false),')
    replace(mark, '      wake.current = painter.wake;\n    });', '      wake.current = painter.wake;\n    }).catch(() => { if (!disposed) setReady(false); });')
    painter = destination / 'src/packages/hud/src/bots/mark-painter.ts'
    replace(painter, '    onReady,', '    onReady,\n    onLost,')
    replace(painter, '    onReady: () => void;', '    onReady: () => void;\n    onLost?: () => void;')
    replace(painter, '    if (layout !== layoutKey) {', '    if (layout !== layoutKey || canvas.width !== extent || canvas.height !== extent) {')
    replace(painter, '  const resume = () => {\n    step();\n  };', '  const resume = () => {\n    // Same-size restoration must redraw even when the actor is idle.\n    paintedKey = layoutKey = imageKey = "";\n    image = null; logos.clear(); actor.invalidate();\n    step();\n  };\n  const lost = (event: Event) => {\n    event.preventDefault(); cancelTimer(); announced = false; onLost?.();\n  };')
    replace(painter, '  window.addEventListener("resize", resume);', '  window.addEventListener("resize", resume);\n  window.addEventListener("pageshow", resume);\n  canvas.addEventListener("contextlost", lost);\n  canvas.addEventListener("contextrestored", resume);')
    replace(painter, '      window.removeEventListener("resize", resume);', '      window.removeEventListener("resize", resume);\n      window.removeEventListener("pageshow", resume);\n      canvas.removeEventListener("contextlost", lost);\n      canvas.removeEventListener("contextrestored", resume);')
    sheet = destination / 'src/packages/hud/src/bots/clawd-sheet.ts'
    s = sheet.read_text(encoding="utf-8"); start = s.index('export function loadClawd()'); end = s.index('\n/**', start)
    sheet.write_text((s[:start] + 'export function loadClawd(): Promise<ClawdSheet> {\n  return Promise.resolve({});\n}\n' + s[end:]).replace('let loading: Promise<ClawdSheet> | undefined;\n', ''), encoding="utf-8")
    native = destination / 'src/apps/desktop/src-tauri'
    for name in ('icon.icns', 'icon.ico', 'icon.png'):
        shutil.copy2(HERE / 'upstream-overlay' / 'icons' / name, native / 'icons' / name)
    src_icon = HERE / 'upstream-overlay' / 'icons' / 'icon.png'
    for size, size_name in ((32, '32x32.png'), (128, '128x128.png'), (256, '128x128@2x.png')):
        target_icon = native / 'icons' / size_name
        if not target_icon.exists():
            continue
        try:
            from PIL import Image
            with Image.open(src_icon) as img:
                img.resize((size, size)).save(target_icon)
        except Exception:
            sips = shutil.which('sips')
            if sips and subprocess.run([sips, '-z', str(size), str(size), str(src_icon), '--out', str(target_icon)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                continue
            shutil.copy2(src_icon, target_icon)
    shutil.copy2(HERE / 'upstream-overlay/motchi-native-build.rs', native / 'build.rs')
    shutil.copy2(HERE / 'upstream-overlay/claude_free_notice.m', native / 'src/claude_free_notice.m')
    config = json.loads((native / 'tauri.conf.json').read_text(encoding="utf-8"))
    version=json.loads((HERE.parent/'plugin.json').read_text(encoding="utf-8"))['version']
    config.update(version=version, productName=LOCK['product'], mainBinaryName=LOCK.get('binary',LOCK['product']), identifier=LOCK['identifier'])
    windows_config=native/'tauri.windows.conf.json'
    if windows_config.exists():
        win=json.loads(windows_config.read_text(encoding='utf-8'));win['identifier']=LOCK['identifier']
        windows_config.write_text(json.dumps(win,indent=2)+'\n',encoding='utf-8')
    config['app']['windows'][0]['title'] = 'Motchi Hub'
    (native / 'tauri.conf.json').write_text(json.dumps(config, indent=2)+'\n', encoding="utf-8")
    caps = native / 'capabilities/default.json'
    replace(caps, '"windows": ["main", "hud-*", "statistics"]',
            '"windows": ["main", "hud-*", "statistics", "motchi-chat-*"]')
    shutil.copy2(HERE / 'upstream-overlay/claude_desktop_usage.rs', destination / 'src/crates/agents/src/claude/desktop_usage.rs')
    copilot_account_identity(destination)
    shutil.copy2(HERE / 'upstream-overlay/claude_desktop_account_tests.rs', destination / 'src/crates/agents/src/claude/motchi_account_tests.rs')
    replace(destination / 'src/crates/agents/src/claude/account_tests.rs',
            'read(&ended).err().as_ref().map(Unread::reason),\n        Some(signed_out)',
            'read(&ended).err().as_ref().map(Unread::reason),\n        Some("Claude\'s desktop session could not authorize the quota request (401). Check the account in Claude, then refresh in Motchi.")')
    with (destination / 'src/crates/agents/src/claude/account_tests.rs').open('a', encoding="utf-8") as out:
        out.write('\ninclude!("motchi_account_tests.rs");\n')
    config['plugins'] = {'updater': {'pubkey': '', 'windows': {'installMode': 'quiet'}}}
    (native / 'tauri.conf.json').write_text(json.dumps(config, indent=2)+'\n', encoding="utf-8")
    for name in ('motchi.rs','motchi_conversation.rs','motchi_accounts.rs','motchi_workbench.rs','motchi_updater.rs'):
        shutil.copy2(HERE / 'upstream-overlay' / name, native / 'src' / name)
    (native / 'src/main.rs').write_text('''#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod motchi;
mod motchi_conversation;
mod motchi_accounts;
mod motchi_workbench;
mod motchi_updater;
fn main() {
    motchi::configure_storage();
    let options=agent_hud_host::HostOptions { canonical_executable: motchi::installed_executable() };
    agent_hud_host::run_with_options(tauri::generate_context!(), Some(std::sync::Arc::new(motchi::Motchi::default())),options);
}
''', encoding="utf-8")
    host = destination / 'src/crates/host/src'
    replace(host / 'instance.rs', 'if same_file(&holder, executable) => Launch::HandOver(path),',
            'if same_file(&holder, executable) || motchi_install_alias(&holder, executable) => Launch::HandOver(path),')
    replace(host / 'instance.rs', '/// Says which copy runs', '''// The installed Mac Hub and its compatibility launcher share one collector.
fn motchi_install_alias(holder: &Path, requested: Option<&Path>) -> bool {
    if !cfg!(target_os = "macos") { return false; }
    let Ok(home) = agent_hud_runtime::home_directory() else { return false; };
    let installed = [
        PathBuf::from("/Applications/Motchi Hub.app/Contents/MacOS/Motchi HUD"),
        PathBuf::from("/Applications/Motchi HUD.app/Contents/MacOS/Motchi HUD"),
        home.join("Applications/Motchi Hub.app/Contents/MacOS/Motchi HUD"),
        home.join("Library/Application Support/Mochi/Motchi HUD.app/Contents/MacOS/Motchi HUD"),
        home.join("Library/Application Support/Mochi/Motchi Hub.app/Contents/MacOS/Motchi HUD"),
    ];
    installed.iter().any(|path| same_file(path, Some(holder)))
        && installed.iter().any(|path| same_file(path, requested))
}

/// Says which copy runs''')
    replace(host / 'lib.rs', 'app.manage(lock.listen(Arc::new(move || auxiliary::show(&handle))));',
            'app.manage(lock.listen(Arc::new(move || {\n                    coordinator::restore_hud(&handle);\n                    auxiliary::show(&handle);\n                })));')
    replace(host / 'lib.rs', '            if shell::reopened(&event) {\n                auxiliary::show(app);',
            '            if shell::reopened(&event) {\n                coordinator::restore_hud(app);\n                auxiliary::show(app);')
    replace(host / 'lib.rs', '            coordinator::start(app.handle())?;\n',
            '            coordinator::start(app.handle())?;\n'
            '            #[cfg(target_os = "linux")]\n'
            '            auxiliary::show(app.handle());\n')
    replace(host / 'coordinator.rs', 'const UPDATE: u8 = 32;',
            'const UPDATE: u8 = 32;\nconst RESTORE_HUD: u8 = 64;')
    replace(host / 'coordinator.rs', '/// The system switched between light and dark.',
            'pub(crate) fn restore_hud(app: &tauri::AppHandle) {\n    wake(app, SCREENS | RESTORE_HUD, |_| {});\n}\n\n/// The system switched between light and dark.')
    replace(host / 'coordinator/worker.rs', 'DISPLAY, SCREENS, SNAPSHOT, UPDATE',
            'DISPLAY, RESTORE_HUD, SCREENS, SNAPSHOT, UPDATE')
    replace(host / 'coordinator/worker.rs', '        if changed & (SNAPSHOT | DISPLAY | SCREENS) != 0 {',
            '        if changed & RESTORE_HUD != 0 { planner.restore(); }\n        if changed & (SNAPSHOT | DISPLAY | SCREENS) != 0 {')
    replace(host / 'hud/plans.rs', '    /// Gives each screen\'s window its plan where the plan changed.',
            '    pub(crate) fn restore(&mut self) { self.configured.clear(); }\n\n    /// Gives each screen\'s window its plan where the plan changed.')
    replace(host.parent / 'Cargo.toml', '"NSLocale", "NSArray", "block2"',
            '"NSLocale", "NSArray", "NSProcessInfo", "block2"')
    replace(host / 'hud/macos.rs', '        native.setCollectionBehavior(\n',
            '''        // Floating HUDs must follow the active app's Stage Manager set.
        let join_apps = if objc2_foundation::NSProcessInfo::processInfo().operatingSystemVersion().majorVersion >= 13 {
            NSWindowCollectionBehavior::CanJoinAllApplications
        } else {
            NSWindowCollectionBehavior::empty()
        };
        native.setCollectionBehavior(
''')
    replace(host / 'hud/macos.rs', '                | NSWindowCollectionBehavior::IgnoresCycle,',
            '                | NSWindowCollectionBehavior::IgnoresCycle\n                | join_apps,')
    shutil.copytree(
        HERE / 'motchi-core',
        destination / 'src/crates/motchi-core',
        ignore=shutil.ignore_patterns('target', '.DS_Store'),
        dirs_exist_ok=True,
    )
    with (native / 'Cargo.toml').open('a', encoding="utf-8") as out:
        out.write('\ntauri-plugin-updater = { version = "=2.10.0" }\n')
        out.write('\nserde_json.workspace = true\nagent-hud-platform.workspace = true\nchrono.workspace = true\nsha2.workspace = true\nmotchi-core = { path = "../../../crates/motchi-core" }\n')
    replace(destination / 'Cargo.lock', 'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",\n "agent-hud-platform",\n "chrono",\n "serde_json",\n "sha2",')
    apply_overlay_patch(destination, 'updater-lock.patch')
    app = destination / 'src/apps/desktop/src'
    replace(app.parent / 'package.json', '    "@agent-hud/ui": "workspace:*",\n',
            '    "@agent-hud/ui": "workspace:*",\n    "@tauri-apps/api": "catalog:",\n    "lucide-react": "catalog:",\n')
    desktop_importer = '''  src/apps/desktop:
    dependencies:
      '@agent-hud/app':
        specifier: workspace:*
        version: link:../../packages/app
      '@agent-hud/ui':
        specifier: workspace:*
        version: link:../../packages/ui
'''
    replace(destination / 'pnpm-lock.yaml', desktop_importer,
            desktop_importer + "      '@tauri-apps/api':\n        specifier: 'catalog:'\n        version: 2.12.4\n"
            + re.search(r"^      lucide-react:\n        specifier: 'catalog:'\n        version: .+\n",
                        (destination / 'pnpm-lock.yaml').read_text(encoding="utf-8"), re.M)[0])
    def link_or_copy(src, dst):
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        if symlink_overlay:
            try:
                os.link(src.resolve(), dst)
                return
            except OSError:
                pass
        shutil.copy2(src, dst)

    link_or_copy(HERE / 'upstream-overlay/Motchi.tsx', app / 'Motchi.tsx')
    for name in ('Workbench.tsx','MotchiLoginGate.tsx','motchi-rpc.ts','motchi-preview-mock.ts','motchi-tokens.css','WorkbenchNavigation.tsx','sidebar-swipe.ts','WorkbenchGalleries.tsx','Orchestra.tsx',
                 'SimpleBotIcon.tsx','MrtAgentMap.tsx','ParallelRunCard.tsx','SpeakingText.tsx','ChatContextMenu.tsx',
                 'agentArtwork.ts','runEventReducer.ts','sendDedupe.ts',
                 'TaskComposer.tsx','TaskProgressCard.tsx','workbench.css','workbench-v3.css','parallel-run.css','antigravity-chat.css','motchi-palette.css'):
        link_or_copy(HERE/'upstream-overlay'/name, app/name)
    ui_mod_dst = app / 'ui-modules'
    if ui_mod_dst.is_symlink():
        ui_mod_dst.unlink()
    ui_mod_dst.mkdir(parents=True, exist_ok=True)
    for item in (HERE / 'upstream-overlay/ui-modules').iterdir():
        if item.is_file():
            link_or_copy(item, ui_mod_dst / item.name)
    shutil.copy2(HERE / 'upstream-overlay/icons/icon.png', app / 'motchi-hub-icon.png')
    bundled_skill_library(app)
    replace(app / 'main.tsx', 'import App from "@agent-hud/app";',
            'import App from "@agent-hud/app";\nimport { MotchiBubbleWindow, MotchiChatWindow, motchiPages } from "./Motchi";\n'
            'import { installPreviewTauriShim } from "./motchi-preview-mock";\n\n'
            'installPreviewTauriShim();\n'
            'const _motchiParams = new URLSearchParams(window.location.search);\n'
            'const _motchiWinMode = _motchiParams.get("window");')
    replace(app / 'main.tsx', '<App />',
            '{_motchiWinMode === "motchi-bubble" ? <MotchiBubbleWindow /> : '
            '_motchiWinMode === "motchi-chat" ? <MotchiChatWindow /> : '
            f'<App productName="Motchi Hub" version="{version}" extensionPages={{motchiPages}} />' + '}')
    ui = destination / 'src/packages/app/src'
    settings_window = ui / 'settings/SettingsWindow.tsx'
    replace(settings_window, 'className="apple-app" data-theme={theme}',
            'className={productName === "Motchi Hub" ? "apple-app motchi-hub-palette" : "apple-app"}\n'
            '          data-theme={theme}')
    statistics_window = ui / 'StatisticsWindow.tsx'
    replace(statistics_window, '  theme,\n  chinese,', '  theme,\n  motchiPalette,\n  chinese,')
    replace(statistics_window, '  theme: "dark" | "light";',
            '  theme: "dark" | "light";\n  motchiPalette?: boolean;')
    replace(statistics_window, 'className="statistics-window" data-theme={theme}',
            'className={motchiPalette ? "statistics-window motchi-hub-palette" : "statistics-window"} data-theme={theme}')
    replace(ui / 'App.tsx', '      <StatisticsWindow\n        snapshot={snapshot}\n        theme={theme}',
            '      <StatisticsWindow\n        snapshot={snapshot}\n'
            '        motchiPalette={productName === "Motchi Hub"}\n'
            '        theme={theme}')
    replace(settings_window, '  const [page, setPage] = useState<Page>("display");',
            '  const [page, setPage] = useState<Page>(() =>\n'
            '    extensionPages.some(item => item.id === "motchi-workbench") ? "motchi-workbench" : "display");\n'
            '  const workbench = page === "motchi-workbench";')
    replace(settings_window, '          <aside className="apple-sidebar">',
            '          {!workbench && <aside className="apple-sidebar">')
    replace(settings_window, '          </aside>', '          </aside>}')
    replace(settings_window, 'page === "agents" ? " is-wide" : ""',
            'workbench ? " is-motchi-workbench" : page === "agents" ? " is-wide" : ""')
    replace(settings_window, '            <div className="settings-header"',
            '            {!workbench && <div className="settings-header"')
    replace(settings_window, '            </div>\n            <div className="settings-scroll">',
            '            </div>}\n            <div className="settings-scroll">')
    shutil.copy2(HERE / 'upstream-overlay/icons/icon.png', ui / 'assets/app-icon.png')
    replace(settings_window, '<img src={appIcon} alt="Agent HUD" width={32} height={32} />',
            '<img src={appIcon} alt="Motchi Hub" className="motchi-glow-icon" width={32} height={32} />')
    shutil.copy2(HERE / 'upstream-overlay/UpdatesPane.tsx', ui / 'settings/UpdatesPane.tsx')
    replace(ui / 'settings/pages.ts', 'Agent HUD updates and beta releases.', 'Motchi Hub releases on GitHub.')
    replace(ui / 'settings/pages.ts', 'Which agents Agent HUD follows, and their accounts.', 'Connect accounts, review usage and history, then configure agents.')
    ext_ts = ui / 'extension.ts'
    ext_src = ext_ts.read_text(encoding='utf-8')
    if '@agent-hud/hud/BotMark' not in ext_src:
        ext_ts.write_text(
            ext_src
            + '\nexport { BotMark, type BotMarkProps } from "@agent-hud/hud/BotMark";\n'
            + 'export { HUDGroundProvider } from "@agent-hud/hud/ground";\n'
            + 'export { RequestActions } from "@agent-hud/hud/RequestActions";\n'
            + 'export type { Approval, IslandEvent, RequestDecision } from "@agent-hud/protocol";\n',
            encoding='utf-8',
        )
    shutil.copy2(HERE / 'upstream-overlay/MotchiDock.tsx', ui / 'MotchiDock.tsx')
    shutil.copy2(HERE / 'upstream-overlay/AgentConnections.tsx', ui / 'settings/agents/AgentConnections.tsx')
    replace(ui / 'settings/agents/AgentWebSignIn.tsx', '{site.signedIn && (', '{site.signedIn && !ended && (')
    shutil.copy2(HERE / 'upstream-overlay/agent-connection-state.ts', ui / 'settings/agents/agent-connection-state.ts')
    shutil.copy2(HERE / 'upstream-overlay/AgentDetail.tsx', ui / 'settings/agents/AgentDetail.tsx')
    shutil.copy2(HERE / 'upstream-overlay/AgentRoles.tsx', ui / 'settings/agents/AgentRoles.tsx')
    agents = ui / 'settings/agents'
    shutil.copy2(HERE / 'upstream-overlay/KimiDesktopConnection.tsx', agents / 'KimiDesktopConnection.tsx')
    replace(agents / 'AgentsPage.tsx', 'import { AgentDetail } from "./AgentDetail";',
            'import { AgentDetail } from "./AgentDetail";\n'
            'import { KimiDesktopConnection, kimiDesktopId } from "./KimiDesktopConnection";')
    replace(agents / 'AgentsPage.tsx', '  const source =',
            '  const showKimiDesktop = selectedID === kimiDesktopId;\n  const source =')
    replace(agents / 'AgentsPage.tsx', '        selected={source?.id}',
            '        selected={showKimiDesktop ? selectedID : source?.id}')
    replace(agents / 'AgentsPage.tsx', '        {source && (',
            '        {showKimiDesktop ? (\n          <KimiDesktopConnection action={action} t={t} />\n        ) : source && (')
    replace(agents / 'AgentList.tsx', 'import type { Text } from "../SettingsPrimitives";',
            'import type { Text } from "../SettingsPrimitives";\n'
            'import { freeLinkLabel } from "./agent-connection-state";\n'
            'import { kimiDesktopId } from "./KimiDesktopConnection";')
    replace(agents / 'AgentList.tsx', '  const found =', '''  const entry = (id: string, name: string) => {
    const { label, detail } = freeLinkLabel(id, t);
    return <span className="agents-list-entry">
      <span className="agents-list-name">{name}</span>
      <span className="agents-list-free-link" id={`free-link-${id}`} title={detail}>{label}</span>
    </span>;
  };
  const found =''')
    replace(agents / 'AgentList.tsx', '      aria-current={provider.id',
            '      aria-label={provider.id === "kimi" ? "Kimi Code" : provider.name}\n'
            '      aria-describedby={`free-link-${provider.id}`}\n      aria-current={provider.id')
    replace(agents / 'AgentList.tsx', '<span className="agents-list-name">{provider.name}</span>',
            '{entry(provider.id, provider.id === "kimi" ? "Kimi Code" : provider.name)}')
    replace(agents / 'AgentList.tsx', '      {found.map(item)}', '''      {found.map(item)}
      <button
        type="button"
        className={`agents-list-item${kimiDesktopId === selected ? " is-selected" : ""}`}
        aria-label="Kimi Desktop"
        aria-describedby={`free-link-${kimiDesktopId}`}
        aria-current={kimiDesktopId === selected ? "true" : undefined}
        onClick={() => select(kimiDesktopId)}
      >
        <HUDLogo source="kimi" size={18} />
        {entry(kimiDesktopId, "Kimi Desktop")}
      </button>''')
    replace(agents / 'agents.css', '  height: 30px;', '  min-height: 40px;')
    replace(agents / 'agents.css', '\n.agents-list-name {', '''
.agents-list-entry {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-width: 0;
  padding-block: 4px;
}
.agents-list-free-link {
  color: var(--muted-foreground);
  font-size: 11px;
  line-height: 14px;
}
.agents-list-name {''')

    shutil.copy2(HERE / 'motion/motchi-pet.js', ui / 'motchi-pet.js')
    meter = destination / 'src/packages/hud/src/usage-meter'
    shutil.copy2(HERE / 'upstream-overlay/UnavailableUsageRing.tsx', meter / 'UnavailableUsageRing.tsx')
    replace(meter / 'mark-usage.tsx', 'import { UsageRing } from "./UsageRing";',
            'import { UsageRing } from "./UsageRing";\nimport { UnavailableUsageRing } from "./UnavailableUsageRing";')
    replace(meter / 'mark-usage.tsx', '  return (\n    <UsageRing',
            '  if (!items.length) return <UnavailableUsageRing size={size} width={ringWidth} light={light}/>;\n  return (\n    <UsageRing')
    replace(ui / 'HUDSurface.tsx', 'import { HUDScene }',
            'import { MotchiDock } from "./MotchiDock";\nimport { HUDScene }')
    shutil.copy2(HERE / 'upstream-overlay/useClaudeDesktopFreeUntil.ts', ui / 'useClaudeDesktopFreeUntil.ts')
    replace(destination / 'src/packages/protocol/src/snapshot.ts', 'export interface Snapshot {',
            'export interface Snapshot {\n  /** Motchi HUD: a Claude Desktop Free-limit banner deadline, in epoch milliseconds. */\n  claudeDesktopFreeUntil?: number | null;')
    replace(ui / 'HUDSurface.tsx', 'import { useHUDPointer }', 'import { useClaudeDesktopFreeUntil } from "./useClaudeDesktopFreeUntil";\nimport { useHUDPointer }')
    replace(ui / 'HUDSurface.tsx', '  const nativePointer = useHUDPointer(screenId);',
            '  const nativePointer = useHUDPointer(screenId);\n  const claudeDesktopFreeUntil = useClaudeDesktopFreeUntil(snapshot);')
    replace(ui / 'HUDSurface.tsx', '      snapshot={snapshot}',
            '      snapshot={{...snapshot, claudeDesktopFreeUntil}}')
    replace(ui / 'HUDSurface.tsx', '    <HUDScene\n', '    <>\n    <MotchiDock edge={dragPreview?.edge ?? shownConfig.edge} mode={dragPreview?.mode ?? shownConfig.mode} geometry={geometry} primary={primary} look={shownConfig} nativePointer={nativePointer} approvals={snapshot.approvals} islandEvents={snapshot.islandEvents?.items} onDecision={decide} />\n    <HUDScene\n')
    # Suppress upstream EndPill bubbles, EndFlights fly-to-bottom animation, and notch wings everywhere — Husky owns approvals/messages.
    replace(destination / 'src/packages/hud/package.json',
            '    "./HUDScene": "./src/HUDScene.tsx",\n',
            '    "./HUDScene": "./src/HUDScene.tsx",\n    "./RequestActions": "./src/RequestActions.tsx",\n')
    # Main Pill shows token/quota usage ONLY; MotchiPillBubble is sole owner of approvals, questions, plans & messages.
    replace(destination / 'src/packages/hud/src/scene/useSceneAlerts.ts',
            '  return {\n'
            '    requests,\n'
            '    news,\n'
            '    request,\n'
            '    event,\n'
            '    glowFlash,\n'
            '    inUsagePanel,\n'
            '    endCounts,\n'
            '  };',
            '  void requests; void request; void event; void glowFlash; void inUsagePanel; void endCounts;\n'
            '  return {\n'
            '    requests: [],\n'
            '    news,\n'
            '    request: undefined,\n'
            '    event: undefined,\n'
            '    glowFlash: null,\n'
            '    inUsagePanel: false,\n'
            '    endCounts: { head: 0, tail: 0 },\n'
            '  };')
    replace(destination / 'src/packages/hud/src/scene/PanelBody.tsx',
            '      <RequestDeliveryNotice\n        delivery={delivery}',
            '      {void delivery}\n      <RequestDeliveryNotice\n        delivery={undefined}')
    replace(ui / 'HUDSurface.tsx',
            '  const [panelCommand, setPanelCommand] = useState<{\n    open: boolean;\n    sequence: number;\n  }>();',
            '  const [panelCommand, setPanelCommand] = useState<{\n    open: boolean;\n    sequence: number;\n  }>();\n'
            '  // Single-Slot Side Stage: collapse Main Pill immediately whenever MotchiPillBubble opens.\n'
            '  useEffect(() => {\n'
            '    if (!isTauri()) return;\n'
            '    const sub = listen<{ visible: boolean; pinned: boolean }>("motchi:bubble-state", ({ payload }) => {\n'
            '      (window as unknown as { __motchiBubbleState?: { visible: boolean; pinned: boolean } }).__motchiBubbleState = payload;\n'
            '      if (payload?.visible) {\n'
            '        setPanelCommand((previous) => ({\n'
            '          open: false,\n'
            '          sequence: (previous?.sequence ?? 0) + 1,\n'
            '        }));\n'
            '      }\n'
            '    });\n'
            '    return () => void sub.then((unlisten) => unlisten());\n'
            '  }, []);')
    replace(destination / 'src/packages/hud/src/ends/DockEnds.tsx',
            '  const hidden = dragging || (notch && cardVisible);',
            '  void dragging; void notch; void cardVisible; const hidden = true;')
    replace(destination / 'src/packages/hud/src/ends/DockEnds.tsx',
            '      <EndFlights',
            '      {!hidden && <EndFlights')
    replace(destination / 'src/packages/hud/src/ends/DockEnds.tsx',
            '        land={ends.land}\n      />',
            '        land={ends.land}\n      />}\n')
    replace(destination / 'src/packages/hud/src/ends/end-geometry.ts',
            '    wings: notch ? wings : { head: 0, tail: 0 },',
            '    wings: (void wings, { head: 0, tail: 0 }), // Husky owns approvals/messages everywhere.')
    replace(ui / 'HUDSurface.tsx', '      flights={flights}\n    />', '      flights={flights}\n    />\n    </>')
    pointer = ui / 'lib/use-hud-pointer.ts'
    pointer.write_text(pointer.read_text(encoding="utf-8").replace('.hud-dock-end"', '.hud-dock-end, .motchi-dock-target, .motchi-notch-agents"'), encoding="utf-8")
    interaction = destination / 'src/packages/hud/src/scene/useHUDInteraction.ts'
    replace(interaction, '    if (dragVisual || dragCandidate.current) return;\n    const bounds',
            '    if (dragVisual || dragCandidate.current) return;\n'
            '    const { x, y } = nativePointer.point;\n'
            '    if (document.elementFromPoint(x, y)?.closest(".motchi-dock-target")) {\n'
            '      // Motchi owns its hover/click surface; agent panel yields cleanly in both Simple & Notch modes.\n'
            '      exited();\n'
            '      return;\n'
            '    }\n'
            '    const motchiState = (window as unknown as { __motchiBubbleState?: { visible?: boolean; pinned?: boolean } }).__motchiBubbleState;\n'
            '    if (motchiState?.pinned) {\n'
            '      // Option A: accidental hover on Main Pill does not open behind a pinned Motchi bubble.\n'
            '      return;\n'
            '    }\n'
            '    const bounds')
    replace(pointer, '  const attributes = new MutationObserver(queue);',
            '  const attributes = new MutationObserver(queue);\n  const sizes = new ResizeObserver(queue);')
    replace(pointer, '    for (const element of document.querySelectorAll(selector))\n      attributes.observe(element, {',
            '    sizes.disconnect();\n    for (const element of document.querySelectorAll(selector)) {\n      sizes.observe(element);\n      attributes.observe(element, {')
    replace(pointer, '        attributeFilter: ["style", "class"],\n      });\n  };',
            '        attributeFilter: ["style", "class"],\n      });\n    }\n  };')
    replace(pointer, '    tree.disconnect();', '    tree.disconnect();\n    sizes.disconnect();')
    replace(pointer, '    let frame = 0;', '    let frame = 0;\n    let retry: ReturnType<typeof setTimeout> | undefined;')
    replace(pointer, '        if (!disposed) console.error("HUD hit region update failed", error);',
            '        if (!disposed) {\n          clearTimeout(retry);\n          retry = setTimeout(report, 250);\n          console.error("HUD hit region update failed", error);\n        }')
    replace(pointer, '      stopObserving();', '      stopObserving();\n      clearTimeout(retry);')
    native_input = destination / 'src/crates/host/src/hud/input.rs'
    replace(native_input, '        let pointer = if window.is_visible().unwrap_or(false) {',
            '        let pointer = if host::shown(&window, state.config.as_ref().is_some_and(|config| config.visible)) {')
    gemini_provider(destination)
    notch_and_quota_marks(destination)
    usage_refresh(destination)
    live_usage_refresh(destination)
    paper_plane_babeltele(destination)
    replace(destination / 'src/packages/protocol/src/settings.ts', '  antigravityCliSettings?: string[];',
            '  antigravityCliSettings?: string[];\n  geminiAgyEnabled?: boolean;')
    core = destination / 'src/crates/core/src'
    replace(core / 'lib.rs', '"antigravityCliSettings":[]', '"antigravityCliSettings":[],"geminiAgyEnabled":true')
    replace(core / 'settings.rs', '            | "readCopilotQuota"',
            '            | "geminiAgyEnabled"\n            | "readCopilotQuota"')
    (destination / 'MOTCHI-MODIFICATIONS.md').write_text(
        'Based on Agent HUD '+revision+' (Apache-2.0). Original licenses/notices retained.\n'
        'Backports Antigravity service discovery from Agent HUD 93ac21c9e89e5ae2e055968c65ef5ba1c4ba26ac.\n'
        'Motchi adds product branding, isolated storage and a companion extension.\n'
        'Restricted Clawd sprite artwork is excluded; provider marks retain their notices.\n'
        'No agent hooks, cross-agent messages or remote service are enabled by preparation.\n', encoding="utf-8")
    # Keep Agent HUD's actual folding/flight renderer; supply missing mailbox ends.
    for name in ('flight-ends.ts','FlightLayer.tsx'):
        shutil.copy2(HERE/'upstream-overlay'/name, destination/'src/packages/hud/src/scene'/name)
    replace(destination/'src/packages/hud/src/HUDScene.tsx',
            '            flights={flights}\n            mode={config.mode}\n',
            '            flights={flights}\n')
    replace(destination/'src/packages/hud/src/HUDScene.tsx',
            '            botLogos={config.botLogos}\n            reduceMotion={reduceMotion}\n',
            '            reduceMotion={reduceMotion}\n')
    settings_assets(destination)
    extension = destination / 'src/crates/host/src/extension.rs'
    replace(extension, 'pub use agent_hud_runtime::{delivery,', 'pub use agent_hud_runtime::{conversation_feed, delivery,')
    shutil.copy2(HERE / 'upstream-overlay/useMotchiConversation.ts', ui / 'useMotchiConversation.ts')
    replace(ui / 'App.tsx', 'import { useHUD }', 'import { useMotchiConversation } from "./useMotchiConversation";\nimport { useHUD }')
    replace(ui / 'App.tsx', 'snapshot: collectedSnapshot,', 'snapshot: rawSnapshot,')
    replace(ui / 'App.tsx', '  const extensionRequest =', '  const collectedSnapshot=useMotchiConversation(rawSnapshot);\n  const extensionRequest =')
    with extension.open('a', encoding="utf-8") as out:
        out.write('\n/// Motchi: use the existing single Settings window and its page delivery.\npub fn show_product_settings(app: &tauri::AppHandle, page: &str) { crate::auxiliary::show_settings_page(app, page.to_owned()); }\n')
    codex_question_receipts(destination)
    apply_overlay_patch(destination, 'antigravity-service-discovery.patch')
    codex_desktop_start(destination)
    tcc_cold_start_isolation(destination)
    conversation_messages(destination)
    idle_wake_delivery_guards(destination)
    hermes_results(destination)
    hud_idle_energy(destination)
    # Remade Motchi Hub Plugins page + scrub all user-visible "Agent HUD" copy to "Motchi Hub"
    shutil.copy2(
        HERE / 'upstream-overlay/AgentPluginsPane.tsx',
        destination / 'src/packages/app/src/settings/AgentPluginsPane.tsx',
    )
    for ui_root in (
        destination / 'src/packages/app/src',
        destination / 'src/packages/hud/src',
        destination / 'src/apps/desktop/src',
        destination / 'src/apps/desktop/index.html',
    ):
        files = [ui_root] if ui_root.is_file() else (
            [p for p in ui_root.rglob('*') if p.suffix in ('.ts', '.tsx', '.html') and p.is_file()]
            if ui_root.is_dir() else []
        )
        for src_file in files:
            if src_file.is_symlink():
                continue
            raw = src_file.read_text(encoding='utf-8')
            updated = raw.replace('Agent HUD', 'Motchi Hub').replace('AgentHud', 'MotchiHub')
            if updated != raw:
                src_file.write_text(updated, encoding='utf-8', newline='\n')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    parser.add_argument('--symlink-overlay', action='store_true')
    args = parser.parse_args()
    print(prepare(args.source.resolve(), args.destination.resolve(), symlink_overlay=args.symlink_overlay))
