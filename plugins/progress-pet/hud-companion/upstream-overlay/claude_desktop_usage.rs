//! Claude's plan limits through the Claude desktop app's claude.ai sign-in.
use super::account::{profile, Folder};
use super::quota_windows::{plan_reading, profile_plan, windows};
use crate::account::{read_json, Answer, Host, HttpFailure, HttpRequest, Reading, Unread};
use crate::l10n;
use crate::Base;
use serde_json::{json, Value};
use std::time::Duration;

/// The Claude desktop app's data folder, where it keeps its claude.ai sign-in.
const DESKTOP: &str = "Claude";
const SITE: &str = "claude.ai";
const WEB_API: &str = "https://claude.ai/api";

/// Local browser observations are scoped to the freshly authenticated organization.
/// An expired window is absent, never an assumed replenished allowance.
fn observed_free_limits(saved:&Value,organization:&str,now:f64)->Value {
    let mut result=json!({});
    for (key,field) in [("5h","five_hour"),("7d","seven_day")] {
        let row=&saved[organization][key];
        if row["plan"]!="free" {continue;}
        let (Some(used),Some(reset),Some(at))=(row["usedPercent"].as_f64(),row["resetAt"].as_f64(),row["observedAt"].as_f64()) else {continue};
        if !used.is_finite()||!(0.0..=100.0).contains(&used)||!reset.is_finite()||!at.is_finite()||reset<=now||reset>now+8.*86400.||at>now+60.||at<now-8.*86400. {continue;}
        let Some(reset)=chrono::DateTime::from_timestamp(reset as i64,0) else {continue};
        let Some(at)=chrono::DateTime::from_timestamp(at as i64,0) else {continue};
        result[field]=json!({"utilization":used,"resets_at":reset.to_rfc3339(),"observedAt":at.to_rfc3339()});
    }
    result
}

/// The enabled browser observer authenticates inside claude.ai. Its bounded
/// metadata record is an independent source; desktop cookie access is unnecessary.
/// Expiring the identity also expires its authority to display saved windows.
fn from_browser(host: &dyn Host, folder: &Folder) -> Option<(Reading,f64)> {
    let saved=read_json(host,&host.folder(Base::AppData).join("Mochi/agent-hud/claude-browser-account.json"))?;
    if saved["version"]!=2 || saved["status"]!="connected" || saved["plan"]!="free" {return None;}
    let identity=|key:&str|saved[key].as_str().filter(|id| (20..=50).contains(&id.len()) && id.chars().all(|c|c.is_ascii_hexdigit()||c=='-'));
    let account=identity("account")?;
    let organization=identity("organization")?;
    let now=chrono::Utc::now().timestamp_millis() as f64/1000.;
    let verified=saved["verifiedAt"].as_f64()?;
    let received=saved["receivedAt"].as_f64()?;
    if !verified.is_finite()||!received.is_finite()||verified<now-180.||verified>now+5.||received<verified-5.||received>verified+30.||received>now+5. {return None;}
    let observed=observed_free_limits(&json!({organization:saved["windows"]}),organization,now);
    let who=json!({"accountUuid":account,"organizationUuid":organization,"emailAddress":"Claude browser account"});
    let mut reading=plan_reading(host,windows(&observed).unwrap_or_default(),&who,Some("free".into()),&folder.path);
    if let Some(account)=&mut reading.account {
        account["checkedAt"]=json!(chrono::DateTime::from_timestamp(verified as i64,0)?.to_rfc3339());
    }
    for row in &mut reading.quotas {
        let key=if row["windowDurationSeconds"]==18000 {"five_hour"} else {"seven_day"};
        row["observedAt"]=observed[key]["observedAt"].clone();
        row["name"]=json!(format!("{} · last observed",row["name"].as_str().unwrap_or("Free allowance")));
    }
    reading.notice=Some(if reading.quotas.is_empty() {
        if saved["quotaStatus"]=="request-failed" {
            "Claude browser account connected, but its usage request was refused or unavailable. Remaining allowance is unavailable. Keep Claude open; a normal completed browser message may report Free allowance metadata."
        } else {
            "Claude browser account connected, but Claude did not report a readable Free quota window. Remaining allowance is unavailable, not unlimited. A normal completed browser message may supply allowance metadata."
        }
    } else {
        "Claude Free allowance last observed in your signed-in browser. Activity elsewhere may reduce it. Keep Claude open to refresh; expiry never assumes a full refill."
    }.into());
    Some((reading,verified))
}

/// The public region redirect proves website availability, never account identity.
fn browser_region_notice(host:&dyn Host)->Option<(String,f64)> {
    let saved=read_json(host,&host.folder(Base::AppData).join("Mochi/agent-hud/claude-browser-availability.json"))?;
    if saved["version"]!=3||saved["status"]!="region-blocked" {return None;}
    let now=chrono::Utc::now().timestamp_millis() as f64/1000.;
    let at=saved["observedAt"].as_f64()?;
    let received=saved["receivedAt"].as_f64()?;
    if !at.is_finite()||!received.is_finite()||at<now-180.||at>now+5.||received<at-5.||received>at+30.||received>now+5. {return None;}
    Some(("Claude website reports that service is unavailable in the current region. Website messages cannot be sent while this restriction applies. Check Claude's supported locations at https://www.anthropic.com/supported-countries or contact Anthropic support.".into(),at))
}

fn desktop_unreadable() -> String {
    l10n::text(
        "暂时无法读取 Claude 桌面版的登录，稍后自动重试",
        "Couldn't read the Claude desktop app's sign-in; retrying shortly",
    )
}

/// claude.ai answered with Cloudflare's browser check. The desktop app, a
/// browser, passes it; this request can't. A signed-out Claude Code reads
/// without it once signed in again, so that is the way back.
fn desktop_challenged(signed_out: bool) -> String {
    if signed_out {
        l10n::text(
            "Claude Code 已退出登录，claude.ai 也要求浏览器验证；运行 claude 重新登录后更新额度",
            "Claude Code is signed out and claude.ai asked for a browser check. Run claude to sign in again to update the quota",
        )
    } else {
        l10n::text(
            "claude.ai 要求浏览器验证，暂时无法通过 Claude 桌面版读取额度，稍后自动重试",
            "claude.ai asked for a browser check, so the Claude desktop app's sign-in can't read the quota; retrying shortly",
        )
    }
}

/// The plan limits through the Claude desktop app's claude.ai sign-in, as
/// claude.ai's own usage page reads them. None when the desktop app has no
/// sign-in to offer, or the user did not allow reading it: the engine's
/// reason then stands. `signed_out`: Claude Code is installed but signed out.
/// Only the default `folder` is read this way.
/// The account the Claude desktop app last signed in to.
fn desktop_user(host: &dyn Host) -> Option<String> {
    read_json(
        host,
        &host.folder(Base::AppData).join(DESKTOP).join("config.json"),
    )?["lastKnownAccountUuid"]
        .as_str()
        .filter(|user| !user.is_empty())
        .map(str::to_owned)
}
/// Whether the desktop app last signed in to the account Claude Code last
/// signed in to in `folder`.
pub(super) fn desktop_is_claude_codes(host: &dyn Host, folder: &Folder) -> bool {
    desktop_user(host).is_some_and(|user| profile(host, folder)["accountUuid"] == user.as_str())
}
pub(super) fn from_desktop(
    host: &dyn Host,
    folder: &Folder,
    signed_out: bool,
) -> Option<Result<Reading, Unread>> {
    let region=browser_region_notice(host);
    if let Some((mut reading,verified))=from_browser(host,folder) {
        if let Some((notice,_))=region.filter(|(_,at)|*at>=verified) {
            reading.notice=Some(format!("{} {}",notice,reading.notice.unwrap_or_default()));
        }
        return Some(Ok(reading));
    }
    let result=from_desktop_session(host,folder,signed_out);
    if let Some((notice,_))=region {
        return Some(match result {
            Some(Ok(mut reading))=>{reading.notice=Some(format!("{} {}",notice,reading.notice.unwrap_or_default()));Ok(reading)},
            Some(Err(error))=>Err(error.reworded(|reason|format!("{reason} {notice}"))),
            None if signed_out=>Err(Unread::SignedOut(format!("Claude Code is signed out. {notice}"))),
            None=>Err(Unread::Failed(notice)),
        });
    }
    result
}

fn from_desktop_session(host:&dyn Host,folder:&Folder,signed_out:bool)->Option<Result<Reading,Unread>> {
    let session = match host.app_cookie(DESKTOP, SITE, "sessionKey") {
        Answer::Found(value) if !value.trim().is_empty() => value,
        Answer::Failed => return Some(Err(Unread::transient(desktop_unreadable()))),
        _ => return None,
    };
    let cookie = format!("sessionKey={}", session.trim());
    let get = |url: &str| {
        host.http_json(&HttpRequest {
            url,
            secrets: &[("Cookie", cookie.as_str())],
            headers: &[("Accept", "application/json")],
            body: None,
            timeout: Duration::from_secs(15),
        })
    };
    // A sign-in claude.ai refuses has ended: as good as none. Its browser
    // check says nothing about the sign-in, so it is named as itself.
    let failed = |failure: HttpFailure| match failure {
        HttpFailure::Status(401) => Some(Err(Unread::Failed(
            "Claude's desktop session could not authorize the quota request (401). Check the account in Claude, then refresh in Motchi.".into()))),
        HttpFailure::Status(403) => Some(Err(Unread::Failed(
            "Claude refused desktop quota access (403). Your desktop app may still be signed in; remaining limits cannot be verified through this connection.".into()))),
        HttpFailure::Challenged => Some(Err(if signed_out {
            Unread::SignedOut(desktop_challenged(true))
        } else {
            Unread::transient(desktop_challenged(false))
        })),
        failure => Some(Err(failure.unread())),
    };
    let user = desktop_user(host);
    let organization = host
        .app_cookie(DESKTOP, SITE, "lastActiveOrg")
        .found()
        .map(|organization| organization.trim().to_owned())
        .filter(|organization| !organization.is_empty());
    let cli = profile(host, folder);
    let same = desktop_is_claude_codes(host, folder)
        && cli["organizationUuid"].is_string()
        && organization
            .as_deref()
            .is_none_or(|organization| cli["organizationUuid"] == organization);
    let mut who = if same {
        // The account Claude Code last signed in to: its name and plan.
        cli
    } else {
        let account = match get(&format!("{WEB_API}/account")) {
            Ok(account) => account,
            Err(failure) => return failed(failure),
        };
        let memberships = account["memberships"]
            .as_array()
            .cloned()
            .unwrap_or_default();
        let membership = memberships
            .iter()
            .find(|membership| {
                organization.is_some()
                    && membership["organization"]["uuid"].as_str() == organization.as_deref()
            })
            .or(memberships.first())
            .cloned()
            .unwrap_or(Value::Null);
        let tier = membership["organization"]["rate_limit_tier"].as_str();
        json!({
            "accountUuid": user.as_deref().or(account["uuid"].as_str()),
            "organizationUuid": organization.as_deref().or(membership["organization"]["uuid"].as_str()),
            "emailAddress": account["email_address"],
            "organizationType": tier.filter(|tier| tier.contains("claude_max")).map(|_| "claude_max"),
            "organizationRateLimitTier": tier,
            "organizationCapabilities":membership["organization"]["capabilities"],
            "organizationRavenType":membership["organization"]["raven_type"],
        })
    };
    let Some(organization) = who["organizationUuid"]
        .as_str()
        .filter(|id| !id.is_empty() && id.chars().all(|c| c.is_ascii_hexdigit() || c == '-'))
    else {
        return Some(Err(Unread::transient(desktop_unreadable())));
    };
    let organization=organization.to_owned();
    let limits = match get(&format!("{WEB_API}/organizations/{organization}/usage")) {
        Ok(limits) => limits,
        Err(failure) => return failed(failure),
    };
    // A successful authenticated usage response can omit all numeric windows.
    // Keep account identity separate from allowance availability. Explicit errors
    // and malformed non-object responses still fail; never invent an allowance.
    if !limits.is_object() || limits.get("error").is_some_and(|v| !v.is_null()) {
        return Some(Err("Claude could not report usage for this sign-in. Refresh the account to try again.".into()));
    }
    if same && windows(&limits).is_none() {
        if let Ok(account)=get(&format!("{WEB_API}/account")) {
            if let Some(org)=account["memberships"].as_array().and_then(|rows|rows.iter().find(|m|m["organization"]["uuid"]==organization)).map(|m|&m["organization"]) {
                who["organizationRateLimitTier"]=org["rate_limit_tier"].clone();
                who["organizationCapabilities"]=org["capabilities"].clone();
                who["organizationRavenType"]=org["raven_type"].clone();
            }
        }
    }
    let caps=who["organizationCapabilities"].as_array();
    let free=who["organizationRavenType"].is_null() && who["organizationRateLimitTier"].as_str().is_some_and(|tier|
        tier=="claude_free"||tier=="default_claude_free"||(tier=="default_claude_ai"&&caps.is_some_and(|c|!c.iter().any(|v|v.as_str().is_some_and(|s|["pro","max","team","enterprise","ultra"].iter().any(|p|s.starts_with(&format!("claude_{p}"))))))));
    let observed=if free && windows(&limits).is_none() {
        let saved=read_json(host,&host.folder(Base::AppData).join("Mochi/agent-hud/claude-free-observations.json")).unwrap_or(Value::Null);
        observed_free_limits(&saved,&organization,chrono::Utc::now().timestamp() as f64)
    } else {Value::Null};
    let reported = windows(&limits).or_else(||windows(&observed));
    let mut reading = plan_reading(host, reported.unwrap_or_default(), &who, if free {Some("free".into())} else {profile_plan(&who)}, &folder.path);
    if observed.is_object() && !reading.quotas.is_empty() {
        for row in &mut reading.quotas {
            let key=if row["windowDurationSeconds"]==18000 {"five_hour"} else {"seven_day"};
            row["observedAt"]=observed[key]["observedAt"].clone();
            row["name"]=json!(format!("{} · last observed",row["name"].as_str().unwrap_or("Free allowance")));
        }
        reading.notice=Some("Claude Free balance observed in your browser after a message. Activity on other devices may reduce it. Expiry waits for a new observation; it does not assume a full refill.".into());
    }
    if reading.quotas.is_empty() {
        reading.notice = Some(l10n::text(
            "Claude 账户已连接，但未返回可读取的额度窗口。剩余额度未知，不代表无限。",
            "Claude account connected, but Claude did not report a readable quota window. Remaining allowance is unavailable, not unlimited.",
        ));
    }
    Some(Ok(reading))
}

#[cfg(test)]
mod observation_tests {
    use super::*;
    #[test]
    fn bounds_identity_and_expiry(){
        let v=json!({"org":{"5h":{"plan":"free","usedPercent":72.5,"resetAt":200.,"observedAt":90.}}});
        assert_eq!(observed_free_limits(&v,"org",100.)["five_hour"]["utilization"],72.5);
        assert!(windows(&observed_free_limits(&v,"other",100.)).is_none());
        assert!(windows(&observed_free_limits(&v,"org",201.)).is_none());
        for bad in [json!(101),json!(-1),json!("72"),Value::Null] {
            let mut changed=v.clone();changed["org"]["5h"]["usedPercent"]=bad;
            assert!(windows(&observed_free_limits(&changed,"org",100.)).is_none());
        }
    }
}
