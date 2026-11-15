//! User-initiated official client login. No credentials or account tokens cross UI IPC.
use serde_json::{json, Value};
use std::{fs, io::Write, path::{Path, PathBuf}, process::{Command, Stdio}};

struct Client {
    app: Option<(&'static str, &'static str)>,
    programs: &'static [&'static str],
    args: &'static [&'static str],
    instruction: &'static str,
    docs: &'static str,
}
fn client(id: &str) -> Option<Client> {
    let (app, programs, args, instruction, docs): (_, &[&str], &[&str], _, _) = match id {
        "claude" => (Some(("Claude.app", "com.anthropic.claudefordesktop")), &["claude"][..], &["auth", "login"][..], "Finish signing in to Claude Code, then return to Motchi and check the account.", "https://code.claude.com/docs/en/authentication"),
        // gh is the quota reader's first credential source. This connects the GitHub
        // identity for quota; it does not install Copilot or start a coding session.
        "copilot" => (None, &["gh"], &["auth", "login", "--hostname", "github.com", "--web"], "Complete GitHub sign-in in Terminal/browser, then check the account in Motchi. Incoming Copilot activity also needs the Copilot client.", "https://docs.github.com/en/copilot/how-tos/copilot-cli/cli-getting-started"),
        "cursor" => (Some(("Cursor.app", "com.todesktop.230313mzl4w4u92")), &[], &[], "Sign in in Cursor Settings, then return to Motchi and check the account.", "https://cursor.com/docs/cli/reference/authentication"),
        "antigravity" => (Some(("Antigravity.app", "com.google.antigravity")), &[], &[], "Sign in in Antigravity and keep it running, then check the account in Motchi.", "https://antigravity.google/docs/plans"),
        "hermes" => (None, &["hermes"], &["auth", "add", "nous", "--type", "oauth"], "Complete the official Nous Portal credential sign-in. Motchi reads Portal credits; other Hermes model providers keep their own accounts.", "https://github.com/NousResearch/hermes-agent"),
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
    spec.programs.iter().find_map(|name| agent_hud_platform::client_executable(name))
}
pub fn status(id: &str) -> Value {
    let Some(spec) = client(id) else { return json!({"available":false,"kind":"client","instruction":"Use the client account or quota sign-in shown below."}); };
    let cli = program(&spec).is_some();
    let app = application(&spec).is_some();
    json!({"available":cli||app,"kind":if cli {"terminal"} else {"app"},"instruction":spec.instruction,
        "notice":if cli||app {None} else {Some("Install the official client using its setup guide, then return here. Existing account readings can still be linked.")}})
}
fn quote(text: &str) -> String { format!("'{}'", text.replace('\'', "'\"'\"'")) }
fn login_script(path: &Path, args: &[&str], instruction: &str) -> String {
    // Everything is fixed by the provider registry or an executable path found
    // locally. No prompt, token, URL or caller-supplied argument enters the shell.
    format!("#!/bin/zsh\ncd -- \"$HOME\" || exit 1\nprintf '%s\\n' {}\nexec {} {}\n",
        quote(instruction), quote(&path.to_string_lossy()), args.iter().map(|s|quote(s)).collect::<Vec<_>>().join(" "))
}
pub fn open(root: &Path, id: &str, documentation: bool) -> Result<Value, String> {
    let spec = client(id).ok_or("Use this agent's own account or quota sign-in controls")?;
    let mut command = Command::new("/usr/bin/open");
    let mut script = None;
    if documentation { command.arg(spec.docs); }
    else if let Some(path) = program(&spec) {
        let directory = root.join("account-login");
        if directory.is_symlink() { return Err("Invalid account login directory".into()); }
        fs::create_dir_all(&directory).map_err(|_|"Could not prepare official login")?;
        #[cfg(unix)] {use std::os::unix::fs::PermissionsExt;fs::set_permissions(&directory,fs::Permissions::from_mode(0o700)).map_err(|_|"Could not protect login directory")?;}
        let stamp=std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_err(|_|"System time unavailable")?.as_nanos();
        let file=directory.join(format!("{id}-{stamp}.command"));
        let mut options=fs::OpenOptions::new();options.write(true).create_new(true);
        #[cfg(unix)] {use std::os::unix::fs::OpenOptionsExt;options.mode(0o700);}
        options.open(&file).and_then(|mut f|f.write_all(login_script(&path,spec.args,spec.instruction).as_bytes())).map_err(|_|"Could not prepare official login")?;
        command.args(["-a", "Terminal"]).arg(&file);script=Some(file);
    } else if let Some(path)=application(&spec) {command.arg(path);}
    else {return Err("The official sign-in client is not installed. Use Setup guide, or link an account already available on this computer.".into());}
    let result=command.stdout(Stdio::null()).stderr(Stdio::null()).status();
    if !result.is_ok_and(|s|s.success()) {if let Some(p)=script {let _=fs::remove_file(p);}return Err("Could not open the official sign-in. Your current account and settings are unchanged.".into());}
    Ok(json!({"opened":true,"instruction":spec.instruction}))
}

#[cfg(test)] mod tests {
    use super::*;
    #[test] fn login_is_allowlisted_and_never_a_prompt() {
        assert!(client("copilot; touch /tmp/no").is_none());
        assert_eq!(client("copilot").unwrap().args,["auth","login","--hostname","github.com","--web"]);
        assert_eq!(client("claude").unwrap().args,["auth","login"]);
        assert!(!status("not-an-agent")["available"].as_bool().unwrap());
    }
    #[test] fn executable_paths_and_instructions_are_literal_shell_words() {
        let script=login_script(Path::new("/tmp/a'b/$(touch nope)`bad`"), &["auth","login"], "Don't run $(anything)");
        assert!(script.contains("exec '/tmp/a'\"'\"'b/$(touch nope)`bad`' 'auth' 'login'"));
        assert!(script.contains("'Don'\"'\"'t run $(anything)'"));
        assert!(!script.contains("--force"));
    }
}
