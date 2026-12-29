//! Cross-platform text workbench. Original HUD owners retain native deliveries.
use agent_hud_host::extension::HostContext;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{fs, io::{BufRead, BufReader, Read, Write}, process::{Command, Stdio}, sync::mpsc, time::{Duration, Instant}};
use tauri::{Emitter, Manager};

const MAX_WORKBENCH_OUTPUT: u64 = 4_000_000;
static HOST_OWNER: std::sync::OnceLock<String> = std::sync::OnceLock::new();

fn host_owner() -> &'static str {
    HOST_OWNER.get_or_init(|| {
        let nanos = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_nanos();
        format!("pid:{}:{nanos}", std::process::id())
    })
}

fn read_worker_output(
    output: impl Read,
    streaming: bool,
    mut emit: impl FnMut(Value),
) -> Result<Value, String> {
    let output = output.take(MAX_WORKBENCH_OUTPUT + 1);
    if !streaming {
        let mut bytes = Vec::new();
        let mut output = output;
        output.read_to_end(&mut bytes).map_err(|_| "Workbench read failed")?;
        if bytes.len() as u64 > MAX_WORKBENCH_OUTPUT {
            return Err("Workbench response too large".into());
        }
        return serde_json::from_slice(&bytes).map_err(|_| "Workbench response incomplete".into());
    }

    let mut reader = BufReader::new(output);
    let mut line = Vec::new();
    let mut count = 0;
    loop {
        line.clear();
        count += reader.read_until(b'\n', &mut line).map_err(|_| "Workbench read failed")? as u64;
        if count > MAX_WORKBENCH_OUTPUT {
            return Err("Workbench response too large".into());
        }
        if line.is_empty() {
            return Err("Workbench response incomplete".into());
        }
        let mut record: Value = serde_json::from_slice(&line).map_err(|_| "Workbench response incomplete")?;
        if let Some(event) = record.as_object_mut().and_then(|row| row.remove("chatEvent")) {
            emit(event);
        } else {
            return Ok(record);
        }
    }
}

fn workbench_executable(app: &tauri::AppHandle) -> Result<std::path::PathBuf, String> {
    let root=app.path().resource_dir().map_err(|_|"Application resources unavailable")?;
    let executable=root.join("motchi-workbench").join(if cfg!(windows){"motchi-workbench.exe"}else{"motchi-workbench"});
    if !executable.is_file(){return Err("The workbench component is missing. Install the complete paired Motchi package.".into());}
    Ok(executable)
}

fn extract_target_window(params: &mut Value) -> String {
    let raw = params
        .as_object_mut()
        .and_then(|map| map.remove("windowLabel"))
        .and_then(|value| value.as_str().map(str::to_owned));
    match raw {
        Some(label)
            if label == "main"
                || label == crate::motchi::BUBBLE_LABEL
                || (label.starts_with("motchi-chat-")
                    && label.len() > 12
                    && label.len() <= 40
                    && label[12..].bytes().all(|b| b.is_ascii_hexdigit())) =>
        {
            label
        }
        _ => "main".to_owned(),
    }
}

pub fn worker(app: &tauri::AppHandle, method: &str, mut params: Value) -> Result<Value,String> {
    let target_window = extract_target_window(&mut params);
    let mut command=Command::new(workbench_executable(app)?);
    command.env("MOTCHI_HOST_OWNER", host_owner());
    command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null());
    let streaming = method == "enquire";
    if streaming { command.arg("--stream-enquiry"); }
    #[cfg(windows)] {use std::os::windows::process::CommandExt;command.creation_flags(0x08000000);}
    let mut child=command.spawn().map_err(|_|"Could not start the Motchi workbench")?;
    let input=serde_json::to_vec(&json!({"method":method,"params":params})).map_err(|_|"Invalid workbench request")?;
    let mut stdin=child.stdin.take().ok_or("Workbench input unavailable")?;
    if stdin.write_all(&input).and_then(|_|stdin.write_all(b"\n")).is_err(){let _=child.kill();let _=child.wait();return Err("Workbench connection ended".into());}
    drop(stdin);
    let stdout=child.stdout.take().ok_or("Workbench output unavailable")?;
    let (send,receive)=mpsc::channel();
    let event_window = app.clone();
    std::thread::spawn(move || {
        let result = read_worker_output(stdout, streaming, |event| {
            let _ = event_window.emit_to(&target_window, "motchi:enquiry", event);
        });
        let _ = send.send(result);
    });
    // The enquiry can compact history for up to 60 s before its 180 s answer.
    let timeout = match method {
        "enquire" => 270,
        "bootstrap_hermes_session" | "pickup_hermes_plane" => 150,
        "chat_compact" => 75,
        "download_github_skill" | "download_github_repo" => 60,
        "search_github_skills" | "search_github_repos" => 30,
        _ => 20,
    };
    let deadline = Instant::now() + Duration::from_secs(timeout);
    loop {
        if child.try_wait().map_err(|_|"Workbench process unavailable")?.is_some(){break;}
        if Instant::now()>=deadline {
            let _=child.kill();
            let _=child.wait();
            return Err(match method {
                "download_github_skill" => "The GitHub download timed out. Check your connection and try again.",
                "chat_compact" => "Conversation compaction timed out. Your original messages are still available.",
                _ => "Workbench did not confirm. Your saved draft remains; do not resend an uncertain message.",
            }.into());
        }
        std::thread::sleep(Duration::from_millis(30));
    }
    let result=receive.recv_timeout(Duration::from_secs(2)).map_err(|_|"Workbench response unavailable")??;
    if let Some(error)=result["error"].as_str(){return Err(error.to_owned());}
    Ok(result["result"].clone())
}

fn message(host:&HostContext,name:&str,args:Value)->Result<Value,String>{
    (host.query)("motchi_message",json!({"name":name,"arguments":args,"caller":{"client":"motchi","sessionId":"motchi-user"}}))
}

fn context(host:&HostContext, mut args:Value)->Result<Value,String>{
    if !args.is_object(){args=json!({});}
    args["hostOwner"]=json!(host_owner());
    let snapshot=(host.snapshot)()?;
    let offers=message(host,"list_sessions",json!({})).unwrap_or(json!({}));
    args["sessions"]=offers["sessions"].clone();
    args["startFolders"]=offers["startFolders"].clone();
    args["observedSessions"]=Value::Array(snapshot["sessions"].as_array().into_iter().flatten().take(120).map(|s|json!({
        "id":s["id"],"source":s["source"],"cwd":s["cwd"],"title":s["title"],"state":s["state"],"parentId":s["parentId"],"model":s["model"]
    })).collect());
    args["approvals"]=snapshot["approvals"].clone();
    args["providers"]=snapshot["providers"].clone();
    args["quotas"]=snapshot["quotas"].clone();
    args["notices"]=snapshot["islandEvents"]["items"].clone();
    if let Ok(root)=crate::motchi::support(){
        let (settings,attention)=native_policy(&root);
        args["legacySettings"]=settings;
        args["notificationPolicy"]=json!({"mutedProjects":attention["muted"].as_array().cloned().unwrap_or_default()});
        let replies_path=root.join("agent-hud/motchi-agent-replies.json");
        args["agentReplies"]=fs::read(replies_path).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).unwrap_or(json!({}))["replies"].clone();
    }
    // A disabled provider cannot remain an execution target through an old lease.
    for provider in snapshot["providers"].as_array().into_iter().flatten() {
        if provider["enabled"]==false {
            if let Some(id)=provider["id"].as_str() {
                if !args["legacySettings"]["agentRoles"].is_object(){args["legacySettings"]["agentRoles"]=json!({});}
                if !args["legacySettings"]["agentRoles"][id].is_object(){args["legacySettings"]["agentRoles"][id]=json!({});}
                args["legacySettings"]["agentRoles"][id]["enabled"]=json!(false);
            }
        }
    }
    if snapshot["settings"]["geminiAgyEnabled"] == false {
        if !args["legacySettings"]["agentRoles"].is_object() {
            args["legacySettings"]["agentRoles"] = json!({});
        }
        let role = &mut args["legacySettings"]["agentRoles"]["gemini-agy"];
        if !role.is_object() { *role = json!({}); }
        role["enabled"] = json!(false);
    }
    Ok(args)
}

fn b64_encode(bytes: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for chunk in bytes.chunks(3) {
        let b0 = chunk[0] as usize;
        let b1 = *chunk.get(1).unwrap_or(&0) as usize;
        let b2 = *chunk.get(2).unwrap_or(&0) as usize;
        out.push(TABLE[b0 >> 2] as char);
        out.push(TABLE[((b0 & 0x03) << 4) | (b1 >> 4)] as char);
        out.push(if chunk.len() > 1 { TABLE[((b1 & 0x0f) << 2) | (b2 >> 6)] as char } else { '=' });
        out.push(if chunk.len() > 2 { TABLE[b2 & 0x3f] as char } else { '=' });
    }
    out
}

fn allowed_attachment_mime(ext: &str) -> Option<&'static str> {
    match ext {
        "png" => Some("image/png"),
        "jpg" | "jpeg" => Some("image/jpeg"),
        "webp" => Some("image/webp"),
        "gif" => Some("image/gif"),
        "pdf" => Some("application/pdf"),
        "docx" => Some("application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        "xlsx" => Some("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        "pptx" => Some("application/vnd.openxmlformats-officedocument.presentationml.presentation"),
        "odt" => Some("application/vnd.oasis.opendocument.text"),
        "rtf" => Some("application/rtf"),
        "doc" => Some("application/msword"),
        "svg" => Some("image/svg+xml"),
        "json" | "jsonl" => Some("application/json"),
        "csv" => Some("text/csv"),
        "tsv" => Some("text/tab-separated-values"),
        "md" | "markdown" => Some("text/markdown"),
        "txt" | "yaml" | "yml" | "toml" | "ini" | "cfg" | "conf" | "xml" | "html" | "htm"
        | "css" | "js" | "mjs" | "cjs" | "ts" | "tsx" | "jsx" | "py" | "rs" | "swift"
        | "java" | "kt" | "go" | "c" | "h" | "cpp" | "hpp" | "sh" | "zsh" | "sql" | "log" => {
            Some("text/plain")
        }
        _ => None,
    }
}

fn read_dropped_attachments(paths: &[std::path::PathBuf]) -> Result<Value, String> {
    const MAX_FILES: usize = 4;
    const MAX_FILE: usize = 2_000_000;
    const MAX_TOTAL: usize = 4_000_000;
    if paths.len() > MAX_FILES {
        return Err(format!("Attach up to {MAX_FILES} files per message."));
    }
    let mut out = Vec::new();
    let mut errors = Vec::new();
    let mut total: usize = 0;
    for path in paths {
        let name = path.file_name().and_then(|s| s.to_str()).unwrap_or("attachment");
        let ext = path.extension().and_then(|s| s.to_str()).unwrap_or("").to_ascii_lowercase();
        let Some(mime) = allowed_attachment_mime(&ext) else {
            errors.push(format!("Unsupported format: {name}"));
            continue;
        };
        let Ok(meta) = fs::metadata(path) else {
            errors.push(format!("Could not read {name}"));
            continue;
        };
        if !meta.is_file() {
            errors.push(format!("{name} is not a file."));
            continue;
        }
        if meta.len() == 0 {
            errors.push(format!("{name} is empty."));
            continue;
        }
        if meta.len() as usize > MAX_FILE {
            errors.push(format!("{name} exceeds the 2 MB per-file limit."));
            continue;
        }
        if total + meta.len() as usize > MAX_TOTAL {
            errors.push("Total attachments exceed the 4 MB limit.".into());
            break;
        }
        let mut bytes = Vec::new();
        match fs::File::open(path).and_then(|file| file.take(MAX_FILE as u64 + 1).read_to_end(&mut bytes)) {
            Ok(_) => {
                if bytes.len() > MAX_FILE || total + bytes.len() > MAX_TOTAL {
                    errors.push(format!("{name} exceeds size limit."));
                    continue;
                }
                total += bytes.len();
                out.push(json!({
                    "name": name,
                    "mime": mime,
                    "size": bytes.len(),
                    "data": b64_encode(&bytes),
                }));
            }
            Err(_) => errors.push(format!("Could not read {name}")),
        }
    }
    Ok(json!({"attachments": out, "errors": errors}))
}

pub fn listen_for_attachments(window: &tauri::WebviewWindow) {
    let emitter = window.clone();
    window.on_webview_event(move |event| {
        let tauri::WebviewEvent::DragDrop(tauri::DragDropEvent::Drop { paths, .. }) = event else { return; };
        let result = read_dropped_attachments(paths)
            .unwrap_or_else(|error| json!({"attachments": [], "errors": [error]}));
        let _ = emitter.emit_to(emitter.label(), "motchi:attachments-dropped", result);
    });
}

pub fn request(app:&tauri::AppHandle, host:&HostContext, params:Value)->Result<Value,String>{
    let action=params["action"].as_str().ok_or("Choose a workbench action")?;
    let args=params["arguments"].clone();
    let result=match action {
        "kimi_desktop_setup"=>{
            let command=workbench_executable(app)?;
            let installed=crate::motchi_accounts::status("kimi-desktop",false)["available"] == true;
            let result=worker(app,"snapshot",json!({}))?;
            let projects: Vec<_> = result["projects"].as_array().into_iter().flatten()
                .filter(|project| project["path"].is_string())
                .map(|project| json!({"id":project["id"],"name":project["name"],"path":project["path"]}))
                .collect();
            let mailboxes: Vec<_> = result["mailboxes"].as_array().into_iter().flatten()
                .filter(|mailbox| mailbox["agent"] == "kimi-desktop")
                .map(|mailbox| json!({"id":mailbox["id"],"project":mailbox["project"],"conversation":mailbox["conversation"]}))
                .collect();
            Ok(json!({"command":command,"installed":installed,"projects":projects,"mailboxes":mailboxes}))
        },
        "snapshot"=>{
            let root=crate::motchi::support()?.join("agent-hud");
            let stamp=sqlite_db_stamp(&root);
            let now=Instant::now();
            let cached=SNAPSHOT_CACHE.get_or_init(||std::sync::Mutex::new(None))
                .lock().ok()
                .and_then(|guard| guard.as_ref().and_then(|(s,at,val)|
                    (*s==stamp && now.saturating_duration_since(*at)<Duration::from_secs(15)).then(||val.clone())));
            let mut result=match cached {
                Some(val)=>val,
                None=>{
                    let fresh=worker(app,"snapshot",context(host,json!({}))?)?;
                    if let Ok(mut guard)=SNAPSHOT_CACHE.get_or_init(||std::sync::Mutex::new(None)).lock() {
                        *guard=Some((stamp,now,fresh.clone()));
                    }
                    fresh
                }
            };
            let snapshot=(host.snapshot)()?;
            result["nativeQuestions"]=Value::Array(snapshot["approvals"].as_array().into_iter().flatten().filter(|q|q["kind"]=="question").cloned().collect());
            result["sessions"]=snapshot["sessions"].clone();
            result["notices"]=snapshot["islandEvents"]["items"].clone();
            result["targets"]=message(host,"list_sessions",json!({})).unwrap_or_else(|e|json!({"error":e}));
            result["replies"]=fs::read(root.join("motchi-agent-replies.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).unwrap_or(json!({}))["replies"].clone();
            Ok(result)
        },
        "answer"=>{
            let snapshot=match (host.snapshot)(){Ok(value)=>value,Err(error)=>return Ok(json!({"accepted":false,"delivery":"not_submitted","error":error}))};
            let card=match crate::motchi_conversation::checked(&snapshot,&args){Ok(card)=>card,Err(error)=>return Ok(json!({"accepted":false,"delivery":"not_submitted","error":error}))};
            match (host.answer)(card["id"].as_str().ok_or("Question identity missing")?,json!({"kind":"answer","answers":args["answers"]})){
                Ok(_)=>Ok(json!({"accepted":true})),
                Err(error)=>{
                    let pre_delivery = error.contains("no longer waiting")
                        || error.contains("must be an object")
                        || error.contains("Unknown ")
                        || error.contains("cannot be empty")
                        || error.contains("not supported")
                        || error.contains("allows one choice")
                        || error.contains("Answers must")
                        || error.contains("no questions");
                    if pre_delivery {
                        Ok(json!({"accepted":false,"delivery":"not_submitted","error":error}))
                    } else {
                        Ok(json!({"accepted":false,"delivery":"uncertain","error":format!("Answer delivery is unconfirmed: {error}")}))
                    }
                }
            }
        },
        "send"=>{
            // Claim is persisted before any side effect. A crash never replays it.
            let draft=worker(app,"claim",context(host,args)?)?;
            let receipt=if draft["target"]["kind"]=="mailbox" {
                worker(app,"send_mailbox",json!({"draft":draft})).unwrap_or_else(|error|json!({"state":"uncertain","reason":error}))
            } else if draft["target"]["kind"]=="local_hermes" {
                worker(app,"send_local_hermes",json!({"draft":draft})).unwrap_or_else(|error|json!({"state":"uncertain","reason":error}))
            } else if draft["target"]["newSession"]==true {
                message(host,"start_session",json!({"client":draft["target"]["agent"],"folder":draft["target"]["folder"],"text":draft["text"]}))
                    .unwrap_or_else(|_|json!({"state":"uncertain","reason":"New-chat delivery was not confirmed. Do not automatically retry."}))
            } else {
                message(host,"send_message",json!({"to":draft["target"]["id"],"text":draft["text"]}))
                    .unwrap_or_else(|_|json!({"state":"uncertain","reason":"Delivery was not confirmed. Do not automatically retry."}))
            };
            worker(app,"receipt",json!({"id":draft["id"],"receipt":receipt}))
        },
        "refresh_receipt"=>{
            let state=worker(app,"snapshot",context(host,json!({}))?)?;
            let row=state["queue"].as_array().and_then(|rows|rows.iter().find(|r|r["id"]==args["id"])).ok_or("Message unavailable")?;
            if row["target"]["kind"]=="mailbox" {return worker(app,"refresh_receipt",args);}
            let id=row["receipt"]["id"].as_str().ok_or("No confirmed message identity; this send cannot be retried automatically")?;
            let receipt=message(host,"get_message",json!({"id":id}))?;
            if receipt["id"]!=id{return Err("The original message identity did not match; its saved receipt is preserved.".into());}
            worker(app,"receipt",json!({"id":row["id"],"receipt":receipt}))
        },
        "enquire"=>{
            let row=worker(app,"enquire",context(host,args)?)?;
            if row["nativeDispatch"]["autoSend"]==true {
                if let (Some(id),Some(revision))=(row["nativeDispatch"]["id"].as_str(),row["nativeDispatch"]["revision"].as_i64()) {
                    let _=request(app,host,json!({"action":"send","arguments":{"id":id,"revision":revision}}));
                }
            }
            Ok(row)
        },
        "coordinate_task"|"start_workflow"|"configure_routing"|"route_task"|"wake_capabilities"|"route_status"|"hermes_gateway_status"|"bootstrap_hermes_session"|"pickup_hermes_plane"|"run_antigravity_slash"=>worker(app,action,context(host,args)?),
        "open_external_url"=>{
            let raw=args["url"].as_str().map(str::trim).ok_or("Missing URL")?;
            if raw.chars().any(|c| c.is_whitespace() || c.is_control()) { return Err("Invalid external URL".into()); }
            let url=tauri::Url::parse(raw).map_err(|_| "Invalid external URL")?;
            if url.scheme()!="https" || url.host_str().is_none() || !url.username().is_empty() || url.password().is_some() {
                return Err("Only public HTTPS URLs can be opened.".into());
            }
            return crate::motchi_accounts::official_url(url.as_str());
        },
        "search_github_skills"|"search_github_repos"|"download_github_skill"|"download_github_repo"|"list_downloaded_skills"|"preview_downloaded_skill"=>
            return worker(app,action,args),
        "confirm_project_folder"|"undo_checklist_change"|"chat_archive"|"chat_clear"|"chat_compact"|"chat_meta"|"chat_branch"|"chat_export"|"cancel_workflow"|"draft"|"edit"|"cancel"|"register"|"reply"|"roles"|"cancel_enquiry"|"confirm_work"|"discard_work"|"generate_role_prompt"|"save_orchestra_team"|"enroll_wake"|"enroll_wake_session"|"revoke_wake_session"|"apply_slash_action"|"hub_account"|"project_groups"|"orch_map_snapshot"|"orch_gate_resolve"|"orch_dispatch_reconcile"|"group_room_snapshot"|"group_room_event"|"group_room_decision"|"group_room_gate_resolve"|"code_graph_snapshot"|"code_graph_query"=>worker(app,action,args),
        _=>Err("Unsupported workbench action".into())
    };
    if result.is_ok() && !matches!(action,"snapshot"|"kimi_desktop_setup"|"wake_capabilities"|"roles"|"route_status"|"run_antigravity_slash"){
        notify_mailbox_notices();
    }
    result
}

pub fn available(app:&tauri::AppHandle)->bool{
    workbench_executable(app).is_ok()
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

fn read_json(path:&std::path::Path)->Value{
    fs::read(path).ok().and_then(|bytes|serde_json::from_slice(&bytes).ok()).unwrap_or(json!({}))
}

// Mac's existing native service owns these files; Windows retains its flat paths.
fn native_policy_paths(root:&std::path::Path,mac:bool,launch:&Value)->(std::path::PathBuf,std::path::PathBuf){
    let flat_settings=root.join("companion-settings.json");
    let settings=if mac{
        let native=root.join("android/companion-settings.json");
        if native.is_file() || !flat_settings.is_file(){native}else{flat_settings}
    }else{flat_settings};
    let flat_attention=root.join("attention-inbox.json");
    let attention=if mac{
        launch["--lock"].as_str().map(std::path::Path::new).filter(|path|path.is_absolute())
            .and_then(|lock|lock.parent()).map(|parent|parent.join("hub/attention-inbox.json"))
            .unwrap_or(flat_attention)
    }else{flat_attention};
    (settings,attention)
}

fn native_policy(root:&std::path::Path)->(Value,Value){
    let launch=read_json(&root.join("Mochi.app/Contents/Resources/launch.json"));
    let (settings,attention)=native_policy_paths(root,cfg!(target_os="macos"),&launch);
    (read_json(&settings),read_json(&attention))
}

// Only observe claimed native task receipts; never claim, send or touch drafts.
fn native_receipts(state:&Value,cursor:&mut usize,limit:usize)->Vec<(String,String)>{
    let mut seen=std::collections::HashSet::new();
    let candidates=state["queue"].as_array().into_iter().flatten().filter_map(|row|{
        let has_tracked_work = row["task"].is_object() || row["id"].as_str().is_some_and(|id|id.starts_with("chat-native-"));
        if row["target"]["kind"]!="native" || !has_tracked_work ||
            !matches!(row["status"].as_str(),Some("dispatching"|"queued"|"taken"|"started"|"received"|"replied"|"uncertain")){return None;}
        let operation=row["id"].as_str().filter(|id|!id.is_empty())?;
        let receipt=row["receipt"]["id"].as_str().filter(|id|!id.is_empty())?;
        seen.insert(receipt.to_owned()).then(||(operation.to_owned(),receipt.to_owned()))
    }).collect::<Vec<_>>();
    if candidates.is_empty(){*cursor=0;return vec![];}
    let start=*cursor%candidates.len();
    let count=limit.min(candidates.len());
    *cursor=(start+count)%candidates.len();
    (0..count).map(|offset|candidates[(start+offset)%candidates.len()].clone()).collect()
}

fn refresh_native_receipts<G,R>(state:&Value,cursor:&mut usize,mut get:G,mut record:R)->usize
where G:FnMut(&str)->Result<Value,String>, R:FnMut(&str,Value)->Result<Value,String>{
    let mut changed=0;
    for (operation,id) in native_receipts(state,cursor,4){
        if let Ok(receipt)=get(&id){
            if receipt["id"]==id && record(&operation,receipt).is_ok(){changed+=1;}
        }
    }
    changed
}

fn bare_wake_session_id(value:&str)->&str{
    ["antigravity:","deepseek:"]
        .into_iter()
        .find_map(|prefix|value.strip_prefix(prefix))
        .unwrap_or(value)
}

fn session_ready_for_wake(snapshot:&Value,session_id:&str)->Result<(),String>{
    let wanted=bare_wake_session_id(session_id.trim());
    if wanted.is_empty(){return Err("Missing wake target session identity.".into());}
    let matching=snapshot["sessions"].as_array().into_iter().flatten().filter(|s|{
        s["parentId"].is_null() && s["id"].as_str().is_some_and(|id|bare_wake_session_id(id.trim())==wanted)
    }).collect::<Vec<_>>();
    if matching.is_empty(){return Err("Exact session is no longer open; wake aborted without send.".into());}
    if matching.len()>1{return Err("Multiple active windows match target session; wake aborted.".into());}
    let has_approval=snapshot["approvals"].as_array().into_iter().flatten().any(|card|{
        let kind=card["kind"].as_str().unwrap_or("");
        (kind.is_empty() || matches!(kind,"permission"|"approval"|"question"|"elicitation"))
            && ["sessionId","session_id","cascadeId"].into_iter().any(|k|card[k].as_str().is_some_and(|sid|bare_wake_session_id(sid.trim())==wanted))
    });
    if has_approval{return Err("Target session is waiting on a native approval or user question.".into());}
    match matching[0]["state"].as_str(){
        Some("idle")=>Ok(()),
        Some("waiting"|"waitingForApproval")=>Err("Target session is waiting on a native approval or user question.".into()),
        Some("running")=>Err("Target session changed to running after snapshot; wake withheld without interrupting.".into()),
        _=>Err("Target session status is unknown; idle wake withheld.".into()),
    }
}

// Idle Paper Plane wake: claim in SQLite first with live eligibility check, then re-verify
// live host snapshot before submitting silently via the existing native adapter.
fn process_wake_actions<C,S,R>(state:&Value,mut claim:C,mut send:S,mut record:R)->usize
where
    C:FnMut(&str,&str,&str)->Result<(),String>,
    S:FnMut(&str,&str)->Result<Value,String>,
    R:FnMut(&str,&str,&str,Value)->Result<Value,String>,
{
    let mut handled=0;
    for action in state["wakeActions"].as_array().into_iter().flatten().take(8){
        let (Some(plane_id),Some(session_id),Some(adapter),Some(text))=(
            action["plane_id"].as_str().filter(|s|!s.is_empty()),
            action["session_id"].as_str().filter(|s|!s.is_empty()),
            action["adapter"].as_str().filter(|s|!s.is_empty()),
            action["text"].as_str().filter(|s|!s.is_empty()),
        ) else {continue;};
        if claim(plane_id,session_id,adapter).is_err(){continue;}
        let receipt=send(session_id,text)
            .unwrap_or_else(|error|json!({"state":"uncertain","reason":error}));
        if record(plane_id,session_id,adapter,receipt).is_ok(){handled+=1;}
    }
    handled
}

fn wake_receipt_candidates(state:&Value,cursor:&mut usize,limit:usize)->Vec<(String,String)>{
    let mut seen=std::collections::HashSet::new();
    let candidates=state["wakes"].as_array().into_iter().flatten().filter_map(|row|{
        if row["status"].as_str()!=Some("wake_requested"){return None;}
        let plane=row["plane_id"].as_str().filter(|id|!id.is_empty())?;
        let msg=row["wakeMessageId"].as_str().filter(|id|!id.is_empty())?;
        seen.insert(msg.to_owned()).then(||(plane.to_owned(),msg.to_owned()))
    }).collect::<Vec<_>>();
    if candidates.is_empty(){*cursor=0;return vec![];}
    let start=*cursor%candidates.len();
    let count=limit.min(candidates.len());
    *cursor=(start+count)%candidates.len();
    (0..count).map(|offset|candidates[(start+offset)%candidates.len()].clone()).collect()
}

fn refresh_wake_receipts<G,R>(state:&Value,cursor:&mut usize,mut get:G,mut record:R)->usize
where G:FnMut(&str)->Result<Value,String>, R:FnMut(&str,Value)->Result<Value,String>{
    let mut changed=0;
    for (plane_id,msg_id) in wake_receipt_candidates(state,cursor,4){
        if let Ok(receipt)=get(&msg_id){
            if receipt["id"]==msg_id && record(&plane_id,receipt).is_ok(){changed+=1;}
        }
    }
    changed
}

fn source_id(snapshot:&Value,source:&str)->String{
    let normalize=|s:&str|s.trim().to_ascii_lowercase().split([' ','_']).filter(|s|!s.is_empty()).collect::<Vec<_>>().join("-");
    let key=normalize(source);
    snapshot["providers"].as_array().into_iter().flatten().find(|p|
        normalize(p["id"].as_str().unwrap_or(""))==key || normalize(p["name"].as_str().unwrap_or(""))==key)
        .and_then(|p|p["id"].as_str()).unwrap_or(&key).to_owned()
}

fn project_identity(notice:&Value)->Option<String>{
    if let Some(id)=notice["projectIdentity"].as_str(){return Some(id.to_owned());}
    let cwd=notice["cwd"].as_str().filter(|cwd|!cwd.is_empty())?;
    let path=std::fs::canonicalize(cwd).unwrap_or_else(|_|std::path::PathBuf::from(cwd));
    let resolved=path.to_string_lossy();
    let resolved=resolved.strip_prefix(r"\\?\").unwrap_or(&resolved);
    Some(format!("{:x}",Sha256::digest(resolved.as_bytes()))[..24].to_owned())
}

fn notice_allowed(snapshot:&Value,notice:&Value,settings:&Value,muted:&Value,minute:&str)->bool{
    if notice["islandAlert"]==false || snapshot["settings"]["hudVisible"]==false || snapshot["status"]["paused"]==true || settings["notificationMode"]=="off" {return false;}
    let start=settings["quietStart"].as_str().unwrap_or("22:00");
    let end=settings["quietEnd"].as_str().unwrap_or("08:00");
    let quiet=if start<end{start<=minute && minute<end}else{start==end || minute>=start || minute<end};
    if settings["quietHours"]==true && quiet{return false;}
    if let Some(project)=project_identity(notice){if muted.as_array().is_some_and(|rows|rows.iter().any(|id|id==&project)){return false;}}
    let phase=notice["phase"].as_str().unwrap_or("");
    let flag=if notice["kind"]=="completion" || matches!(phase,"finished"|"turn-ended"){"notifyTaskDone"}else{"notifyMonitoring"};
    // Hub rows already carry the canonical Agents flags in islandAlert.
    // Reapplying an older native flag would override the user's saved Hub choice.
    if notice["kind"]!="hub-lifecycle" && settings[flag]==false{return false;}
    let source=source_id(snapshot,notice["source"].as_str().unwrap_or(""));
    if snapshot["sourcePreferences"][&source]["live"]==false || snapshot["sourcePreferences"][&source]["reminders"]==false{return false;}
    !snapshot["providers"].as_array().into_iter().flatten().any(|p|p["id"]==source && p["enabled"]==false)
}

pub fn passive_notice_allowed(snapshot:&Value,notice:&Value)->bool{
    let Ok(root)=crate::motchi::support() else{return false;};
    let (settings,attention)=native_policy(&root);
    notice_allowed(snapshot,notice,&settings,&attention["muted"],&chrono::Local::now().format("%H:%M").to_string())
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
    #[test] fn native_policy_uses_installed_mac_settings_and_original_launch_hub(){
        let root=std::env::temp_dir().join(format!("motchi-policy-paths-{}-{}",std::process::id(),std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        fs::create_dir_all(root.join("android")).unwrap();
        fs::write(root.join("android/companion-settings.json"),br#"{"autoDispatchTasks":false,"agentRoles":{"copilot":{"enabled":false}}}"#).unwrap();
        fs::write(root.join("companion-settings.json"),br#"{"autoDispatchTasks":true}"#).unwrap();
        let runtime=root.join("native-runtime");fs::create_dir_all(runtime.join("hub")).unwrap();
        fs::write(runtime.join("hub/attention-inbox.json"),br#"{"muted":["original-project"]}"#).unwrap();
        let launch=json!({"--lock":runtime.join("hub.lock")});
        let (settings,attention)=native_policy_paths(&root,true,&launch);
        assert_eq!(settings,root.join("android/companion-settings.json"));
        assert_eq!(read_json(&settings)["autoDispatchTasks"],false);
        assert_eq!(read_json(&settings)["agentRoles"]["copilot"]["enabled"],false);
        assert_eq!(read_json(&attention)["muted"],json!(["original-project"]));
        assert_eq!(native_policy_paths(&root,false,&launch),(root.join("companion-settings.json"),root.join("attention-inbox.json")));
        fs::remove_file(root.join("android/companion-settings.json")).unwrap();
        assert_eq!(native_policy_paths(&root,true,&json!({})),(root.join("companion-settings.json"),root.join("attention-inbox.json")));
        fs::remove_dir_all(root).unwrap();
    }
    fn native_row(id:usize,status:&str)->Value{
        json!({"id":format!("task-{id}"),"target":{"kind":"native","id":"original-chat"},"task":{"agent":"codex"},"status":status,"receipt":{"id":format!("receipt-{id}")}})
    }
    #[test] fn native_observation_is_bounded_and_fair(){
        let state=json!({"queue":(0..7).map(|i|native_row(i,"started")).collect::<Vec<_>>()});
        let mut cursor=0;let mut seen=std::collections::HashSet::new();
        for _ in 0..2{
            let batch=native_receipts(&state,&mut cursor,4);assert_eq!(batch.len(),4);
            for (_,id) in batch{seen.insert(id);}
        }
        assert_eq!(seen.len(),7);
    }
    #[test] fn native_observation_skips_drafts_terminal_mailboxes_and_unbound_sends(){
        let mut missing=native_row(6,"uncertain");missing["receipt"]=json!({});
        let mut ordinary=native_row(7,"queued");ordinary.as_object_mut().unwrap().remove("task");
        let mut mailbox=native_row(8,"queued");mailbox["target"]["kind"]=json!("mailbox");
        let state=json!({"queue":[native_row(0,"draft"),native_row(1,"cancelled"),native_row(2,"done"),native_row(3,"refused"),native_row(4,"expired"),missing,ordinary,mailbox,native_row(9,"queued"),native_row(9,"queued")]});
        assert_eq!(native_receipts(&state,&mut 0,4),vec![("task-9".into(),"receipt-9".into())]);
    }
    #[test] fn refresh_only_reads_exact_original_ids_and_rejects_mismatched_owner_results(){
        let state=json!({"queue":[native_row(1,"queued"),native_row(2,"uncertain")]});
        let original=state.clone();let mut reads=vec![];let mut records=vec![];
        let changed=refresh_native_receipts(&state,&mut 0,|id|{
            reads.push(id.to_owned());Ok(json!({"id":if id=="receipt-1"{id}else{"different"},"state":"done"}))
        },|operation,receipt|{records.push((operation.to_owned(),receipt));Ok(json!({}))});
        assert_eq!(reads,vec!["receipt-1","receipt-2"]);assert_eq!(changed,1);
        assert_eq!(records[0].0,"task-1");assert_eq!(state,original);
    }
    #[test] fn passive_notices_follow_real_host_and_native_policy(){
        let host=json!({"providers":[{"id":"codex","name":"Codex","enabled":true}],"sourcePreferences":{"codex":{"live":true,"reminders":true}},"settings":{"hudVisible":true}});
        let notice=json!({"source":"Codex","kind":"hub-lifecycle","phase":"turn-ended","projectIdentity":"project-a","islandAlert":true});
        let settings=json!({"notificationMode":"action","notifyTaskDone":true,"quietHours":false});
        assert!(notice_allowed(&host,&notice,&settings,&json!([]),"12:00"));
        for path in [vec!["sourcePreferences","codex","live"],vec!["sourcePreferences","codex","reminders"],vec!["settings","hudVisible"]]{
            let mut changed=host.clone();let mut value=&mut changed;
            for key in path{value=&mut value[key];}*value=json!(false);
            assert!(!notice_allowed(&changed,&notice,&settings,&json!([]),"12:00"));
        }
        let mut changed=host.clone();changed["status"]=json!({"paused":true});
        assert!(!notice_allowed(&changed,&notice,&settings,&json!([]),"12:00"));
        changed=host.clone();changed["providers"][0]["enabled"]=json!(false);
        assert!(!notice_allowed(&changed,&notice,&settings,&json!([]),"12:00"));
        for patch in [json!({"notificationMode":"off"}),json!({"quietHours":true,"quietStart":"22:00","quietEnd":"08:00"})]{
            let mut changed=settings.clone();for (key,value) in patch.as_object().unwrap(){changed[key]=value.clone();}
            assert!(!notice_allowed(&host,&notice,&changed,&json!([]),"23:00"));
        }
        assert!(!notice_allowed(&host,&notice,&settings,&json!(["project-a"]),"12:00"));
        let mut suppressed=notice.clone();suppressed["islandAlert"]=json!(false);
        assert!(!notice_allowed(&host,&suppressed,&settings,&json!([]),"12:00"));
        let mut legacy_off=settings.clone();legacy_off["notifyTaskDone"]=json!(false);
        assert!(notice_allowed(&host,&notice,&legacy_off,&json!([]),"12:00"));
        let mut ordinary=notice.clone();ordinary["kind"]=json!("completion");
        assert!(!notice_allowed(&host,&ordinary,&legacy_off,&json!([]),"12:00"));
    }
    #[test] fn idle_wake_claims_before_send_and_records_uncertain_without_retry(){
        let state=json!({"wakeActions":[
            {"plane_id":"plane:1","session_id":"antigravity:u1","adapter":"native_local_service","text":"Read wake 1"},
            {"plane_id":"plane:2","session_id":"codex-2","adapter":"native_desktop_ipc_or_daemon_queue","text":"Read wake 2"}
        ]});
        let mut sent=vec![];
        let mut recorded=vec![];
        let count=process_wake_actions(&state,
            |pid,_sid,_adp| if pid=="plane:1"{Err("already claimed".into())}else{Ok(())},
            |sid,text|{sent.push((sid.to_owned(),text.to_owned()));Err("socket dropped".into())},
            |pid,sid,adp,receipt|{recorded.push((pid.to_owned(),sid.to_owned(),adp.to_owned(),receipt));Ok(json!({}))});
        assert_eq!(count,1);
        assert_eq!(sent.len(),1);
        assert_eq!(sent[0].0,"codex-2");
        assert_eq!(recorded[0].0,"plane:2");
        assert_eq!(recorded[0].1,"codex-2");
        assert_eq!(recorded[0].2,"native_desktop_ipc_or_daemon_queue");
        assert_eq!(recorded[0].3["state"],"uncertain");
    }
    #[test] fn host_owner_is_stable_and_pid_scoped(){
        let a=host_owner();
        let b=host_owner();
        assert_eq!(a,b);
        assert!(a.starts_with(&format!("pid:{}:",std::process::id())));
    }
    #[test] fn session_ready_for_wake_enforces_idle_and_rejects_unknown_or_approval(){
        assert!(session_ready_for_wake(&json!({"sessions":[{"id":"antigravity:c1","state":"idle","parentId":null}]}),"antigravity:c1").is_ok());
        assert!(session_ready_for_wake(&json!({"sessions":[{"id":"antigravity:c1","state":"running","parentId":null}]}),"antigravity:c1").is_err());
        assert!(session_ready_for_wake(&json!({"sessions":[{"id":"antigravity:c1","state":"unknown","parentId":null}]}),"antigravity:c1").is_err());
        assert!(session_ready_for_wake(&json!({"sessions":[{"id":"antigravity:c1","parentId":null}]}),"antigravity:c1").is_err());
        assert!(session_ready_for_wake(&json!({"sessions":[{"id":"antigravity:c1","state":"idle","parentId":null}],"approvals":[{"kind":"permission","cascadeId":"c1"}]}),"antigravity:c1").is_err());
    }
    #[test] fn wake_receipt_refresh_requires_exact_message_id(){
        let state=json!({"wakes":[
            {"plane_id":"plane:a","status":"wake_requested","wakeMessageId":"msg-a"},
            {"plane_id":"plane:b","status":"wake_requested","wakeMessageId":"msg-b"},
            {"plane_id":"plane:c","status":"agent_acknowledged","wakeMessageId":"msg-c"}
        ]});
        let mut cursor=0;let mut reads=vec![];let mut updates=vec![];
        let changed=refresh_wake_receipts(&state,&mut cursor,
            |id|{reads.push(id.to_owned());Ok(json!({"id":if id=="msg-a"{id}else{"wrong"},"state":"done"}))},
            |pid,receipt|{updates.push((pid.to_owned(),receipt));Ok(json!({}))});
        assert_eq!(reads,vec!["msg-a","msg-b"]);
        assert_eq!(changed,1);
        assert_eq!(updates[0].0,"plane:a");
    }
    #[test] fn native_permission_owner_stays_visible(){
        let result=presentation(&json!({"approvals":[{"id":"permission","kind":"permission"},{"id":"ordinary","kind":"question"}]}));
        assert_eq!(result["requests"],json!(["ordinary"]));
    }
}

// Presentation observes committed mail only. It never sends, acknowledges or
// replays history. Native transport already owns its own hud:flight events.
struct MailboxFlights {
    started: f64,
    seen: std::collections::HashSet<String>,
}
impl MailboxFlights {
    fn new(started:f64)->Self { Self { started, seen:Default::default() } }
    fn observe(&mut self, state:&Value, now:f64)->Vec<Value> {
        let mut flights=Vec::new();
        let rows:Vec<_>=state["planes"].as_array().into_iter().flatten().collect();
        self.seen.retain(|id|rows.iter().any(|row|row["id"].as_str()==Some(id.as_str())));
        for row in rows.into_iter().rev() {
            let Some(created)=row["created"].as_f64() else {continue};
            if !created.is_finite() || created<self.started || now-created>15. || created>now+1. {continue;}
            if !matches!(row["status"].as_str(),Some("queued"|"received"|"replied")){continue;}
            let (Some(id),Some(sender),Some(recipient),Some(from),Some(to))=(row["id"].as_str(),row["sender"].as_str(),row["recipient"].as_str(),row["from_agent"].as_str(),row["to_agent"].as_str()) else {continue};
            if [id,sender,recipient,from,to].iter().any(|s|s.is_empty()||s.len()>200) || sender==recipient || !self.seen.insert(id.to_owned()){continue;}
            let mut lane=[sender,recipient];lane.sort();
            flights.push(json!({"lane":format!("mailbox:{}:{}",lane[0],lane[1]),"from":from,"to":to,
                "fromLeft":sender<recipient,"arrives":false,"falls":false}));
        }
        flights
    }
}

#[cfg(test)] mod mailbox_flight_tests {
    use super::*;
    fn plane(id:&str,from:&str,to:&str,at:f64)->Value {json!({"id":id,"sender":format!("box:{from}"),"recipient":format!("box:{to}"),"from_agent":from,"to_agent":to,"created":at,"status":"queued"})}
    #[test] fn only_new_committed_mail_flies_once_and_return_uses_same_lane(){
        let mut projection=MailboxFlights::new(100.);
        let mut state=json!({"planes":[plane("new","codex","claude",101.),plane("old","codex","claude",90.)]});
        let first=projection.observe(&state,102.);assert_eq!(first.len(),1);assert_eq!(first[0]["from"],"codex");
        state["planes"][0]["status"]=json!("received");assert!(projection.observe(&state,103.).is_empty());
        state["planes"].as_array_mut().unwrap().insert(0,plane("reply","claude","codex",104.));
        let back=projection.observe(&state,105.);assert_eq!(back.len(),1);assert_eq!(first[0]["lane"],back[0]["lane"]);assert_ne!(first[0]["fromLeft"],back[0]["fromLeft"]);
        assert!(MailboxFlights::new(106.).observe(&state,107.).is_empty());
    }
    #[test] fn drafts_failed_uncertain_and_old_snapshots_do_not_fly(){
        let mut projection=MailboxFlights::new(100.);
        for status in ["draft","failed","uncertain","cancelled"]{let mut row=plane(status,"codex","copilot",101.);row["status"]=json!(status);assert!(projection.observe(&json!({"planes":[row]}),102.).is_empty());}
        assert!(projection.observe(&json!({"planes":[plane("late","codex","claude",101.)]}),130.).is_empty());
    }
}

static WORKBENCH_WAKE: (std::sync::Mutex<u64>, std::sync::Condvar) = (std::sync::Mutex::new(0), std::sync::Condvar::new());
static SNAPSHOT_CACHE: std::sync::OnceLock<std::sync::Mutex<Option<(Vec<(u128,u64)>, Instant, Value)>>> = std::sync::OnceLock::new();

pub fn notify_mailbox_notices(){
    if let Some(cache)=SNAPSHOT_CACHE.get() {
        if let Ok(mut guard)=cache.lock() { *guard=None; }
    }
    let (lock,cvar)=&WORKBENCH_WAKE;
    if let Ok(mut seq)=lock.lock(){
        *seq=seq.wrapping_add(1);
        cvar.notify_all();
    }
}

fn sqlite_db_stamp(root:&std::path::Path)->Vec<(u128,u64)>{
    let agents_dir=root.parent().unwrap_or(root).join("agents");
    let mut paths: Vec<std::path::PathBuf> = ["projects.sqlite3","projects.sqlite3-wal","conversations.sqlite3","conversations.sqlite3-wal"]
        .into_iter().map(|name|agents_dir.join(name)).collect();
    paths.push(root.join("motchi-agent-replies.json"));
    paths.into_iter().map(|path|{
        fs::metadata(path).ok().map_or((0,0),|meta|{
            let modified=meta.modified().ok()
                .and_then(|t|t.duration_since(std::time::UNIX_EPOCH).ok())
                .map_or(0,|d|d.as_nanos());
            (modified,meta.len())
        })
    }).collect()
}

fn state_has_active_work(state:&Value)->bool{
    let active_flow=state["workflows"].as_array().into_iter().flatten().any(|flow|{
        !matches!(flow["status"].as_str(),Some("completed"|"cancelled"|"canceled"|"failed"|"discarded"|"done"))
    });
    let active_wake_actions=state["wakeActions"].as_array().is_some_and(|rows|!rows.is_empty());
    let active_wakes=state["wakes"].as_array().into_iter().flatten().any(|row|{
        matches!(row["status"].as_str(),Some("waiting_idle"|"claiming"|"wake_requested"))
    });
    let active_hermes=state["hermesPickups"].as_array().is_some_and(|rows|!rows.is_empty());
    let active_native=state["queue"].as_array().into_iter().flatten().any(|row|{
        let has_tracked_work = row["task"].is_object() || row["id"].as_str().is_some_and(|id|id.starts_with("chat-native-"));
        row["target"]["kind"]=="native" && has_tracked_work &&
            matches!(row["status"].as_str(),Some("dispatching"|"queued"|"taken"|"started"|"received"|"replied"|"uncertain"))
    });
    active_flow || active_wake_actions || active_wakes || active_hermes || active_native
}

fn should_poll_workbench(
    last_poll:Option<Instant>,
    now:Instant,
    active_work:bool,
    db_stamp:&[(u128,u64)],
    last_db_stamp:&[(u128,u64)],
    wake_seq:u64,
    last_wake_seq:u64,
    idle_resync:Duration,
)->bool{
    let Some(last)=last_poll else {return true;};
    active_work
        || db_stamp!=last_db_stamp
        || wake_seq!=last_wake_seq
        || now.duration_since(last)>=idle_resync
}

fn wait_mailbox_interval(last_seq:u64,stop:&std::sync::atomic::AtomicBool,total:Duration){
    let (lock,cvar)=&WORKBENCH_WAKE;
    let deadline=Instant::now()+total;
    let Ok(mut guard)=lock.lock() else {
        while !stop.load(std::sync::atomic::Ordering::Acquire) && Instant::now()<deadline {
            std::thread::sleep(Duration::from_millis(250));
        }
        return;
    };
    while !stop.load(std::sync::atomic::Ordering::Acquire){
        if *guard!=last_seq{return;}
        let now=Instant::now();
        if now>=deadline{return;}
        let step=deadline.saturating_duration_since(now).min(Duration::from_millis(500));
        match cvar.wait_timeout(guard,step){
            Ok((next,_))=>{guard=next;},
            Err(_)=>return,
        }
    }
}

pub fn start_mailbox_notices(app:tauri::AppHandle,host:HostContext,root:std::path::PathBuf,stop:std::sync::Arc<std::sync::atomic::AtomicBool>){
    std::thread::spawn(move||{
        let mut cursor=0;
        let mut wake_cursor=0;
        let mut flights=MailboxFlights::new(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs_f64());
        let mut last_poll:Option<Instant>=None;
        let mut last_db_stamp:Vec<(u128,u64)>=Vec::new();
        let mut active_work=false;
        let mut last_wake_seq=WORKBENCH_WAKE.0.lock().map(|seq|*seq).unwrap_or(0);
        let idle_resync=Duration::from_secs(60);
        while !stop.load(std::sync::atomic::Ordering::Acquire){
            let db_stamp=sqlite_db_stamp(&root);
            let wake_seq=WORKBENCH_WAKE.0.lock().map(|seq|*seq).unwrap_or(last_wake_seq);
            let now_inst=Instant::now();
            if should_poll_workbench(last_poll,now_inst,active_work,&db_stamp,&last_db_stamp,wake_seq,last_wake_seq,idle_resync){
                let db_changed = last_poll.is_some() && db_stamp != last_db_stamp;
                last_poll=Some(now_inst);
                last_db_stamp=db_stamp;
                last_wake_seq=wake_seq;
                if let Ok(mut state)=context(&host,json!({})).and_then(|args|worker(&app,"snapshot",args)){
                    // Only persisted, explicitly started workflow stages may auto-send.
                    for flow in state["workflows"].as_array().into_iter().flatten().filter(|f|f["status"]=="queued_native"){
                        if let Some(row)=state["queue"].as_array().into_iter().flatten().find(|r|r["id"]==flow["operation"]&&r["status"]=="draft"){
                            let _=request(&app,&host,json!({"action":"send","arguments":{"id":row["id"],"revision":row["revision"]}}));
                        }
                    }
                    let wakes_sent=process_wake_actions(&state,
                        |plane_id,session_id,adapter|context(&host,json!({"plane_id":plane_id,"session_id":session_id,"adapter":adapter}))
                            .and_then(|args|worker(&app,"claim_wake",args)).map(|_|()),
                        |session_id,text|{
                            let live=(host.snapshot)().map_err(|_|"Host snapshot unavailable".to_owned())?;
                            if let Err(reason)=session_ready_for_wake(&live,session_id){
                                return Ok(json!({"state":"refused","reason":reason,"sessionId":session_id}));
                            }
                            message(&host,"send_message",json!({"to":session_id,"text":text,"requireIdle":true}))
                        },
                        |plane_id,session_id,adapter,receipt|worker(&app,"wake_receipt",json!({"plane_id":plane_id,"session_id":session_id,"adapter":adapter,"hostOwner":host_owner(),"receipt":receipt})));
                    let wakes_updated=refresh_wake_receipts(&state,&mut wake_cursor,
                        |id|message(&host,"get_message",json!({"id":id})),
                        |plane_id,receipt|worker(&app,"wake_receipt",json!({"plane_id":plane_id,"hostOwner":host_owner(),"receipt":receipt})));
                    let native_updated=refresh_native_receipts(&state,&mut cursor,
                        |id|message(&host,"get_message",json!({"id":id})),
                        |id,receipt|worker(&app,"receipt",json!({"id":id,"receipt":receipt})));
                    let mut hermes_picked=0usize;
                    for item in state["hermesPickups"].as_array().into_iter().flatten().take(2){
                        if let Some(plane_id)=item["plane_id"].as_str().filter(|id|!id.is_empty()){
                            let pickup_args=context(&host,json!({"plane_id":plane_id})).unwrap_or_else(|_|json!({"plane_id":plane_id}));
                            if worker(&app,"pickup_hermes_plane",pickup_args).is_ok(){hermes_picked+=1;}
                        }
                    }
                    if wakes_sent>0 || wakes_updated>0 || native_updated>0 || hermes_picked>0{
                        if let Ok(updated)=context(&host,json!({})).and_then(|args|worker(&app,"snapshot",args)){state=updated;}
                    }
                    active_work=state_has_active_work(&state);
                    let now=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs_f64();
                    let new_flights = flights.observe(&state,now);
                    let had_flights = !new_flights.is_empty();
                    for flight in new_flights{let _=app.emit("hud:flight",flight);}
                    if db_changed || had_flights || wakes_sent>0 || wakes_updated>0 || native_updated>0 || hermes_picked>0 {
                        if let Some(cache)=SNAPSHOT_CACHE.get() {
                            if let Ok(mut guard)=cache.lock() { *guard=None; }
                        }
                        let _=app.emit("motchi:refresh", json!({"ts": now}));
                    }
                    // Mac's existing native owner alone presents questions and notices.
                    if !cfg!(target_os="macos"){
                        let snapshot=(host.snapshot)().unwrap_or(json!({"settings":{"hudVisible":false}}));
                        let notice=state["messages"].as_array().into_iter().flatten().find(|row|passive_notice_allowed(&snapshot,row));
                        let path=root.join("workbench-notice.json");
                        if let Some(notice)=notice{
                            if let Ok(bytes)=serde_json::to_vec(notice){let _=fs::write(&path,bytes);}
                        }else{let _=fs::remove_file(&path);}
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
                }else{
                    active_work=false;
                    if !cfg!(target_os="macos"){let _=fs::remove_file(root.join("workbench-notice.json"));}
                }
            }
            wait_mailbox_interval(last_wake_seq,&stop,Duration::from_secs(3));
        }
    });
}

#[cfg(test)] mod idle_poll_tests {
    use super::*;
    #[test] fn skips_idle_worker_polls_and_wakes_on_activity_or_db_change() {
        let t0 = Instant::now();
        let resync = Duration::from_secs(60);
        let stamp_a = vec![(100, 4096), (200, 0)];
        let stamp_b = vec![(100, 4096), (201, 512)];
        assert!(should_poll_workbench(None, t0, false, &stamp_a, &[], 0, 0, resync));
        assert!(!should_poll_workbench(Some(t0), t0 + Duration::from_secs(3), false, &stamp_a, &stamp_a, 1, 1, resync));
        assert!(should_poll_workbench(Some(t0), t0 + Duration::from_secs(3), true, &stamp_a, &stamp_a, 1, 1, resync));
        assert!(should_poll_workbench(Some(t0), t0 + Duration::from_secs(3), false, &stamp_b, &stamp_a, 1, 1, resync));
        assert!(should_poll_workbench(Some(t0), t0 + Duration::from_secs(3), false, &stamp_a, &stamp_a, 2, 1, resync));
        assert!(should_poll_workbench(Some(t0), t0 + Duration::from_secs(60), false, &stamp_a, &stamp_a, 1, 1, resync));
    }
    #[test] fn detects_active_workflows_wakes_and_native_receipts() {
        assert!(!state_has_active_work(&json!({"workflows":[{"status":"completed"}],"wakeActions":[],"wakes":[{"status":"agent_acknowledged"}],"queue":[{"target":{"kind":"native"},"task":{},"status":"completed"}]})));
        assert!(state_has_active_work(&json!({"workflows":[{"status":"waiting"}]})));
        assert!(state_has_active_work(&json!({"wakeActions":[{"plane_id":"plane:1"}]})));
        assert!(state_has_active_work(&json!({"wakes":[{"status":"waiting_idle"}]})));
        assert!(state_has_active_work(&json!({"queue":[{"target":{"kind":"native"},"task":{},"status":"queued"}]})));
    }
    #[test] fn extracts_and_validates_originating_window_label() {
        let mut valid = json!({"thread": "t1", "windowLabel": "motchi-chat-0123456789abcdef"});
        assert_eq!(extract_target_window(&mut valid), "motchi-chat-0123456789abcdef");
        assert!(valid.get("windowLabel").is_none());

        let mut bubble = json!({"thread": "motchi-general-chat", "windowLabel": crate::motchi::BUBBLE_LABEL});
        assert_eq!(extract_target_window(&mut bubble), crate::motchi::BUBBLE_LABEL);
        assert!(bubble.get("windowLabel").is_none());

        let mut spoofed = json!({"thread": "t1", "windowLabel": "hud-0"});
        assert_eq!(extract_target_window(&mut spoofed), "main");
        assert!(spoofed.get("windowLabel").is_none());

        let mut omitted = json!({"thread": "t1"});
        assert_eq!(extract_target_window(&mut omitted), "main");
    }
}
