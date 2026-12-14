//! Private question/message bridge. Existing HUD owners perform delivery.
use agent_hud_host::extension::HostContext;
use agent_hud_host::extension::conversation_feed::{Batch, ConversationSink, Fact, Kind, Role};
use serde_json::{json, Value};
use std::{collections::HashMap, fs, io::{BufRead, BufReader, Read, Write}, path::PathBuf,
    sync::{Arc, Mutex, atomic::{AtomicBool,AtomicUsize,Ordering}}, time::{Duration,SystemTime,UNIX_EPOCH}};

#[cfg_attr(not(unix), allow(dead_code))]
struct ConnectionSlot(Arc<AtomicUsize>);
impl Drop for ConnectionSlot {fn drop(&mut self){self.0.fetch_sub(1,Ordering::AcqRel);}}

fn now()->f64 {SystemTime::now().duration_since(UNIX_EPOCH).map(|d|d.as_secs_f64()).unwrap_or(0.)}
fn save(path:&PathBuf,value:&Value)->Result<(),String>{
    let temp=path.with_extension("tmp");
    fs::write(&temp,serde_json::to_vec(value).map_err(|e|e.to_string())?).map_err(|e|e.to_string())?;
    #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;fs::set_permissions(&temp,fs::Permissions::from_mode(0o600)).map_err(|e|e.to_string())?;}
    fs::rename(temp,path).map_err(|e|e.to_string())
}
pub fn ownership(root:&PathBuf)->Value {
    let value=fs::read(root.join("motchi-conversation-owner.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok());
    match value {Some(mut v) if v["owner"]=="motchi"&&v["expires"].as_f64().is_some_and(|e|e>now()&&e<=now()+4.)=>{v["active"]=json!(true);v},_=>json!({"active":false,"requests":[],"completed":[]})}
}
pub(crate) fn checked<'a>(snapshot:&'a Value,body:&Value)->Result<&'a Value,String>{
    let expected=&body["expected"];
    let card=snapshot["approvals"].as_array().and_then(|rows|rows.iter().find(|r|r["id"]==expected["id"]))
        .ok_or("This request is no longer waiting")?;
    if card!=expected||card["kind"]!="question"||card["answersQuestion"]!=true{return Err("This question changed or cannot be answered through Motchi".into());}
    let answers=body["answers"].as_object().ok_or("Answers are required")?;
    let questions=card["questions"].as_array().ok_or("Questions are unavailable")?;
    if questions.is_empty()||questions.len()!=answers.len()||questions.iter().any(|q|q["answerKey"].as_str().is_none_or(|k|!answers.contains_key(k))){return Err("Answer every question in this request".into());}
    Ok(card)
}
#[cfg_attr(not(target_os = "macos"), allow(dead_code))]
pub fn start(host:HostContext,root:PathBuf,stop:Arc<AtomicBool>)->Result<(),String>{
    #[cfg(unix)] {
        use std::os::unix::{fs::{MetadataExt, PermissionsExt}, io::AsRawFd, net::{UnixListener,UnixStream}};
        #[repr(C)]
        struct PollFd {
            fd: std::os::raw::c_int,
            events: std::os::raw::c_short,
            revents: std::os::raw::c_short,
        }
        #[cfg(target_os = "macos")]
        type Nfds = std::os::raw::c_uint;
        #[cfg(not(target_os = "macos"))]
        type Nfds = std::os::raw::c_ulong;
        const POLLIN: std::os::raw::c_short = 0x0001;
        unsafe extern "C" {
            fn poll(fds: *mut PollFd, nfds: Nfds, timeout: std::os::raw::c_int) -> std::os::raw::c_int;
        }
        fs::create_dir_all(&root).map_err(|e|e.to_string())?;
        let path=root.join("motchi-conversation.sock");
        if path.is_symlink(){return Err("Invalid conversation socket".into());}
        if path.exists(){if UnixStream::connect(&path).is_ok(){return Err("Conversation bridge already runs".into());}fs::remove_file(&path).map_err(|e|e.to_string())?;}
        let listener=UnixListener::bind(&path).map_err(|e|e.to_string())?;
        fs::set_permissions(&path,fs::Permissions::from_mode(0o600)).map_err(|e|e.to_string())?;
        listener.set_nonblocking(true).map_err(|e|e.to_string())?;
        let bound_identity=fs::symlink_metadata(&path).ok().map(|m|(m.dev(),m.ino()));
        let active=Arc::new(AtomicUsize::new(0));
        std::thread::spawn(move||{
            let mut pfd = PollFd { fd: listener.as_raw_fd(), events: POLLIN, revents: 0 };
            while !stop.load(Ordering::Acquire){
                pfd.revents = 0;
                let ready = unsafe { poll(&mut pfd, 1 as Nfds, 500) };
                if ready == 0 { continue; }
                if ready < 0 {
                    if std::io::Error::last_os_error().kind() == std::io::ErrorKind::Interrupted { continue; }
                    std::thread::sleep(Duration::from_millis(50));
                    continue;
                }
                let (mut stream,_)=match listener.accept(){
                    Ok(v)=>v,
                    Err(e) if e.kind()==std::io::ErrorKind::WouldBlock=>continue,
                    Err(_)=>{std::thread::sleep(Duration::from_millis(50));continue}
                };
                if active.fetch_add(1,Ordering::AcqRel)>=16{active.fetch_sub(1,Ordering::AcqRel);continue;}
                let slot=ConnectionSlot(active.clone());let host=host.clone();let root=root.clone();
                // Original-client delivery can wait for IPC. Keep snapshots and
                // question ownership responsive on separate bounded connections.
                std::thread::spawn(move||{
                let _slot=slot;
                // BSD/macOS accepts inherit O_NONBLOCK from the listener. A
                // large card otherwise writes only the first socket buffer.
                if stream.set_nonblocking(false).is_err(){return;}
                let _=stream.set_read_timeout(Some(Duration::from_secs(2)));let _=stream.set_write_timeout(Some(Duration::from_secs(2)));
                let result=(||->Result<Value,String>{
                    let mut line=String::new();BufReader::new((&stream).take(131073)).read_line(&mut line).map_err(|_|"Conversation read failed")?;
                    if line.len()>131072||!line.ends_with('\n'){return Err("Invalid conversation request".into());}
                    let body:Value=serde_json::from_str(&line).map_err(|_|"Invalid conversation request")?;
                    let snapshot=(host.snapshot)()?;
                    match body["action"].as_str(){
                        Some("snapshot")=>{
                            let cards:Vec<Value>=snapshot["approvals"].as_array().into_iter().flatten().filter(|q|q["kind"]=="question").take(100).cloned().collect();
                            let sessions:Vec<Value>=snapshot["sessions"].as_array().into_iter().flatten().take(100).map(|s|json!({"id":s["id"],"source":s["source"],"vendorName":s["vendorName"],"cwd":s["cwd"],"title":s["title"],"state":s["state"],"model":s["model"]})).collect();
                            let saved=fs::read(root.join("motchi-agent-replies.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).unwrap_or(json!({}));
                            let replies:Vec<Value>=saved["replies"].as_object().into_iter().flat_map(|r|r.values()).take(64).cloned().collect();
                            let completions:Vec<Value>=snapshot["islandEvents"]["items"].as_array().into_iter().flatten().filter(|e|e["kind"]=="completion").cloned().collect();
                            let notices:Vec<Value>=snapshot["islandEvents"]["items"].as_array().into_iter().flatten().filter(|e|e["kind"]!="completion").take(100).cloned().collect();
                            Ok(json!({"questions":cards,"sessions":sessions,"replies":replies,"completions":completions,"notices":notices,"deliveries":snapshot["requestDeliveries"]}))
                        },
                        Some("messages")=>{
                            let name=body["method"].as_str().ok_or("Message method required")?;
                            if !["list_sessions","send_message","start_session","get_message"].contains(&name){return Err("Unsupported message action".into());}
                            // This fixed local sender represents the user's Motchi composer.
                            // Never impersonate an observed agent or accept a caller identity.
                            (host.query)("motchi_message",json!({"name":name,"arguments":body["arguments"],
                                "caller":{"client":"motchi","sessionId":"motchi-user"}}))
                        },
                        Some("answer")=>{let card=checked(&snapshot,&body)?;match (host.answer)(card["id"].as_str().ok_or("Request id unavailable")?,json!({"kind":"answer","answers":body["answers"]})){Ok(_)=>Ok(json!({"accepted":true})),Err(error)=>Ok(json!({"error":error,"uncertain":true}))}},
                        _=>Err("Only ordinary questions can be answered here".into())
                    }
                })();
                let value=result.unwrap_or_else(|error|json!({"error":error}));
                if let Ok(mut bytes)=serde_json::to_vec(&value){bytes.push(b'\n');let _=stream.write_all(&bytes);}
                });
            }
            if let Some((dev, ino)) = bound_identity {
                if fs::symlink_metadata(&path).ok().is_some_and(|m| m.dev() == dev && m.ino() == ino) {
                    let _=fs::remove_file(&path);
                }
            }
        });
    }
    Ok(())
}

pub struct Replies {path:PathBuf, state:Mutex<Value>, started:f64}
impl Replies {
    pub fn summary(&self,source:&str)->Value{
        let Ok(state)=self.state.lock() else {return json!({"results":0,"lastReplyAt":null});};
        let rows:Vec<&Value>=state["replies"].as_object().into_iter().flat_map(|r|r.values()).filter(|r|r["source"]==source).collect();
        let latest=rows.iter().filter_map(|r|r["at"].as_f64()).filter(|v|v.is_finite()).reduce(f64::max);
        json!({"results":rows.len(),"lastReplyAt":latest})
    }
    pub fn new(root:PathBuf)->Self{
        let path=root.join("motchi-agent-replies.json");
        let mut state=fs::read(&path).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).filter(Value::is_object).unwrap_or(json!({}));
        for key in ["positions","replies"] {if !state[key].is_object(){state[key]=json!({});}}
        state["pending"]=json!({});
        Self{path,state:Mutex::new(state),started:now()}
    }
}
impl ConversationSink for Replies {
    fn positions(&self)->Result<HashMap<PathBuf,u64>,String>{
        let s=self.state.lock().map_err(|_|"Reply store unavailable")?;
        Ok(s["positions"].as_object().into_iter().flatten().filter_map(|(k,v)|Some((PathBuf::from(k),v.as_u64()?))).collect())
    }
    fn deliver(&self,batch:Batch)->Result<(),String>{
        let mut stored=self.state.lock().map_err(|_|"Reply store unavailable")?;
        let mut s=stored.clone();
        let key=format!("{}:{}",batch.source,batch.session);
        for fact in batch.facts {
            match fact {
                Fact::Item(item) if item.role==Role::Assistant&&item.kind==Kind::Text=>{
                    // Only display newly observed replies; historical catch-up stays silent.
                    if item.at_ms.is_some_and(|t|t as f64/1000.>=self.started){
                        s["pending"][&key]=json!({"turn":item.turn,"text":item.text.chars().take(12000).collect::<String>(),"truncated":item.text.chars().count()>12000,"item":item.id,"at":now()});
                    }
                },
                Fact::TurnEnded{turn,at_ms,outcome} if outcome.as_deref()==Some("completed")=>{
                    if s["pending"][&key]["turn"]==turn&&at_ms.is_some_and(|t|t as f64/1000.>=self.started){
                        s["replies"][&key]=json!({"key":format!("{key}:{turn}"),"session":batch.session,"source":batch.source,"turn":turn,"text":s["pending"][&key]["text"],"truncated":s["pending"][&key]["truncated"],"at":now()});
                    }
                    s["pending"].as_object_mut().map(|r|r.remove(&key));
                },_=>{}
            }
        }
        s["positions"][batch.path.to_string_lossy().as_ref()]=json!(batch.end_offset);
        for field in ["pending","replies"] {
            while s[field].as_object().map_or(0,|m|m.len())>64 {
                let key=s[field].as_object().unwrap().iter().min_by(|(ak,a),(bk,b)| {
                    a["at"].as_f64().unwrap_or(0.).total_cmp(&b["at"].as_f64().unwrap_or(0.)).then_with(||ak.cmp(bk))
                }).unwrap().0.clone();
                s[field].as_object_mut().unwrap().remove(&key);
            }
        }
        save(&self.path,&s)?;
        *stored=s;
        Ok(())
    }
}

#[cfg(test)] mod tests {
    use super::*;
    #[test] fn new_result_survives_when_its_chat_sorts_before_the_history_limit() {
        use agent_hud_host::extension::conversation_feed::Item;
        let root=std::env::temp_dir().join(format!("motchi-recent-{}-{}",std::process::id(),(now()*1e6) as u64));
        fs::create_dir_all(&root).unwrap();let replies=Replies::new(root.clone());
        {
            let mut state=replies.state.lock().unwrap();
            for index in 0..64 { state["replies"][format!("codex:z{index:02}")]=json!({"key":format!("old-{index}"),"at":index+1}); }
        }
        let at=((replies.started+1.)*1000.) as i64;
        replies.deliver(Batch{source:"codex".into(),session:"a-new".into(),path:root.join("new-chat"),end_offset:17,facts:vec![
            Fact::Item(Item{turn:Some("new-turn".into()),id:"reply".into(),order:1,role:Role::Assistant,kind:Kind::Text,text:"Newest answer".into(),at_ms:Some(at)}),
            Fact::TurnEnded{turn:"new-turn".into(),at_ms:Some(at),outcome:Some("completed".into())}]}).unwrap();
        let restored=Replies::new(root.clone());let state=restored.state.lock().unwrap();
        assert_eq!(state["replies"]["codex:a-new"]["text"],"Newest answer");
        assert_eq!(state["replies"].as_object().unwrap().len(),64);
        assert!(state["replies"].get("codex:z00").is_none());
        assert_eq!(state["positions"][root.join("new-chat").to_string_lossy().as_ref()],17);
        fs::remove_dir_all(root).unwrap();
    }
    #[test] fn incoming_summary_keeps_agents_separate_without_exposing_messages(){
        use agent_hud_host::extension::conversation_feed::Item;
        let root=std::env::temp_dir().join(format!("motchi-incoming-{}-{}",std::process::id(),(now()*1e6) as u64));
        fs::create_dir_all(&root).unwrap();let replies=Replies::new(root.clone());let at=((replies.started+1.)*1000.) as i64;
        for source in ["codex","copilot","cursor"] {
            replies.deliver(Batch{source:source.into(),session:"same-id".into(),path:root.join(source),end_offset:1,facts:vec![
                Fact::Item(Item{turn:Some("t".into()),id:"a".into(),order:1,role:Role::Assistant,kind:Kind::Text,text:format!("private {source} answer"),at_ms:Some(at)}),
                Fact::TurnEnded{turn:"t".into(),at_ms:Some(at),outcome:Some("completed".into())}]}).unwrap();
        }
        assert_eq!(replies.summary("copilot")["results"],1);assert_eq!(replies.summary("unknown")["results"],0);
        assert!(!replies.summary("copilot").to_string().contains("private"));
        let restored=Replies::new(root.clone());assert_eq!(restored.summary("cursor")["results"],1);
        fs::remove_dir_all(root).unwrap();
    }
    #[test] fn ordinary_answers_keep_the_exact_request(){
        let q=json!({"id":"q","kind":"question","answersQuestion":true,"sessionId":"chat-a","questions":[{"answerKey":"a"},{"answerKey":"b"}]});
        let s=json!({"approvals":[q.clone()]});let mut b=json!({"expected":q,"answers":{"a":{"custom":"one"},"b":{"custom":"two"}}});
        assert!(checked(&s,&b).is_ok());b["expected"]["sessionId"]=json!("chat-b");assert!(checked(&s,&b).is_err());
        b["expected"]=s["approvals"][0].clone();b["answers"].as_object_mut().unwrap().remove("b");assert!(checked(&s,&b).is_err());
        let p=json!({"id":"q","kind":"permission","answersQuestion":true,"questions":[]});assert!(checked(&json!({"approvals":[p.clone()]}),&json!({"expected":p,"answers":{}})).is_err());
    }
    #[test] fn completed_replies_are_new_and_storage_is_transactional(){
        use agent_hud_host::extension::conversation_feed::Item;
        let root=std::env::temp_dir().join(format!("motchi-replies-{}-{}",std::process::id(),(now()*1e6) as u64));
        let replies=Replies::new(root.clone());
        let time=((replies.started+1.)*1000.) as i64;
        let batch=|at|Batch{source:"codex".into(),session:"chat".into(),path:root.join("fixture"),end_offset:55,facts:vec![
            Fact::Item(Item{turn:Some("turn".into()),id:"answer".into(),order:1,role:Role::Assistant,kind:Kind::Text,text:"The result".into(),at_ms:Some(at)}),
            Fact::TurnEnded{turn:"turn".into(),at_ms:Some(at),outcome:Some("completed".into())}]};
        assert!(replies.deliver(batch(time)).is_err());assert!(replies.positions().unwrap().is_empty());
        fs::create_dir_all(&root).unwrap();
        replies.deliver(batch(0)).unwrap();assert!(replies.state.lock().unwrap()["replies"].as_object().unwrap().is_empty());
        replies.deliver(batch(time)).unwrap();
        assert_eq!(replies.state.lock().unwrap()["replies"]["codex:chat"]["text"],"The result");
        let restored=Replies::new(root.clone());assert_eq!(restored.positions().unwrap()[&root.join("fixture")],55);
        assert_eq!(restored.state.lock().unwrap()["replies"]["codex:chat"]["key"],"codex:chat:turn");
        fs::remove_dir_all(root).unwrap();
    }
    #[cfg(unix)]
    #[test] fn large_snapshots_survive_macos_socket_backpressure(){
        use std::os::unix::net::UnixStream;
        let root=PathBuf::from(format!("/tmp/motchi-socket-{}-{}",std::process::id(),(now()*1e6) as u64));
        let large="x".repeat(100_000);
        let snapshot=json!({"approvals":[{"id":"q","kind":"question","input":large}],"sessions":[]});
        let host=HostContext{snapshot:Arc::new(move||Ok(snapshot.clone())),query:Arc::new(|_,_|Err("unused".into())),
            answer:Arc::new(|_,_|panic!("Snapshot must never send an answer")),publish:Arc::new(|_|{}),update:Arc::new(|_|{})};
        let stop=Arc::new(AtomicBool::new(false));start(host,root.clone(),Arc::clone(&stop)).unwrap();
        let mut stream=UnixStream::connect(root.join("motchi-conversation.sock")).unwrap();
        stream.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
        stream.write_all(b"{\"action\":\"snapshot\"}\n").unwrap();
        // Force the writer to fill its first buffer before the client drains it.
        std::thread::sleep(Duration::from_millis(80));
        let mut line=String::new();BufReader::new(stream).read_line(&mut line).unwrap();
        assert!(line.ends_with('\n'));assert_eq!(serde_json::from_str::<Value>(&line).unwrap()["questions"][0]["input"].as_str().unwrap().len(),100_000);
        stop.store(true,Ordering::Release);std::thread::sleep(Duration::from_millis(100));fs::remove_dir_all(root).unwrap();
    }
    #[cfg(unix)]
    #[test] fn slow_message_owner_does_not_block_question_snapshots(){
        use std::os::unix::net::UnixStream;
        let root=PathBuf::from(format!("/tmp/motchi-slow-{}-{}",std::process::id(),(now()*1e6) as u64));
        let (entered,ready)=std::sync::mpsc::channel();let (release,wait)=std::sync::mpsc::channel();let wait=Mutex::new(wait);
        let host=HostContext{snapshot:Arc::new(||Ok(json!({"approvals":[{"id":"q","kind":"question"}]}))),
            query:Arc::new(move|_,_|{entered.send(()).unwrap();let _=wait.lock().unwrap().recv_timeout(Duration::from_secs(3));Ok(json!({"state":"queued"}))}),
            answer:Arc::new(|_,_|panic!("Read-only fixture")),publish:Arc::new(|_|{}),update:Arc::new(|_|{})};
        let stop=Arc::new(AtomicBool::new(false));start(host,root.clone(),stop.clone()).unwrap();
        let mut slow=UnixStream::connect(root.join("motchi-conversation.sock")).unwrap();
        slow.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
        writeln!(slow,"{}",json!({"action":"messages","method":"send_message","arguments":{}})).unwrap();
        ready.recv_timeout(Duration::from_secs(2)).unwrap();
        let mut snapshot=UnixStream::connect(root.join("motchi-conversation.sock")).unwrap();
        snapshot.set_read_timeout(Some(Duration::from_millis(750))).unwrap();
        writeln!(snapshot,"{}",json!({"action":"snapshot"})).unwrap();
        let mut line=String::new();BufReader::new(snapshot).read_line(&mut line).unwrap();
        assert_eq!(serde_json::from_str::<Value>(&line).unwrap()["questions"][0]["id"],"q");
        release.send(()).unwrap();line.clear();BufReader::new(slow).read_line(&mut line).unwrap();
        assert_eq!(serde_json::from_str::<Value>(&line).unwrap()["state"],"queued");
        stop.store(true,Ordering::Release);std::thread::sleep(Duration::from_millis(100));fs::remove_dir_all(root).unwrap();
    }
    #[cfg(unix)]
    #[test] fn messages_share_the_host_owner_and_cannot_impersonate_an_agent(){
        use std::os::unix::net::UnixStream;
        let root=PathBuf::from(format!("/tmp/motchi-messages-{}-{}",std::process::id(),(now()*1e6) as u64));
        let calls=Arc::new(std::sync::Mutex::new(Vec::new()));let captured=calls.clone();
        let host=HostContext{snapshot:Arc::new(||Ok(json!({}))),query:Arc::new(move|method,params|{
            assert_eq!(method,"motchi_message");captured.lock().unwrap().push(params);Ok(json!({"id":"message","state":"queued"}))}),
            answer:Arc::new(|_,_|panic!("Messages must not decide permissions")),publish:Arc::new(|_|{}),update:Arc::new(|_|{})};
        let stop=Arc::new(AtomicBool::new(false));start(host,root.clone(),stop.clone()).unwrap();
        let request=|body:Value|{
            let mut stream=UnixStream::connect(root.join("motchi-conversation.sock")).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(3))).unwrap();
            writeln!(stream,"{}",body).unwrap();let mut line=String::new();BufReader::new(stream).read_line(&mut line).unwrap();
            serde_json::from_str::<Value>(&line).unwrap()
        };
        let result=request(json!({"action":"messages","method":"send_message","arguments":{"to":"exact-chat","text":"More detail?"},"caller":{"client":"codex","sessionId":"forged"}}));
        assert_eq!(result["state"],"queued");
        let sent=calls.lock().unwrap()[0].clone();assert_eq!(sent["arguments"]["to"],"exact-chat");
        assert_eq!(sent["caller"],json!({"client":"motchi","sessionId":"motchi-user"}));
        assert!(request(json!({"action":"messages","method":"answer_request","arguments":{}}))["error"].is_string());
        assert_eq!(calls.lock().unwrap().len(),1);
        stop.store(true,Ordering::Release);std::thread::sleep(Duration::from_millis(100));fs::remove_dir_all(root).unwrap();
    }

}
