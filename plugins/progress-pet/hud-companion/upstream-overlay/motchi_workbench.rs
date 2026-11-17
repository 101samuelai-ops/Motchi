//! Cross-platform text workbench. Original HUD owners retain native deliveries.
use agent_hud_host::extension::HostContext;
use serde_json::{json, Value};
use std::{fs, io::{Read, Write}, process::{Command, Stdio}, sync::mpsc, time::{Duration, Instant}};
use tauri::Manager;

pub fn worker(app: &tauri::AppHandle, method: &str, params: Value) -> Result<Value,String> {
    let root=app.path().resource_dir().map_err(|_|"Application resources unavailable")?;
    let executable=root.join("motchi-workbench").join(if cfg!(windows){"motchi-workbench.exe"}else{"motchi-workbench"});
    if !executable.is_file(){return Err("The workbench component is missing. Install the complete paired Motchi package.".into());}
    let mut command=Command::new(executable);
    command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    #[cfg(windows)] {use std::os::windows::process::CommandExt;command.creation_flags(0x08000000);}
    let mut child=command.spawn().map_err(|_|"Could not start the Motchi workbench")?;
    let input=serde_json::to_vec(&json!({"method":method,"params":params})).map_err(|_|"Invalid workbench request")?;
    let mut stdin=child.stdin.take().ok_or("Workbench input unavailable")?;
    if stdin.write_all(&input).and_then(|_|stdin.write_all(b"\n")).is_err(){let _=child.kill();let _=child.wait();return Err("Workbench connection ended".into());}
    drop(stdin);
    let stdout=child.stdout.take().ok_or("Workbench output unavailable")?;
    let (send,receive)=mpsc::channel();
    std::thread::spawn(move||{let mut bytes=Vec::new();let result=stdout.take(4_000_001).read_to_end(&mut bytes).map(|_|bytes);let _=send.send(result);});
    let deadline=Instant::now()+Duration::from_secs(if method=="enquire"{210}else{20});
    loop {
        if child.try_wait().map_err(|_|"Workbench process unavailable")?.is_some(){break;}
        if Instant::now()>=deadline {let _=child.kill();let _=child.wait();return Err("Workbench did not confirm. Your saved draft remains; do not resend an uncertain message.".into());}
        std::thread::sleep(Duration::from_millis(30));
    }
    let bytes=receive.recv_timeout(Duration::from_secs(2)).map_err(|_|"Workbench response unavailable")?.map_err(|_|"Workbench read failed")?;
    if bytes.len()>4_000_000{return Err("Workbench response too large".into());}
    let result:Value=serde_json::from_slice(&bytes).map_err(|_|"Workbench response incomplete")?;
    if let Some(error)=result["error"].as_str(){return Err(error.to_owned());}
    Ok(result["result"].clone())
}

fn message(host:&HostContext,name:&str,args:Value)->Result<Value,String>{
    (host.query)("motchi_message",json!({"name":name,"arguments":args,"caller":{"client":"motchi","sessionId":"motchi-user"}}))
}

pub fn request(app:&tauri::AppHandle, host:&HostContext, params:Value)->Result<Value,String>{
    let action=params["action"].as_str().ok_or("Choose a workbench action")?;
    let mut args=params["arguments"].clone();
    match action {
        "snapshot"=>{
            let mut result=worker(app,"snapshot",json!({}))?;
            let snapshot=(host.snapshot)()?;
            result["nativeQuestions"]=Value::Array(snapshot["approvals"].as_array().into_iter().flatten().filter(|q|q["kind"]=="question").cloned().collect());
            result["sessions"]=snapshot["sessions"].clone();
            result["notices"]=snapshot["islandEvents"]["items"].clone();
            result["targets"]=message(host,"list_sessions",json!({})).unwrap_or_else(|e|json!({"error":e}));
            let root=crate::motchi::support()?.join("agent-hud");
            result["replies"]=fs::read(root.join("motchi-agent-replies.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).unwrap_or(json!({}))["replies"].clone();
            Ok(result)
        },
        "answer"=>{
            let snapshot=match (host.snapshot)(){Ok(value)=>value,Err(error)=>return Ok(json!({"accepted":false,"delivery":"not_submitted","error":error}))};
            let card=match crate::motchi_conversation::checked(&snapshot,&args){Ok(card)=>card,Err(error)=>return Ok(json!({"accepted":false,"delivery":"not_submitted","error":error}))};
            match (host.answer)(card["id"].as_str().ok_or("Question identity missing")?,json!({"kind":"answer","answers":args["answers"]})){
                Ok(_)=>Ok(json!({"accepted":true})),Err(_)=>Ok(json!({"accepted":false,"delivery":"uncertain","error":"Answer delivery is unconfirmed. Your text is retained; check the request before sending again."}))
            }
        },
        "send"=>{
            // Claim is persisted before any side effect. A crash never replays it.
            let draft=worker(app,"claim",args)?;
            let receipt=if draft["target"]["kind"]=="mailbox" {
                worker(app,"send_mailbox",json!({"draft":draft})).unwrap_or_else(|error|json!({"state":"uncertain","reason":error}))
            } else {
                message(host,"send_message",json!({"to":draft["target"]["id"],"text":draft["text"]}))
                    .unwrap_or_else(|_|json!({"state":"uncertain","reason":"Delivery was not confirmed. Do not automatically retry."}))
            };
            worker(app,"receipt",json!({"id":draft["id"],"receipt":receipt}))
        },
        "refresh_receipt"=>{
            let state=worker(app,"snapshot",json!({}))?;
            let row=state["queue"].as_array().and_then(|rows|rows.iter().find(|r|r["id"]==args["id"])).ok_or("Message unavailable")?;
            if row["target"]["kind"]=="mailbox" {return worker(app,"refresh_receipt",args);}
            let id=row["receipt"]["id"].as_str().ok_or("No confirmed message identity; this send cannot be retried automatically")?;
            let receipt=message(host,"get_message",json!({"id":id}))?;
            worker(app,"receipt",json!({"id":row["id"],"receipt":receipt}))
        },
        "enquire"=>{args["sessions"]=(host.snapshot)()?["sessions"].clone();worker(app,action,args)},
        "draft"|"edit"|"cancel"|"register"|"reply"|"roles"|"cancel_enquiry"|"confirm_work"|"discard_work"=>worker(app,action,args),
        _=>Err("Unsupported workbench action".into())
    }
}

pub fn available(app:&tauri::AppHandle)->bool{
    app.path().resource_dir().is_ok_and(|root|root.join("motchi-workbench").join(if cfg!(windows){"motchi-workbench.exe"}else{"motchi-workbench"}).is_file())
}

pub fn presentation(snapshot:&Value)->Value{
    json!({"active":true,"expires":std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs_f64()+3.,
        "requests":snapshot["approvals"].as_array().into_iter().flatten().filter(|q|q["kind"]=="question").map(|q|q["id"].clone()).collect::<Vec<_>>(),
        "completed":snapshot["islandEvents"]["items"].as_array().into_iter().flatten().filter(|e|e["kind"]=="completion").map(|e|format!("{}:{}:{}",e["source"].as_str().unwrap_or(""),e["sessionId"].as_str().unwrap_or(""),e["turnId"].as_str().unwrap_or(""))).collect::<Vec<_>>(),
        "notices":snapshot["islandEvents"]["items"].as_array().into_iter().flatten().map(|e|e["id"].clone()).collect::<Vec<_>>()})
}

fn new_question(path:&std::path::Path,snapshot:&Value)->Result<bool,String>{
    let mut seen:Vec<String>=if path.exists(){serde_json::from_slice(&fs::read(path).map_err(|_|"Question history unavailable")?).map_err(|_|"Question history unreadable")?}else{vec![]};
    let mut changed=false;
    for card in snapshot["approvals"].as_array().into_iter().flatten().filter(|q|q["kind"]=="question"&&q["answersQuestion"]==true){
        if let Some(id)=card["id"].as_str(){if !seen.iter().any(|old|old==id){seen.push(id.to_owned());changed=true;}}
    }
    if changed{
        // Keep identity-only dismissal memory; never clear a live question.
        let temporary=path.with_extension("tmp");
        fs::write(&temporary,serde_json::to_vec(&seen).map_err(|_|"Question history unavailable")?).map_err(|_|"Could not save question history")?;
        fs::rename(temporary,path).map_err(|_|"Could not save question history")?;
    }
    Ok(changed)
}

pub fn observe(app:&tauri::AppHandle,root:&std::path::Path,snapshot:&Value){
    if available(app)&&new_question(&root.join("workbench-presented-requests.json"),snapshot).unwrap_or(false){
        agent_hud_host::extension::show_product_settings(app,"motchi-workbench");
    }
}

#[cfg(test)] mod tests{
    use super::*;
    #[test] fn dismissed_request_never_reopens_on_reconnect(){
        let root=std::env::temp_dir().join(format!("motchi-question-test-{}-{}",std::process::id(),std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        fs::create_dir_all(&root).unwrap();let path=root.join("seen.json");
        let snapshot=json!({"approvals":[{"id":"q1","kind":"question","answersQuestion":true}]});
        assert!(new_question(&path,&snapshot).unwrap());
        assert!(!new_question(&path,&json!({"approvals":[]})).unwrap());
        assert!(!new_question(&path,&snapshot).unwrap());
        assert!(new_question(&path,&json!({"approvals":[{"id":"q2","kind":"question","answersQuestion":true}]})).unwrap());
        fs::remove_dir_all(root).unwrap();
    }
    #[test] fn native_permission_owner_stays_visible(){
        let result=presentation(&json!({"approvals":[{"id":"permission","kind":"permission"},{"id":"ordinary","kind":"question"}]}));
        assert_eq!(result["requests"],json!(["ordinary"]));
    }
}

pub fn start_mailbox_notices(app:tauri::AppHandle,root:std::path::PathBuf,stop:std::sync::Arc<std::sync::atomic::AtomicBool>){
    std::thread::spawn(move||{
        while !stop.load(std::sync::atomic::Ordering::Acquire){
            if let Ok(state)=worker(&app,"snapshot",json!({})){
                if let Some(notice)=state["messages"].as_array().and_then(|rows|rows.first()){
                    if let Ok(bytes)=serde_json::to_vec(notice){let _=fs::write(root.join("workbench-notice.json"),bytes);}
                }
                let ui=&state["uiRequest"];
                let now=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs_f64();
                if ui["at"].as_f64().is_some_and(|at|now-at<15.) && (ui["action"]=="show" || ui["action"]=="settings") &&
                    new_question(&root.join("workbench-ui-presented.json"),&json!({"approvals":[{"id":ui["id"],"kind":"question","answersQuestion":true}]})).unwrap_or(false){
                    agent_hud_host::extension::show_product_settings(&app,if ui["action"]=="settings"{"agents"}else{"motchi-workbench"});
                }
                let cards=state["questions"].as_array().into_iter().flatten().map(|q|json!({"id":q["id"],"kind":"question","answersQuestion":true})).collect::<Vec<_>>();
                if new_question(&root.join("workbench-mcp-presented.json"),&json!({"approvals":cards})).unwrap_or(false){
                    agent_hud_host::extension::show_product_settings(&app,"motchi-workbench");
                }
            }
            for _ in 0..30{if stop.load(std::sync::atomic::Ordering::Acquire){return;}std::thread::sleep(Duration::from_millis(100));}
        }
    });
}
