//! Codex Desktop validates the follower method, then returns its result over IPC.
//! DesktopIpc already correlates requestId; preserve owner and exact turn checks.
use serde_json::Value;
use super::pending::QUESTION_METHOD;

pub(super) fn confirms(receipt: &Value, owner: &str, turn: Option<&str>) -> bool {
    let Some(turn) = turn.filter(|id| !id.is_empty()) else { return false };
    if owner.is_empty() || receipt["handledByClientId"] != owner { return false; }
    let result = &receipt["result"];
    let accepted = match result.get("method") {
        // The older full follower envelope is still supported explicitly.
        Some(method) if method == QUESTION_METHOD => &result["result"]["result"],
        Some(_) => return false,
        // Current Desktop's cQ handler checks a.method, then returns a.result.
        None => &result["result"],
    };
    accepted["turnId"].as_str() == Some(turn)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    fn current() -> Value {
        json!({"type":"response","requestId":"matching-request","resultType":"success",
            "handledByClientId":"owner","result":{"result":{"turnId":"exact-turn"}}})
    }
    #[test]
    fn current_desktop_unwrapped_result_confirms_the_exact_turn() {
        assert!(confirms(&current(), "owner", Some("exact-turn")));
    }
    #[test]
    fn legacy_follower_envelope_is_supported_without_ambiguous_fallback() {
        let mut receipt=current();
        receipt["result"]=json!({"method":QUESTION_METHOD,"result":receipt["result"]});
        assert!(confirms(&receipt,"owner",Some("exact-turn")));
        receipt["result"]["method"]=json!("another-method");
        assert!(!confirms(&receipt,"owner",Some("exact-turn")));
    }
    #[test]
    fn wrong_owner_turn_missing_or_malformed_receipts_stay_unconfirmed() {
        let receipt=current();
        assert!(!confirms(&receipt,"other-owner",Some("exact-turn")));
        assert!(!confirms(&receipt,"owner",Some("other-turn")));
        assert!(!confirms(&receipt,"owner",None));
        assert!(!confirms(&receipt,"owner",Some("")));
        for result in [Value::Null,json!({}),json!({"turnId":"exact-turn"}),
            json!({"result":{"turnId":null}}),json!({"method":"another-method","result":{"turnId":"exact-turn"}})] {
            let mut broken=receipt.clone();broken["result"]=result;
            assert!(!confirms(&broken,"owner",Some("exact-turn")));
        }
    }
}
