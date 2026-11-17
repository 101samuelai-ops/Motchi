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
            let snapshot=(host.snapshot)()?;
            let card=crate::motchi_conversation::checked(&snapshot,&args)?;
            match (host.answer)(card["id"].as_str().ok_or("Question identity missing")?,json!({"kind":"answer","answers":args["answers"]})){
                Ok(_)=>Ok(json!({"accepted":true})),Err(_)=>Err("Answer delivery is unconfirmed. Your text is retained; check the request before sending again.".into())
            }
        },
        "send"=>{
            // Claim is persisted before any side effect. A crash never replays it.
            let draft=worker(app,"claim",args)?;
            let receipt=if draft["target"]["kind"]=="mailbox" {
                worker(app,"send_mailbox",json!({"draft":draft})).unwrap_or_else(|error|json!({"state":"refused","reason":error}))
            } else {
                message(host,"send_message",json!({"to":draft["target"]["id"],"text":draft["text"]}))
                    .unwrap_or_else(|_|json!({"state":"uncertain","reason":"Delivery was not confirmed. Do not automatically retry."}))
            };
            worker(app,"receipt",json!({"id":draft["id"],"receipt":receipt}))
        },
        "refresh_receipt"=>{
            let state=worker(app,"snapshot",json!({}))?;
            let row=state["queue"].as_array().and_then(|rows|rows.iter().find(|r|r["id"]==args["id"])).ok_or("Message unavailable")?;
            if row["target"]["kind"]!="native" {return Ok(row.clone());}
            let id=row["receipt"]["id"].as_str().ok_or("No confirmed message identity; this send cannot be retried automatically")?;
            let receipt=message(host,"get_message",json!({"id":id}))?;
            worker(app,"receipt",json!({"id":row["id"],"receipt":receipt}))
        },
        "enquire"=>{args["sessions"]=(host.snapshot)()?["sessions"].clone();worker(app,action,args)},
        "draft"|"edit"|"cancel"|"register"|"reply"|"roles"|"cancel_enquiry"=>worker(app,action,args),
        _=>Err("Unsupported workbench action".into())
    }
}
