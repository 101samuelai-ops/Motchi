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
    return std::env::var_os("XDG_DATA_HOME").filter(|v| !v.is_empty()).map(PathBuf::from).or_else(||std::env::var_os("HOME").filter(|v| !v.is_empty()).map(|h|PathBuf::from(h).join(".local/share"))).map(|p|p.join("Motchi")).ok_or("User home unavailable".into());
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
        // Approve standard macOS install roots (/Applications, ~/Applications) plus legacy Application Support alias.
        let current=std::env::current_exe().ok()?.canonicalize().ok()?;
        let mut roots: Vec<PathBuf> = vec![PathBuf::from("/Applications")];
        if let Some(home) = std::env::var_os("HOME") {
            roots.push(PathBuf::from(home).join("Applications"));
        }
        if let Ok(root) = support() {
            roots.push(root);
        }
        let names = ["Motchi Hub.app/Contents/MacOS/Motchi HUD","Motchi HUD.app/Contents/MacOS/Motchi HUD"];
        for dir in roots {
            for name in names {
                let path = dir.join(name);
                if path.is_file() && path.canonicalize().ok().as_ref() == Some(&current) {
                    return Some(path);
                }
            }
        }
        None
    }
}

fn emit_bubble_state(app: &tauri::AppHandle, visible: bool, pinned: bool, focus_agent: Option<&str>, auto_pop: bool) {
    use tauri::Emitter;
    let _ = app.emit(
        "motchi:bubble-state",
        json!({
            "visible": visible,
            "pinned": pinned,
            "focusAgent": focus_agent,
            "autoPop": auto_pop,
        }),
    );
}

#[derive(Default)]
pub struct Motchi {
    host: Mutex<Option<HostContext>>,
    app: Mutex<Option<tauri::AppHandle>>,
    stop: Arc<std::sync::atomic::AtomicBool>,
    replies: Mutex<Option<Arc<crate::motchi_conversation::Replies>>>,
    last_anchor: Mutex<Option<(String, Value, std::time::Instant)>>,
    last_bubble_blur: Arc<Mutex<Option<std::time::Instant>>>,
    bubble_pinned: Arc<Mutex<bool>>,
    bubble_hover_gen: Arc<std::sync::atomic::AtomicU64>,
    chat_window_lock: Mutex<()>,
    #[cfg(target_os="macos")]
    companion_launch: Mutex<()>,
}

impl Motchi {
    #[cfg(target_os="macos")]
    fn ensure_companion(&self) -> Result<(), String> {
        let _launch = self.companion_launch.lock().map_err(|_| "Motchi service unavailable")?;
        let root = support()?;
        if companion_ready(&root) { return Ok(()); }
        let bundle = bundled_companion();
        let lock = launch_lock()?;
        let parent = Path::new(&lock).parent().ok_or("Missing Motchi runtime directory")?;
        fs::create_dir_all(parent).map_err(|_| "Could not create the Motchi runtime directory")?;
        let mut command = std::process::Command::new("/usr/bin/open");
        command.arg("-gj");
        if let Some(bundle) = bundle {
            let legacy = legacy_launch(&root);
            let project = legacy["--project"].as_str().filter(|path| Path::new(path).is_dir())
                .map(PathBuf::from).unwrap_or(root.clone());
            command.arg(bundle).args(["--args", "--hub-managed", "--hud", "--lock"]).arg(&lock)
                .arg("--project").arg(project)
                .arg("--hub-owner-pid").arg(std::process::id().to_string());
            let python = resolve_compatible_python(legacy["--python"].as_str())?;
            command.args(["--python", &python]);
        } else {
            command.arg(root.join("Mochi.app"));
        }
        let status = command.status().map_err(|_| "Could not start the Motchi service")?;
        if !status.success() { return Err("Could not start the Motchi service".into()); }
        let deadline = std::time::Instant::now() + std::time::Duration::from_secs(5);
        while std::time::Instant::now() < deadline {
            if companion_ready(&root) { return Ok(()); }
            std::thread::sleep(std::time::Duration::from_millis(100));
        }
        Err("The Motchi service did not become ready. Try again.".into())
    }
}

#[cfg(target_os="macos")]
fn bundled_companion() -> Option<PathBuf> {
    let executable = std::env::current_exe().ok()?;
    let path = executable.parent()?.parent()?.join("Helpers/Motchi Service.app");
    path.is_dir().then_some(path)
}

#[cfg(target_os="macos")]
fn is_compatible_python(path: &str) -> bool {
    if !Path::new(path).is_file() { return false; }
    std::process::Command::new(path)
        .args(["-c", "import sys, tomllib; assert sys.version_info >= (3, 11)"])
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

#[cfg(target_os="macos")]
fn resolve_compatible_python_with(legacy: Option<&str>, candidates: &[&str], probe: impl Fn(&str) -> bool) -> Result<String, String> {
    if let Some(path) = legacy.filter(|p| !p.is_empty() && probe(p)) {
        return Ok(path.to_owned());
    }
    for candidate in candidates {
        if probe(candidate) {
            return Ok((*candidate).to_owned());
        }
    }
    Err("Motchi service requires Python 3.11 or newer (with tomllib), but no compatible python3 runtime was found.".into())
}

#[cfg(target_os="macos")]
fn resolve_compatible_python(legacy: Option<&str>) -> Result<String, String> {
    const CANDIDATES: &[&str] = &[
        "/opt/homebrew/bin/python3",
        "/opt/homebrew/bin/python3.13",
        "/opt/homebrew/bin/python3.12",
        "/opt/homebrew/bin/python3.11",
        "/usr/local/bin/python3",
        "/usr/local/bin/python3.13",
        "/usr/local/bin/python3.12",
        "/usr/local/bin/python3.11",
        "/Library/Frameworks/Python.framework/Versions/Current/bin/python3",
        "/usr/bin/python3",
    ];
    resolve_compatible_python_with(legacy, CANDIDATES, is_compatible_python)
}

fn legacy_launch(root: &Path) -> Value {
    fs::read(root.join("Mochi.app/Contents/Resources/launch.json")).ok()
        .and_then(|bytes| serde_json::from_slice(&bytes).ok()).unwrap_or(Value::Null)
}

fn launch_lock() -> Result<String, String> {
    let root = support()?;
    Ok(legacy_launch(&root)["--lock"].as_str().filter(|path| !path.is_empty())
        .map(str::to_owned).unwrap_or_else(|| root.join("hub.lock").to_string_lossy().into_owned()))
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

#[cfg(target_os = "macos")]
fn open_settings_if_requested(app: &tauri::AppHandle, lock: &str) {
    let path=PathBuf::from(format!("{lock}.hudsettings-open"));
    let fresh=fs::metadata(&path).ok().and_then(|m|m.modified().ok()).and_then(|m|m.elapsed().ok()).is_some_and(|d|d.as_secs()<10);
    if !fresh { return; }
    let section=fs::read(&path).ok().and_then(|bytes|serde_json::from_slice::<Value>(&bytes).ok())
        .and_then(|v|v["section"].as_str().map(str::to_owned)).unwrap_or_default();
    let page=match section.as_str() {
        "workbench" => "motchi-workbench".to_owned(),
        "hud-general" | "appearance" => "general".to_owned(),
        "hud-display" => "display".to_owned(),
        "roles" | "agents" => "agents".to_owned(),
        "connections" | "device-connection" => "motchi-connections".to_owned(),
        "voice" | "voice-studio" | "character" | "privacy" | "general" | "brain" | "companion" => "motchi".to_owned(),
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

fn should_write_anchor(
    cache: &Mutex<Option<(String, Value, std::time::Instant)>>,
    lock: &str,
    key: Value,
    now_at: std::time::Instant,
) -> bool {
    let Ok(mut guard) = cache.lock() else { return true; };
    let stale = match guard.as_ref() {
        Some((prev_lock, prev_key, at)) => {
            prev_lock != lock
                || prev_key != &key
                || now_at.duration_since(*at) >= std::time::Duration::from_millis(1800)
        }
        None => true,
    };
    if stale {
        *guard = Some((lock.to_owned(), key, now_at));
    }
    stale
}

fn hud_pet_state_with_write(lock: Option<&str>, anchor: Value, write_anchor: bool) -> Value {
    let state = lock.and_then(|lock| {
        if write_anchor {
            atomic_json(PathBuf::from(format!("{lock}.hudhost.json")), anchor).ok()?;
        }
        let bytes = fs::read(format!("{lock}.hudhost-state.json")).ok()?;
        serde_json::from_slice::<Value>(&bytes).ok()
    }).unwrap_or(Value::Null);
    let fresh = state["at"].as_f64().is_some_and(|at| now() - at < 4.0);
    json!({
        "expanded": fresh && state["expanded"] == true,
        "character": state["character"].as_str().unwrap_or("husky"),
        "characterOwner": if fresh && state["characterOwner"] != "hud" { "companion" } else { "hud" },
        "petState": if fresh { state["petState"].as_str().unwrap_or("idle") } else { "idle" },
        "engaged": fresh && state["engaged"] == true,
        "motion": state["motion"].as_str().unwrap_or("system"),
        "microphone": fresh && state["microphone"] == true,
    })
}

#[cfg_attr(not(test), allow(dead_code))]
fn hud_pet_state(lock: Option<&str>, anchor: Value) -> Value {
    hud_pet_state_with_write(lock, anchor, true)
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
    if let Some(raw)=params["url"].as_str() {
        let url=tauri::Url::parse(raw).map_err(|_|"Invalid sign-in URL")?;
        if url.scheme()!="https" || url.host_str()!=Some("auth.openai.com") || !url.username().is_empty() || url.password().is_some() || url.port_or_known_default()!=Some(443) {
            return Err("Unexpected sign-in destination".into());
        }
        return crate::motchi_accounts::official_url(url.as_str());
    } else if let Some(provider)=params["documentation"].as_str() {
        if provider != "codex" { return crate::motchi_accounts::open(&support()?,provider,true,false); }
        return crate::motchi_accounts::official_url("https://developers.openai.com/codex/auth");
    } else {
        return crate::motchi_accounts::open(&support()?,params["client"].as_str().ok_or("Choose an agent")?,false,params["signOut"]==true);
    }
}

fn percent_encode(input: &str) -> String {
    const HEX: &[u8; 16] = b"0123456789ABCDEF";
    let mut out = String::with_capacity(input.len());
    for byte in input.as_bytes() {
        if byte.is_ascii_alphanumeric() || matches!(byte, b'-' | b'_' | b'.' | b'~') {
            out.push(*byte as char);
        } else {
            out.push('%');
            out.push(HEX[(byte >> 4) as usize] as char);
            out.push(HEX[(byte & 0x0f) as usize] as char);
        }
    }
    out
}

fn chat_window_target(params: &Value) -> Result<(String, String, String, String), String> {
    use sha2::{Digest, Sha256};
    let thread = params["thread"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty() && s.len() <= 300 && !s.chars().any(char::is_control))
        .ok_or("Choose a conversation to open.")?;
    let digest = format!("{:x}", Sha256::digest(thread.as_bytes()));
    let label = format!("motchi-chat-{}", &digest[..16]);
    let raw_title = params["title"]
        .as_str()
        .map(str::trim)
        .filter(|s| !s.is_empty() && !s.chars().any(char::is_control));
    let short_title: String = raw_title.unwrap_or("Conversation").chars().take(80).collect();
    let window_title = format!("{short_title} — Motchi Hub");
    let rel = format!("index.html?window=motchi-chat&thread={}", percent_encode(thread));
    Ok((label, rel, window_title, thread.to_owned()))
}

fn open_chat_window(app: &tauri::AppHandle, lock: &Mutex<()>, params: &Value) -> Result<Value, String> {
    let (label, rel, window_title, thread) = chat_window_target(params)?;
    show_chat_window(app, lock, &label, &rel, &window_title, &thread, false, true, None, None, None)
}

const BUBBLE_THREAD: &str = "motchi-general-chat";
pub(crate) const BUBBLE_LABEL: &str = "motchi-chat-bubble";
const BUBBLE_URL: &str = "index.html?window=motchi-bubble&thread=motchi-general-chat";

fn compute_bubble_position(anchor: &Value, width: f64, height: f64, bounds: (f64, f64, f64, f64)) -> Option<(f64, f64)> {
    let ax = anchor["x"].as_f64().filter(|v| v.is_finite())?;
    let ay = anchor["y"].as_f64().filter(|v| v.is_finite())?;
    let edge = anchor["edge"].as_str().unwrap_or("free");
    let strip_left = anchor["stripLeft"].as_f64().filter(|v| v.is_finite());
    let strip_right = anchor["stripRight"].as_f64().filter(|v| v.is_finite());
    let (bx, by) = match edge {
        "left" => (strip_right.unwrap_or(ax + 46.0) + 6.0, ay),
        "right" => (strip_left.unwrap_or(ax) - width - 6.0, ay),
        "top" => (ax - width / 2.0 + 23.0, ay + 38.0),
        "bottom" => (ax - width / 2.0 + 23.0, ay - height - 6.0),
        _ => (strip_right.unwrap_or(ax + 46.0) + 6.0, ay),
    };
    let (left, top, screen_w, screen_h) = bounds;
    let margin = 6.0;
    let max_x = (left + screen_w - width - margin).max(left + margin);
    let max_y = (top + screen_h - height - margin).max(top + margin);
    Some((bx.clamp(left + margin, max_x), by.clamp(top + margin, max_y)))
}

fn bubble_position(app: &tauri::AppHandle, anchor: Option<&Value>, width: f64, height: f64) -> Option<(f64, f64)> {
    let anchor = anchor?;
    let ax = anchor["x"].as_f64().filter(|v| v.is_finite())?;
    let ay = anchor["y"].as_f64().filter(|v| v.is_finite())?;
    let monitor = app.available_monitors().ok().and_then(|list| {
        list.into_iter().find(|m| {
            let scale = m.scale_factor().max(1.0);
            let pos = m.position();
            let size = m.size();
            let (lx, ly) = (pos.x as f64 / scale, pos.y as f64 / scale);
            let (lw, lh) = (size.width as f64 / scale, size.height as f64 / scale);
            ax >= lx && ax <= lx + lw && ay >= ly && ay <= ly + lh
        })
    }).or_else(|| app.primary_monitor().ok().flatten())?;
    let scale = monitor.scale_factor().max(1.0);
    let area = monitor.work_area();
    let bounds = (
        area.position.x as f64 / scale,
        area.position.y as f64 / scale,
        area.size.width as f64 / scale,
        area.size.height as f64 / scale,
    );
    compute_bubble_position(anchor, width, height, bounds)
}

#[cfg(target_os = "macos")]
unsafe extern "C" {
    fn motchi_configure_bubble_window(ns_window: *mut std::ffi::c_void);
    fn motchi_update_bubble_glass(ns_window: *mut std::ffi::c_void, is_light: bool, use_vibrancy: bool);
    fn motchi_invalidate_bubble_shadow(ns_window: *mut std::ffi::c_void);
    fn motchi_order_bubble_front_no_focus(ns_window: *mut std::ffi::c_void);
    fn motchi_window_has_attached_sheet(ns_window: *mut std::ffi::c_void) -> bool;
}

#[cfg(target_os = "macos")]
fn configure_macos_bubble_window(window: &tauri::WebviewWindow, anchor: Option<&Value>) {
    let look = anchor.map(|a| validated_look(&a["look"])).unwrap_or_else(|| validated_look(&Value::Null));
    let is_light = look["appearance"].as_str() == Some("light");
    let use_vibrancy = look["solidTransparency"].as_f64().unwrap_or(0.18) > 0.01;
    let win = window.clone();
    let (tx, rx) = std::sync::mpsc::sync_channel::<()>(1);
    if window.run_on_main_thread(move || {
        if let Ok(ns_win) = win.ns_window() {
            unsafe {
                motchi_configure_bubble_window(ns_win);
                motchi_update_bubble_glass(ns_win, is_light, use_vibrancy);
            }
        }
        let _ = tx.send(());
    }).is_ok() {
        let _ = rx.recv_timeout(std::time::Duration::from_millis(250));
    }
}

#[cfg(target_os = "macos")]
fn apply_macos_bubble_glass(window: &tauri::WebviewWindow, look: &Value) {
    let is_light = look["appearance"].as_str() == Some("light");
    let use_vibrancy = look["solidTransparency"].as_f64().unwrap_or(0.18) > 0.01;
    let win = window.clone();
    let _ = window.run_on_main_thread(move || {
        if let Ok(ns_win) = win.ns_window() {
            unsafe { motchi_update_bubble_glass(ns_win, is_light, use_vibrancy); }
        }
    });
}

#[cfg(target_os = "macos")]
fn invalidate_macos_bubble_shadow(window: &tauri::WebviewWindow) {
    let win = window.clone();
    let _ = window.run_on_main_thread(move || {
        if let Ok(ns_win) = win.ns_window() {
            unsafe { motchi_invalidate_bubble_shadow(ns_win); }
        }
    });
}

#[cfg(target_os = "macos")]
fn order_macos_bubble_front_no_focus(window: &tauri::WebviewWindow) {
    let win = window.clone();
    let _ = window.run_on_main_thread(move || {
        if let Ok(ns_win) = win.ns_window() {
            unsafe { motchi_order_bubble_front_no_focus(ns_win); }
        }
    });
}

fn load_chat_window_geometry() -> (f64, f64) {
    let default = (1360.0, 860.0);
    let Ok(dir) = support() else { return default; };
    let Ok(bytes) = fs::read(dir.join("chat-window-geometry.json")) else { return default; };
    let Ok(val) = serde_json::from_slice::<Value>(&bytes) else { return default; };
    let w = val["width"].as_f64().filter(|v| v.is_finite()).unwrap_or(default.0).clamp(860.0, 2400.0);
    let h = val["height"].as_f64().filter(|v| v.is_finite()).unwrap_or(default.1).clamp(600.0, 1600.0);
    (w, h)
}

fn save_chat_window_geometry(width: f64, height: f64) {
    if !width.is_finite() || !height.is_finite() || width < 860.0 || height < 600.0 {
        return;
    }
    if let Ok(dir) = support() {
        let _ = fs::create_dir_all(&dir);
        let payload = json!({ "width": width.round(), "height": height.round() });
        let _ = fs::write(dir.join("chat-window-geometry.json"), payload.to_string());
    }
}

fn show_chat_window(app: &tauri::AppHandle, lock: &Mutex<()>, label: &str, url: &str, title: &str, thread: &str, bubble: bool, focus: bool, anchor: Option<&Value>, last_blur: Option<Arc<Mutex<Option<std::time::Instant>>>>, pinned: Option<Arc<Mutex<bool>>>) -> Result<Value, String> {
    // Runs on requests::native_request's blocking worker; return real build/show/focus errors cleanly.
    let _guard = lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    let (width, height, min_width, min_height) = if bubble { (364.0, 96.0, 320.0, 76.0) }
        else {
            let (saved_w, saved_h) = load_chat_window_geometry();
            (saved_w, saved_h, 860.0, 600.0)
        };
    let target_pos = if bubble { bubble_position(app, anchor, width, height) } else { None };
    let (window, reused) = match app.get_webview_window(label) {
        Some(window) => (window, true),
        None => {
            let mut builder = tauri::WebviewWindowBuilder::new(app, label, tauri::WebviewUrl::App(url.into()))
                .title(title)
                .visible(false)
                .skip_taskbar(bubble)
                .inner_size(width, height)
                .min_inner_size(min_width, min_height)
                .decorations(!bubble)
                .transparent(bubble)
                .shadow(!bubble)
                .resizable(!bubble)
                .maximizable(!bubble)
                .minimizable(!bubble)
                .visible_on_all_workspaces(bubble)
                .always_on_top(bubble);
            builder = if let Some((x, y)) = target_pos { builder.position(x, y) } else { builder.center() };
            let window = builder
                .build()
                .map_err(|error| format!("Could not open chat window: {error}"))?;
            if !bubble {
                let win_for_resize = window.clone();
                window.on_window_event(move |event| {
                    if let tauri::WindowEvent::Resized(size) = event {
                        let scale = win_for_resize.scale_factor().unwrap_or(1.0);
                        if scale > 0.0 {
                            save_chat_window_geometry(size.width as f64 / scale, size.height as f64 / scale);
                        }
                    }
                });
            }
            if bubble {
                let dismiss = window.clone();
                let dismiss_app = app.clone();
                let blur_at = last_blur.clone();
                let pin_flag = pinned.clone();
                window.on_window_event(move |event| {
                    if let tauri::WindowEvent::Focused(false) = event {
                        #[cfg(target_os = "macos")]
                        {
                            if let Ok(ns_win) = dismiss.ns_window() {
                                if unsafe { motchi_window_has_attached_sheet(ns_win) } {
                                    return;
                                }
                            }
                        }
                        if let Some(ref pf) = pin_flag {
                            if let Ok(mut g) = pf.lock() { *g = false; }
                        }
                        if let Some(ref slot) = blur_at {
                            if let Ok(mut guard) = slot.lock() {
                                *guard = Some(std::time::Instant::now());
                            }
                        }
                        let _ = dismiss.hide();
                        emit_bubble_state(&dismiss_app, false, false, None, false);
                    }
                });
            }
            crate::motchi_workbench::listen_for_attachments(&window);
            (window, false)
        }
    };
    if bubble {
        #[cfg(target_os = "macos")]
        configure_macos_bubble_window(&window, anchor);
    }
    if let Some((x, y)) = target_pos {
        let _ = window.set_position(tauri::Position::Logical(tauri::LogicalPosition::new(x, y)));
    }
    window.unminimize().map_err(|error| format!("Could not restore chat window: {error}"))?;
    if bubble && !focus {
        #[cfg(target_os = "macos")]
        order_macos_bubble_front_no_focus(&window);
        #[cfg(not(target_os = "macos"))]
        window.show().map_err(|error| format!("Could not show chat window: {error}"))?;
        emit_bubble_state(app, true, false, None, false);
    } else {
        window.show().map_err(|error| format!("Could not show chat window: {error}"))?;
        window.set_focus().map_err(|error| format!("Could not focus chat window: {error}"))?;
        if bubble {
            emit_bubble_state(app, true, true, Some("all"), false);
        }
    }
    Ok(json!({ "opened": true, "reused": reused, "window": label, "thread": thread }))
}

impl ProductExtension for Motchi {
    fn setup_native(&self, app: &tauri::AppHandle) -> Result<(), String> {
        crate::motchi_updater::setup(app)?;
        *self.app.lock().map_err(|_| "Host unavailable")? = Some(app.clone());
        if let Some(window) = app.get_webview_window("main") {
            crate::motchi_workbench::listen_for_attachments(&window);
        }
        // Settings must work even when the resting renderer is hidden, asleep
        // or has no display geometry. Do not depend on its presentation lease.
        #[cfg(target_os = "macos")]
        {
            let settings_app = app.clone();
            let stop = Arc::clone(&self.stop);
            let mut cached_lock = launch_lock().ok();
            let mut ticks: u32 = 0;
            std::thread::spawn(move || loop {
                if stop.load(std::sync::atomic::Ordering::Acquire) { break; }
                ticks = ticks.wrapping_add(1);
                if cached_lock.is_none() || ticks % 10 == 0 {
                    if let Ok(lock) = launch_lock() { cached_lock = Some(lock); }
                }
                if let Some(lock) = cached_lock.as_deref() { open_settings_if_requested(&settings_app, lock); }
                std::thread::sleep(std::time::Duration::from_millis(500));
            });
        }
        Ok(())
    }
    fn start(&self, host: HostContext) -> Result<(), String> {
        *self.host.lock().map_err(|_| "Companion state unavailable")? = Some(host.clone());
        if !std::env::args().any(|arg|arg=="--demo") {
            let root=support()?.join("agent-hud");
            fs::create_dir_all(&root).map_err(|_|"Cannot open Motchi data folder")?;
            *self.replies.lock().map_err(|_|"Reply store unavailable")?=Some(Arc::new(crate::motchi_conversation::Replies::new(root.clone())));
            if let Some(app)=self.app.lock().map_err(|_|"Window unavailable")?.as_ref(){
                crate::motchi_workbench::start_mailbox_notices(app.clone(),host.clone(),root.clone(),Arc::clone(&self.stop));
            }
            #[cfg(target_os="macos")]
            if let Err(error) = crate::motchi_conversation::start(host,root,Arc::clone(&self.stop)) {
                eprintln!("motchi conversation socket warning: {error}");
            }
        }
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
        if method=="motchi.workbench.open" {
            self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
            if let Ok(mut g) = self.bubble_pinned.lock() { *g = false; }
            let app=self.app.lock().map_err(|_|"Window unavailable")?.clone().ok_or("Window unavailable")?;
            if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                let _ = window.hide();
            }
            emit_bubble_state(&app, false, false, None, false);
            agent_hud_host::extension::show_product_settings(&app,"motchi-workbench");
            return Ok(json!({"opened":true}));
        }
        if method=="motchi.workbench.open_window" {
            let app=self.app.lock().map_err(|_|"Window unavailable")?.clone().ok_or("Window unavailable")?;
            return open_chat_window(&app, &self.chat_window_lock, &params);
        }
        if method=="motchi.bubble_state" {
            let app=self.app.lock().map_err(|_|"Window unavailable")?.clone().ok_or("Window unavailable")?;
            let visible = app.get_webview_window(BUBBLE_LABEL).and_then(|w| w.is_visible().ok()).unwrap_or(false);
            let pinned = self.bubble_pinned.lock().ok().map(|g| *g).unwrap_or(false);
            return Ok(json!({ "visible": visible, "pinned": pinned }));
        }
        if method=="motchi.bubble_resize" {
            let w = params["width"].as_f64().filter(|v| v.is_finite()).unwrap_or(364.0).clamp(320.0, 440.0);
            let h = params["height"].as_f64().filter(|v| v.is_finite()).unwrap_or(96.0).clamp(76.0, 620.0);
            let app = self.app.lock().map_err(|_| "Window unavailable")?.clone().ok_or("Window unavailable")?;
            if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                let _ = window.set_size(tauri::Size::Logical(tauri::LogicalSize::new(w, h)));
                let anchor = self.last_anchor.lock().ok().and_then(|g| g.as_ref().map(|(_, k, _)| k.clone()));
                if let Some((x, y)) = bubble_position(&app, anchor.as_ref(), w, h) {
                    let _ = window.set_position(tauri::Position::Logical(tauri::LogicalPosition::new(x, y)));
                }
                #[cfg(target_os = "macos")]
                invalidate_macos_bubble_shadow(&window);
            }
            return Ok(json!({ "width": w, "height": h }));
        }
        if method=="motchi.bubble_look" {
            let anchor = self.last_anchor.lock().ok().and_then(|g| g.as_ref().map(|(_, k, _)| k.clone()));
            let look = anchor.as_ref().map(|a| validated_look(&a["look"])).unwrap_or_else(|| validated_look(&Value::Null));
            let edge = anchor.as_ref().and_then(|a| a["edge"].as_str()).unwrap_or("left");
            if let Some(app) = self.app.lock().ok().and_then(|g| g.clone()) {
                if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                    #[cfg(target_os = "macos")]
                    apply_macos_bubble_glass(&window, &look);
                    let _ = window;
                }
            }
            return Ok(json!({ "look": look, "edge": edge }));
        }
        if method=="motchi.bubble_hover" {
            if params["keepAlive"] == true {
                self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                return Ok(json!({ "kept": true }));
            }
            let open = params["open"] == true;
            let only_if_unpinned = params["onlyIfUnpinned"] == true;
            let delay_ms = params["delayMs"].as_u64().unwrap_or(0).min(1000);
            let auto_dismiss_ms = params["autoDismissMs"].as_u64().unwrap_or(0).min(15_000);
            let focus_agent = params["focusAgent"].as_str().filter(|s| !s.is_empty());
            let app = self.app.lock().map_err(|_| "Window unavailable")?.clone().ok_or("Window unavailable")?;
            if !open {
                let is_pinned = self.bubble_pinned.lock().ok().map(|g| *g).unwrap_or(false);
                if only_if_unpinned && is_pinned {
                    return Ok(json!({ "kept": true }));
                }
                let gen = self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst) + 1;
                if delay_ms == 0 {
                    if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                        let _ = window.hide();
                    }
                    if !only_if_unpinned {
                        if let Ok(mut g) = self.bubble_pinned.lock() { *g = false; }
                    }
                    emit_bubble_state(&app, false, false, None, false);
                    return Ok(json!({ "hidden": true }));
                }
                let hover_gen = Arc::clone(&self.bubble_hover_gen);
                let pinned = Arc::clone(&self.bubble_pinned);
                std::thread::spawn(move || {
                    std::thread::sleep(std::time::Duration::from_millis(delay_ms));
                    if hover_gen.load(std::sync::atomic::Ordering::SeqCst) != gen {
                        return;
                    }
                    let currently_pinned = pinned.lock().ok().map(|g| *g).unwrap_or(false);
                    if only_if_unpinned && currently_pinned {
                        return;
                    }
                    if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                        let _ = window.hide();
                    }
                    if !only_if_unpinned {
                        if let Ok(mut g) = pinned.lock() { *g = false; }
                    }
                    emit_bubble_state(&app, false, false, None, false);
                });
                return Ok(json!({ "scheduled": true, "delayMs": delay_ms }));
            }
            let gen = self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst) + 1;
            let is_pinned = self.bubble_pinned.lock().ok().map(|g| *g).unwrap_or(false);
            let already_visible = app.get_webview_window(BUBBLE_LABEL)
                .and_then(|w| w.is_visible().ok())
                .unwrap_or(false);
            if !already_visible {
                let anchor = self.last_anchor.lock().ok().and_then(|g| g.as_ref().map(|(_, k, _)| k.clone()));
                show_chat_window(&app, &self.chat_window_lock, BUBBLE_LABEL, BUBBLE_URL, "Motchi Chat", BUBBLE_THREAD, true, false, anchor.as_ref(), Some(Arc::clone(&self.last_bubble_blur)), Some(Arc::clone(&self.bubble_pinned)))?;
            }
            emit_bubble_state(&app, true, is_pinned, focus_agent, auto_dismiss_ms > 0);
            if auto_dismiss_ms > 0 && !is_pinned {
                let hover_gen = Arc::clone(&self.bubble_hover_gen);
                let pinned = Arc::clone(&self.bubble_pinned);
                let dismiss_app = app.clone();
                std::thread::spawn(move || {
                    std::thread::sleep(std::time::Duration::from_millis(auto_dismiss_ms));
                    if hover_gen.load(std::sync::atomic::Ordering::SeqCst) != gen {
                        return;
                    }
                    if pinned.lock().ok().map(|g| *g).unwrap_or(false) {
                        return;
                    }
                    if let Some(window) = dismiss_app.get_webview_window(BUBBLE_LABEL) {
                        let _ = window.hide();
                    }
                    emit_bubble_state(&dismiss_app, false, false, None, false);
                });
            }
            return Ok(json!({ "preview": !already_visible, "visible": true, "autoDismissMs": auto_dismiss_ms }));
        }
        if method=="motchi.bubble_pin" {
            self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
            if let Ok(mut g) = self.bubble_pinned.lock() { *g = true; }
            if let Some(app) = self.app.lock().ok().and_then(|g| g.clone()) {
                if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                    let _ = window.set_focus();
                }
                emit_bubble_state(&app, true, true, None, false);
            }
            return Ok(json!({ "pinned": true }));
        }
        if method=="motchi.bubble_hide" {
            self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
            if let Ok(mut g) = self.bubble_pinned.lock() { *g = false; }
            let app = self.app.lock().map_err(|_| "Window unavailable")?.clone().ok_or("Window unavailable")?;
            if let Some(window) = app.get_webview_window(BUBBLE_LABEL) {
                let _ = window.hide();
            }
            emit_bubble_state(&app, false, false, None, false);
            return Ok(json!({ "hidden": true }));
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
                    if let (Some(x), Some(y)) = (
                        params["x"].as_f64().filter(|v| v.is_finite() && v.abs() < 20000.0),
                        params["y"].as_f64().filter(|v| v.is_finite() && v.abs() < 20000.0),
                    ) {
                        let edge = params["edge"].as_str().filter(|s| ["top", "bottom", "left", "right"].contains(s)).unwrap_or("free");
                        let look = validated_look(&params["look"]);
                        let mut key = json!({"x": x, "y": y, "edge": edge, "look": look});
                        for field in ["stripLeft", "stripRight", "stripWidth"] {
                            if let Some(v) = params[field].as_f64().filter(|v| v.is_finite()) {
                                key[field] = json!(v);
                            }
                        }
                        if let Ok(mut guard) = self.last_anchor.lock() {
                            *guard = Some((String::new(), key, std::time::Instant::now()));
                        }
                    }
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
                if std::env::args().any(|arg|arg=="--demo" || arg=="--demo-script") {return Err("Open Motchi Hub in live mode to connect.".into());}
                #[cfg(target_os="macos")]
                self.ensure_companion()?;
                Ok(json!({"connected":true}))
            },
            "motchi.conversation" => Ok(crate::motchi_conversation::ownership(&support()?.join("agent-hud"))),
            "motchi.settings" => {
                if params["action"] == "openThread" {
                    let id=params["threadId"].as_str().filter(|s|s.len()==36 && s.chars().all(|c|c.is_ascii_hexdigit()||c=='-')).ok_or("Invalid Codex thread")?;
                    let _ = crate::motchi_accounts::official_url(&format!("codex://threads/{id}"));
                    return Ok(json!({"type":"noop"}));
                }
                if params["action"] == "openDeviceUrl" {
                    let raw=params["url"].as_str().ok_or("Missing device install URL")?;
                    let url=tauri::Url::parse(raw).map_err(|_| "Invalid device install URL")?;
                    let host=url.host_str().ok_or("Invalid device install URL")?;
                    let local_ip=host.trim_matches(|c| c=='['||c==']').parse::<std::net::IpAddr>().ok().is_some_and(|ip| match ip {
                        std::net::IpAddr::V4(v4) => v4.is_loopback() || v4.is_private() || v4.is_link_local() || v4.is_unspecified() || v4.is_broadcast() || v4.is_multicast(),
                        std::net::IpAddr::V6(v6) => v6.is_loopback() || v6.is_unspecified() || v6.is_multicast() || (v6.segments()[0] & 0xfe00)==0xfc00 || (v6.segments()[0] & 0xffc0)==0xfe80,
                    });
                    if url.scheme()!="https" || !url.username().is_empty() || url.password().is_some() || url.query().is_some() || url.fragment().is_some() || host=="localhost" || host.ends_with(".local") || host.ends_with(".localhost") || local_ip {
                        return Err("Only public HTTPS install URLs without secrets or queries can be opened.".into());
                    }
                    crate::motchi_accounts::official_url(url.as_str()).map_err(|_| "Could not open URL".to_string())?;
                    return Ok(json!({"type":"noop","action":"openDeviceUrl","opened":true}));
                }
                #[cfg(target_os="macos")]
                if !std::env::args().any(|arg|arg=="--demo" || arg=="--demo-script") {
                    self.ensure_companion()?;
                }
                settings_request(params)
            },
            "motchi.updates.check" => {
                let app = self.app.lock().map_err(|_| "Settings unavailable")?.clone().ok_or("Settings unavailable")?;
                crate::motchi_updater::check(&app)
            },
            "motchi.updates.install" => {
                let app = self.app.lock().map_err(|_| "Settings unavailable")?.clone().ok_or("Settings unavailable")?;
                crate::motchi_updater::install(&app, params["version"].as_str().ok_or("Choose an update version.")?)
            },
            "motchi.account.open" => open_account(params),
            "motchi.account.status" => {
                let source=params["client"].as_str().ok_or("Choose an agent")?;
                let mut status=crate::motchi_accounts::status(source, params["checkAccount"] == true);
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
                let lock = launch_lock().ok();
                let look = validated_look(&params["look"]);
                let owner = if params["characterOwner"]=="hud" {"hud"} else {"companion"};
                let mut key = json!({"x":x,"y":y,"edge":edge,"look":look,"characterOwner":owner});
                for field in ["stripLeft", "stripRight", "stripWidth"] {
                    if let Some(v) = params[field].as_f64().filter(|v| v.is_finite()) {
                        key[field] = json!(v);
                    }
                }
                let write_anchor = lock.as_deref().is_some_and(|path| {
                    should_write_anchor(&self.last_anchor, path, key, std::time::Instant::now())
                });
                Ok(hud_pet_state_with_write(lock.as_deref(), json!({"protocol":1,"expires":now()+8.0,
                    "x":x,"y":y,"edge":edge,"look":look,"characterOwner":owner}), write_anchor))
            }
            "motchi.status" => {
                let root = support()?;
                #[cfg(target_os="macos")]
                let installed = bundled_companion().is_some() || root.join("Mochi.app").is_dir();
                #[cfg(not(target_os="macos"))]
                let installed = false;
                Ok(json!({"installed":installed,
                    "voiceOwner":"Motchi companion", "opensMicrophone":false,
                    "agentHudRuntime":"native", "compatibility":"macOS prototype"}))
            }
            "motchi.open" => {
                if params["fromDock"] == true {
                    self.bubble_hover_gen.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                    let app = self.app.lock().map_err(|_| "Window unavailable")?.clone().ok_or("Window unavailable")?;
                    let recently_blurred = self.last_bubble_blur.lock().ok()
                        .and_then(|g| *g)
                        .is_some_and(|at| at.elapsed() < std::time::Duration::from_millis(250));
                    let was_pinned = self.bubble_pinned.lock().ok().map(|g| *g).unwrap_or(false);
                    if let Some(existing) = app.get_webview_window(BUBBLE_LABEL) {
                        if (existing.is_visible().unwrap_or(false) && was_pinned) || recently_blurred {
                            if let Ok(mut g) = self.last_bubble_blur.lock() { *g = None; }
                            if let Ok(mut g) = self.bubble_pinned.lock() { *g = false; }
                            let _ = existing.hide();
                            emit_bubble_state(&app, false, false, None, false);
                            return Ok(json!({"workbench":true,"closed":true}));
                        }
                    } else if recently_blurred {
                        if let Ok(mut g) = self.last_bubble_blur.lock() { *g = None; }
                        if let Ok(mut g) = self.bubble_pinned.lock() { *g = false; }
                        emit_bubble_state(&app, false, false, None, false);
                        return Ok(json!({"workbench":true,"closed":true}));
                    }
                    if let Ok(mut g) = self.last_bubble_blur.lock() { *g = None; }
                    if let Ok(mut g) = self.bubble_pinned.lock() { *g = true; }
                    let anchor = self.last_anchor.lock().ok().and_then(|g| g.as_ref().map(|(_, k, _)| k.clone()));
                    show_chat_window(&app, &self.chat_window_lock, BUBBLE_LABEL, BUBBLE_URL, "Motchi Chat", BUBBLE_THREAD, true, true, anchor.as_ref(), Some(Arc::clone(&self.last_bubble_blur)), Some(Arc::clone(&self.bubble_pinned)))?;
                    return Ok(json!({"workbench":true}));
                }
                #[cfg(target_os="macos")]
                {
                    if std::env::args().any(|arg|arg=="--demo" || arg=="--demo-script") {
                        return Ok(json!({"bubble":true}));
                    }
                    self.ensure_companion()?;
                    let lock = launch_lock()?;
                    // The native Companion consumes the request in its popup loop.
                    fs::write(format!("{lock}.talk"), b"")
                        .map_err(|_| "Could not request the Motchi conversation")?;
                    Ok(json!({"requested":true}))
                }
                #[cfg(not(target_os="macos"))]
                {
                    let app = self.app.lock().map_err(|_| "Window unavailable")?.clone().ok_or("Window unavailable")?;
                    agent_hud_host::extension::show_product_settings(&app, "motchi-workbench");
                    Ok(json!({"opened":true}))
                }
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
    #[test] fn installed_companion_without_a_live_socket_is_disconnected() {
        let root=fixture();
        assert!(!companion_ready(&root));
        fs::remove_dir_all(root).unwrap();
    }
    #[test] fn hud_pet_stays_visible_without_companion_anchor_directory() {
        let root = fixture();
        let lock = root.join("missing").join("hub.lock");
        let state = hud_pet_state(lock.to_str(), json!({"characterOwner":"hud"}));
        assert_eq!(state["characterOwner"], "hud");
        assert_eq!(state["character"], "husky");
        assert_eq!(state["expanded"], false);
        assert_eq!(state["microphone"], false);
        assert!(!lock.parent().unwrap().exists());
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
        assert!(companion_ready(&root));
        server.join().unwrap();fs::remove_dir_all(root).unwrap();
    }
    #[test] fn unchanged_anchor_skips_redundant_disk_writes_until_refresh_window() {
        let cache = Mutex::new(None);
        let t0 = std::time::Instant::now();
        let key = json!({"x":10.0,"y":0.0,"edge":"top","look":{},"characterOwner":"companion"});
        assert!(should_write_anchor(&cache, "a.lock", key.clone(), t0));
        assert!(!should_write_anchor(&cache, "a.lock", key.clone(), t0 + std::time::Duration::from_millis(750)));
        assert!(should_write_anchor(&cache, "a.lock", json!({"x":12.0,"y":0.0,"edge":"top","look":{},"characterOwner":"companion"}), t0 + std::time::Duration::from_millis(800)));
        assert!(should_write_anchor(&cache, "a.lock", key, t0 + std::time::Duration::from_millis(2700)));
    }
    #[test] fn chat_window_target_validates_encodes_and_scopes_label() {
        assert!(chat_window_target(&json!({"thread": ""})).is_err());
        assert!(chat_window_target(&json!({"thread": "bad\nline"})).is_err());
        let (label, rel, title, thread) = chat_window_target(&json!({"thread": "chat a/b?c=1", "title": "My Chat"})).unwrap();
        assert!(label.starts_with("motchi-chat-"));
        assert_eq!(label.len(), "motchi-chat-".len() + 16);
        assert_eq!(rel, "index.html?window=motchi-chat&thread=chat%20a%2Fb%3Fc%3D1");
        assert_eq!(title, "My Chat — Motchi Hub");
        assert_eq!(thread, "chat a/b?c=1");
    }
    #[cfg(target_os="macos")]
    #[test] fn resolve_compatible_python_preserves_valid_and_rejects_incompatible() {
        let kept = resolve_compatible_python_with(Some("/custom/py312"), &["/opt/homebrew/bin/python3"], |p| p == "/custom/py312").unwrap();
        assert_eq!(kept, "/custom/py312");
        let fallback = resolve_compatible_python_with(Some("/usr/bin/python3"), &["/opt/homebrew/bin/python3"], |p| p == "/opt/homebrew/bin/python3").unwrap();
        assert_eq!(fallback, "/opt/homebrew/bin/python3");
        let err = resolve_compatible_python_with(Some("/usr/bin/python3"), &["/usr/bin/python3"], |_| false).unwrap_err();
        assert!(err.contains("Python 3.11"));
    }
    #[test] fn bubble_positions_beside_motchi_and_clamps_to_screen() {
        let bounds = (0.0, 25.0, 1440.0, 875.0);
        let left = compute_bubble_position(&json!({"x": 12.0, "y": 120.0, "edge": "left"}), 440.0, 550.0, bounds).unwrap();
        assert_eq!(left, (70.0, 112.0));
        let right = compute_bubble_position(&json!({"x": 1390.0, "y": 700.0, "edge": "right"}), 440.0, 550.0, bounds).unwrap();
        assert_eq!(right, (938.0, 342.0));
        let top = compute_bubble_position(&json!({"x": 700.0, "y": 25.0, "edge": "top"}), 440.0, 550.0, bounds).unwrap();
        assert_eq!(top, (503.0, 67.0));
    }
}
