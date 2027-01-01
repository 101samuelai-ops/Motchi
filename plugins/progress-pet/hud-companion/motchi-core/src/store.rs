//! SQLite WAL persistence compatible with existing Motchi Hub databases
//! (`projects.sqlite3` and `conversations.sqlite3`).
use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub fn now_secs() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs_f64()
}

pub fn default_agents_dir() -> PathBuf {
    for key in ["MOTCHI_AGENTS_DIR", "MOTCHI_WORKBENCH_TEST_ROOT"] {
        if let Ok(explicit) = std::env::var(key) {
            if !explicit.trim().is_empty() {
                return PathBuf::from(explicit);
            }
        }
    }
    #[cfg(target_os = "macos")]
    if let Some(home) = dirs::home_dir() {
        return home.join("Library/Application Support/Mochi/agents");
    }
    #[cfg(target_os = "windows")]
    if let Some(local) = dirs::data_local_dir() {
        return local.join("Motchi/agents");
    }
    dirs::data_dir()
        .unwrap_or_else(|| PathBuf::from("."))
        .join("Motchi/agents")
}

pub fn project_id_for_path(path: &Path) -> String {
    let canonical = fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
    let raw = canonical.to_string_lossy();
    let normalized = raw.strip_prefix(r"\\?\").unwrap_or(&raw);
    let digest = format!("{:x}", Sha256::digest(normalized.as_bytes()));
    digest[..24].to_owned()
}

pub fn validate_text(raw: Option<&Value>, label: &str, max_len: usize) -> Result<String, String> {
    let text = raw
        .and_then(|v| v.as_str())
        .map(str::trim)
        .unwrap_or_default();
    if text.is_empty() {
        return Err(format!("Missing {label}."));
    }
    if text.chars().count() > max_len {
        return Err(format!("{label} exceeds {max_len} characters."));
    }
    Ok(text.to_owned())
}

#[derive(Clone, Debug)]
pub struct MotchiStore {
    pub folder: PathBuf,
    pub projects_db: PathBuf,
    pub conversations_db: PathBuf,
}

impl MotchiStore {
    pub fn open(folder: PathBuf) -> Result<Self, String> {
        fs::create_dir_all(&folder).map_err(|e| format!("Could not create store dir: {e}"))?;
        let store = Self {
            projects_db: folder.join("projects.sqlite3"),
            conversations_db: folder.join("conversations.sqlite3"),
            folder,
        };
        store.init_schemas()?;
        Ok(store)
    }

    pub fn connect_projects(&self) -> Result<Connection, String> {
        let conn = Connection::open(&self.projects_db)
            .map_err(|e| format!("Could not open projects DB: {e}"))?;
        conn.busy_timeout(std::time::Duration::from_secs(5))
            .map_err(|e| e.to_string())?;
        let _ = conn.pragma_update(None, "journal_mode", "WAL");
        let _ = conn.pragma_update(None, "synchronous", "NORMAL");
        let _ = conn.pragma_update(None, "foreign_keys", "ON");
        Ok(conn)
    }

    pub fn connect_conversations(&self) -> Result<Connection, String> {
        let conn = Connection::open(&self.conversations_db)
            .map_err(|e| format!("Could not open conversations DB: {e}"))?;
        conn.busy_timeout(std::time::Duration::from_secs(5))
            .map_err(|e| e.to_string())?;
        let _ = conn.pragma_update(None, "journal_mode", "WAL");
        let _ = conn.pragma_update(None, "synchronous", "NORMAL");
        Ok(conn)
    }

    fn init_schemas(&self) -> Result<(), String> {
        let c = self.connect_projects()?;
        c.execute_batch(
            r#"
            CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS projects(
                id TEXT PRIMARY KEY, path TEXT UNIQUE, name TEXT,
                revision INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL,
                coverage TEXT NOT NULL DEFAULT '{}'
            );
            CREATE TABLE IF NOT EXISTS tasks(
                project TEXT, id TEXT, title TEXT, acceptance TEXT, status TEXT,
                priority TEXT, dependencies TEXT, evidence TEXT,
                manual INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(project, id)
            );
            CREATE TABLE IF NOT EXISTS drafts(
                id TEXT PRIMARY KEY, project TEXT, agent TEXT, conversation TEXT,
                run TEXT, body TEXT, digest TEXT, status TEXT, receipt TEXT, created REAL
            );
            CREATE TABLE IF NOT EXISTS questions(
                id TEXT PRIMARY KEY, project TEXT, name TEXT, question TEXT,
                options TEXT, status TEXT, answer TEXT, expires REAL
            );
            CREATE TABLE IF NOT EXISTS question_routes(
                id TEXT PRIMARY KEY, project TEXT, agent TEXT, conversation TEXT, run TEXT
            );
            CREATE TABLE IF NOT EXISTS companion_messages(
                id TEXT PRIMARY KEY, project TEXT, agent TEXT, body TEXT, created REAL
            );
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS agent_mailboxes(
                id TEXT PRIMARY KEY, project TEXT, agent TEXT,
                conversation TEXT, run TEXT, expires REAL
            );
            CREATE TABLE IF NOT EXISTS paper_planes(
                id TEXT PRIMARY KEY, operation TEXT, project TEXT, sender TEXT,
                recipient TEXT, body TEXT, reply_to TEXT, depth INTEGER,
                digest TEXT, status TEXT, created REAL, UNIQUE(sender, operation)
            );
            CREATE TABLE IF NOT EXISTS paper_plane_wakes(
                plane_id TEXT PRIMARY KEY, project TEXT, recipient TEXT, agent TEXT,
                conversation TEXT, run TEXT, status TEXT, attempts INTEGER NOT NULL DEFAULT 0,
                failure_kind TEXT, wake_message_id TEXT, updated REAL
            );
            CREATE TABLE IF NOT EXISTS paper_plane_wake_grants(
                plane_id TEXT PRIMARY KEY, provenance TEXT, authorized_by TEXT, created REAL
            );
            CREATE TABLE IF NOT EXISTS paper_plane_wake_sessions(
                mailbox_id TEXT PRIMARY KEY, project TEXT, agent TEXT,
                conversation TEXT, run TEXT, provenance TEXT, enrolled_by TEXT,
                enrolled_at REAL, revoked_at REAL
            );
            CREATE TABLE IF NOT EXISTS hub_tasks(
                operation TEXT PRIMARY KEY, project TEXT, title TEXT,
                agent TEXT, purpose TEXT, target TEXT
            );
            CREATE TABLE IF NOT EXISTS workbench_queue(
                id TEXT PRIMARY KEY, target TEXT, body TEXT,
                revision INTEGER, status TEXT, receipt TEXT, created REAL
            );
            CREATE TABLE IF NOT EXISTS workbench_enquiries(
                id TEXT PRIMARY KEY, thread TEXT, question TEXT,
                answer TEXT, status TEXT, created REAL
            );
            CREATE TABLE IF NOT EXISTS hub_workflows(
                id TEXT PRIMARY KEY, project TEXT, request TEXT, data TEXT, updated REAL
            );
            CREATE TABLE IF NOT EXISTS orchestra_teams(
                project TEXT, id TEXT, data TEXT, PRIMARY KEY(project, id)
            );
            CREATE TABLE IF NOT EXISTS group_room_events(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL,
                room_id TEXT NOT NULL,
                project_id TEXT NOT NULL DEFAULT '',
                parent_id TEXT,
                reply_to TEXT,
                speaker TEXT NOT NULL,
                kind TEXT NOT NULL,
                visibility TEXT NOT NULL DEFAULT 'chat',
                body TEXT NOT NULL DEFAULT '',
                content_hash TEXT NOT NULL,
                hop INTEGER NOT NULL DEFAULT 0,
                meta TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS group_room_decisions(
                decision_id TEXT PRIMARY KEY,
                room_id TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                proposed_by TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'proposed',
                superseded_by TEXT,
                reason TEXT NOT NULL DEFAULT '',
                station_event_id TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS group_room_cursors(
                room_id TEXT NOT NULL,
                agent TEXT NOT NULL,
                last_seen_seq INTEGER NOT NULL DEFAULT 0,
                summary_through_seq INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL,
                PRIMARY KEY(room_id, agent)
            );
            CREATE TABLE IF NOT EXISTS group_room_summaries(
                room_id TEXT NOT NULL,
                level INTEGER NOT NULL DEFAULT 1,
                through_seq INTEGER NOT NULL DEFAULT 0,
                summary_text TEXT NOT NULL DEFAULT '',
                token_count INTEGER NOT NULL DEFAULT 0,
                updated_at REAL NOT NULL,
                PRIMARY KEY(room_id, level)
            );
            CREATE TABLE IF NOT EXISTS group_room_gates(
                gate_id TEXT PRIMARY KEY,
                room_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                agent TEXT NOT NULL,
                action_summary TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                answer TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                resolved_at REAL
            );
            CREATE TABLE IF NOT EXISTS orch_runs(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL UNIQUE,
                project_id TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                objective TEXT NOT NULL,
                created_at REAL NOT NULL,
                consumer_generation INTEGER NOT NULL DEFAULT 1,
                legacy INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                coordinator_handle TEXT
            );
            CREATE TABLE IF NOT EXISTS orch_tasks(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL UNIQUE,
                run_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                title TEXT NOT NULL,
                spec TEXT NOT NULL,
                created_at REAL NOT NULL,
                status TEXT NOT NULL,
                active_dispatch_id TEXT,
                worktree_mode TEXT NOT NULL,
                budget_policy_id TEXT,
                notes_json TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS orch_dispatches(
                dispatch_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                role TEXT NOT NULL,
                operation_id TEXT NOT NULL UNIQUE,
                attempt INTEGER NOT NULL,
                created_at REAL NOT NULL,
                status TEXT NOT NULL,
                worktree_lease_id TEXT,
                reply_to TEXT,
                payload_digest TEXT NOT NULL,
                UNIQUE(task_id, attempt)
            );
            CREATE TABLE IF NOT EXISTS orch_gates(
                gate_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                task_id TEXT,
                dispatch_id TEXT,
                agent_id TEXT,
                operation_id TEXT NOT NULL UNIQUE,
                reply_to TEXT,
                question TEXT NOT NULL,
                options_json TEXT NOT NULL,
                created_at REAL NOT NULL,
                status TEXT NOT NULL,
                resolved_answer TEXT,
                resolved_by TEXT,
                resolved_at REAL,
                payload_digest TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orch_receipts(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                receipt_id TEXT NOT NULL UNIQUE,
                project_id TEXT NOT NULL,
                chat_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                task_id TEXT,
                dispatch_id TEXT,
                agent_id TEXT,
                operation_id TEXT NOT NULL,
                reply_to TEXT,
                status TEXT NOT NULL,
                payload_digest TEXT NOT NULL,
                recorded_at REAL NOT NULL,
                paper_plane_id TEXT,
                detail TEXT NOT NULL DEFAULT '',
                UNIQUE(operation_id, status)
            );
            CREATE TABLE IF NOT EXISTS orch_worktree_leases(
                lease_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                dispatch_id TEXT NOT NULL,
                owner_agent_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                worktree_path TEXT NOT NULL,
                base_revision TEXT NOT NULL,
                created_at REAL NOT NULL,
                status TEXT NOT NULL,
                branch_name TEXT
            );
            CREATE TABLE IF NOT EXISTS orch_verification_evidence(
                evidence_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                dispatch_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                verifier_agent_id TEXT NOT NULL,
                worktree_revision TEXT NOT NULL,
                checks_json TEXT NOT NULL,
                passed INTEGER NOT NULL,
                verified_at REAL NOT NULL,
                artifact_refs_json TEXT NOT NULL DEFAULT '[]',
                UNIQUE(task_id, dispatch_id, worktree_revision)
            );
            "#,
        )
        .map_err(|e| format!("Projects schema init failed: {e}"))?;

        let conv = self.connect_conversations()?;
        conv.execute_batch(
            r#"
            CREATE TABLE IF NOT EXISTS chat_memory(
                thread TEXT PRIMARY KEY, memo TEXT NOT NULL DEFAULT '',
                through_seq INTEGER NOT NULL DEFAULT 0,
                revision INTEGER NOT NULL DEFAULT 0, issue TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS chat_turns(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE,
                thread TEXT, request TEXT, question TEXT,
                answer TEXT NOT NULL DEFAULT '', status TEXT,
                result TEXT NOT NULL DEFAULT '{}', replay TEXT,
                created REAL, heartbeat REAL, superseded INTEGER NOT NULL DEFAULT 0,
                UNIQUE(thread, request)
            );
            CREATE TABLE IF NOT EXISTS chat_clears(
                thread TEXT PRIMARY KEY, version INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chat_meta(
                thread TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '',
                pinned INTEGER NOT NULL DEFAULT 0, unread INTEGER NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0, project_id TEXT DEFAULT NULL,
                updated REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS chat_project_threads(
                project_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL,
                agent TEXT NOT NULL DEFAULT 'motchi', updated REAL NOT NULL
            );
            "#,
        )
        .map_err(|e| format!("Conversations schema init failed: {e}"))?;
        Ok(())
    }

    pub fn get_setting(&self, key: &str) -> Result<Option<Value>, String> {
        let c = self.connect_projects()?;
        let raw: Option<String> = c
            .query_row("SELECT value FROM settings WHERE key=?1", [key], |r| r.get(0))
            .optional()
            .map_err(|e| e.to_string())?;
        Ok(raw.and_then(|s| serde_json::from_str(&s).ok()))
    }

    pub fn set_setting(&self, key: &str, value: &Value) -> Result<(), String> {
        let c = self.connect_projects()?;
        let encoded = serde_json::to_string(value).map_err(|e| e.to_string())?;
        c.execute(
            "INSERT INTO settings(key, value) VALUES(?1, ?2) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            params![key, encoded],
        )
        .map_err(|e| e.to_string())?;
        Ok(())
    }

    pub fn list_projects(&self) -> Result<Vec<Value>, String> {
        let c = self.connect_projects()?;
        let mut stmt = c
            .prepare("SELECT id, path, name, revision, updated, coverage FROM projects ORDER BY updated DESC")
            .map_err(|e| e.to_string())?;
        let rows = stmt
            .query_map([], |r| {
                let coverage_raw: String = r.get(5)?;
                let coverage: Value = serde_json::from_str(&coverage_raw).unwrap_or_else(|_| json!({}));
                Ok(json!({
                    "id": r.get::<_, String>(0)?,
                    "path": r.get::<_, String>(1)?,
                    "name": r.get::<_, String>(2)?,
                    "revision": r.get::<_, i64>(3)?,
                    "updated": r.get::<_, f64>(4)?,
                    "coverage": coverage,
                }))
            })
            .map_err(|e| e.to_string())?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row.map_err(|e| e.to_string())?);
        }
        Ok(out)
    }

    pub fn get_project(&self, project_id: &str) -> Result<Value, String> {
        let c = self.connect_projects()?;
        c.query_row(
            "SELECT id, path, name, revision, updated, coverage FROM projects WHERE id=?1",
            [project_id],
            |r| {
                let coverage_raw: String = r.get(5)?;
                let coverage: Value = serde_json::from_str(&coverage_raw).unwrap_or_else(|_| json!({}));
                Ok(json!({
                    "id": r.get::<_, String>(0)?,
                    "path": r.get::<_, String>(1)?,
                    "name": r.get::<_, String>(2)?,
                    "revision": r.get::<_, i64>(3)?,
                    "updated": r.get::<_, f64>(4)?,
                    "coverage": coverage,
                }))
            },
        )
        .optional()
        .map_err(|e| e.to_string())?
        .ok_or_else(|| format!("Unknown project: {project_id}"))
    }

    pub fn register_project(&self, raw_path: Option<&str>, display_name: Option<&str>) -> Result<Value, String> {
        let name_trimmed = display_name.unwrap_or("").trim();
        let (path_buf, proj_name) = if let Some(p) = raw_path.filter(|s| !s.trim().is_empty()) {
            let pb = fs::canonicalize(p).unwrap_or_else(|_| PathBuf::from(p));
            let name = if !name_trimmed.is_empty() {
                name_trimmed.to_owned()
            } else {
                pb.file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or("Project")
                    .to_owned()
            };
            (pb, name)
        } else if !name_trimmed.is_empty() {
            let safe: String = name_trimmed
                .chars()
                .filter(|c| c.is_alphanumeric() || " -_".contains(*c))
                .collect::<String>()
                .trim_matches(|c| c == ' ' || c == '.')
                .to_owned();
            let safe = if safe.is_empty() { "Project".to_owned() } else { safe };
            let base = dirs::home_dir()
                .unwrap_or_else(|| PathBuf::from("."))
                .join("Documents/Motchi Hub");
            let managed = base.join(&safe);
            fs::create_dir_all(&managed).map_err(|e| format!("Could not create project folder: {e}"))?;
            (fs::canonicalize(&managed).unwrap_or(managed), name_trimmed.to_owned())
        } else {
            return Err("Provide a project path or name.".into());
        };

        let id = project_id_for_path(&path_buf);
        let path_str = path_buf.to_string_lossy().to_string();
        let ts = now_secs();
        let c = self.connect_projects()?;
        c.execute(
            "INSERT OR IGNORE INTO roots(path) VALUES(?1)",
            params![path_str],
        )
        .map_err(|e| e.to_string())?;
        c.execute(
            "INSERT INTO projects(id, path, name, revision, updated, coverage)
             VALUES(?1, ?2, ?3, 0, ?4, '{}')
             ON CONFLICT(id) DO UPDATE SET name=excluded.name, updated=excluded.updated",
            params![id, path_str, proj_name, ts],
        )
        .map_err(|e| e.to_string())?;
        self.get_project(&id)
    }

    pub fn unregister_project(&self, project_id: &str) -> Result<Value, String> {
        let id = project_id.trim();
        if id.is_empty() {
            return Err("Provide a project id.".into());
        }
        let proj_like = format!("project:{id}:%");
        let group_like = format!("group:{id}:%");

        let c = self.connect_projects()?;
        let path: Option<String> = c
            .query_row("SELECT path FROM projects WHERE id=?1", params![id], |r| r.get(0))
            .optional()
            .map_err(|e| e.to_string())?;
        c.execute("DELETE FROM projects WHERE id=?1", params![id])
            .map_err(|e| e.to_string())?;
        if let Some(p) = path {
            c.execute("DELETE FROM roots WHERE path=?1", params![p])
                .map_err(|e| e.to_string())?;
        }
        // Purge all Motchi Hub metadata linked to this project (never touches files on disk).
        for sql in [
            "DELETE FROM tasks WHERE project=?1",
            "DELETE FROM drafts WHERE project=?1",
            "DELETE FROM questions WHERE project=?1",
            "DELETE FROM hub_tasks WHERE project=?1",
            "DELETE FROM hub_workflows WHERE project=?1",
            "DELETE FROM orchestra_teams WHERE project=?1",
        ] {
            c.execute(sql, params![id]).map_err(|e| e.to_string())?;
        }
        c.execute(
            "DELETE FROM group_room_events WHERE project_id=?1 OR room_id LIKE ?2 OR room_id LIKE ?3",
            params![id, proj_like, group_like],
        )
        .map_err(|e| e.to_string())?;
        for sql in [
            "DELETE FROM group_room_decisions WHERE room_id LIKE ?1 OR room_id LIKE ?2",
            "DELETE FROM group_room_cursors WHERE room_id LIKE ?1 OR room_id LIKE ?2",
            "DELETE FROM group_room_summaries WHERE room_id LIKE ?1 OR room_id LIKE ?2",
            "DELETE FROM group_room_gates WHERE room_id LIKE ?1 OR room_id LIKE ?2",
        ] {
            c.execute(sql, params![proj_like, group_like])
                .map_err(|e| e.to_string())?;
        }
        for sql in [
            "DELETE FROM orch_runs WHERE project_id=?1",
            "DELETE FROM orch_tasks WHERE project_id=?1",
            "DELETE FROM orch_dispatches WHERE project_id=?1",
            "DELETE FROM orch_gates WHERE project_id=?1",
            "DELETE FROM orch_receipts WHERE project_id=?1",
        ] {
            c.execute(sql, params![id]).map_err(|e| e.to_string())?;
        }
        drop(c);

        if let Some(Value::Object(mut groups)) = self.get_setting("project_groups")? {
            if groups.remove(id).is_some() {
                self.set_setting("project_groups", &Value::Object(groups))?;
            }
        }

        let conv = self.connect_conversations()?;
        conv.execute("DELETE FROM chat_project_threads WHERE project_id=?1", params![id])
            .map_err(|e| e.to_string())?;
        // Delete dependent thread tables before chat_meta (subquery depends on chat_meta.project_id).
        for sql in [
            "DELETE FROM chat_turns WHERE thread LIKE ?1 OR thread LIKE ?2 OR thread IN (SELECT thread FROM chat_meta WHERE project_id=?3)",
            "DELETE FROM chat_memory WHERE thread LIKE ?1 OR thread LIKE ?2 OR thread IN (SELECT thread FROM chat_meta WHERE project_id=?3)",
            "DELETE FROM chat_clears WHERE thread LIKE ?1 OR thread LIKE ?2 OR thread IN (SELECT thread FROM chat_meta WHERE project_id=?3)",
        ] {
            conv.execute(sql, params![proj_like, group_like, id])
                .map_err(|e| e.to_string())?;
        }
        conv.execute(
            "DELETE FROM chat_meta WHERE project_id=?1 OR thread LIKE ?2 OR thread LIKE ?3",
            params![id, proj_like, group_like],
        )
        .map_err(|e| e.to_string())?;

        Ok(json!({ "id": id, "removed": true }))
    }

    pub fn task_progress(&self) -> Result<Value, String> {
        let c = self.connect_projects()?;
        let mut stmt = c
            .prepare("SELECT project, id, title, status, priority FROM tasks ORDER BY rowid DESC LIMIT 100")
            .map_err(|e| e.to_string())?;
        let mut items: Vec<Value> = Vec::new();
        let rows = stmt
            .query_map([], |r| {
                let status: String = r.get(3)?;
                let done = matches!(status.as_str(), "done" | "completed" | "verified");
                Ok(json!({
                    "projectId": r.get::<_, String>(0)?,
                    "id": r.get::<_, String>(1)?,
                    "title": r.get::<_, String>(2)?,
                    "summary": r.get::<_, String>(2)?,
                    "status": status,
                    "priority": r.get::<_, Option<String>>(4)?.unwrap_or_default(),
                    "agent": "motchi",
                    "percent": if done { 100 } else { 0 },
                    "stale": false,
                }))
            })
            .map_err(|e| e.to_string())?;
        for row in rows {
            items.push(row.map_err(|e| e.to_string())?);
        }
        Ok(Value::Array(items))
    }

    pub fn list_questions(&self) -> Result<Vec<Value>, String> {
        let c = self.connect_projects()?;
        let mut stmt = c
            .prepare("SELECT q.id, q.project, q.name, q.question, q.options, q.status, q.answer, q.expires, COALESCE(r.agent, 'Connected agent') FROM questions q LEFT JOIN question_routes r ON r.id=q.id WHERE q.status='open' ORDER BY q.expires ASC LIMIT 50")
            .map_err(|e| e.to_string())?;
        let rows = stmt
            .query_map([], |r| {
                let options_raw: String = r.get(4)?;
                let options: Vec<String> = serde_json::from_str(&options_raw).unwrap_or_default();
                let option_objs: Vec<Value> = options.iter().map(|o| json!({"label": o})).collect();
                let qtext: String = r.get(3)?;
                Ok(json!({
                    "id": r.get::<_, String>(0)?,
                    "project": r.get::<_, String>(1)?,
                    "project_name": r.get::<_, Option<String>>(2)?,
                    "title": r.get::<_, Option<String>>(2)?,
                    "question": qtext,
                    "options": options,
                    "status": r.get::<_, String>(5)?,
                    "answer": r.get::<_, Option<String>>(6)?,
                    "expires": r.get::<_, Option<f64>>(7)?,
                    "source": r.get::<_, String>(8)?,
                    "questions": [{"answerKey": "answer", "question": qtext, "options": option_objs}],
                }))
            })
            .map_err(|e| e.to_string())?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row.map_err(|e| e.to_string())?);
        }
        Ok(out)
    }

    pub fn list_drafts(&self) -> Result<Vec<Value>, String> {
        let c = self.connect_projects()?;
        let mut stmt = c
            .prepare("SELECT id, project, agent, conversation, run, body, digest, status, receipt, created FROM drafts ORDER BY created DESC LIMIT 60")
            .map_err(|e| e.to_string())?;
        let rows = stmt
            .query_map([], |r| {
                let receipt_raw: Option<String> = r.get(8)?;
                let receipt: Value = receipt_raw
                    .as_deref()
                    .and_then(|s| serde_json::from_str(s).ok())
                    .unwrap_or_else(|| json!({}));
                Ok(json!({
                    "id": r.get::<_, String>(0)?,
                    "project": r.get::<_, String>(1)?,
                    "agent": r.get::<_, String>(2)?,
                    "conversation": r.get::<_, String>(3)?,
                    "run": r.get::<_, String>(4)?,
                    "body": r.get::<_, String>(5)?,
                    "digest": r.get::<_, Option<String>>(6)?,
                    "status": r.get::<_, String>(7)?,
                    "receipt": receipt,
                    "created": r.get::<_, f64>(9)?,
                }))
            })
            .map_err(|e| e.to_string())?;
        let mut out = Vec::new();
        for row in rows {
            out.push(row.map_err(|e| e.to_string())?);
        }
        Ok(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn unregister_project_cleans_hub_metadata_and_keeps_disk_and_other_projects() {
        let root = std::env::temp_dir().join(format!("motchi-unreg-test-{}", uuid::Uuid::new_v4().simple()));
        let dir_a = root.join("proj-a");
        let dir_b = root.join("proj-b");
        let store_root = root.join("store");
        fs::create_dir_all(&dir_a).unwrap();
        fs::create_dir_all(&dir_b).unwrap();
        fs::create_dir_all(&store_root).unwrap();
        fs::write(dir_a.join("keep.txt"), "safe").unwrap();

        let store = MotchiStore::open(store_root).unwrap();
        let pa = store.register_project(dir_a.to_str(), Some("Alpha")).unwrap();
        let pb = store.register_project(dir_b.to_str(), Some("Beta")).unwrap();
        let id_a = pa["id"].as_str().unwrap();
        let id_b = pb["id"].as_str().unwrap();

        store
            .set_setting(
                "project_groups",
                &json!({
                    id_a: [{"id": "main", "name": "Main Group"}],
                    id_b: [{"id": "main", "name": "Main Group"}]
                }),
            )
            .unwrap();

        {
            let c = store.connect_projects().unwrap();
            c.execute("INSERT INTO orchestra_teams(project, id, data) VALUES(?1, 'coding', '{}')", params![id_a]).unwrap();
            c.execute("INSERT INTO orchestra_teams(project, id, data) VALUES(?1, 'coding', '{}')", params![id_b]).unwrap();
            c.execute(
                "INSERT INTO group_room_decisions(decision_id, room_id, title, proposed_by, station_event_id, updated_at) VALUES('d1', ?1, 'T1', 'motchi', 'e1', 1.0)",
                params![format!("project:{id_a}:main")],
            ).unwrap();
            c.execute(
                "INSERT INTO group_room_decisions(decision_id, room_id, title, proposed_by, station_event_id, updated_at) VALUES('d2', ?1, 'T2', 'motchi', 'e2', 1.0)",
                params![format!("project:{id_b}:main")],
            ).unwrap();
        }
        {
            let conv = store.connect_conversations().unwrap();
            let linked = "chat-linked-a";
            conv.execute(
                "INSERT INTO chat_meta(thread, title, project_id, updated) VALUES(?1, 'Linked A', ?2, 1.0)",
                params![linked, id_a],
            ).unwrap();
            conv.execute(
                "INSERT INTO chat_turns(id, thread, request, question, answer, status, created, heartbeat) VALUES('t1', ?1, 'r1', 'hi', 'yo', 'done', 1.0, 1.0)",
                params![format!("project:{id_a}:main")],
            ).unwrap();
            conv.execute(
                "INSERT INTO chat_turns(id, thread, request, question, answer, status, created, heartbeat) VALUES('t2', ?1, 'r2', 'hi', 'yo', 'done', 1.0, 1.0)",
                params![linked],
            ).unwrap();
            conv.execute(
                "INSERT INTO chat_turns(id, thread, request, question, answer, status, created, heartbeat) VALUES('t3', ?1, 'r3', 'hi', 'yo', 'done', 1.0, 1.0)",
                params![format!("project:{id_b}:main")],
            ).unwrap();
            conv.execute("INSERT INTO chat_memory(thread, memo) VALUES(?1, 'memo-a')", params![format!("project:{id_a}:main")]).unwrap();
            conv.execute("INSERT INTO chat_memory(thread, memo) VALUES(?1, 'memo-b')", params![format!("project:{id_b}:main")]).unwrap();
            conv.execute(
                "INSERT INTO chat_project_threads(project_id, thread_id, agent, updated) VALUES(?1, 'th-a', 'motchi', 1.0)",
                params![id_a],
            ).unwrap();
            conv.execute(
                "INSERT INTO chat_project_threads(project_id, thread_id, agent, updated) VALUES(?1, 'th-b', 'motchi', 1.0)",
                params![id_b],
            ).unwrap();
        }

        let res = store.unregister_project(id_a).unwrap();
        assert_eq!(res["removed"], json!(true));
        // Disk files untouched
        assert!(dir_a.join("keep.txt").exists());
        // Other project preserved, deleted project purged
        let groups = store.get_setting("project_groups").unwrap().unwrap();
        assert!(groups.get(id_a).is_none());
        assert!(groups.get(id_b).is_some());

        let c = store.connect_projects().unwrap();
        let count_a: i64 = c.query_row("SELECT COUNT(*) FROM orchestra_teams WHERE project=?1", params![id_a], |r| r.get(0)).unwrap();
        let count_b: i64 = c.query_row("SELECT COUNT(*) FROM orchestra_teams WHERE project=?1", params![id_b], |r| r.get(0)).unwrap();
        let dec_a: i64 = c.query_row("SELECT COUNT(*) FROM group_room_decisions WHERE decision_id='d1'", [], |r| r.get(0)).unwrap();
        let dec_b: i64 = c.query_row("SELECT COUNT(*) FROM group_room_decisions WHERE decision_id='d2'", [], |r| r.get(0)).unwrap();
        assert_eq!((count_a, count_b, dec_a, dec_b), (0, 1, 0, 1));

        let conv = store.connect_conversations().unwrap();
        let turns_a: i64 = conv.query_row("SELECT COUNT(*) FROM chat_turns WHERE id IN ('t1','t2')", [], |r| r.get(0)).unwrap();
        let turns_b: i64 = conv.query_row("SELECT COUNT(*) FROM chat_turns WHERE id='t3'", [], |r| r.get(0)).unwrap();
        let meta_a: i64 = conv.query_row("SELECT COUNT(*) FROM chat_meta WHERE project_id=?1", params![id_a], |r| r.get(0)).unwrap();
        let mem_a: i64 = conv.query_row("SELECT COUNT(*) FROM chat_memory WHERE memo='memo-a'", [], |r| r.get(0)).unwrap();
        let mem_b: i64 = conv.query_row("SELECT COUNT(*) FROM chat_memory WHERE memo='memo-b'", [], |r| r.get(0)).unwrap();
        let pt_a: i64 = conv.query_row("SELECT COUNT(*) FROM chat_project_threads WHERE project_id=?1", params![id_a], |r| r.get(0)).unwrap();
        let pt_b: i64 = conv.query_row("SELECT COUNT(*) FROM chat_project_threads WHERE project_id=?1", params![id_b], |r| r.get(0)).unwrap();
        assert_eq!((turns_a, turns_b, meta_a, mem_a, mem_b, pt_a, pt_b), (0, 1, 0, 0, 1, 0, 1));
        let _ = fs::remove_dir_all(&root);
    }
}
