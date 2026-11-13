// Included in the upstream Desktop adapter tests: real framed Unix IPC, fake owner.
#[test]
fn motchi_question_reply_confirms_current_desktop_and_rejects_wrong_identity() {
    for variant in ["current", "legacy", "wrong-owner", "wrong-turn", "wrong-method"] {
        let temporary = tempfile::Builder::new().prefix("").tempdir().unwrap();
        let directory=temporary.path().join("q");fs::create_dir_all(directory.join("ipc")).unwrap();
        let listener=UnixListener::bind(directory.join("ipc/ipc.sock")).unwrap();
        let requests=Requests::default();
        let mut observer=CodexDesktopObserver::start(directory,requests.clone(),Arc::new(|| {})).unwrap();
        let (go,ready)=std::sync::mpsc::channel();
        let worker=thread::spawn(move || {
            let (mut stream,_)=listener.accept().unwrap();stream.set_read_timeout(Some(Duration::from_secs(4))).unwrap();
            let init=read(&mut stream);response(&mut stream,&init,json!({"clientId":"stream-client"}));
            let discovery=read(&mut stream);response(&mut stream,&discovery,json!({}));
            assert_eq!(read(&mut stream)["params"]["following"],true);
            let mut state=snapshot(vec![]);
            state["turnHistory"]=json!({"kind":"canonical","history":{"islands":[{"entries":[{"value":"key"}]}],"entitiesByKey":{"key":{"turnId":"turn-fixture","status":"inProgress","items":[{"type":"agentMessage","id":"question","questions":[{"title":"Which universities?","options":[]}]}]}}}});
            send(&mut stream,json!({"type":"broadcast","method":"thread-stream-state-changed","version":11,"sourceClientId":"owner","params":{"hostId":"local","conversationId":THREAD,"change":{"type":"snapshot","revision":1,"conversationState":state}}}));
            let (mut answer,_)=listener.accept().unwrap();answer.set_read_timeout(Some(Duration::from_secs(4))).unwrap();
            let init=read(&mut answer);response(&mut answer,&init,json!({"clientId":"answer-client"}));
            let discovery=read(&mut answer);response(&mut answer,&discovery,json!({}));
            let mutation=read(&mut answer);
            assert_eq!(mutation["method"],pending::QUESTION_METHOD);assert_eq!(mutation["targetClientId"],"owner");
            let words=mutation["params"]["input"][0]["text"].as_str().unwrap();
            assert!(words.contains("Could you compare both?"));assert!(words.contains("questionItemId"));
            let turn=if variant=="wrong-turn" {"another-turn"} else {"turn-fixture"};
            let result=if variant=="legacy" || variant=="wrong-method" {
                json!({"method":if variant=="wrong-method" {"another-method"} else {pending::QUESTION_METHOD},"result":{"result":{"turnId":turn}}})
            } else {json!({"result":{"turnId":turn}})};
            send(&mut answer,json!({"type":"response","requestId":mutation["requestId"],"resultType":"success","handledByClientId":if variant=="wrong-owner" {"someone-else"} else {"owner"},"result":result}));
            ready.recv_timeout(Duration::from_secs(4)).unwrap();
        });
        observer.update_sessions(&[json!({"id":THREAD,"source":AGENT.id,"state":"running","navigationTarget":{"kind":"codex-thread","id":THREAD}})]);
        wait(|| requests.views(crate::hooks::now_ms()).len()==1);
        let card=requests.views(crate::hooks::now_ms())[0].clone();
        let id=card["id"].as_str().unwrap();let key=card["questions"][0]["answerKey"].as_str().unwrap();
        requests.answer(id,&json!({"kind":"answer","answers":{key:{"custom":"Could you compare both?"}}}),crate::hooks::now_ms()).unwrap();
        let expected=if variant=="current" || variant=="legacy" {"confirmed"} else {"uncertain"};
        wait(|| requests.deliveries(crate::hooks::now_ms()).iter().any(|r|r["id"]==id&&r["state"]==expected));
        assert!(requests.answer(id,&json!({"kind":"answer","answers":{key:{"custom":"Do not replay"}}}),crate::hooks::now_ms()).is_err());
        go.send(()).unwrap();worker.join().unwrap();observer.stop();
    }
}
