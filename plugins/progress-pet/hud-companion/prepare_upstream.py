"""Prepare the pinned complete Agent HUD source with a narrow Motchi overlay.

Only writes a new build directory. Never changes agent settings or starts capture.
Upstream remains pinned; generated dependencies and binaries stay out of Git.
"""
import argparse
import io
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / 'upstream.lock.json').read_text(encoding="utf-8"))


def replace(path, old, new):
    source = path.read_text(encoding="utf-8")
    if source.count(old) != 1:
        raise ValueError(f'Upstream patch no longer applies exactly: {path.name}')
    path.write_text(source.replace(old, new), encoding="utf-8")


def settings_assets(destination):
    """Bundle the existing settings view, with scripts externalized for CSP."""
    scripts = HERE.parent / 'skills/completion-pet/scripts'
    target = destination / 'src/apps/desktop/public/motchi'
    target.mkdir(parents=True, exist_ok=True)
    html = (scripts / 'dialog.html').read_text(encoding="utf-8")
    inline = re.search(r'<script>([\s\S]*?)</script>', html)
    if not inline: raise ValueError('Settings script is missing')
    (target / 'settings-runtime.js').write_text(inline.group(1), encoding="utf-8")
    html = html[:inline.start()] + '<script src="settings-runtime.js"></script>' + html[inline.end():]
    html = html.replace('<head>', '<head><script src="settings-embed.js"></script>')
    html = html.replace('</head>', '<link rel="stylesheet" href="settings-embed.css"></head>')
    (target / 'settings.html').write_text(html, encoding="utf-8")
    shutil.copy2(HERE / 'motion/motchi-pet.js', target / 'motchi-pet.js')
    for name in ('characters.js', 'planning-ui.js', 'microphone-control.js', 'hud-surface.js', 'agent-hud-theme.css', 'agent-hud-settings.css', 'motchi-ui.css'):
        shutil.copy2(scripts / name, target / name)
    # HUD code is not loaded in this settings-only surface.
    (target / 'hud.js').write_text('/* Settings window: no conversation island. */\n', encoding="utf-8")
    for name in ('settings-embed.js', 'settings-embed.css'):
        shutil.copy2(HERE / 'upstream-overlay' / name, target / name)


def codex_question_receipts(destination):
    """Adapt only ordinary-question acknowledgments; retain exact owner/turn checks."""
    client = destination / 'src/crates/platform/src/clients/codex'
    module = client / 'desktop.rs'
    source = module.read_text(encoding="utf-8")
    if 'mod question_receipt;' not in source:
        replace(module, 'mod reply;\n', 'mod reply;\nmod question_receipt;\n')
    shutil.copy2(HERE / 'upstream-overlay/codex_question_receipt.rs', client / 'desktop/question_receipt.rs')
    shutil.copy2(HERE / 'upstream-overlay/codex_question_delivery_tests.rs', client / 'desktop/question_delivery_tests.rs')
    tests = client / 'desktop/tests.rs'
    include = '\ninclude!("question_delivery_tests.rs");\n'
    if include not in tests.read_text(encoding="utf-8"):
        with tests.open('a', encoding="utf-8") as out: out.write(include)
    reply = client / 'desktop/reply.rs'
    old = 'if receipt["handledByClientId"] != item.owner || receipt["result"]["method"] != method {'
    new = 'if receipt["handledByClientId"] != item.owner || (method != pending::QUESTION_METHOD && receipt["result"]["method"] != method) {'
    if old in reply.read_text(encoding="utf-8"): replace(reply, old, new)
    elif new not in reply.read_text(encoding="utf-8"): raise ValueError('Unexpected Codex reply identity check')
    old = '''} else if receipt["result"]["result"]["result"]["turnId"]
            != item.turn_id.as_deref().unwrap_or("")
        {'''
    new = '} else if !super::question_receipt::confirms(&receipt, &item.owner, item.turn_id.as_deref()) {'
    if old in reply.read_text(encoding="utf-8"): replace(reply, old, new)
    elif new not in reply.read_text(encoding="utf-8"): raise ValueError('Unexpected Codex question turn check')



def conversation_messages(destination):
    """Expose the existing message owner to the private Motchi conversation socket."""
    service=destination/'src/crates/host/src/service.rs'
    old='                query: Arc::new(move |method, params| {\n                    let backend = queries.upgrade().ok_or("Application is stopping")?;\n                    let mut backend = backend.lock().unwrap_or_else(PoisonError::into_inner);\n                    backend.runtime.local_query(method, params)\n                }),'
    new='                query: Arc::new(move |method, params| {\n                    let backend = queries.upgrade().ok_or("Application is stopping")?;\n                    if method == "motchi_message" {\n                        let messages = backend.lock().unwrap_or_else(PoisonError::into_inner)\n                            .messages.clone().ok_or("Agent messaging is loading")?;\n                        // Release the backend lock: the one shared owner reads it itself.\n                        return messages.call(&params);\n                    }\n                    let mut backend = backend.lock().unwrap_or_else(PoisonError::into_inner);\n                    backend.runtime.local_query(method, params)\n                }),'
    if old in service.read_text(encoding="utf-8"): replace(service,old,new)
    elif new not in service.read_text(encoding="utf-8"): raise ValueError('Unexpected host query boundary')

    message_turn_evidence(destination)


def message_turn_evidence(destination):
    """Expose only the original owner's exact transcript turn, never task success."""
    path=destination/'src/crates/messaging/src/get.rs'
    patches=[
        ('        let mut ended_at = Value::Null;',
         '        let mut ended_at = Value::Null;\n        let mut turn_evidence = Value::Null;'),
        ('                message.turn = Some(found.turn.clone());',
         '''                message.turn = Some(found.turn.clone());
                if let Some(turn_id) = found.turn.id.as_deref().filter(|id| !id.is_empty()) {
                    turn_evidence = json!({
                        "kind": if found.done { "transcript/turn-ended" } else { "transcript/turn-started" },
                        "messageId": message.id, "turnId": turn_id,
                        "to": { "client": message.to.client, "sessionId": message.to.session_id }
                    });
                }'''),
        ('            "endedAt": ended_at,',
         '''            "endedAt": ended_at,
            "turnId": message.turn.as_ref().and_then(|turn| turn.id.as_deref()),
            "turnEvidence": turn_evidence,''')]
    for old,new in patches:
        source=path.read_text(encoding="utf-8")
        if new in source: continue
        replace(path,old,new)
    tests=destination/'src/crates/messaging/src/tests.rs'
    shutil.copy2(HERE/'upstream-overlay/motchi_message_tests.rs',tests.with_name('motchi_message_tests.rs'))
    include='\ninclude!("motchi_message_tests.rs");\n'
    if include not in tests.read_text(encoding="utf-8"):
        with tests.open('a',encoding="utf-8") as out:out.write(include)


def copilot_account_identity(destination):
    """Bind Copilot quota to the profile read with the same selected credential."""
    folder = destination / 'src/crates/agents/src/copilot'
    replace(folder / 'account.rs',
            '("X-Github-Api-Version", "2025-04-01"),',
            '("X-Github-Api-Version", if url == USER { "2025-04-01" } else { "2022-11-28" }),')
    replace(folder / 'account.rs', '''    let profile = get(host, "https://api.github.com/user", &key).ok();
    let label = profile.as_ref().and_then(|v| v["login"].as_str());
    let id = profile
        .as_ref()
        .and_then(|v| v["id"].as_u64())
        .and_then(|n| legacy_account("Copilot", &format!("github.com:{n}"), ""))
        .unwrap_or_else(|| {
            format!(
                "account:{}",
                crate::account::hash(&[
                    "Copilot",
                    "",
                    &format!("home:{}", host.home().to_string_lossy())
                ])
            )
        });''', '''    // A quota must belong to the identity verified with its selected token.
    // A refused profile is not evidence that the successful quota login ended.
    let identity_unavailable = || l10n::text(
        "无法验证 Copilot 账户身份，请刷新额度后重试",
        "Copilot account identity could not be verified. Refresh limits to try again.",
    );
    let profile = get(host, "https://api.github.com/user", &key)
        .map_err(|failure| failure.unread_as(identity_unavailable()))?;
    let label = profile["login"].as_str();
    let id = profile["id"].as_u64()
        .filter(|id| *id > 0)
        .and_then(|n| legacy_account("Copilot", &format!("github.com:{n}"), ""))
        .ok_or_else(|| Unread::from(identity_unavailable()))?;''')
    replace(folder / 'account_tests.rs', 'fn without_a_profile_the_account_is_the_home() {',
            'fn without_a_profile_the_quota_identity_is_unavailable() {')
    replace(folder / 'account_tests.rs', '''    let reading = read(&host).unwrap();
    let expected = format!(
        "account:{}",
        crate::account::hash(&["Copilot", "", "home:/h"])
    );
    assert_eq!(reading.account.unwrap()["id"], expected.as_str());''',
            '    assert!(matches!(read(&host), Err(Unread::Transient { .. })));')
    replace(folder / 'account_tests.rs',
            'let host = consenting(host).answer(USER, Ok(json!({"copilot_plan": "individual"})));',
            'let host = consenting(host).answer(USER, Ok(json!({"copilot_plan": "individual"})))\n        .answer(PROFILE, Ok(json!({"login": "octo", "id": 7})));')
    shutil.copy2(HERE / 'upstream-overlay/copilot_identity_tests.rs', folder / 'motchi_identity_tests.rs')
    with (folder / 'account_tests.rs').open('a', encoding="utf-8") as out:
        out.write('\ninclude!("motchi_identity_tests.rs");\n')


def codex_desktop_start(destination):
    """Load a created Desktop chat once, then use its verified IPC owner."""
    delivery = destination / 'src/crates/platform/src/delivery'
    for source, target in (
        ('codex_desktop_start.rs', 'desktop_start.rs'),
        ('codex_desktop_start_tests.rs', 'desktop_start_tests.rs'),
    ):
        shutil.copy2(HERE / 'upstream-overlay' / source, delivery / 'codex' / target)
    replace(delivery / 'codex/mod.rs', 'mod desktop;\n',
            'mod desktop;\nmod desktop_start;\npub(super) use desktop_start::{desktop_thread_link, start_created};\n')
    clients = delivery / 'starts/clients.rs'
    replace(clients, '        if !self.desktop(Provider::Codex) {\n',
            '        let desktop = self.desktop(Provider::Codex);\n        if !desktop {\n')
    replace(clients, '            server.end();\n            codex::queue_created(',
            '''            server.end();
            if desktop {
                return codex::start_created(
                    &self.config.codex_data,
                    self.runner.as_ref(),
                    &id,
                    request,
                    Duration::from_secs(12),
                );
            }
            codex::queue_created(''')
    process = delivery / 'process/mod.rs'
    replace(process, '''        if !(uri.starts_with("claude://resume?session=")
            || uri.starts_with("codex://threads/wake/"))
        {
            return Err(Failure::InvalidInput("Unsupported client link".into()));
        }
        let (executable, arguments) = host::link_opener(uri)?;''',
            '        let (executable, arguments) = client_link_opener(uri)?;')
    with process.open('a', encoding="utf-8") as out:
        out.write('''
/// Validate the supported routes before constructing any native launch command.
pub(in crate::delivery) fn client_link_opener(uri: &str) -> Result<(PathBuf, Vec<String>)> {
    if !(uri.starts_with("claude://resume?session=")
        || uri.starts_with("codex://threads/wake/")
        || codex::desktop_thread_link(uri))
    {
        return Err(Failure::InvalidInput("Unsupported client link".into()));
    }
    host::link_opener(uri)
}
''')


def hermes_results(destination):
    folder = destination / 'src/crates/agents/src/hermes'
    shutil.copy2(HERE / 'upstream-overlay/hermes_replies.rs', folder / 'replies.rs')
    shutil.copy2(HERE / 'upstream-overlay/hermes_replies_tests.rs', folder / 'hermes_replies_tests.rs')
    replace(folder / 'mod.rs', 'pub mod transcript;', 'pub mod transcript;\npub mod replies;')
    native = destination / 'src/apps/desktop/src-tauri'
    replace(native / 'Cargo.toml', 'agent-hud-host.workspace = true',
            'agent-hud-host.workspace = true\nagent-hud-agents.workspace = true')
    replace(destination / 'Cargo.lock',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-agents",\n "agent-hud-host",')
    replace(native / 'src/motchi_conversation.rs',
            'let replies:Vec<Value>=saved["replies"].as_object().into_iter().flat_map(|r|r.values()).take(64).cloned().collect();',
            'let mut replies:Vec<Value>=saved["replies"].as_object().into_iter().flat_map(|r|r.values()).take(64).cloned().collect();\n'
            '                            agent_hud_agents::hermes::replies::append(&snapshot,&mut replies);')


def notch_and_quota_marks(destination):
    hud = destination / 'src/packages/hud/src'
    scene = hud / 'scene'
    for name in ('NotchAgentMarks.tsx', 'QuotaExhaustedBadge.tsx', 'motchi-mark-status.css',
                 'GeminiAgyMark.tsx', 'GeminiAgyQuota.ts', 'gemini-agy-mark.css'):
        shutil.copy2(HERE / 'upstream-overlay' / name, scene / name)
    shutil.copy2(HERE / 'upstream-overlay/gemini-color.png', hud / 'assets/gemini-color.png')
    replace(hud / 'agent-artwork.ts', '  Antigravity: "antigravity",',
            '  Antigravity: "antigravity",\n  "Gemini agy": "gemini-color",')
    replace(hud / 'agent-artwork.ts', '  antigravity: "Antigravity",',
            '  antigravity: "Antigravity",\n  "gemini-agy": "Gemini agy",')
    replace(hud.parent / 'package.json', '    "./model": "./src/model.ts",',
            '    "./model": "./src/model.ts",\n    "./scene/GeminiAgyQuota": "./src/scene/GeminiAgyQuota.ts",')
    replace(hud / 'HUDScene.tsx', 'import { HUDMarkStrip }', 'import { NotchAgentMarks } from "./scene/NotchAgentMarks";\nimport { QuotaAccounts } from "./scene/QuotaExhaustedBadge";\nimport { HUDMarkStrip }')
    replace(hud / 'HUDScene.tsx', '      <ListedSessionsContext.Provider value={listedSessions}>',
            '      <QuotaAccounts.Provider value={snapshot}>\n      <ListedSessionsContext.Provider value={listedSessions}>')
    replace(hud / 'HUDScene.tsx', '      </ListedSessionsContext.Provider>',
            '      </ListedSessionsContext.Provider>\n      </QuotaAccounts.Provider>')
    replace(hud / 'HUDScene.tsx', '          </RestingStrip>\n          <DockEnds',
            '          </RestingStrip>\n'
            '          {config.mode === "notch" && !dragVisual && <NotchAgentMarks\n'
            '            strip={strip} width={width} vendors={vendors} light={light} bots={config.botLogos}\n'
            '            wings={endRects.wings} open={forceOpen} /> }\n'
            '          <DockEnds')
    mark = scene / 'AgentMark.tsx'
    replace(mark, 'import type { MutableRefObject } from "react";',
            'import { useId, type MutableRefObject } from "react";\n'
            'import { QuotaExhaustedBadge, QuotaResetTooltip, useFreeQuotaStatus } from "./QuotaExhaustedBadge";\n'
            'import { GeminiAgyMark } from "./GeminiAgyMark";\nimport { geminiAgyId } from "./GeminiAgyQuota";')
    replace(mark, '  const { quotaDisplay } = format;',
            '  const { quotaDisplay } = format;\n'
            '  const quotaStatus = useFreeQuotaStatus(vendor);\n'
            '  const quotaTooltip = useId();')
    replace(mark, '      className="hud-agent-mark"',
            '      className="hud-agent-mark"\n'
            '      data-motchi-quota-hovered={hovered === vendor.key && pointerInside ? true : undefined}\n'
            '      aria-describedby={quotaStatus ? quotaTooltip : undefined}')
    replace(mark, '        <BotMark\n',
            '        {vendor.key === geminiAgyId ? <GeminiAgyMark vendor={vendor} size={metrics.logo}\n'
            '          hovered={hovered === vendor.key && pointerInside && !dragVisual} animate={!reduceMotion && !dragVisual} /> : (\n'
            '        <BotMark\n')
    replace(mark, '            style={config.simpleStyle}',
            '            style={config.simpleStyle}\n'
            '            single={vendor.key === geminiAgyId}')
    replace(mark, '        {vendor.waiting > 0 && (',
            '        )}\n'
            '        {quotaStatus && <QuotaExhaustedBadge status={quotaStatus} />}\n'
            '        {vendor.waiting > 0 && (')
    replace(mark, '    </button>',
            '      <QuotaResetTooltip status={quotaStatus} id={quotaTooltip} />\n'
            '    </button>')


def prepare(source, destination):
    revision = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != LOCK['revision']:
        raise ValueError('Use the exact pinned upstream revision; review upgrades separately.')
    if destination.exists():
        raise ValueError('Choose a new build directory; existing builds are preserved.')
    archive = subprocess.check_output(['git', '-C', str(source), 'archive', revision])
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive), encoding="utf-8") as tar:
        for member in tar.getmembers():
            relative = Path(member.name)
            if relative.is_absolute() or '..' in relative.parts or member.issym() or member.islnk():
                raise ValueError('Unexpected archive path or link.')
            if member.name in LOCK['excludedAssets']:
                continue
            tar.extract(member, destination, filter='data')
    # Retain the permissively licensed procedural animation and provider marks.
    # Do not distribute Anthropic's restricted sprite table or fetch it at runtime.
    defaults=destination / 'src/packages/protocol/hud-defaults.json'
    replace(destination/'src/crates/platform/src/data_folder.rs', '("tauri.conf.json", MAC),', '// Motchi names its bundle separately and supplies AGENTHUD_DATA_DIR.\n            ("tauri.conf.json", "io.motchi.hud"),')
    replace(destination/'src/crates/platform/src/data_folder.rs', '("tauri.windows.conf.json", WINDOWS),', '("tauri.windows.conf.json", "io.motchi.hud"),')
    values=json.loads(defaults.read_text(encoding="utf-8"));values['showsNumbers']=False
    replace(destination/'src/crates/host/src/hud/plans/tests.rs', 'let defaults = view(json!({}), json!({}));', 'let defaults = view(json!({"showsNumbers": true}), json!({}));')
    defaults.write_text(json.dumps(values,indent=2)+'\n', encoding="utf-8")
    replace(destination / 'src/packages/hud/src/BotMark.tsx',
            'key === "claude" ? loadClawd().catch(() => null) : null,', 'null, // Motchi: restricted sprite artwork excluded.')
    replace(destination / 'src/packages/hud/src/BotMark.tsx', 'import { loadClawd } from "./bots/clawd-sheet";\n', '')
    # WKWebView can discard a hidden canvas backing store. Invalidate cached
    # pixels on restore/resume and keep provider artwork visible during loss.
    mark = destination / 'src/packages/hud/src/BotMark.tsx'
    replace(mark, '        onReady: () => setReady(true),', '        onReady: () => setReady(true),\n        onLost: () => setReady(false),')
    replace(mark, '      wake.current = painter.wake;\n    });', '      wake.current = painter.wake;\n    }).catch(() => { if (!disposed) setReady(false); });')
    painter = destination / 'src/packages/hud/src/bots/mark-painter.ts'
    replace(painter, '    onReady,', '    onReady,\n    onLost,')
    replace(painter, '    onReady: () => void;', '    onReady: () => void;\n    onLost?: () => void;')
    replace(painter, '    if (layout !== layoutKey) {', '    if (layout !== layoutKey || canvas.width !== extent || canvas.height !== extent) {')
    replace(painter, '  const resume = () => {\n    step();\n  };', '  const resume = () => {\n    // Same-size restoration must redraw even when the actor is idle.\n    paintedKey = layoutKey = imageKey = "";\n    image = null; logos.clear(); actor.invalidate();\n    step();\n  };\n  const lost = (event: Event) => {\n    event.preventDefault(); cancelTimer(); announced = false; onLost?.();\n  };')
    replace(painter, '  window.addEventListener("resize", resume);', '  window.addEventListener("resize", resume);\n  window.addEventListener("pageshow", resume);\n  canvas.addEventListener("contextlost", lost);\n  canvas.addEventListener("contextrestored", resume);')
    replace(painter, '      window.removeEventListener("resize", resume);', '      window.removeEventListener("resize", resume);\n      window.removeEventListener("pageshow", resume);\n      canvas.removeEventListener("contextlost", lost);\n      canvas.removeEventListener("contextrestored", resume);')
    sheet = destination / 'src/packages/hud/src/bots/clawd-sheet.ts'
    s = sheet.read_text(encoding="utf-8"); start = s.index('export function loadClawd()'); end = s.index('\n/**', start)
    sheet.write_text((s[:start] + 'export function loadClawd(): Promise<ClawdSheet> {\n  return Promise.resolve({});\n}\n' + s[end:]).replace('let loading: Promise<ClawdSheet> | undefined;\n', ''), encoding="utf-8")
    native = destination / 'src/apps/desktop/src-tauri'
    shutil.copy2(HERE / 'upstream-overlay/motchi-native-build.rs', native / 'build.rs')
    shutil.copy2(HERE / 'upstream-overlay/claude_free_notice.m', native / 'src/claude_free_notice.m')
    config = json.loads((native / 'tauri.conf.json').read_text(encoding="utf-8"))
    version=json.loads((HERE.parent/'plugin.json').read_text(encoding="utf-8"))['version']
    config.update(version=version, productName=LOCK['product'], mainBinaryName=LOCK.get('binary',LOCK['product']), identifier=LOCK['identifier'])
    windows_config=native/'tauri.windows.conf.json'
    if windows_config.exists():
        win=json.loads(windows_config.read_text(encoding='utf-8'));win['identifier']=LOCK['identifier']
        windows_config.write_text(json.dumps(win,indent=2)+'\n',encoding='utf-8')
    config['app']['windows'][0]['title'] = 'Motchi Hub'
    (native / 'tauri.conf.json').write_text(json.dumps(config, indent=2)+'\n', encoding="utf-8")
    shutil.copy2(HERE / 'upstream-overlay/claude_desktop_usage.rs', destination / 'src/crates/agents/src/claude/desktop_usage.rs')
    copilot_account_identity(destination)
    shutil.copy2(HERE / 'upstream-overlay/claude_desktop_account_tests.rs', destination / 'src/crates/agents/src/claude/motchi_account_tests.rs')
    replace(destination / 'src/crates/agents/src/claude/account_tests.rs',
            'read(&ended).err().as_ref().map(Unread::reason),\n        Some(signed_out)',
            'read(&ended).err().as_ref().map(Unread::reason),\n        Some("Claude\'s desktop session could not authorize the quota request (401). Check the account in Claude, then refresh in Motchi.")')
    with (destination / 'src/crates/agents/src/claude/account_tests.rs').open('a', encoding="utf-8") as out:
        out.write('\ninclude!("motchi_account_tests.rs");\n')
    for name in ('motchi.rs','motchi_conversation.rs','motchi_accounts.rs','motchi_workbench.rs'):
        shutil.copy2(HERE / 'upstream-overlay' / name, native / 'src' / name)
    (native / 'src/main.rs').write_text('''#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod motchi;
mod motchi_conversation;
mod motchi_accounts;
mod motchi_workbench;
fn main() {
    motchi::configure_storage();
    let options=agent_hud_host::HostOptions { canonical_executable: motchi::installed_executable() };
    agent_hud_host::run_with_options(tauri::generate_context!(), Some(std::sync::Arc::new(motchi::Motchi::default())),options);
}
''', encoding="utf-8")
    with (native / 'Cargo.toml').open('a', encoding="utf-8") as out:
        out.write('\nserde_json.workspace = true\nagent-hud-platform.workspace = true\nchrono.workspace = true\nsha2.workspace = true\n')
    replace(destination / 'Cargo.lock', 'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",\n "agent-hud-platform",\n "chrono",\n "serde_json",\n "sha2",')
    app = destination / 'src/apps/desktop/src'
    replace(app.parent / 'package.json', '    "@agent-hud/ui": "workspace:*",\n',
            '    "@agent-hud/ui": "workspace:*",\n    "@tauri-apps/api": "catalog:",\n')
    desktop_importer = '''  src/apps/desktop:
    dependencies:
      '@agent-hud/app':
        specifier: workspace:*
        version: link:../../packages/app
      '@agent-hud/ui':
        specifier: workspace:*
        version: link:../../packages/ui
'''
    replace(destination / 'pnpm-lock.yaml', desktop_importer,
            desktop_importer + "      '@tauri-apps/api':\n        specifier: 'catalog:'\n        version: 2.12.4\n")
    shutil.copy2(HERE / 'upstream-overlay/Motchi.tsx', app / 'Motchi.tsx')
    for name in ('Workbench.tsx','TaskComposer.tsx','workbench.css'):
        shutil.copy2(HERE/'upstream-overlay'/name,app/name)
    replace(app / 'main.tsx', 'import App from "@agent-hud/app";',
            'import App from "@agent-hud/app";\nimport { motchiPages } from "./Motchi";')
    replace(app / 'main.tsx', '<App />', f'<App productName="Motchi Hub" version="{version}" extensionPages={{motchiPages}} />')
    ui = destination / 'src/packages/app/src'
    shutil.copy2(HERE / 'upstream-overlay/UpdatesPane.tsx', ui / 'settings/UpdatesPane.tsx')
    replace(ui / 'settings/pages.ts', 'Agent HUD updates and beta releases.', 'Paired Motchi Hub and companion releases.')
    replace(ui / 'settings/pages.ts', 'Which agents Agent HUD follows, and their accounts.', 'Connect accounts, review usage and history, then configure agents.')
    shutil.copy2(HERE / 'upstream-overlay/MotchiDock.tsx', ui / 'MotchiDock.tsx')
    shutil.copy2(HERE / 'upstream-overlay/AgentConnections.tsx', ui / 'settings/agents/AgentConnections.tsx')
    replace(ui / 'settings/agents/AgentWebSignIn.tsx', '{site.signedIn && (', '{site.signedIn && !ended && (')
    shutil.copy2(HERE / 'upstream-overlay/agent-connection-state.ts', ui / 'settings/agents/agent-connection-state.ts')
    shutil.copy2(HERE / 'upstream-overlay/AgentDetail.tsx', ui / 'settings/agents/AgentDetail.tsx')
    shutil.copy2(HERE / 'upstream-overlay/AgentRoles.tsx', ui / 'settings/agents/AgentRoles.tsx')
    agents = ui / 'settings/agents'
    shutil.copy2(HERE / 'upstream-overlay/GeminiAgyAccount.tsx', agents / 'GeminiAgyAccount.tsx')
    shutil.copy2(HERE / 'upstream-overlay/KimiDesktopConnection.tsx', agents / 'KimiDesktopConnection.tsx')
    replace(agents / 'AgentsPage.tsx', 'import { AgentDetail } from "./AgentDetail";',
            'import { AgentDetail } from "./AgentDetail";\nimport { GeminiAgyAccount } from "./GeminiAgyAccount";\n'
            'import { KimiDesktopConnection, kimiDesktopId } from "./KimiDesktopConnection";\n'
            'import { geminiAgyId } from "@agent-hud/hud/scene/GeminiAgyQuota";')
    replace(agents / 'AgentsPage.tsx', '  const source =',
            '  const showGeminiAgy = selectedID === geminiAgyId;\n'
            '  const showKimiDesktop = selectedID === kimiDesktopId;\n  const source =')
    replace(agents / 'AgentsPage.tsx', '        selected={source?.id}',
            '        selected={showKimiDesktop || showGeminiAgy ? selectedID : source?.id}\n'
            '        geminiAgyEnabled={snapshot.settings.geminiAgyEnabled !== false}')
    replace(agents / 'AgentsPage.tsx', '        {source && (',
            '        {showKimiDesktop ? (\n          <KimiDesktopConnection action={action} t={t} />\n'
            '        ) : showGeminiAgy ? (\n          <GeminiAgyAccount snapshot={snapshot} action={action} active={active} t={t} />\n        ) : source && (')
    replace(agents / 'AgentList.tsx', 'import type { Text } from "../SettingsPrimitives";',
            'import type { Text } from "../SettingsPrimitives";\n'
            'import { kimiDesktopId } from "./KimiDesktopConnection";\n'
            'import { geminiAgyId, geminiAgyName } from "@agent-hud/hud/scene/GeminiAgyQuota";')
    replace(agents / 'AgentList.tsx', '  selected,\n  select,',
            '  selected,\n  geminiAgyEnabled,\n  select,')
    replace(agents / 'AgentList.tsx', '  selected?: string;',
            '  selected?: string;\n  geminiAgyEnabled: boolean;')
    replace(agents / 'AgentList.tsx', '<span className="agents-list-name">{provider.name}</span>',
            '<span className="agents-list-name">{provider.id === "kimi" ? "Kimi Code" : provider.name}</span>')
    replace(agents / 'AgentList.tsx', '      {found.map(item)}', '''      {found.map(item)}
      <button
        type="button"
        className={`agents-list-item${geminiAgyId === selected ? " is-selected" : ""}${geminiAgyEnabled ? "" : " is-off"}`}
        aria-label={geminiAgyName}
        aria-current={geminiAgyId === selected ? "true" : undefined}
        onClick={() => select(geminiAgyId)}
      >
        <HUDLogo source={geminiAgyId} size={18} />
        <span className="agents-list-name">{geminiAgyName}</span>
        {!geminiAgyEnabled && <span className="agents-list-state">{t("Off", "已关闭")}</span>}
      </button>
      <button
        type="button"
        className={`agents-list-item${kimiDesktopId === selected ? " is-selected" : ""}`}
        aria-label="Kimi Desktop"
        aria-current={kimiDesktopId === selected ? "true" : undefined}
        onClick={() => select(kimiDesktopId)}
      >
        <HUDLogo source="kimi" size={18} />
        <span className="agents-list-name">Kimi Desktop</span>
      </button>''')
    replace(ui / 'settings/AntigravityAccounts.tsx', 't("Antigravity CLI accounts", "Antigravity CLI 账户")',
            't("Gemini agy quota connection", "Gemini agy 额度连接")')

    shutil.copy2(HERE / 'motion/motchi-pet.js', ui / 'motchi-pet.js')
    meter = destination / 'src/packages/hud/src/usage-meter'
    shutil.copy2(HERE / 'upstream-overlay/UnavailableUsageRing.tsx', meter / 'UnavailableUsageRing.tsx')
    windows = meter / 'mark-windows.ts'
    replace(windows, 'import { MAX_USAGE_ITEMS } from "./arcs.ts";',
            'import { MAX_USAGE_ITEMS } from "./arcs.ts";\nimport { geminiAgyId } from "../scene/GeminiAgyQuota";')
    replace(windows, '  const shown = vendor.quotas.filter(\n    (row) => blockRows([row], layout?.blocks?.[row.vendor]).length,\n  );',
            '  const singleWindow = vendor.quotas[0]?.vendor === geminiAgyId;\n'
            '  const shown = vendor.quotas.filter((row) =>\n'
            '    (!singleWindow || !resetPassed(row, now)) &&\n'
            '    blockRows([row], layout?.blocks?.[row.vendor]).length,\n  );')
    replace(windows, '  const account = quotaAccountKey(tightest ?? shown[0]);',
            '  if (singleWindow) return tightest ? [tightest] : [];\n'
            '  const account = quotaAccountKey(tightest ?? shown[0]);')
    replace(meter / 'mark-usage.tsx', 'import { UsageRing } from "./UsageRing";',
            'import { UsageRing } from "./UsageRing";\nimport { UnavailableUsageRing } from "./UnavailableUsageRing";')
    replace(meter / 'mark-usage.tsx', '  return (\n    <UsageRing',
            '  if (!items.length) return <UnavailableUsageRing size={size} width={ringWidth} light={light}/>;\n  return (\n    <UsageRing')
    replace(meter / 'mark-usage.tsx', '  style,\n  items,',
            '  style,\n  single = false,\n  items,')
    replace(meter / 'mark-usage.tsx', '  style: RingStyle;\n  items: RingItem[];',
            '  style: RingStyle;\n  single?: boolean;\n  items: RingItem[];')
    replace(meter / 'mark-usage.tsx', '      style={style}\n      items={items}',
            '      style={single ? "rings" : style}\n      items={single ? items.slice(0, 1) : items}')
    replace(meter / 'mark-usage.tsx', '      track={markTrack(light)}\n      reduceMotion={reduceMotion}\n      styles=',
            '      track={markTrack(light)}\n      reduceMotion={single || reduceMotion}\n      styles=')
    replace(ui / 'HUDSurface.tsx', 'import { HUDScene }',
            'import { MotchiDock } from "./MotchiDock";\n'
            'import { geminiAgyHUD } from "@agent-hud/hud/scene/GeminiAgyQuota";\n'
            'import { useGeminiAgyClient } from "./settings/agents/GeminiAgyAccount";\nimport { HUDScene }')
    shutil.copy2(HERE / 'upstream-overlay/useClaudeDesktopFreeUntil.ts', ui / 'useClaudeDesktopFreeUntil.ts')
    replace(destination / 'src/packages/protocol/src/snapshot.ts', 'export interface Snapshot {',
            'export interface Snapshot {\n  /** Motchi HUD: a Claude Desktop Free-limit banner deadline, in epoch milliseconds. */\n  claudeDesktopFreeUntil?: number | null;')
    replace(ui / 'HUDSurface.tsx', 'import { useHUDPointer }', 'import { useClaudeDesktopFreeUntil } from "./useClaudeDesktopFreeUntil";\nimport { useHUDPointer }')
    replace(ui / 'HUDSurface.tsx', '  const nativePointer = useHUDPointer(screenId);',
            '  const nativePointer = useHUDPointer(screenId);\n  const claudeDesktopFreeUntil = useClaudeDesktopFreeUntil(snapshot);\n'
            '  const { status: geminiAgy } = useGeminiAgyClient(snapshot.mode !== "demo" && snapshot.settings.geminiAgyEnabled !== false);')
    replace(ui / 'HUDSurface.tsx', '      snapshot={snapshot}',
            '      snapshot={geminiAgyHUD({...snapshot, claudeDesktopFreeUntil}, geminiAgy?.available === true)}')
    replace(ui / 'HUDSurface.tsx', '    <HUDScene\n', '    <>\n    <MotchiDock edge={dragPreview?.edge ?? shownConfig.edge} mode={dragPreview?.mode ?? shownConfig.mode} geometry={geometry} primary={primary} look={shownConfig} />\n    <HUDScene\n')
    replace(ui / 'HUDSurface.tsx', '      flights={flights}\n    />', '      flights={flights}\n    />\n    </>')
    pointer = ui / 'lib/use-hud-pointer.ts'
    pointer.write_text(pointer.read_text(encoding="utf-8").replace('.hud-dock-end"', '.hud-dock-end, .motchi-dock-target, .motchi-notch-agents"'), encoding="utf-8")
    notch_and_quota_marks(destination)
    replace(destination / 'src/packages/protocol/src/settings.ts', '  antigravityCliSettings?: string[];',
            '  antigravityCliSettings?: string[];\n  geminiAgyEnabled?: boolean;')
    core = destination / 'src/crates/core/src'
    replace(core / 'lib.rs', '"antigravityCliSettings":[]', '"antigravityCliSettings":[],"geminiAgyEnabled":true')
    replace(core / 'settings.rs', '            | "readCopilotQuota"',
            '            | "geminiAgyEnabled"\n            | "readCopilotQuota"')
    (destination / 'MOTCHI-MODIFICATIONS.md').write_text(
        'Based on Agent HUD '+revision+' (Apache-2.0). Original licenses/notices retained.\n'
        'Motchi adds product branding, isolated storage and a companion extension.\n'
        'Restricted Clawd sprite artwork is excluded; provider marks retain their notices.\n'
        'No agent hooks, cross-agent messages or remote service are enabled by preparation.\n', encoding="utf-8")
    # Keep Agent HUD's actual folding/flight renderer; supply missing mailbox ends.
    for name in ('flight-ends.ts','FlightLayer.tsx'):
        shutil.copy2(HERE/'upstream-overlay'/name, destination/'src/packages/hud/src/scene'/name)
    settings_assets(destination)
    extension = destination / 'src/crates/host/src/extension.rs'
    replace(extension, 'pub use agent_hud_runtime::{delivery,', 'pub use agent_hud_runtime::{conversation_feed, delivery,')
    shutil.copy2(HERE / 'upstream-overlay/useMotchiConversation.ts', ui / 'useMotchiConversation.ts')
    replace(ui / 'App.tsx', 'import { useHUD }', 'import { useMotchiConversation } from "./useMotchiConversation";\nimport { useHUD }')
    replace(ui / 'App.tsx', 'snapshot: collectedSnapshot,', 'snapshot: rawSnapshot,')
    replace(ui / 'App.tsx', '  const extensionRequest =', '  const collectedSnapshot=useMotchiConversation(rawSnapshot);\n  const extensionRequest =')
    with extension.open('a', encoding="utf-8") as out:
        out.write('\n/// Motchi: use the existing single Settings window and its page delivery.\npub fn show_product_settings(app: &tauri::AppHandle, page: &str) { crate::auxiliary::show_settings_page(app, page.to_owned()); }\n')
    codex_question_receipts(destination)
    codex_desktop_start(destination)
    conversation_messages(destination)
    hermes_results(destination)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.source.resolve(), args.destination.resolve()))
