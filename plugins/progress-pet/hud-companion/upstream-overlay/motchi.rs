//! Motchi's narrow extension. Agent HUD keeps ownership of its complete runtime.
use agent_hud_host::extension::{HostContext, ProductExtension};
use serde_json::{json, Value};
use tauri::Manager;
use std::{fs, path::PathBuf, sync::{Arc, Mutex}, time::{SystemTime, UNIX_EPOCH}};

fn support() -> Result<PathBuf, String> {
    #[cfg(target_os = "macos")]
    return std::env::var_os("HOME").map(|p| PathBuf::from(p).join("Library/Application Support/Mochi"))
        .ok_or("User home unavailable".into());
    #[cfg(not(target_os = "macos"))]
    return Err("The Motchi native voice extension is currently qualified on macOS only.".into());
}

pub fn configure_storage() {
    if let Ok(root) = support() {
        // Separate from both upstream's database and Motchi's existing project state.
        std::env::set_var("AGENTHUD_DATA_DIR", root.join("agent-hud"));
    }
}

pub fn installed_executable() -> Option<PathBuf> {
    let path=support().ok()?.join("Motchi HUD.app/Contents/MacOS/Motchi HUD");
    // A development checkout never becomes an installed hook executable.
    if path.is_file() && std::env::current_exe().ok()?.canonicalize().ok()? == path.canonicalize().ok()? { Some(path) } else { None }
}

#[derive(Default)]
pub struct Motchi { host: Mutex<Option<HostContext>>, app: Mutex<Option<tauri::AppHandle>> }

fn launch_lock() -> Result<String, String> {
    let launch: Value = serde_json::from_slice(&fs::read(support()?.join("Mochi.app/Contents/Resources/launch.json"))
        .map_err(|_| "Motchi launch configuration unavailable")?).map_err(|_| "Invalid Motchi configuration")?;
    launch["--lock"].as_str().map(str::to_owned).filter(|s| !s.is_empty()).ok_or("Missing Motchi destination".into())
}
fn now() -> f64 { SystemTime::now().duration_since(UNIX_EPOCH).map(|d|d.as_secs_f64()).unwrap_or(0.0) }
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

impl ProductExtension for Motchi {
    fn setup_native(&self, app: &tauri::AppHandle) -> Result<(), String> {
        *self.app.lock().map_err(|_| "Host unavailable")? = Some(app.clone());
        Ok(())
    }
    fn start(&self, host: HostContext) -> Result<(), String> {
        *self.host.lock().map_err(|_| "Companion state unavailable")? = Some(host);
        Ok(())
    }
    fn request(&self, method: &str, params: Value) -> Result<Value, String> {
        match method {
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
                    "x":x,"y":y,"edge":edge}))?;
                let state=fs::read(format!("{lock}.hudhost-state.json")).ok().and_then(|b|serde_json::from_slice::<Value>(&b).ok()).unwrap_or(Value::Null);
                let fresh=now()-state["at"].as_f64().unwrap_or(0.0)<4.0;
                Ok(json!({"expanded":state["expanded"].as_bool().unwrap_or(false) && fresh,
                    "character":state["character"].as_str().unwrap_or("motchi"),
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
    fn stop(&self) { if let Ok(mut host) = self.host.lock() { *host = None; } }
}
