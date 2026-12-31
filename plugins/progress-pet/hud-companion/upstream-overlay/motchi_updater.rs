use serde_json::{json, Value};
use std::{path::PathBuf, process::Command, time::Duration};
use tauri_plugin_updater::UpdaterExt;

const ASSETS: &str = "https://api.github.com/repos/101samuelai-ops/motchi-hub/releases/assets/";
const LEGACY_ASSETS: &str = "https://api.github.com/repos/101samuelai-ops/Motchi-Hub-Downloads/releases/assets/";
const PUBLIC_KEY: Option<&str> = option_env!("MOTCHI_UPDATER_PUBLIC_KEY");

pub fn setup(app: &tauri::AppHandle) -> Result<(), String> {
    if let Some(key) = PUBLIC_KEY.filter(|key| !key.trim().is_empty()) {
        app.plugin(tauri_plugin_updater::Builder::new().pubkey(key).build())
            .map_err(|_| "The signed updater could not start.")?;
    }
    Ok(())
}

fn asset_url(id: u64) -> String {
    format!("{ASSETS}{id}")
}

fn asset_url_matches(url: &str, id: u64) -> bool {
    url == format!("{ASSETS}{id}") || url == format!("{LEGACY_ASSETS}{id}")
}

fn github_token() -> Option<String> {
    #[cfg_attr(not(windows), allow(unused_mut))]
    let mut paths = vec![
        PathBuf::from("/opt/homebrew/bin/gh"),
        PathBuf::from("/usr/local/bin/gh"),
    ];
    #[cfg(windows)]
    if let Some(pf) = std::env::var_os("ProgramFiles").filter(|v| !v.is_empty()) {
        paths.push(PathBuf::from(pf).join("GitHub CLI/gh.exe"));
    }
    let program = paths.into_iter().find(|p| p.is_file()).unwrap_or_else(|| "gh".into());
    let mut command = Command::new(program);
    command.args(["auth", "token", "--hostname", "github.com"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let output = command.output().ok()?;
    let token = String::from_utf8(output.stdout).ok()?;
    if !output.status.success() || token.trim().is_empty() {
        return None;
    }
    Some(token.trim().to_owned())
}

pub fn check(app: &tauri::AppHandle) -> Result<Value, String> {
    let mut release = crate::motchi_workbench::worker(
        app, "check_updates", json!({"version": app.package_info().version.to_string()}),
    )?;
    if release["status"] == "available" && PUBLIC_KEY.is_none_or(|key| key.trim().is_empty()) {
        release["status"] = json!("bootstrap_required");
    }
    #[cfg(target_os = "linux")]
    if release["status"] == "available" && std::env::var_os("APPIMAGE").is_none() {
        release["status"] = json!("bootstrap_required");
    }
    Ok(release)
}

pub fn install(app: &tauri::AppHandle, version: &str) -> Result<Value, String> {
    static INSTALLING: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _installing = match INSTALLING.try_lock() {
        Ok(guard) => guard,
        Err(std::sync::TryLockError::Poisoned(poison)) => poison.into_inner(),
        Err(std::sync::TryLockError::WouldBlock) => return Err("An update is already in progress.".into()),
    };
    let release = check(app)?;
    if release["status"] != "available" || release["version"] != version {
        return Err("The selected update changed. Check for updates again.".into());
    }
    let manifest = release["manifestId"].as_u64().ok_or("The signed update manifest is missing.")?;
    let asset = release["assetId"].as_u64().ok_or("The update package is missing.")?;
    let build_updater = |token: Option<&str>| -> Result<_, String> {
        let mut builder = app.updater_builder()
            .endpoints(vec![asset_url(manifest).parse().map_err(|_| "Invalid manifest address.")?])
            .map_err(|_| "Invalid manifest address.")?
            .header("Accept", "application/octet-stream").map_err(|_| "Invalid download request.")?
            .header("User-Agent", "Motchi-Hub-Updater").map_err(|_| "Invalid download request.")?
            .timeout(Duration::from_secs(20));
        if let Some(tok) = token {
            builder = builder.header("Authorization", format!("Bearer {tok}"))
                .map_err(|_| "GitHub sign-in is required.")?;
        }
        builder.build().map_err(|e| format!("The updater is unavailable for this installation: {e}"))
    };
    let token = github_token();
    tauri::async_runtime::block_on(async {
        let checked = match token.as_deref() {
            Some(tok) => match build_updater(Some(tok))?.check().await {
                Ok(res) => res,
                Err(_) => build_updater(None)?.check().await
                    .map_err(|e| format!("Could not read the GitHub update manifest: {e}"))?,
            },
            None => build_updater(None)?.check().await
                .map_err(|e| format!("Could not read the GitHub update manifest: {e}"))?,
        };
        let mut update = checked.ok_or("The signed update is no longer available.")?;
        if update.version != version || !asset_url_matches(update.download_url.as_str(), asset) {
            return Err("The signed manifest does not match the selected GitHub release.".to_string());
        }
        update.timeout = Some(Duration::from_secs(900));
        update.download_and_install(|_, _| {}, || {}).await
            .map_err(|e| format!("Could not verify or install the update: {e}"))?;
        Ok::<(), String>(())
    })?;
    // On Windows Tauri exits after starting NSIS, which relaunches the updated app.
    app.restart();
}
