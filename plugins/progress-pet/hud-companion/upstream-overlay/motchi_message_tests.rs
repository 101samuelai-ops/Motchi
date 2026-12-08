// Exact original-owner evidence, using upstream's fake transcript and delivery hosts.
#[test]
fn motchi_owner_attests_the_original_turn_without_claiming_task_success() {
    let mut world=World::on();
    let sent=world.send(("claude",CLAUDE),CODEX,"Review this bounded task");
    let id=sent["id"].clone();
    let queued=world.get(&id);
    assert_eq!(queued["turnEvidence"],Value::Null);
    let delivered=world.codex.0.lock().unwrap()[0].text.clone();
    world.transcripts.prompt(CODEX,"original-turn",&delivered);
    world.transcripts.reply(CODEX,"original-turn","This is a partial answer.");
    world.live(CODEX,json!({"turnId":"original-turn","turnStartedAt":"2026-10-22T01:00:00Z","endedAt":"2026-10-22T01:01:00Z"}));
    let ended=world.get(&id); // The first observation may already be done.
    assert_eq!(ended["state"],"done");
    assert_eq!(ended["turnId"],"original-turn");
    assert_eq!(ended["turnEvidence"],json!({"kind":"transcript/turn-ended","messageId":id,"turnId":"original-turn","to":{"client":"codex","sessionId":CODEX}}));
    assert!(ended.get("completionEvidence").is_none());
    world.transcripts.prompt(CODEX,"later-turn","Unrelated work");
    world.transcripts.reply(CODEX,"later-turn","A different answer");
    world.live(CODEX,json!({"turnId":"later-turn","turnStartedAt":"2026-10-22T01:02:00Z","endedAt":"2026-10-22T01:03:00Z"}));
    let later=world.get(&id);
    assert_eq!(later["turnId"],ended["turnId"]);
    assert_eq!(later["turnEvidence"],ended["turnEvidence"]);
}
#[test]
fn motchi_stored_owner_attests_the_original_turn() {
    stored(motchi_owner_attests_the_original_turn_without_claiming_task_success);
}
#[test]
fn motchi_require_idle_and_unknown_state_enforce_idle_after_snapshot() {
    let mut world = World::on();
    world.antigravity();
    world.state(ANTIGRAVITY, "running");
    let running = world.call(
        Some(("codex", CODEX)),
        "send_message",
        json!({"to": ANTIGRAVITY, "text": "Wake running", "requireIdle": true}),
    );
    assert_eq!(running["state"], "refused");

    world.state(ANTIGRAVITY, "unverified");
    let unknown = world.call(
        Some(("codex", CODEX)),
        "send_message",
        json!({"to": ANTIGRAVITY, "text": "Wake unverified", "requireIdle": true}),
    );
    assert_eq!(unknown["state"], "refused");
    assert_eq!(
        world
            .call(Some(("codex", CODEX)), "list_sessions", json!({}))["sessions"]
            .as_array()
            .unwrap()
            .iter()
            .find(|s| s["id"] == ANTIGRAVITY)
            .unwrap()["state"],
        "unknown"
    );

    world.state(ANTIGRAVITY, "idle");
    world.snapshot["approvals"] = json!([{"id":"perm-1","kind":"permission","cascadeId":format!("antigravity:{ANTIGRAVITY}")}]);
    let blocked = world.call(
        Some(("codex", CODEX)),
        "send_message",
        json!({"to": ANTIGRAVITY, "text": "Wake approval", "requireIdle": true}),
    );
    assert_eq!(blocked["state"], "refused");

    world.snapshot["approvals"] = json!([]);
    let ok = world.call(
        Some(("codex", CODEX)),
        "send_message",
        json!({"to": ANTIGRAVITY, "text": "Wake idle", "requireIdle": true}),
    );
    assert_eq!(ok["state"], "queued");
}
