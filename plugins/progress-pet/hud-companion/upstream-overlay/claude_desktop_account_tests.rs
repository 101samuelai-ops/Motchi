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
#[test]
fn motchi_free_observation_requires_current_free_org_and_matching_snapshot() {
    let now=chrono::Utc::now().timestamp();
    let saved=json!({"abcd":{"5h":{"plan":"free","usedPercent":63.0,"resetAt":now+3600,"observedAt":now-60}}});
    for (caps,tier,expected) in [(json!(["chat"]),"default_claude_ai",true),(json!(["chat","claude_pro"]),"default_claude_ai",false),(Value::Null,"default_claude_ai",false)] {
        let host=motchi_desktop_response(Ok(json!({"limits":[]})))
            .answer("https://claude.ai/api/account",Ok(json!({"uuid":"user-9","memberships":[{"organization":{"uuid":"abcd","rate_limit_tier":tier,"capabilities":caps}}]})))
            .file("/u/AppData/Mochi/agent-hud/claude-free-observations.json",&saved.to_string());
        let reading=read(&host).unwrap();assert_eq!(!reading.quotas.is_empty(),expected);
        if expected {assert_eq!(reading.quotas[0]["usedPercent"],63.0);assert!(reading.quotas[0]["observedAt"].is_string());}
    }
}

fn motchi_browser_snapshot() -> Value {
    let now=chrono::Utc::now().timestamp();
    json!({"version":2,"status":"connected","plan":"free","account":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","organization":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","verifiedAt":now,"receivedAt":now,"quotaStatus":"reported","windows":{"5h":{"plan":"free","usedPercent":38.0,"resetAt":now+3600,"observedAt":now}}})
}
#[test]
fn motchi_fresh_browser_quota_survives_challenged_or_missing_desktop_session() {
    for host in [FakeHost::new("/u"),motchi_desktop_response(Err(HttpFailure::Challenged))] {
        let host=host.file("/u/AppData/Mochi/agent-hud/claude-browser-account.json",&motchi_browser_snapshot().to_string());
        let reading=read(&host).expect("verified browser source must not require desktop requests");
        assert_eq!(reading.quotas[0]["usedPercent"],38.0);
        assert_eq!(reading.account.unwrap()["id"],legacy_account("Claude","bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa").unwrap());
        assert!(reading.notice.unwrap().contains("browser"));
    }
}
#[test]
fn motchi_browser_identity_without_windows_is_connected_but_unknown() {
    let mut snapshot=motchi_browser_snapshot();snapshot["windows"]=json!({});snapshot["quotaStatus"]=json!("not-reported");
    let host=FakeHost::new("/u").file("/u/AppData/Mochi/agent-hud/claude-browser-account.json",&snapshot.to_string());
    let reading=read(&host).unwrap();assert!(reading.quotas.is_empty());assert!(reading.failure.is_none());
    assert!(reading.notice.unwrap().contains("unavailable"));
}
#[test]
fn motchi_browser_expiry_signout_and_invalid_identity_do_not_bypass_desktop_failure() {
    let now=chrono::Utc::now().timestamp();
    for (key,value) in [("verifiedAt",json!(now-181)),("verifiedAt",json!(now+61)),("status",json!("signed-out")),("plan",json!("pro")),("account",json!("invalid")),("organization",json!("invalid"))] {
        let mut snapshot=motchi_browser_snapshot();snapshot[key]=value;
        let host=motchi_desktop_response(Err(HttpFailure::Challenged)).file("/u/AppData/Mochi/agent-hud/claude-browser-account.json",&snapshot.to_string());
        assert!(read(&host).is_err(),"must reject {key}");
    }
}
#[test]
fn motchi_browser_reset_never_assumes_refill() {
    let mut snapshot=motchi_browser_snapshot();snapshot["windows"]["5h"]["resetAt"]=json!(chrono::Utc::now().timestamp()-1);
    let host=FakeHost::new("/u").file("/u/AppData/Mochi/agent-hud/claude-browser-account.json",&snapshot.to_string());
    assert!(read(&host).unwrap().quotas.is_empty());
}

fn motchi_region_snapshot(at:i64)->Value {
    json!({"version":3,"status":"region-blocked","observedAt":at,"receivedAt":at})
}
#[test]
fn motchi_current_region_block_explains_missing_web_access_without_signout() {
    let now=chrono::Utc::now().timestamp();
    for host in [FakeHost::new("/u"),motchi_desktop_response(Err(HttpFailure::Status(403)))] {
        let host=host.file("/u/AppData/Mochi/agent-hud/claude-browser-availability.json",&motchi_region_snapshot(now).to_string());
        let error=read(&host).err().expect("Current website restriction must remain actionable without an account API");
        assert!(error.reason().contains("region"));
        assert!(!matches!(error,Unread::SignedOut(_)));
    }
}
#[test]
fn motchi_region_notice_keeps_real_quota_and_newer_account_supersedes_it() {
    let now=chrono::Utc::now().timestamp();
    for (blocked_at,has_notice) in [(now,true),(now-1,false)] {
        let host=FakeHost::new("/u")
            .file("/u/AppData/Mochi/agent-hud/claude-browser-account.json",&motchi_browser_snapshot().to_string())
            .file("/u/AppData/Mochi/agent-hud/claude-browser-availability.json",&motchi_region_snapshot(blocked_at).to_string());
        let reading=read(&host).unwrap();
        assert_eq!(reading.quotas[0]["usedPercent"],38.0);
        assert_eq!(reading.notice.unwrap().contains("region"),has_notice);
    }
}
#[test]
fn motchi_region_lease_rejects_expiry_future_invalid_status_and_bad_receipt_time() {
    let now=chrono::Utc::now().timestamp();
    for (key,value) in [("observedAt",json!(now-181)),("observedAt",json!(now+6)),("status",json!("connected")),("receivedAt",json!(now+31)),("version",json!(2))] {
        let mut snapshot=motchi_region_snapshot(now);snapshot[key]=value;
        let host=motchi_desktop_response(Err(HttpFailure::Status(403)))
            .file("/u/AppData/Mochi/agent-hud/claude-browser-availability.json",&snapshot.to_string());
        let error=read(&host).err().unwrap();assert!(error.reason().contains("403"),"must reject {key}");
    }
}
#[test]
fn motchi_region_notice_preserves_failure_kind_and_independent_signout() {
    let now=chrono::Utc::now().timestamp();
    let folder=Folder {path:"/u/.claude".into(),added:false};
    for (host,signed_out,kind) in [
        (FakeHost::new("/u"),false,"failed"),
        (FakeHost::new("/u"),true,"signedOut"),
        (motchi_desktop_response(Err(HttpFailure::Challenged)),true,"signedOut"),
        (motchi_desktop_response(Err(HttpFailure::Challenged)),false,"transient"),
    ] {
        let host=host.file("/u/AppData/Mochi/agent-hud/claude-browser-availability.json",&motchi_region_snapshot(now).to_string());
        let error=from_desktop(&host,&folder,signed_out).unwrap().err().unwrap();
        assert_eq!(error.kind(),kind,"region notice cannot change the existing authentication or retry state");
        assert!(error.reason().contains("region"));
    }
}
