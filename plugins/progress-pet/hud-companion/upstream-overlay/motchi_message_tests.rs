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
