use serde_json::{json, Value};
use std::time::Duration;
use tauri_plugin_updater::{Update, UpdaterExt};

const RELEASES: &str = "https://github.com/101samuelai-ops/Motchi-Hub-Downloads/releases";
const PUBLIC_KEY: Option<&str> = option_env!("MOTCHI_UPDATER_PUBLIC_KEY");

pub fn setup(app: &tauri::AppHandle) -> Result<(), String> {
    if let Some(key) = PUBLIC_KEY.filter(|key| !key.trim().is_empty()) {
        app.plugin(tauri_plugin_updater::Builder::new().pubkey(key).build())
            .map_err(|_| "The signed updater could not start.")?;
    }
    Ok(())
}

fn supports_install() -> bool {
    PUBLIC_KEY.is_some_and(|key| !key.trim().is_empty())
        && (!cfg!(target_os = "linux") || std::env::var_os("APPIMAGE").is_some())
}

async fn available(app: &tauri::AppHandle) -> Result<Option<Update>, String> {
    let manifest = format!("{RELEASES}/latest/download/updates.json");
    let updater = app.updater_builder()
        .endpoints(vec![manifest.parse().map_err(|_| "Invalid update feed address.")?])
        .map_err(|_| "Invalid update feed address.")?
        .timeout(Duration::from_secs(20))
        .build().map_err(|_| "The updater is unavailable for this installation.")?;
    let update = updater.check().await.map_err(|_| "Could not read the GitHub update feed.")?;
    if let Some(update) = &update {
        let suffix = match std::env::consts::OS {
            "macos" => "macOS-arm64.app.tar.gz",
            "windows" => "windows-x64.exe",
            "linux" => "linux-x64.AppImage",
            _ => return Err("Updates are unavailable for this platform.".into()),
        };
        let version = &update.version;
        let expected = format!("{RELEASES}/download/v{version}/Motchi-Hub-{version}-{suffix}");
        if update.download_url.as_str() != expected {
            return Err("The update feed points to an unexpected package.".into());
        }
    }
    Ok(update)
}

pub fn check(app: &tauri::AppHandle) -> Result<Value, String> {
    let installed = app.package_info().version.to_string();
    if !supports_install() {
        return Ok(json!({"status":"bootstrap_required","installed":installed,"url":RELEASES}));
    }
    Ok(match tauri::async_runtime::block_on(available(app)) {
        Ok(Some(update)) => json!({"status":"available","installed":installed,
            "version":update.version,"url":format!("{RELEASES}/tag/v{}", update.version)}),
        Ok(None) => json!({"status":"current","installed":installed,"url":RELEASES}),
        Err(_) => json!({"status":"unavailable","installed":installed,"url":RELEASES}),
    })
}

pub fn install(app: &tauri::AppHandle, version: &str) -> Result<Value, String> {
    static INSTALLING: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _installing = INSTALLING.try_lock().map_err(|_| "An update is already in progress.")?;
    if !supports_install() {
        return Err("Install the desktop beta first to enable updates.".into());
    }
    tauri::async_runtime::block_on(async {
        let mut update = available(app).await?
            .filter(|update| update.version == version)
            .ok_or("The selected update changed. Check for updates again.")?;
        update.timeout = Some(Duration::from_secs(900));
        update.download_and_install(|_, _| {}, || {}).await.map_err(|_| {
            "Could not verify or install the update. Check the installation and try again.".to_owned()
        })?;
        Ok::<(), String>(())
    })?;
    // On Windows Tauri exits after starting NSIS, which relaunches the updated app.
    app.restart();
}
