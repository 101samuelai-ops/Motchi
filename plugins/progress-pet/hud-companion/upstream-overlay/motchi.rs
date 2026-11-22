//! Motchi's narrow extension. Agent HUD keeps ownership of its complete runtime.
use agent_hud_host::extension::{HostContext, ProductExtension};
use serde_json::{json, Value};
use tauri::Manager;
use std::io::{BufRead, BufReader, Read, Write};
use std::{fs, path::{Path, PathBuf}, sync::{Arc, Mutex}, time::{SystemTime, UNIX_EPOCH}};

pub(crate) fn support() -> Result<PathBuf, String> {
    #[cfg(target_os = "macos")]
    return std::env::var_os("HOME").map(|p| PathBuf::from(p).join("Library/Application Support/Mochi"))
        .ok_or("User home unavailable".into());
    #[cfg(target_os = "windows")]
    return std::env::var_os("LOCALAPPDATA").map(|p|PathBuf::from(p).join("Motchi")).ok_or("Local application data unavailable".into());
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    return std::env::var_os("XDG_DATA_HOME").map(PathBuf::from).or_else(||std::env::var_os("HOME").map(|h|PathBuf::from(h).join(".local/share"))).map(|p|p.join("Motchi")).ok_or("User home unavailable".into());
}

pub fn configure_storage() {
    if let Ok(root) = support() {
        // Separate from both upstream's database and Motchi's existing project state.
        std::env::set_var("AGENTHUD_DATA_DIR", root.join("agent-hud"));
    }
}

pub fn installed_executable() -> Option<PathBuf> {
    #[cfg(not(target_os="macos"))]
    return std::env::current_exe().ok();
    #[cfg(target_os="macos")]
    {
        // Preserve the old executable and app path as upgrade compatibility aliases.
        let root=support().ok()?;
        let current=std::env::current_exe().ok()?.canonicalize().ok()?;
        ["Motchi Hub.app/Contents/MacOS/Motchi HUD","Motchi HUD.app/Contents/MacOS/Motchi HUD"]
            .into_iter().map(|name|root.join(name)).find(|path|path.is_file()&&path.canonicalize().ok().as_ref()==Some(&current))
    }
}

#[derive(Default)]
pub struct Motchi { host: Mutex<Option<HostContext>>, app: Mutex<Option<tauri::AppHandle>>, stop: Arc<std::sync::atomic::AtomicBool>, replies: Mutex<Option<Arc<crate::motchi_conversation::Replies>>> }

fn launch_lock() -> Result<String, String> {
    let launch: Value = serde_json::from_slice(&fs::read(support()?.join("Mochi.app/Contents/Resources/launch.json"))
        .map_err(|_| "Motchi launch configuration unavailable")?).map_err(|_| "Invalid Motchi configuration")?;
    launch["--lock"].as_str().map(str::to_owned).filter(|s| !s.is_empty()).ok_or("Missing Motchi destination".into())
}

fn companion_launch_command(root: &Path) -> Result<std::process::Command, String> {
    let app = root.join("Mochi.app");
    if !app.is_dir() { return Err("Install the Motchi companion first.".into()); }
    let launch: Value = serde_json::from_slice(&fs::read(app.join("Contents/Resources/launch.json"))
        .map_err(|_| "Motchi launch configuration unavailable")?).map_err(|_| "Invalid Motchi configuration")?;
    if launch["--lock"].as_str().is_none_or(|s|s.is_empty()) { return Err("Missing Motchi destination".into()); }
    // Legacy launchers can replace another request owner before taking their
    // lock. Starting the HUD must never opt into that destructive behavior.
    if launch["--replace"] == true { return Err("This companion has a legacy replacement launcher. Update its launch configuration before reconnecting.".into()); }
    let mut command = std::process::Command::new("/usr/bin/open");
    command.arg("-g");
    command.arg(app);
    Ok(command)
}

fn ensure_companion(root: &Path) -> Result<Value, String> {
    if companion_ready(root) { return Ok(json!({"requested":false,"connected":true})); }
    // LaunchServices reuses an existing app. Never replace/terminate its process
    // or rebuild state: it may still own a question, task, draft or microphone.
    if !companion_launch_command(root)?.stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null()).status().map_err(|_|"Could not start Motchi")?.success() {
        return Err("Motchi did not start. Check its installation, then reconnect.".into());
    }
    let deadline=std::time::Instant::now()+std::time::Duration::from_secs(5);
    while std::time::Instant::now()<deadline {
        if companion_ready(root) { return Ok(json!({"requested":true,"connected":true})); }
        std::thread::sleep(std::time::Duration::from_millis(100));
    }
    Ok(json!({"requested":true,"connected":false}))
}
fn companion_ready(root: &Path) -> bool {
    #[cfg(unix)] {
        use std::os::unix::net::UnixStream;
        let Ok(mut stream)=UnixStream::connect(root.join("hud-settings.sock")) else {return false;};
        let timeout=Some(std::time::Duration::from_millis(200));
        if stream.set_read_timeout(timeout).is_err() || stream.set_write_timeout(timeout).is_err() {return false;}
        // The existing no-op handshake neither loads projects nor writes settings.
        if stream.write_all(b"{\"action\":\"ready\"}\n").is_err() {return false;}
        let mut reply=String::new();
        return BufReader::new(stream.take(4097)).read_line(&mut reply).is_ok() && reply.len()<=4096 && reply.ends_with('\n') &&
            serde_json::from_str::<Value>(&reply).is_ok_and(|v|v["type"]=="noop");
    }
    #[cfg(not(unix))] {let _=root;false}
}
fn now() -> f64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d|d.as_secs_f64()).unwrap_or(0.0) }
fn settings_request(params: Value) -> Result<Value, String> {
    #[cfg(unix)] {
        use std::os::unix::net::UnixStream;
        let bytes=serde_json::to_vec(&params).map_err(|_| "Invalid settings request")?;
        if bytes.len()>32768 { return Err("Settings request too large".into()); }
        let mut stream=UnixStream::connect(support()?.join("hud-settings.sock")).map_err(|_| "Open Motchi to connect its settings")?;
        stream.set_read_timeout(Some(std::time::Duration::from_secs(8))).map_err(|e|e.to_string())?;
        stream.set_write_timeout(Some(std::time::Duration::from_secs(2))).map_err(|e|e.to_string())?;
        stream.write_all(&bytes).and_then(|_|stream.write_all(b"\n")).map_err(|_|"Settings connection unavailable")?;
        let mut reply=String::new();
        BufReader::new(stream.take(32_000_001)).read_line(&mut reply).map_err(|_| "Settings request timed out")?;
        if reply.len()>32_000_000 || !reply.ends_with('\n') { return Err("Incomplete settings response".into()); }
        return serde_json::from_str(&reply).map_err(|_|"Invalid settings response".into());
    }
    #[cfg(not(unix))] { let _=params;Err("Native companion settings are not qualified on this platform yet".into()) }
}

fn open_settings_if_requested(app: &tauri::AppHandle, lock: &str) {
    let path=PathBuf::from(format!("{lock}.hudsettings-open"));
    let fresh=fs::metadata(&path).ok().and_then(|m|m.modified().ok()).and_then(|m|m.elapsed().ok()).is_some_and(|d|d.as_secs()<10);
    if !fresh { return; }
    let section=fs::read(&path).ok().and_then(|bytes|serde_json::from_slice::<Value>(&bytes).ok())
        .and_then(|v|v["section"].as_str().map(str::to_owned)).unwrap_or_default();
    let page=match section.as_str() {
        "workbench" => "motchi-workbench".to_owned(),
        "hud-general" => "general".to_owned(),
        "hud-display" => "display".to_owned(),
        "roles" | "agents" => "agents".to_owned(),
        "voice" | "character" | "projects" | "planning" | "attention" | "connections" | "appearance" | "privacy" => format!("motchi-{section}"),
        _ => "motchi".to_owned(),
    };
    let _=fs::remove_file(path);
    agent_hud_host::extension::show_product_settings(app,&page);
}
fn atomic_json(path: PathBuf, value: Value) -> Result<(), String> {
    let temporary = path.with_extension("tmp");
    let bytes = serde_json::to_vec(&value).map_err(|e|e.to_string())?;
    fs::write(&temporary, bytes).map_err(|e|e.to_string())?;
    #[cfg(unix)] {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&temporary, fs::Permissions::from_mode(0o600)).map_err(|e|e.to_string())?;
    }
    fs::rename(temporary,path).map_err(|e|e.to_string())
}

// A small, validated presentation projection. Never accepts CSS or arbitrary styles.
fn validated_look(value: &Value) -> Value {
    json!({"appearance":value["appearance"].as_str().filter(|v|["dark","light","system"].contains(v)).unwrap_or("dark"),
        "solidTransparency":value["solidTransparency"].as_f64().filter(|v|v.is_finite() && (0.0..=1.0).contains(v)).unwrap_or(0.18),
        "panelWidth":value["panelWidth"].as_f64().filter(|v|v.is_finite()).unwrap_or(540.0).clamp(480.0,960.0),
        "layoutDensity":value["layoutDensity"].as_str().filter(|v|["normal","compact","comfortable"].contains(v)).unwrap_or("normal")})
}

// Only official fixed destinations or the CLI-issued OAuth URL can be opened.
fn open_account(params: Value) -> Result<Value, String> {
    let mut command=std::process::Command::new("/usr/bin/open");
    if let Some(raw)=params["url"].as_str() {
        let url=tauri::Url::parse(raw).map_err(|_|"Invalid sign-in URL")?;
        if url.scheme()!="https" || url.host_str()!=Some("auth.openai.com") || !url.username().is_empty() || url.password().is_some() || url.port_or_known_default()!=Some(443) {
            return Err("Unexpected sign-in destination".into());
        }
        command.arg(url.as_str());
    } else if let Some(provider)=params["documentation"].as_str() {
        if provider != "codex" { return crate::motchi_accounts::open(&support()?,provider,true,false); }
        let url=match provider {
            "codex"=>"https://developers.openai.com/codex/pricing",
            "claude"=>"https://code.claude.com/docs/en/authentication",
            "copilot"=>"https://docs.github.com/en/copilot/get-started/plans",
            "cursor"=>"https://cursor.com/docs/account/pricing",
            "antigravity"=>"https://antigravity.google/docs/plans",
            "windsurf"=>"https://windsurf.com/pricing",
            "trae"=>"https://www.trae.ai/",
            _=>return Err("No verified sign-in destination for this agent".into()),
        };command.arg(url);
    } else {
        return crate::motchi_accounts::open(&support()?,params["client"].as_str().ok_or("Choose an agent")?,false,params["signOut"]==true);
    }
    let status=command.stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null()).status().map_err(|_|"Could not open the official sign-in")?;
    if !status.success(){return Err("The official app is not installed here. Install its client, sign in there, then refresh limits. See Official plan details.".into());}
    Ok(json!({"opened":true}))
}

impl ProductExtension for Motchi {
    fn setup_native(&self, app: &tauri::AppHandle) -> Result<(), String> {
        *self.app.lock().map_err(|_| "Host unavailable")? = Some(app.clone());
        // Only the installed customer entry point starts the paired companion.
        // Development/demo builds must not attach to a user's live owner.
        if cfg!(target_os="macos") && installed_executable().is_some() && !std::env::args().any(|arg|arg=="--demo") {
            std::thread::spawn(|| {if let Ok(root)=support() {let _=ensure_companion(&root);}});
        }
        // Settings must work even when the resting renderer is hidden, asleep
        // or has no display geometry. Do not depend on its presentation lease.
        let settings_app = app.clone();
        std::thread::spawn(move || loop {
            if let Ok(lock) = launch_lock() { open_settings_if_requested(&settings_app, &lock); }
            std::thread::sleep(std::time::Duration::from_millis(150));
        });
        Ok(())
    }
    fn start(&self, host: HostContext) -> Result<(), String> {
        if !std::env::args().any(|arg|arg=="--demo") {
            let root=support()?.join("agent-hud");
            *self.replies.lock().map_err(|_|"Reply store unavailable")?=Some(Arc::new(crate::motchi_conversation::Replies::new(root.clone())));
            crate::motchi_conversation::start(host.clone(),root.clone(),Arc::clone(&self.stop))?;
            if let Some(app)=self.app.lock().map_err(|_|"Window unavailable")?.as_ref(){
                fs::create_dir_all(&root).map_err(|_|"Cannot open Motchi data folder")?;
                crate::motchi_workbench::start_mailbox_notices(app.clone(),host.clone(),root,Arc::clone(&self.stop));
            }
        }
        *self.host.lock().map_err(|_| "Companion state unavailable")? = Some(host);
        Ok(())
    }
    fn request(&self, method: &str, params: Value) -> Result<Value, String> {
        if method=="motchi.claude-free-downtime" {
            #[cfg(target_os="macos")]
            if !std::env::args().any(|arg|arg=="--demo") {
                // The native reader only returns the banner's confirmed deadline.
                unsafe extern "C" { fn motchi_claude_free_until() -> i64; }
                let until=unsafe { motchi_claude_free_until() };
                if until>0 { return Ok(json!(until * 1000)); }
            }
            return Ok(Value::Null);
        }
        if method=="motchi.workbench" {
            let app=self.app.lock().map_err(|_|"Window unavailable")?.clone().ok_or("Window unavailable")?;
            let host=self.host.lock().map_err(|_|"Host unavailable")?.clone().ok_or("Host unavailable")?;
            return crate::motchi_workbench::request(&app,&host,params);
        }
        if method=="motchi.workbench.open" || (method=="motchi.open" && !cfg!(target_os="macos")) {
            let app=self.app.lock().map_err(|_|"Window unavailable")?.clone().ok_or("Window unavailable")?;
            agent_hud_host::extension::show_product_settings(&app,"motchi-workbench");
            return Ok(json!({"opened":true}));
        }
        if !cfg!(target_os="macos") {
            match method {
                "motchi.start" => return Ok(json!({"connected":true})),
                "motchi.status" => return Ok(json!({"installed":true,"opensMicrophone":false,"compatibility":"native text workbench"})),
                "motchi.conversation"=>{
                    let app=self.app.lock().map_err(|_|"Window unavailable")?.clone().ok_or("Window unavailable")?;
                    if !crate::motchi_workbench::available(&app){return Ok(json!({"active":false}));}
                    let host=self.host.lock().map_err(|_|"Host unavailable")?.clone().ok_or("Host unavailable")?;
                    return Ok(crate::motchi_workbench::presentation(&(host.snapshot)()?));
                },
                "motchi.anchor" => {
                    let host=self.host.lock().map_err(|_|"Host unavailable")?.clone().ok_or("Host unavailable")?;
                    let snapshot=(host.snapshot)()?;
                    let mut notice=snapshot["islandEvents"]["items"].as_array().into_iter().flatten().filter(|e|crate::motchi_workbench::passive_notice_allowed(&snapshot,e)).max_by_key(|e|e["at"].as_str().unwrap_or("")).cloned();
                    let local=fs::read(support()?.join("agent-hud/workbench-notice.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok());
                    if local.as_ref().is_some_and(|n|crate::motchi_workbench::passive_notice_allowed(&snapshot,n) && n["at"].as_str().unwrap_or("")>notice.as_ref().and_then(|old|old["at"].as_str()).unwrap_or("")){notice=local;}
                    return Ok(json!({"characterOwner":"hud","character":"husky","petState":"idle","microphone":false,"motion":"system","notice":notice}));
                },
                _=>{}
            }
        }
        match method {
            "motchi.start" => {
                if std::env::args().any(|arg|arg=="--demo") {return Err("Open the installed Motchi Hub to reconnect.".into());}
                ensure_companion(&support()?)
            },
            "motchi.conversation" => Ok(crate::motchi_conversation::ownership(&support()?.join("agent-hud"))),
            "motchi.settings" => {
                if params["action"] == "openThread" {
                    let id=params["threadId"].as_str().filter(|s|s.len()==36 && s.chars().all(|c|c.is_ascii_hexdigit()||c=='-')).ok_or("Invalid Codex thread")?;
                    #[cfg(target_os="macos")]
                    std::process::Command::new("/usr/bin/open").arg(format!("codex://threads/{id}")).status().map_err(|_| "Could not open Codex")?;
                    return Ok(json!({"type":"noop"}));
                }
                settings_request(params)
            },
            "motchi.account.open" => open_account(params),
            "motchi.account.status" => {
                let source=params["client"].as_str().ok_or("Choose an agent")?;
                let mut status=crate::motchi_accounts::status(source);
                status["incoming"]=self.replies.lock().map_err(|_|"Reply store unavailable")?.as_ref()
                    .map(|r|r.summary(source)).unwrap_or(json!({"results":0,"lastReplyAt":null}));
                Ok(status)
            },
            "motchi.account.roles" => {
                let app=self.app.lock().map_err(|_|"Settings unavailable")?.clone().ok_or("Settings unavailable")?;
                agent_hud_host::extension::show_product_settings(&app, "agents");
                Ok(serde_json::json!({"opened":true}))
            }
            "motchi.account.plugins" => {
                let app=self.app.lock().map_err(|_|"Settings unavailable")?.clone().ok_or("Settings unavailable")?;
                agent_hud_host::extension::show_product_settings(&app,"agent-plugins");
                Ok(json!({"opened":true}))
            },
            "motchi.anchor" => {
                // A short lease hides only the old resting island. Losing this
                // renderer restores it; neither capture nor project state moves.
                if std::env::args().any(|arg| arg == "--demo") { return Ok(json!({"demo":true})); }
                let app = self.app.lock().map_err(|_| "Host unavailable")?.clone().ok_or("Host unavailable")?;
                let label = params["window"].as_str().ok_or("Missing HUD window")?;
                app.get_webview_window(label).ok_or("HUD window unavailable")?;
                if !label.starts_with("hud") { return Err("Not a HUD surface".into()); }
                let x = params["x"].as_f64().filter(|x|x.is_finite() && x.abs()<20000.0).ok_or("Invalid anchor")?;
                let y = params["y"].as_f64().filter(|y|y.is_finite() && y.abs()<20000.0).ok_or("Invalid anchor")?;
                let edge=params["edge"].as_str().filter(|s|["top","bottom","left","right"].contains(s)).unwrap_or("free");
                let lock=launch_lock()?;
                atomic_json(PathBuf::from(format!("{lock}.hudhost.json")),json!({"protocol":1,"expires":now()+3.0,
                    "x":x,"y":y,"edge":edge,"look":validated_look(&params["look"]),"characterOwner":if params["characterOwner"]=="hud" {"hud"} else {"companion"}}))?;
                let state=fs::read(format!("{lock}.hudhost-state.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).unwrap_or(Value::Null);
                let fresh=now()-state["at"].as_f64().unwrap_or(0.0)<4.0;
                Ok(json!({"expanded":state["expanded"].as_bool().unwrap_or(false) && fresh,
                    "character":state["character"].as_str().unwrap_or("motchi"),
                    "characterOwner":if fresh && state["characterOwner"]=="hud" {"hud"} else {"companion"},
                    "petState":if fresh {state["petState"].as_str().unwrap_or("idle")} else {"idle"},
                    "engaged":state["engaged"].as_bool().unwrap_or(false) && fresh,
                    "motion":state["motion"].as_str().unwrap_or("system"),
                    "microphone":state["microphone"].as_bool().unwrap_or(false) && fresh}))
            }
            "motchi.status" => {
                let root = support()?;
                Ok(json!({"installed":root.join("Mochi.app").is_dir(),
                    "voiceOwner":"Motchi companion", "opensMicrophone":false,
                    "agentHudRuntime":"native", "compatibility":"macOS prototype"}))
            }
            "motchi.open" => {
                let root = support()?;
                let app = root.join("Mochi.app");
                if !app.is_dir() { return Err("Install the Motchi companion first.".into()); }
                let launch: Value = serde_json::from_slice(&fs::read(app.join("Contents/Resources/launch.json")).map_err(|_| "Motchi launch configuration unavailable")?)
                    .map_err(|_| "Motchi launch configuration is invalid")?;
                let lock = launch["--lock"].as_str().ok_or("Motchi launch destination unavailable")?;
                let path = PathBuf::from(format!("{lock}.talk"));
                // Read only the installed app's fixed destination, never a caller path.
                fs::write(path, b"").map_err(|_| "Could not request the Motchi conversation")?;
                #[cfg(target_os = "macos")]
                if !std::process::Command::new("/usr/bin/open").arg(app).status().map_err(|_| "Could not open Motchi")?.success() {
                    return Err("Motchi did not open".into());
                }
                Ok(json!({"requested":true}))
            }
            _ => Err("Unknown Motchi extension request".into()),
        }
    }
    fn observe_snapshot(&self, snapshot: Arc<Value>) {
        if std::env::args().any(|arg| arg == "--demo") { return; }
        // Private local projection for Motchi's future context adapter. This is
        // observed usage/activity, never evidence that a project task is done.
        if let Ok(root) = support() {
            let directory = root.join("agent-hud");
            if fs::create_dir_all(&directory).is_err() { return; }
            if !cfg!(target_os="macos") {
                if let Ok(app)=self.app.lock(){if let Some(app)=app.as_ref(){crate::motchi_workbench::observe(app,&directory,&snapshot);}}
            }
            #[cfg(unix)] {
                use std::os::unix::fs::PermissionsExt;
                let _ = fs::set_permissions(&directory, fs::Permissions::from_mode(0o700));
            }
            let value = json!({"protocol":1,"at":SystemTime::now().duration_since(UNIX_EPOCH).map(|d|d.as_secs()).unwrap_or(0),"snapshot":snapshot.as_ref()});
            if let Ok(bytes) = serde_json::to_vec(&value) {
                let temporary = directory.join("motchi-snapshot.tmp");
                if fs::write(&temporary, bytes).is_ok() {
                    let _ = fs::rename(temporary, directory.join("motchi-snapshot.json"));
                }
            }
        }
    }
    // Upstream's optional quota sharing keeps its own pairing; Motchi's calendar
    // remains on its existing authenticated project/voice service.
    fn shares_with_phones(&self) -> bool { false }
    fn conversation_sink(&self)->Option<agent_hud_host::extension::conversation_feed::Sink> {
        self.replies.lock().ok()?.clone().map(|s|s as agent_hud_host::extension::conversation_feed::Sink)
    }
    fn stop(&self) { self.stop.store(true,std::sync::atomic::Ordering::Release);if let Ok(mut host) = self.host.lock() { *host = None; } }
}

#[cfg(test)] mod lifecycle_tests {
    use super::*;
    static FIXTURE_ID: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    fn fixture() -> PathBuf {
        let id=FIXTURE_ID.fetch_add(1,std::sync::atomic::Ordering::Relaxed);
        let root=std::env::temp_dir().join(format!("motchi-lifecycle-{}-{}-{id}",std::process::id(),(now()*1e6) as u64));
        let resources=root.join("Mochi.app/Contents/Resources");
        fs::create_dir_all(&resources).unwrap();
        fs::write(resources.join("launch.json"),json!({"--lock":root.join("companion.lock"),"--replace":false}).to_string()).unwrap();
        root
    }
    #[test] fn quiet_start_targets_only_the_installed_companion_without_activation() {
        let root=fixture();
        let command=companion_launch_command(&root).unwrap();
        let arguments=command.get_args().map(|a|a.to_string_lossy().into_owned()).collect::<Vec<_>>();
        assert_eq!(command.get_program(),"/usr/bin/open");
        assert_eq!(arguments,vec!["-g".to_owned(),root.join("Mochi.app").to_string_lossy().into_owned()]);
        fs::remove_dir_all(root).unwrap();
    }
    #[test] fn automatic_start_refuses_a_legacy_replacement_configuration() {
        let root=fixture();
        fs::write(root.join("Mochi.app/Contents/Resources/launch.json"),json!({"--lock":root.join("companion.lock"),"--replace":true}).to_string()).unwrap();
        assert!(companion_launch_command(&root).is_err());
        fs::remove_dir_all(root).unwrap();
    }
    #[test] fn incomplete_installation_cannot_start_a_companion() {
        let root=fixture();
        fs::remove_file(root.join("Mochi.app/Contents/Resources/launch.json")).unwrap();
        assert!(companion_launch_command(&root).is_err());
        fs::remove_dir_all(root).unwrap();
    }
    #[cfg(unix)]
    #[test] fn reconnect_reuses_a_live_owner_even_when_its_bundle_is_not_available() {
        use std::os::unix::net::UnixListener;
        // A short socket path keeps this fixture inside macOS's sockaddr limit.
        let root=PathBuf::from(format!("/tmp/motchi-live-{}-{}",std::process::id(),(now()*1e6) as u64));
        fs::create_dir_all(&root).unwrap();
        let listener=UnixListener::bind(root.join("hud-settings.sock")).unwrap();
        listener.set_nonblocking(true).unwrap();
        let server=std::thread::spawn(move||{
            let deadline=std::time::Instant::now()+std::time::Duration::from_secs(1);
            while std::time::Instant::now()<deadline {
                if let Ok((mut stream,_))=listener.accept() {
                    stream.set_nonblocking(false).unwrap();stream.set_read_timeout(Some(std::time::Duration::from_secs(1))).unwrap();
                    let mut body=String::new();BufReader::new(&stream).read_line(&mut body).unwrap();
                    assert_eq!(serde_json::from_str::<Value>(&body).unwrap(),json!({"action":"ready"}));
                    stream.write_all(b"{\"type\":\"noop\"}\n").unwrap();return;
                }
                std::thread::sleep(std::time::Duration::from_millis(5));
            }
            panic!("Existing owner was not checked");
        });
        let result=ensure_companion(&root);
        assert!(result.is_ok(),"reusing a healthy owner must not need a new app launch: {result:?}");
        assert_eq!(result.unwrap(),json!({"requested":false,"connected":true}));
        server.join().unwrap();fs::remove_dir_all(root).unwrap();
    }
}
