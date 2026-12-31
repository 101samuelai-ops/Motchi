//! User-initiated official client login. No credentials or account tokens cross UI IPC.
use serde_json::{json, Value};
use std::{fs, io::{Read, Write}, path::{Path, PathBuf}, process::{Command, Stdio}};

struct Client {
    app: Option<(&'static str, &'static str)>,
    programs: &'static [&'static str],
    args: &'static [&'static str],
    instruction: &'static str,
    docs: &'static str,
}
fn client(id: &str) -> Option<Client> {
    let (app, programs, args, instruction, docs): (_, &[&str], &[&str], _, _) = match id {
        "codex" => (Some(("Codex.app", "com.openai.codex")), &["codex"][..], &["login"][..], "Complete sign-in in Codex, then return to Motchi to refresh the account.", "https://developers.openai.com/codex/auth"),
        "claude" => (Some(("Claude.app", "com.anthropic.claudefordesktop")), &["claude"][..], &["auth", "login"][..], "Finish signing in to Claude Code, then return to Motchi and check the account.", "https://code.claude.com/docs/en/authentication"),
        // gh is the quota reader's first credential source. This connects the GitHub
        // identity for quota; it does not install Copilot or start a coding session.
        "copilot" => (None, &["gh"], &["auth", "login", "--hostname", "github.com", "--web"], "Complete GitHub sign-in in Terminal/browser, then check the account in Motchi. Incoming Copilot activity also needs the Copilot client.", "https://docs.github.com/en/copilot/how-tos/copilot-cli/cli-getting-started"),
        "cursor" => (Some(("Cursor.app", "com.todesktop.230313mzl4w4u92")), &[], &[], "Sign in in Cursor Settings, then return to Motchi and check the account.", "https://cursor.com/docs/cli/reference/authentication"),
        "kimi-desktop" => (Some(("Kimi.app", "com.moonshot.kimichat")), &[], &[], "Kimi Desktop opens in its official app.", "https://www.kimi.com/download"),
        "antigravity" => (Some(("Antigravity.app", "com.google.antigravity")), &["agy"][..], &[][..], "Sign in in Antigravity or Antigravity CLI (agy), then return to Motchi and check the account.", "https://antigravity.google/docs/plans"),
        "gemini" => (Some(("Gemini.app", "com.google.GeminiMacOS")), &["gemini"][..], &[][..], "Sign in in Gemini or Gemini CLI, then return to Motchi and check the account.", "https://github.com/google-gemini/gemini-cli"),
        "hermes" => (None, &["hermes"], &["auth", "add", "nous", "--type", "oauth"], "Complete the official Nous Portal credential sign-in. Motchi reads Portal credits; other Hermes model providers keep their own accounts.", "https://github.com/NousResearch/hermes-agent"),
        "deepseek" => (Some(("DeepSeek.app", "com.deepseek.harness")), &["deepseek-harness", "deepseek", "dsh"], &[], "Start DeepSeek Harness or sign in to DeepSeek, then return to Motchi to connect.", "https://api-docs.deepseek.com/"),
        "opencode" => (None, &["opencode"], &[], "Complete sign-in in OpenCode, then return to Motchi and check the account.", "https://opencode.ai/docs"),
        "qwen" => (None, &["qwen"], &[], "In Qwen Code, enter /auth and choose your account. Current Qwen account login requires Plus or Pro. Subscription quota is not yet exposed in Motchi.", "https://qwenlm.github.io/qwen-code-docs/en/users/configuration/auth/"),
        "windsurf" => (Some(("Windsurf.app", "com.exafunction.windsurf")), &[], &[], "Sign in in Windsurf. This build has no Windsurf quota or incoming-chat adapter.", "https://windsurf.com/pricing"),
        "trae" => (Some(("Trae.app", "com.trae.app")), &[], &[], "Sign in in TRAE for agent use. Use the separate quota sign-in in Motchi to read website limits.", "https://www.trae.ai/"),
        _ => return None,
    };
    Some(Client { app, programs, args, instruction, docs })
}

fn application(spec: &Client) -> Option<PathBuf> {
    let (name, bundle) = spec.app?;
    let home = std::env::var_os("HOME").map(PathBuf::from)?;
    let found = [PathBuf::from("/Applications").join(name), home.join("Applications").join(name)]
        .into_iter().find(|p| p.is_dir());
    #[cfg(target_os = "macos")]
    return found.or_else(|| agent_hud_platform::registered_applications(bundle).into_iter().find(|p| p.is_dir()));
    #[cfg(not(target_os = "macos"))]
    { let _ = bundle; found }
}
fn program(spec: &Client) -> Option<PathBuf> {
    spec.programs.iter().find_map(|name| {
        if let Some(found) = agent_hud_platform::client_executable(name) {
            return Some(found);
        }
        let home = std::env::var_os("HOME").map(PathBuf::from);
        let candidates = [
            home.as_ref().map(|h| h.join(".local/bin").join(name)),
            Some(PathBuf::from("/opt/homebrew/bin").join(name)),
            Some(PathBuf::from("/usr/local/bin").join(name)),
        ];
        candidates.into_iter().flatten().find(|p| p.is_file())
    })
}
// Presence is deliberately weaker than authenticated account/quota readiness.
// Claude's last-known account can outlive sign-out; never use it to grant access.
fn desktop_account_detected(id: &str) -> bool {
    if id != "claude" { return false; }
    #[cfg(target_os = "macos")]
    let path = std::env::var_os("HOME").filter(|v| !v.is_empty()).map(PathBuf::from).map(|h| h.join("Library/Application Support/Claude/config.json"));
    #[cfg(target_os = "windows")]
    let path = std::env::var_os("APPDATA").filter(|v| !v.is_empty()).map(PathBuf::from).map(|a| a.join("Claude/config.json"));
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    let path = std::env::var_os("XDG_CONFIG_HOME").filter(|v| !v.is_empty()).map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").filter(|v| !v.is_empty()).map(|h| PathBuf::from(h).join(".config")))
        .map(|c| c.join("Claude/config.json"));
    let Some(path) = path else { return false };
    let Ok(file)=fs::File::open(path) else {return false};
    let mut data=Vec::new();
    if file.take(1_048_577).read_to_end(&mut data).is_err() || data.len()>1_048_576 {return false;}
    serde_json::from_slice::<Value>(&data).ok().is_some_and(|v|v["lastKnownAccountUuid"].as_str().is_some_and(|id|!id.trim().is_empty()))
}
pub fn status(id: &str, check_account: bool) -> Value {
    let Some(spec) = client(id) else { return json!({"available":false,"kind":"client","instruction":"Use the client account or quota sign-in shown below."}); };
    let executable = program(&spec);
    let cli = executable.is_some();
    let app = application(&spec).is_some();
    let signed_in = if check_account && id == "antigravity" {
        executable.as_deref().and_then(agy_signed_in)
    } else { None };
    json!({"available":cli||app,"kind":if cli {"terminal"} else {"app"},
        "signedIn":signed_in,
        "canLaunch":cfg!(target_os="macos") || (cfg!(windows) && cli),
        "desktopAccountDetected":app && desktop_account_detected(id),
        "instruction":if id=="claude" && !cli && app {"Claude desktop is available. Open its account menu to manage your sign-in; Claude Code is a separate client."} else if id=="gemini" && !cli && app {"Gemini desktop is available. Open its account menu to manage your sign-in; Gemini CLI is a separate client."} else {spec.instruction},
        "signOutLabel":if id=="copilot" {"Sign out…"} else if id=="claude" && app {"Sign out in Claude"} else if id=="antigravity" && app {"Sign out in Antigravity"} else if id=="gemini" && app {"Sign out in Gemini"} else {"Sign out in client"},
        "signOutInstruction":if id=="copilot" {"Sign out opens GitHub CLI's account confirmation in Terminal. It affects other apps using that same CLI account."} else {"Sign out opens the official client. Complete sign-out there; Motchi checks the result without deleting credentials."},
        "notice":if cli||app {None} else {Some("Install the official client using its setup guide, then return here. Existing account readings can still be linked.")}})
}
fn quote(text: &str) -> String { format!("'{}'", text.replace('\'', "'\"'\"'")) }
#[cfg(target_os = "macos")]
fn mac_proxy(output: &str) -> Option<String> {
    let entries: std::collections::HashMap<_, _> =
        output.lines().filter_map(|line| line.trim().split_once(" : ")).collect();
    if entries.get("HTTPSEnable") != Some(&"1") { return None; }
    let host = entries.get("HTTPSProxy")?;
    if host.is_empty() || !host.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-')) {
        return None;
    }
    let port = entries.get("HTTPSPort")?.parse::<u16>().ok().filter(|port| *port > 0)?;
    Some(format!("http://{host}:{port}"))
}

fn system_proxy() -> Option<String> {
    #[cfg(target_os = "macos")]
    {
        let result = Command::new("/usr/sbin/scutil").arg("--proxy").output().ok()?;
        if result.status.success() {
            return mac_proxy(std::str::from_utf8(&result.stdout).ok()?);
        }
    }
    None
}

fn agy_signed_in(path: &Path) -> Option<bool> {
    use std::time::{Duration, Instant};
    let mut command = Command::new(path);
    command.arg("models").stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    if let Some(proxy) = system_proxy() {
        for (key, lowercase) in [("HTTPS_PROXY", "https_proxy"), ("HTTP_PROXY", "http_proxy")] {
            if [key, lowercase].into_iter().all(|name| std::env::var_os(name).is_none_or(|v| v.is_empty())) {
                command.env(key, &proxy);
            }
        }
    }
    let mut child = command.spawn().ok()?;
    let out_reader = child.stdout.take().map(|out| std::thread::spawn(move || {
        let mut buf = Vec::new();
        let _ = out.take(1_048_576).read_to_end(&mut buf);
        buf
    }));
    let err_reader = child.stderr.take().map(|err| std::thread::spawn(move || {
        let mut buf = Vec::new();
        let _ = err.take(1_048_576).read_to_end(&mut buf);
        buf
    }));
    let deadline = Instant::now() + Duration::from_secs(8);
    let status = loop {
        match child.try_wait() {
            Ok(Some(status)) => break Some(status),
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(50)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                break None;
            }
        }
    };
    let stdout = out_reader.and_then(|h| h.join().ok()).unwrap_or_default();
    let stderr = err_reader.and_then(|h| h.join().ok()).unwrap_or_default();
    let status = status?;
    agy_account_result(status.success(), &stdout, &stderr)
}

fn agy_account_result(success: bool, stdout: &[u8], stderr: &[u8]) -> Option<bool> {
    let models = String::from_utf8_lossy(stdout);
    let diagnostics = format!("{models}\n{}", String::from_utf8_lossy(stderr)).to_ascii_lowercase();
    if ["authentication required", "not authenticated", "not logged in", "login required",
        "please log in", "please sign in"].iter().any(|message| diagnostics.contains(message)) {
        return Some(false);
    }
    if success && models.lines().any(|line| line.split_once('\t').is_some_and(|(id, name)|
        !id.is_empty() && !name.trim().is_empty())) {
        return Some(true);
    }
    None
}

fn login_script(path: &Path, args: &[&str], instruction: &str, proxy: Option<&str>) -> String {
    // Everything is fixed by the provider registry or an executable path found
    // locally. No prompt, token, URL or caller-supplied argument enters the shell.
    let executable_dir = path.parent().unwrap_or_else(|| Path::new("/usr/bin"));
    let proxy_exports = proxy.map_or_else(String::new, |value| {
        let value = quote(value);
        format!("if [[ -z \"$HTTPS_PROXY$https_proxy\" ]]; then export HTTPS_PROXY={value}; fi\nif [[ -z \"$HTTP_PROXY$http_proxy\" ]]; then export HTTP_PROXY={value}; fi\n")
    });
    format!("#!/bin/zsh\ncd -- \"$HOME\" || exit 1\nexport PATH={}:$PATH:/opt/homebrew/bin:/usr/local/bin\n{proxy_exports}printf '%s\\n' {}\nexec {} {}\n",
        quote(&executable_dir.to_string_lossy()), quote(instruction), quote(&path.to_string_lossy()),
        args.iter().map(|s|quote(s)).collect::<Vec<_>>().join(" "))
}
// Launch only the official client flow; never remove a stored credential or
// declare success merely because a window opened. gh asks which account to remove.
fn logout_args(id: &str) -> &'static [&'static str] {
    match id {
        "copilot" => &["auth", "logout", "--hostname", "github.com"],
        "claude" => &["auth", "logout"],
        "codex" => &["logout"],
        _ => &[],
    }
}
fn logout_instruction(id: &str) -> &'static str {
    match id {
        "copilot" => "Confirm the GitHub account to sign out in Terminal. This also signs that account out of other tools using GitHub CLI. Motchi will check the result.",
        "claude" => "Complete sign-out in the Claude client that opens (desktop: use its account menu). Claude desktop and Claude Code can have separate logins. Motchi will check the remaining account connection.",
        "antigravity" => "Complete sign-out in Antigravity (CLI: enter /logout). Motchi will check the account when you return.",
        "gemini" => "Complete sign-out in Gemini or Gemini CLI, then refresh the account in Motchi.",
        _ => "Use the official client's account settings to sign out, then refresh the account in Motchi. This may affect other apps sharing that login.",
    }
}
pub(crate) fn official_url(url:&str)->Result<Value,String>{
    #[cfg(windows)]
    let result=Command::new("rundll32.exe").args(["url.dll,FileProtocolHandler",url]).spawn();
    #[cfg(not(windows))]
    let result=Command::new(if cfg!(target_os="macos"){ "/usr/bin/open" }else{ "xdg-open" }).arg(url).spawn();
    result.map_err(|_|"Could not open the official setup guide")?;
    Ok(json!({"opened":true}))
}

pub fn open(root: &Path, id: &str, documentation: bool, sign_out: bool) -> Result<Value, String> {
    let spec = client(id).ok_or("Use this agent's own account or quota sign-in controls")?;
    if !cfg!(target_os="macos") {
        if documentation {return official_url(spec.docs);}
        #[cfg(windows)]
        if let Some(path)=program(&spec) {
            use std::os::windows::process::CommandExt;
            let args=if sign_out {logout_args(id)} else {spec.args};
            let mut command = Command::new(path);
            command.args(args).creation_flags(0x00000010);
            if id == "antigravity" {
                if let Some(home) = std::env::var_os("USERPROFILE") { command.current_dir(home); }
            }
            command.spawn().map_err(|_|"Could not start the official client. Follow its setup guide.")?;
            return Ok(json!({"opened":true,"instruction":if sign_out {logout_instruction(id)}else{spec.instruction}}));
        }
        return Err("Open the official client to manage its account, then refresh here. Setup guide has the installation steps.".into());
    }
    let mut command = Command::new("/usr/bin/open");
    let mut script = None;
    if documentation { command.arg(spec.docs); }
    else if sign_out && id != "claude" && application(&spec).is_some() {
        command.arg(application(&spec).ok_or("The official client is unavailable")?);
    }
    else if let Some(path) = program(&spec) {
        let directory = root.join("account-login");
        if directory.is_symlink() { return Err("Invalid account login directory".into()); }
        fs::create_dir_all(&directory).map_err(|_|"Could not prepare official login")?;
        #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;fs::set_permissions(&directory,fs::Permissions::from_mode(0o700)).map_err(|_|"Could not protect login directory")?;}
        let stamp=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_err(|_|"System time unavailable")?.as_nanos();
        let file=directory.join(format!("{id}-{stamp}.command"));
        let mut options=fs::OpenOptions::new();options.write(true).create_new(true);
        #[cfg(unix)] {use std::os::unix::fs::OpenOptionsExt;options.mode(0o700);}
        let proxy = if id == "antigravity" { system_proxy() } else { None };
        options.open(&file).and_then(|mut f|f.write_all(login_script(&path,if sign_out {logout_args(id)} else {spec.args},if sign_out {logout_instruction(id)} else {spec.instruction},proxy.as_deref()).as_bytes())).map_err(|_|"Could not prepare official login")?;
        command.args(["-a", "Terminal"]).arg(&file);script=Some(file);
    } else if let Some(path)=application(&spec) {command.arg(path);}
    else {return Err("The official sign-in client is not installed. Use Setup guide, or link an account already available on this computer.".into());}
    let result=command.stdout(Stdio::null()).stderr(Stdio::null()).status();
    if !result.is_ok_and(|s|s.success()) {if let Some(p)=script {let _=fs::remove_file(p);}return Err("Could not open the official sign-in. Your current account and settings are unchanged.".into());}
    Ok(json!({"opened":true,"instruction":if sign_out {logout_instruction(id)} else {spec.instruction}}))
}

#[cfg(test)] mod tests {
    use super::*;
    #[test] fn login_is_allowlisted_and_never_a_prompt() {
        assert!(client("copilot; touch /tmp/no").is_none());
        assert_eq!(client("copilot").unwrap().args,["auth","login","--hostname","github.com","--web"]);
        assert_eq!(client("claude").unwrap().args,["auth","login"]);
        let agy = client("antigravity").unwrap();
        assert_eq!(agy.programs, ["agy"]);
        assert_eq!(agy.app, Some(("Antigravity.app", "com.google.antigravity")));
        assert!(agy.args.is_empty());
        let gemini = client("gemini").unwrap();
        assert_eq!(gemini.programs, ["gemini"]);
        assert_eq!(gemini.app, Some(("Gemini.app", "com.google.GeminiMacOS")));
        assert!(gemini.args.is_empty());
        assert!(client("antigravity-cli").is_none());
        assert!(client("gemini-cli").is_none());
        assert!(!status("not-an-agent", false)["available"].as_bool().unwrap());
    }
    #[test] fn logout_keeps_provider_confirmation_and_uses_no_login_arguments() {
        assert_eq!(logout_args("copilot"), ["auth", "logout", "--hostname", "github.com"]);
        assert_eq!(logout_args("claude"), ["auth", "logout"]);
        assert!(logout_args("qwen").is_empty());
        assert!(!logout_args("copilot").contains(&"--user"));
        assert!(!logout_args("copilot").contains(&"--yes"));
    }
    #[test] fn executable_paths_and_instructions_are_literal_shell_words() {
        let script=login_script(Path::new("/tmp/a'b/$(touch nope)`bad`"), &["auth","login"], "Don't run $(anything)", None);
        assert!(script.contains("exec '/tmp/a'\"'\"'b/$(touch nope)`bad`' 'auth' 'login'"));
        assert!(script.contains("'Don'\"'\"'t run $(anything)'"));
        assert!(!script.contains("--force"));
    }
    #[test] fn agy_authentication_is_separate_from_connectivity() {
        assert_eq!(agy_account_result(true, b"gemini-4-neon-high\tGemini 4 Neon (High)\n", b""), Some(true));
        assert_eq!(agy_account_result(false, b"", b"Authentication required"), Some(false));
        assert_eq!(agy_account_result(false, b"", b"i/o timeout"), None);
        assert_eq!(agy_account_result(true, b"", b""), None);
    }
    #[cfg(target_os = "macos")]
    #[test] fn agy_launch_uses_an_enabled_system_proxy() {
        let proxy = mac_proxy("HTTPSEnable : 1\n HTTPSProxy : 127.0.0.1\n HTTPSPort : 7897\n");
        assert_eq!(proxy.as_deref(), Some("http://127.0.0.1:7897"));
        assert!(mac_proxy("HTTPSEnable : 0\n HTTPSProxy : 127.0.0.1\n HTTPSPort : 7897").is_none());
        let script = login_script(Path::new("/bin/agy"), &[], "Sign in", proxy.as_deref());
        assert!(script.contains("export HTTPS_PROXY='http://127.0.0.1:7897'"));
    }
}
