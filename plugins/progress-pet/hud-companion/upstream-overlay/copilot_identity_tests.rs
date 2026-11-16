// The public GitHub profile API rejects Copilot's private API version.
#[test]
fn motchi_profile_uses_public_api_with_the_quota_credential() {
    let host = consenting(
        FakeHost::new("/h")
            .env("GH_TOKEN", "quota-credential")
            .answer(USER, Ok(premium(json!({}))))
            .answer(PROFILE, Ok(json!({"login": "quota-owner", "id": 7}))),
    );
    let reading = read(&host).unwrap();
    assert_eq!(reading.account.as_ref().unwrap()["label"], "quota-owner");
    assert_eq!(reading.quotas[0]["accountId"], reading.account.as_ref().unwrap()["id"]);
    let asked = host.asked.borrow();
    assert_eq!(asked.as_slice(), [
        (USER.into(), Some("token quota-credential".into())),
        (PROFILE.into(), Some("token quota-credential".into())),
    ]);
    let headers = host.headers.borrow();
    let version = |index: usize| headers[index].iter()
        .find(|(name, _)| name.eq_ignore_ascii_case("x-github-api-version"))
        .map(|(_, value)| value.as_str());
    assert_eq!(version(0), Some("2025-04-01"));
    assert_eq!(version(1), Some("2022-11-28"));
}

#[test]
fn motchi_unverified_profile_withholds_quota_without_claiming_signout() {
    for profile in [
        Err(HttpFailure::Status(400)),
        Err(HttpFailure::Status(401)),
        Err(HttpFailure::Status(403)),
        Err(HttpFailure::Unreachable),
        Ok(json!({"login": "local-name-only"})),
        Ok(json!({"login": "invalid", "id": 0})),
    ] {
        let host = consenting(
            FakeHost::new("/h")
                .env("GH_TOKEN", "quota-credential")
                .answer(USER, Ok(premium(json!({}))))
                .answer(PROFILE, profile),
        );
        let failure = read(&host).err().expect("Quota must not be attached to a machine-local fallback");
        assert!(!matches!(failure, Unread::SignedOut(_)));
        assert!(failure.reason().contains("identity"));
        assert_eq!(host.asked.borrow().len(), 2, "Never try another identity after quota success");
    }
}
