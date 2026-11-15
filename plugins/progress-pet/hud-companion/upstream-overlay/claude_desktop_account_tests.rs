// Authenticated identity survives an absent allowance; refusals do not.
fn motchi_desktop_response(response: Result<Value, HttpFailure>) -> FakeHost {
    let mut host = FakeHost::new("/u")
        .file("/u/AppData/Claude/config.json", &json!({"lastKnownAccountUuid":"user-9"}).to_string())
        .answer("https://claude.ai/api/account", Ok(json!({"uuid":"user-9","email_address":"fixture@example.invalid","memberships":[{"organization":{"uuid":"abcd","rate_limit_tier":"default_claude_pro"}}]})))
        .answer("https://claude.ai/api/organizations/abcd/usage", response);
    host.cookies.insert("Claude|claude.ai|sessionKey".into(), Answer::Found("fixture-session".into()));
    host.cookies.insert("Claude|claude.ai|lastActiveOrg".into(), Answer::Found("abcd".into()));
    host
}
#[test]
fn motchi_signed_in_without_numeric_limits_keeps_account() {
    for body in [json!({}), json!({"five_hour":null,"seven_day":null}), json!({"limits":[]})] {
        let reading=read(&motchi_desktop_response(Ok(body))).unwrap();
        assert_eq!(reading.account.unwrap()["label"],"fixture@example.invalid");
        assert!(reading.quotas.is_empty());
        assert!(reading.failure.is_none());
        assert!(reading.notice.unwrap().contains("Remaining allowance is unavailable"));
    }
}
#[test]
fn motchi_error_payload_is_not_a_connected_empty_allowance() {
    for body in [json!({"error":{"type":"authentication_error"}}),json!([]),Value::Null] {
        assert!(read(&motchi_desktop_response(Ok(body))).is_err());
    }
}
#[test]
fn motchi_refused_desktop_session_does_not_connect_from_local_identity() {
    for code in [401,403] {
        let error=read(&motchi_desktop_response(Err(HttpFailure::Status(code)))).err().unwrap();
        assert!(error.reason().contains(&code.to_string()));
        assert!(!error.reason().contains("engine"));
    }
}
