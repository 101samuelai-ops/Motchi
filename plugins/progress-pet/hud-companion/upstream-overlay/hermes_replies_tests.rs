use super::*;
use rusqlite::params;
use tempfile::TempDir;

struct Fixture {
    _temp: TempDir,
    db: Connection,
    session: Value,
}
impl Fixture {
    fn new() -> Self {
        let temp = tempfile::tempdir().unwrap();
        let path = temp.path().join("state.db");
        let db = Connection::open(&path).unwrap();
        db.execute_batch("CREATE TABLE sessions (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, parent_session_id TEXT, cwd TEXT);
            CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT,
            tool_call_id TEXT, tool_calls TEXT, tool_name TEXT, timestamp REAL NOT NULL,
            finish_reason TEXT, reasoning TEXT, reasoning_content TEXT,
            active INTEGER DEFAULT 1, compacted INTEGER DEFAULT 0,
            _compressed_summary INTEGER DEFAULT 0);
            CREATE INDEX idx_messages_session_id ON messages(session_id,id);
            INSERT INTO sessions VALUES ('one','cli',NULL,'/fixture/one');
            INSERT INTO sessions VALUES ('other','cli',NULL,'/fixture/other');").unwrap();
        let session = json!({"source":"hermes","id":"hermes:one","cwd":"/fixture/one",
            "logPath":path,"state":"idle","liveFacts":{"outcome":"completed",
            "turnId":"original-turn","turnStartedAt":"2026-11-17T00:00:01Z",
            "endedAt":"2026-11-17T00:00:05Z","requests":[]}});
        Self { _temp: temp, db, session }
    }
    fn message(&self, session: &str, role: &str, text: &str, finish: Option<&str>) {
        self.db.execute("INSERT INTO messages(session_id,role,content,timestamp,finish_reason)
            VALUES (?1,?2,?3,1794873603.25,?4)", params![session,role,text,finish]).unwrap();
    }
}

#[test]
fn exact_completed_top_level_session_yields_literal_answer_with_stable_poll_identity() {
    let f = Fixture::new();
    f.message("one", "user", "First question", None);
    f.message("one", "assistant", "Exact answer 莫奇", Some("stop"));
    f.message("other", "assistant", "PRIVATE OTHER CHAT", Some("stop"));
    let reply = read(&f.session).unwrap().unwrap();
    assert_eq!(reply["text"], "Exact answer 莫奇");
    assert_eq!(reply["key"], "hermes:hermes:one:original-turn");
    assert_eq!(reply["session"], "hermes:one");
    assert_eq!(reply["at"], 1794873603.25);
    assert_eq!(reply["truncated"], false);
    assert_eq!(Some(reply), read(&f.session).unwrap(), "polling must not mint a fresh notification");
}

#[test]
fn assistant_text_cannot_complete_an_active_or_waiting_task() {
    let mut f = Fixture::new();
    f.message("one", "assistant", "Finished earlier", Some("stop"));
    for state in ["running", "waitingOnInput", "unknown"] {
        f.session["state"] = json!(state);
        assert!(read(&f.session).unwrap().is_none());
    }
    f.session["state"] = json!("idle");
    f.session["liveFacts"]["outcome"] = Value::Null;
    assert!(read(&f.session).unwrap().is_none());
    f.session["liveFacts"]["outcome"] = json!("completed");
    f.session["liveFacts"]["requests"] = json!([{"id":"pending-original-owner"}]);
    assert!(read(&f.session).unwrap().is_none());
}

#[test]
fn no_answer_and_newer_unfinished_messages_never_reuse_an_older_answer() {
    for (role, finish) in [("user", None), ("tool", None), ("assistant", None),
                           ("assistant", Some("length")), ("assistant", Some("tool_calls"))] {
        let f = Fixture::new();
        assert!(read(&f.session).unwrap().is_none());
        f.message("one", "assistant", "Old answer", Some("stop"));
        f.message("one", role, "Unfinished current turn", finish);
        assert!(read(&f.session).unwrap().is_none(), "{role} {finish:?}");
    }
}

#[test]
fn tool_calls_and_internal_reasoning_never_become_the_answer() {
    let f = Fixture::new();
    f.message("one", "assistant", "Visible answer", Some("stop"));
    f.db.execute("UPDATE messages SET reasoning='PRIVATE REASONING', reasoning_content='PRIVATE THOUGHT'", []).unwrap();
    assert_eq!(read(&f.session).unwrap().unwrap()["text"], "Visible answer");
    f.db.execute("UPDATE messages SET tool_calls='[{\"name\":\"terminal\"}]'", []).unwrap();
    assert!(read(&f.session).unwrap().is_none());
}

#[test]
fn child_session_wrong_identity_and_wrong_project_are_not_read() {
    let mut f = Fixture::new();
    f.message("one", "assistant", "Only this session", Some("stop"));
    f.session["id"] = json!("hermes:missing");
    assert!(read(&f.session).unwrap().is_none());
    f.session["id"] = json!("hermes:profile:one");
    assert!(read(&f.session).unwrap().is_none());
    f.session["id"] = json!("hermes:one");
    f.session["cwd"] = json!("/fixture/other");
    assert!(read(&f.session).unwrap().is_none());
    f.session["cwd"] = json!("/fixture/one");
    f.db.execute("UPDATE sessions SET parent_session_id='parent' WHERE id='one'", []).unwrap();
    assert!(read(&f.session).unwrap().is_none());
}

#[test]
fn inactive_and_compressed_messages_are_not_visible_answers() {
    let f = Fixture::new();
    f.message("one", "assistant", "Visible answer", Some("stop"));
    f.message("one", "assistant", "Removed draft", Some("stop"));
    f.db.execute("UPDATE messages SET active=0 WHERE content='Removed draft'", []).unwrap();
    f.message("one", "assistant", "Internal summary", Some("stop"));
    f.db.execute("UPDATE messages SET _compressed_summary=1 WHERE content='Internal summary'", []).unwrap();
    assert_eq!(read(&f.session).unwrap().unwrap()["text"], "Visible answer");
}

#[test]
fn bounded_recent_tail_does_not_search_all_history_for_an_answer() {
    let f = Fixture::new();
    f.message("one", "assistant", "Old answer outside bounded tail", Some("stop"));
    for _ in 0..65 {
        f.message("one", "assistant", "Discarded draft", Some("stop"));
    }
    f.db.execute("UPDATE messages SET active=0 WHERE content='Discarded draft'", []).unwrap();
    assert!(read(&f.session).unwrap().is_none());
}

#[test]
fn completed_hook_must_cover_the_answer_timestamp() {
    let mut f = Fixture::new();
    f.message("one", "assistant", "Old turn", Some("stop"));
    f.session["liveFacts"]["turnStartedAt"] = json!("2026-11-17T00:00:04Z");
    assert!(read(&f.session).unwrap().is_none());
    f.session["liveFacts"]["turnStartedAt"] = json!("2026-11-17T00:00:01Z");
    f.session["liveFacts"]["endedAt"] = json!("2026-11-17T00:00:02Z");
    assert!(read(&f.session).unwrap().is_none());
}

#[test]
fn huge_unicode_answer_is_bounded_and_marked_truncated() {
    let f = Fixture::new();
    f.message("one", "assistant", &"莫".repeat(100_000), Some("stop"));
    let reply = read(&f.session).unwrap().unwrap();
    assert_eq!(reply["text"].as_str().unwrap().chars().count(), 12_000);
    assert_eq!(reply["truncated"], true);
}

#[test]
fn missing_database_is_never_created_and_reader_never_changes_rows() {
    let mut f = Fixture::new();
    f.message("one", "assistant", "Answer", Some("stop"));
    let before: i64 = f.db.query_row("PRAGMA data_version", [], |r| r.get(0)).unwrap();
    assert!(read(&f.session).unwrap().is_some());
    let after: i64 = f.db.query_row("PRAGMA data_version", [], |r| r.get(0)).unwrap();
    assert_eq!(after, before);
    let missing = f._temp.path().join("missing/state.db");
    f.session["logPath"] = json!(missing);
    assert!(read(&f.session).is_err());
    assert!(!missing.exists());
}

#[test]
fn profile_session_id_must_match_the_observed_database_profile() {
    let mut f = Fixture::new();
    f.message("one", "assistant", "Profile answer", Some("stop"));
    let profile = f._temp.path().join("profiles/work");
    std::fs::create_dir_all(&profile).unwrap();
    std::fs::copy(f._temp.path().join("state.db"), profile.join("state.db")).unwrap();
    f.session["logPath"] = json!(profile.join("state.db"));
    f.session["id"] = json!("hermes:work:one");
    assert_eq!(read(&f.session).unwrap().unwrap()["text"], "Profile answer");
    f.session["id"] = json!("hermes:other:one");
    assert!(read(&f.session).unwrap().is_none());
}

#[test]
fn snapshot_merge_keeps_one_stable_reply_and_does_not_drop_it_behind_old_results() {
    let f = Fixture::new();
    f.message("one", "assistant", "Current answer", Some("stop"));
    let snapshot = json!({"sessions":[f.session]});
    let mut replies: Vec<Value> = (0..64).map(|n| json!({"key":format!("old-{n}"),"at":1})).collect();
    append(&snapshot, &mut replies);
    assert_eq!(replies.len(), 64);
    assert_eq!(replies[0]["text"], "Current answer");
    let first = replies.clone();
    append(&snapshot, &mut replies);
    assert_eq!(replies, first);
    assert_eq!(replies.iter().filter(|r|r["key"]=="hermes:hermes:one:original-turn").count(), 1);
}

#[test]
fn snapshot_merge_caps_database_sessions_and_preserves_existing_result_on_failure() {
    let f = Fixture::new();
    f.message("one", "assistant", "Must remain outside this poll", Some("stop"));
    let mut sessions = vec![json!({"source":"hermes","state":"running"});32];
    sessions.push(f.session);
    let existing = json!({"key":"original","text":"Preserved result","at":1});
    let mut replies = vec![existing.clone()];
    append(&json!({"sessions":sessions}), &mut replies);
    assert_eq!(replies, vec![existing]);
}
