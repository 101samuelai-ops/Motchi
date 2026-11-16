use super::*;
use crate::delivery::{
    fixtures::StartFixture,
    process::{CommandPlan, ProcessOutput, ProcessRunner},
};
use serde_json::{json, Value};

const THREAD: &str = "11111111-2222-4333-8444-555555555555";
const REQUEST: &str = "22222222-3333-4444-8555-666666666666";

#[derive(Default)]
struct Launch {
    opened: Mutex<Vec<String>>,
    fail: bool,
}
impl ProcessRunner for Launch {
    fn run(&self, _: &CommandPlan) -> Result<ProcessOutput> {
        panic!("a Desktop start must never use a fallback command");
    }
    fn open(&self, uri: &str) -> Result<()> {
        self.opened.lock().unwrap().push(uri.into());
        if self.fail {
            Err(Failure::Unavailable("fixture launch failure".into()))
        } else {
            Ok(())
        }
    }
}
fn request() -> StartRequest {
    StartRequest {
        provider: Provider::Codex,
        request_id: REQUEST.into(),
        text: "Ask the fixture a question".into(),
        folder: String::new(),
        title: Some("Fixture Desktop start".into()),
    }
}

#[test]
fn only_an_exact_uuid_thread_route_extends_the_client_link_allowlist() {
    let link = format!("codex://threads/{THREAD}");
    assert!(desktop_thread_link(&link));
    let (executable, arguments) = process::client_link_opener(&link).unwrap();
    #[cfg(target_os = "macos")]
    {
        assert_eq!(executable, Path::new("/usr/bin/open"));
        assert_eq!(arguments, vec!["-g", &link]);
    }
    #[cfg(not(target_os = "macos"))]
    let _ = (executable, arguments);
    for bad in [
        "codex://threads/".to_owned(),
        "codex://threads/not-a-uuid".to_owned(),
        format!("codex://threads/{THREAD}?message=send"),
        format!("codex://threads/{THREAD}#other"),
        format!("codex://threads/{THREAD}/extra"),
        format!("codex://threads/{{{THREAD}}}"),
        format!("codex://threads/urn:uuid:{THREAD}"),
        format!("codex://threads/{THREAD}\n"),
        format!("https://threads/{THREAD}"),
    ] {
        assert!(!desktop_thread_link(&bad), "{bad}");
        assert!(matches!(
            process::client_link_opener(&bad),
            Err(Failure::InvalidInput(_))
        ));
    }
    // Existing links keep their existing native command and behavior.
    for existing in [
        format!("codex://threads/wake/{THREAD}"),
        format!("claude://resume?session={THREAD}"),
    ] {
        assert_eq!(
            process::client_link_opener(&existing).unwrap(),
            host::link_opener(&existing).unwrap()
        );
    }
}

#[test]
fn invalid_start_identity_never_opens_a_client() {
    let launch = Launch::default();
    let mut wrong = request();
    wrong.provider = Provider::Claude;
    for (thread, request, timeout) in [
        ("other", request(), Duration::from_secs(1)),
        (THREAD, wrong, Duration::from_secs(1)),
        (THREAD, request(), Duration::ZERO),
    ] {
        assert!(matches!(
            start_created(Path::new("/unused"), &launch, thread, &request, timeout),
            Err(Failure::InvalidInput(_))
        ));
    }
    assert!(launch.opened.lock().unwrap().is_empty());
}

#[test]
fn missing_owner_is_bounded_without_queuing_or_reopening() {
    let fixture = StartFixture::new();
    let launch = Launch::default();
    let began = Instant::now();
    let result = start_created(
        &fixture.config().codex_data,
        &launch,
        THREAD,
        &request(),
        Duration::from_millis(30),
    );
    assert!(matches!(result, Err(Failure::Unavailable(_))));
    assert!(began.elapsed() < Duration::from_secs(1));
    assert_eq!(
        *launch.opened.lock().unwrap(),
        vec![format!("codex://threads/{THREAD}")]
    );
}

#[cfg(unix)]
mod ipc {
    use super::*;
    use std::{
        fs,
        io::{Read, Write},
        os::unix::{
            fs::PermissionsExt,
            net::{UnixListener, UnixStream},
        },
        thread,
    };

    fn listener(data: &Path) -> UnixListener {
        fs::create_dir_all(data.join("ipc")).unwrap();
        let listener = UnixListener::bind(data.join("ipc/ipc.sock")).unwrap();
        listener.set_nonblocking(true).unwrap();
        listener
    }
    fn accept(listener: &UnixListener) -> UnixStream {
        let until = Instant::now() + Duration::from_secs(3);
        loop {
            match listener.accept() {
                Ok((socket, _)) => {
                    socket.set_nonblocking(false).unwrap();
                    socket
                        .set_read_timeout(Some(Duration::from_secs(2)))
                        .unwrap();
                    return socket;
                }
                Err(error)
                    if error.kind() == std::io::ErrorKind::WouldBlock && Instant::now() < until =>
                {
                    thread::sleep(Duration::from_millis(5))
                }
                Err(error) => panic!("fixture accept failed: {error}"),
            }
        }
    }
    fn read(socket: &mut UnixStream) -> Value {
        let mut header = [0; 4];
        socket.read_exact(&mut header).unwrap();
        let mut bytes = vec![0; u32::from_le_bytes(header) as usize];
        socket.read_exact(&mut bytes).unwrap();
        serde_json::from_slice(&bytes).unwrap()
    }
    fn respond(socket: &mut UnixStream, request: &Value, fields: Value) {
        let mut response = json!({"type":"response","requestId":request["requestId"],"resultType":"success","handledByClientId":"fixture-owner"});
        response
            .as_object_mut()
            .unwrap()
            .extend(fields.as_object().unwrap().clone());
        let bytes = serde_json::to_vec(&response).unwrap();
        socket
            .write_all(&(bytes.len() as u32).to_le_bytes())
            .unwrap();
        socket.write_all(&bytes).unwrap();
    }
    fn discover(socket: &mut UnixStream, owner: bool) {
        let initialize = read(socket);
        assert_eq!(initialize["method"], "initialize");
        respond(
            socket,
            &initialize,
            json!({"result":{"clientId":"fixture-client"}}),
        );
        let discovery = read(socket);
        assert_eq!(discovery["method"], "thread-owner-discovery");
        assert_eq!(
            discovery["params"],
            json!({"hostId":"local","conversationId":THREAD})
        );
        respond(
            socket,
            &discovery,
            if owner {
                json!({"result":{}})
            } else {
                json!({"resultType":"error","error":"no-client-found"})
            },
        );
    }
    fn mutation(socket: &mut UnixStream) -> Value {
        let send = read(socket);
        assert_eq!(send["method"], "thread-follower-start-turn");
        assert_eq!(send["version"], 2);
        assert_eq!(send["sourceClientId"], "fixture-client");
        assert_eq!(send["targetClientId"], "fixture-owner");
        assert_eq!(
            send["params"],
            json!({"conversationId":THREAD,"turnStart":{"request":{"threadId":THREAD,"clientUserMessageId":format!("agent-hud:{REQUEST}"),"input":[{"type":"text","text":request().text,"text_elements":[]}]},"context":{"inheritThreadSettings":true}}})
        );
        send
    }
    fn no_more_connections(listener: UnixListener) {
        assert!(
            matches!(listener.accept(), Err(error) if error.kind() == std::io::ErrorKind::WouldBlock)
        );
    }

    #[test]
    fn a_missing_owner_then_success_sends_once_through_the_exact_desktop_owner() {
        let fixture = StartFixture::new();
        let data = fixture.config().codex_data;
        let listener = listener(&data);
        let worker = thread::spawn(move || {
            let mut absent = accept(&listener);
            discover(&mut absent, false);
            let mut byte = [0];
            assert_eq!(
                absent.read(&mut byte).unwrap(),
                0,
                "no mutation before an owner exists"
            );
            let mut owned = accept(&listener);
            discover(&mut owned, true);
            let send = mutation(&mut owned);
            respond(
                &mut owned,
                &send,
                json!({"result":{"result":{"turn":{"id":"fixture-turn"}}}}),
            );
            listener
        });
        let launch = Launch::default();
        start_created(&data, &launch, THREAD, &request(), Duration::from_secs(2)).unwrap();
        assert_eq!(launch.opened.lock().unwrap().len(), 1);
        no_more_connections(worker.join().unwrap());
    }

    #[test]
    fn initialize_or_discovery_timeout_retries_only_before_any_turn_bytes() {
        for slow_discovery in [false, true] {
            let fixture = StartFixture::new();
            let data = fixture.config().codex_data;
            let listener = listener(&data);
            let worker = thread::spawn(move || {
                let mut loading = accept(&listener);
                let initialize = read(&mut loading);
                assert_eq!(initialize["method"], "initialize");
                if slow_discovery {
                    respond(
                        &mut loading,
                        &initialize,
                        json!({"result":{"clientId":"fixture-client"}}),
                    );
                    let discovery = read(&mut loading);
                    assert_eq!(discovery["method"], "thread-owner-discovery");
                    assert_eq!(discovery["params"]["conversationId"], THREAD);
                }
                // Withhold this read-only response until its first deadline.
                // The client must close without ever sending a turn mutation.
                let mut byte = [0];
                assert_eq!(loading.read(&mut byte).unwrap(), 0);
                let mut ready = accept(&listener);
                discover(&mut ready, true);
                let send = mutation(&mut ready);
                respond(
                    &mut ready,
                    &send,
                    json!({"result":{"result":{"turn":{"id":"fixture-turn"}}}}),
                );
                listener
            });
            let launch = Launch::default();
            let began = Instant::now();
            start_created(
                &data,
                &launch,
                THREAD,
                &request(),
                Duration::from_millis(1200),
            )
            .unwrap();
            assert!(began.elapsed() < Duration::from_secs(2));
            assert_eq!(launch.opened.lock().unwrap().len(), 1);
            no_more_connections(worker.join().unwrap());
        }
    }

    #[test]
    fn a_timeout_after_turn_bytes_is_uncertain_and_never_retried() {
        let fixture = StartFixture::new();
        let data = fixture.config().codex_data;
        let listener = listener(&data);
        let worker = thread::spawn(move || {
            let mut socket = accept(&listener);
            discover(&mut socket, true);
            mutation(&mut socket);
            // Keep the connection open without acknowledging. The adapter must
            // classify this timeout by whether mutation bytes were written.
            let mut byte = [0];
            assert_eq!(socket.read(&mut byte).unwrap(), 0);
            listener
        });
        let launch = Launch::default();
        let result = start_created(
            &data,
            &launch,
            THREAD,
            &request(),
            Duration::from_millis(1200),
        );
        assert!(matches!(result, Err(Failure::AcceptanceUncertain)));
        assert_eq!(launch.opened.lock().unwrap().len(), 1);
        no_more_connections(worker.join().unwrap());
    }

    #[test]
    fn owner_refusal_expires_without_a_turn_mutation() {
        let fixture = StartFixture::new();
        let data = fixture.config().codex_data;
        let listener = listener(&data);
        let worker = thread::spawn(move || {
            let mut socket = accept(&listener);
            discover(&mut socket, false);
            let mut byte = [0];
            assert_eq!(socket.read(&mut byte).unwrap(), 0);
            listener
        });
        let result = start_created(
            &data,
            &Launch::default(),
            THREAD,
            &request(),
            Duration::from_millis(200),
        );
        assert!(matches!(result, Err(Failure::Unavailable(_))));
        no_more_connections(worker.join().unwrap());
    }

    #[test]
    fn ambiguous_or_rejected_mutations_are_never_retried() {
        for response in [
            None,
            Some(
                json!({"handledByClientId":"other-owner","result":{"result":{"turn":{"id":"fixture-turn"}}}}),
            ),
            Some(json!({"result":{"result":{}}})),
            // This error is retryable only at discovery, never after dispatch.
            Some(json!({"resultType":"error","error":"no-client-found"})),
        ] {
            let fixture = StartFixture::new();
            let data = fixture.config().codex_data;
            let listener = listener(&data);
            let worker = thread::spawn(move || {
                let mut socket = accept(&listener);
                discover(&mut socket, true);
                let send = mutation(&mut socket);
                if let Some(response) = response {
                    respond(&mut socket, &send, response);
                }
                listener
            });
            let launch = Launch::default();
            let result = start_created(&data, &launch, THREAD, &request(), Duration::from_secs(2));
            assert!(
                matches!(
                    result,
                    Err(Failure::AcceptanceUncertain | Failure::Rejected(_))
                ),
                "{result:?}"
            );
            assert_eq!(launch.opened.lock().unwrap().len(), 1);
            no_more_connections(worker.join().unwrap());
        }
    }

    #[test]
    fn a_failed_open_never_connects_or_reopens() {
        let fixture = StartFixture::new();
        let data = fixture.config().codex_data;
        let listener = listener(&data);
        let launch = Launch {
            fail: true,
            ..Launch::default()
        };
        assert!(matches!(
            start_created(&data, &launch, THREAD, &request(), Duration::from_secs(1)),
            Err(Failure::Unavailable(_))
        ));
        assert_eq!(launch.opened.lock().unwrap().len(), 1);
        no_more_connections(listener);
    }

    #[test]
    fn a_persisted_created_chat_is_not_recreated_or_replayed_after_ambiguous_delivery() {
        let fixture = StartFixture::new();
        let mut config = fixture.config();
        config
            .environment
            .insert("PATH".into(), "/usr/bin:/bin".into());
        let script = config.codex_executable.as_ref().unwrap();
        fs::create_dir_all(script.parent().unwrap()).unwrap();
        // This executable only implements a fixture protocol. It does not
        // load Codex, a user's data, or any provider/model credentials.
        fs::write(
            script,
            format!(
                r#"#!/usr/bin/env python3
import json, os, sys
for line in sys.stdin:
    message = json.loads(line)
    method = message.get('method')
    if 'id' not in message: continue
    with open(os.path.join(os.environ['CODEX_HOME'], 'fixture-methods'), 'a') as out:
        out.write(method + '\n')
    if method == 'thread/start': result = {{'thread': {{'id': '{THREAD}'}}}}
    elif method in ('initialize', 'thread/name/set'): result = {{}}
    else: raise RuntimeError('unexpected fixture mutation: ' + str(method))
    print(json.dumps({{'id': message['id'], 'result': result}}), flush=True)
"#
            ),
        )
        .unwrap();
        fs::set_permissions(script, fs::Permissions::from_mode(0o755)).unwrap();
        fixture.install("Codex.app", false, true);
        let listener = listener(&config.codex_data);
        let worker = thread::spawn(move || {
            let mut socket = accept(&listener);
            discover(&mut socket, true);
            mutation(&mut socket);
            // Drop the acknowledgment after the exact first-turn mutation.
            listener
        });
        let launch = Arc::new(Launch::default());
        let mut starts =
            SessionStarts::with_runner(config.clone(), fixture.receipts(), launch.clone()).unwrap();
        starts.set_application_folders(vec![fixture.root.join("Applications")]);
        starts.update_offers(&[]);
        let receipt = starts.start(request()).unwrap();
        assert_eq!(receipt.state, "uncertain");
        assert_eq!(receipt.thread_id.as_deref(), Some(THREAD));
        assert_eq!(receipt.session_id.as_deref(), Some(THREAD));
        let methods = fs::read_to_string(config.codex_data.join("fixture-methods")).unwrap();
        assert_eq!(methods, "initialize\nthread/start\nthread/name/set\n");
        let relaunched =
            SessionStarts::with_runner(config.clone(), fixture.receipts(), launch.clone()).unwrap();
        let saved = relaunched.start(request()).unwrap();
        assert_eq!(saved.state, "uncertain");
        assert_eq!(saved.thread_id, receipt.thread_id);
        assert_eq!(saved.reason, receipt.reason);
        assert_eq!(
            fs::read_to_string(config.codex_data.join("fixture-methods")).unwrap(),
            methods
        );
        assert_eq!(launch.opened.lock().unwrap().len(), 1);
        let mut changed = request();
        changed.text.push_str(" changed");
        assert!(matches!(
            relaunched.start(changed),
            Err(Failure::IdentityConflict)
        ));
        no_more_connections(worker.join().unwrap());
    }
}
