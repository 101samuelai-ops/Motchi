//! Load a newly created Desktop chat before its first turn. The normal thread
//! link establishes Desktop ownership; the wake link alone does not. Only an
//! absent owner or timeout before dispatch may be retried, never a dispatched
//! mutation.
use super::*;
use std::time::Instant;

pub(in crate::delivery) fn desktop_thread_link(uri: &str) -> bool {
    uri.strip_prefix("codex://threads/")
        .is_some_and(|id| id.len() == 36 && valid_uuid(id))
}

pub(in crate::delivery) fn start_created(
    data: &Path,
    runner: &dyn process::ProcessRunner,
    thread: &str,
    request: &StartRequest,
    timeout: Duration,
) -> Result<()> {
    let uri = format!("codex://threads/{thread}");
    if request.provider != Provider::Codex
        || !valid_uuid(&request.request_id)
        || !desktop_thread_link(&uri)
        || timeout.is_zero()
    {
        return Err(Failure::InvalidInput(
            "Invalid new Desktop chat identity".into(),
        ));
    }
    // Opening is deliberately once only. Failure leaves the caller's already
    // created chat ID on its durable uncertain receipt, with no queue fallback.
    runner.open(&uri)?;
    let target = SessionTarget {
        provider: Provider::Codex,
        session_id: thread.into(),
        thread_id: Some(thread.into()),
        parent_id: None,
    };
    let send = SendRequest {
        provider: Provider::Codex,
        session_id: thread.into(),
        request_id: request.request_id.clone(),
        text: request.text.clone(),
        form: PromptForm::default(),
        operation: Operation::Start,
        expected_turn_id: None,
    };
    let deadline = Instant::now() + timeout;
    loop {
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining < Duration::from_millis(2) {
            return Err(Failure::Unavailable(
                "Codex Desktop has not loaded the created chat; no first message was sent".into(),
            ));
        }
        // The existing adapter renews its timeout before mutation. Reserve half
        // the remaining budget for each phase so that the whole wait is bounded.
        let attempt = (remaining / 2).min(Duration::from_secs(5));
        match desktop::deliver(data, &target, &send, thread, attempt) {
            Ok(Some(_)) => return Ok(()),
            // None means socket unavailable or an explicit no-client-found
            // discovery response. For this explicit Start, TimedOut also proves
            // no turn bytes were written: desktop::deliver maps every timeout
            // after its first mutation byte to AcceptanceUncertain. A slow
            // initialize/discovery can therefore retry inside the same deadline.
            Ok(None) | Err(Failure::TimedOut) => std::thread::sleep(
                Duration::from_millis(250).min(deadline.saturating_duration_since(Instant::now())),
            ),
            Err(error) => return Err(error),
        }
    }
}

#[cfg(test)]
#[path = "desktop_start_tests.rs"]
mod tests;
