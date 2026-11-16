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
LOCK = json.loads((HERE / 'upstream.lock.json').read_text())


def replace(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError(f'Upstream patch no longer applies exactly: {path.name}')
    path.write_text(source.replace(old, new))


def settings_assets(destination):
    """Bundle the existing settings view, with scripts externalized for CSP."""
    scripts = HERE.parent / 'skills/completion-pet/scripts'
    target = destination / 'src/apps/desktop/public/motchi'
    target.mkdir(parents=True, exist_ok=True)
    html = (scripts / 'dialog.html').read_text()
    inline = re.search(r'<script>([\s\S]*?)</script>', html)
    if not inline: raise ValueError('Settings script is missing')
    (target / 'settings-runtime.js').write_text(inline.group(1))
    html = html[:inline.start()] + '<script src="settings-runtime.js"></script>' + html[inline.end():]
    html = html.replace('<head>', '<head><script src="settings-embed.js"></script>')
    html = html.replace('</head>', '<link rel="stylesheet" href="settings-embed.css"></head>')
    (target / 'settings.html').write_text(html)
    shutil.copy2(HERE / 'motion/motchi-pet.js', target / 'motchi-pet.js')
    for name in ('characters.js', 'planning-ui.js', 'microphone-control.js', 'hud-surface.js', 'agent-hud-theme.css', 'agent-hud-settings.css', 'motchi-ui.css'):
        shutil.copy2(scripts / name, target / name)
    # HUD code is not loaded in this settings-only surface.
    (target / 'hud.js').write_text('/* Settings window: no conversation island. */\n')
    for name in ('settings-embed.js', 'settings-embed.css'):
        shutil.copy2(HERE / 'upstream-overlay' / name, target / name)


def codex_question_receipts(destination):
    """Adapt only ordinary-question acknowledgments; retain exact owner/turn checks."""
    client = destination / 'src/crates/platform/src/clients/codex'
    module = client / 'desktop.rs'
    source = module.read_text()
    if 'mod question_receipt;' not in source:
        replace(module, 'mod reply;\n', 'mod reply;\nmod question_receipt;\n')
    shutil.copy2(HERE / 'upstream-overlay/codex_question_receipt.rs', client / 'desktop/question_receipt.rs')
    shutil.copy2(HERE / 'upstream-overlay/codex_question_delivery_tests.rs', client / 'desktop/question_delivery_tests.rs')
    tests = client / 'desktop/tests.rs'
    include = '\ninclude!("question_delivery_tests.rs");\n'
    if include not in tests.read_text():
        with tests.open('a') as out: out.write(include)
    reply = client / 'desktop/reply.rs'
    old = 'if receipt["handledByClientId"] != item.owner || receipt["result"]["method"] != method {'
    new = 'if receipt["handledByClientId"] != item.owner || (method != pending::QUESTION_METHOD && receipt["result"]["method"] != method) {'
    if old in reply.read_text(): replace(reply, old, new)
    elif new not in reply.read_text(): raise ValueError('Unexpected Codex reply identity check')
    old = '''} else if receipt["result"]["result"]["result"]["turnId"]
            != item.turn_id.as_deref().unwrap_or("")
        {'''
    new = '} else if !super::question_receipt::confirms(&receipt, &item.owner, item.turn_id.as_deref()) {'
    if old in reply.read_text(): replace(reply, old, new)
    elif new not in reply.read_text(): raise ValueError('Unexpected Codex question turn check')



def conversation_messages(destination):
    """Expose the existing message owner to the private Motchi conversation socket."""
    service=destination/'src/crates/host/src/service.rs'
    old='                query: Arc::new(move |method, params| {\n                    let backend = queries.upgrade().ok_or("Application is stopping")?;\n                    let mut backend = backend.lock().unwrap_or_else(PoisonError::into_inner);\n                    backend.runtime.local_query(method, params)\n                }),'
    new='                query: Arc::new(move |method, params| {\n                    let backend = queries.upgrade().ok_or("Application is stopping")?;\n                    if method == "motchi_message" {\n                        let messages = backend.lock().unwrap_or_else(PoisonError::into_inner)\n                            .messages.clone().ok_or("Agent messaging is loading")?;\n                        // Release the backend lock: the one shared owner reads it itself.\n                        return messages.call(&params);\n                    }\n                    let mut backend = backend.lock().unwrap_or_else(PoisonError::into_inner);\n                    backend.runtime.local_query(method, params)\n                }),'
    if old in service.read_text(): replace(service,old,new)
    elif new not in service.read_text(): raise ValueError('Unexpected host query boundary')


def prepare(source, destination):
    revision = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != LOCK['revision']:
        raise ValueError('Use the exact pinned upstream revision; review upgrades separately.')
    if destination.exists():
        raise ValueError('Choose a new build directory; existing builds are preserved.')
    archive = subprocess.check_output(['git', '-C', str(source), 'archive', revision])
    destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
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
    values=json.loads(defaults.read_text());values['showsNumbers']=False
    replace(destination/'src/crates/host/src/hud/plans/tests.rs', 'let defaults = view(json!({}), json!({}));', 'let defaults = view(json!({"showsNumbers": true}), json!({}));')
    defaults.write_text(json.dumps(values,indent=2)+'\n')
    replace(destination / 'src/packages/hud/src/BotMark.tsx',
            'key === "claude" ? loadClawd().catch(() => null) : null,', 'null, // Motchi: restricted sprite artwork excluded.')
    replace(destination / 'src/packages/hud/src/BotMark.tsx', 'import { loadClawd } from "./bots/clawd-sheet";\n', '')
    sheet = destination / 'src/packages/hud/src/bots/clawd-sheet.ts'
    s = sheet.read_text(); start = s.index('export function loadClawd()'); end = s.index('\n/**', start)
    sheet.write_text((s[:start] + 'export function loadClawd(): Promise<ClawdSheet> {\n  return Promise.resolve({});\n}\n' + s[end:]).replace('let loading: Promise<ClawdSheet> | undefined;\n', ''))
    native = destination / 'src/apps/desktop/src-tauri'
    config = json.loads((native / 'tauri.conf.json').read_text())
    version=json.loads((HERE.parent/'plugin.json').read_text())['version']
    config.update(version=version, productName=LOCK['product'], mainBinaryName=LOCK['product'], identifier=LOCK['identifier'])
    config['app']['windows'][0]['title'] = 'Motchi — Agent HUD settings'
    (native / 'tauri.conf.json').write_text(json.dumps(config, indent=2)+'\n')
    shutil.copy2(HERE / 'upstream-overlay/claude_desktop_usage.rs', destination / 'src/crates/agents/src/claude/desktop_usage.rs')
    shutil.copy2(HERE / 'upstream-overlay/claude_desktop_account_tests.rs', destination / 'src/crates/agents/src/claude/motchi_account_tests.rs')
    replace(destination / 'src/crates/agents/src/claude/account_tests.rs',
            'read(&ended).err().as_ref().map(Unread::reason),\n        Some(signed_out)',
            'read(&ended).err().as_ref().map(Unread::reason),\n        Some("Claude\'s desktop session could not authorize the quota request (401). Check the account in Claude, then refresh in Motchi.")')
    with (destination / 'src/crates/agents/src/claude/account_tests.rs').open('a') as out:
        out.write('\ninclude!("motchi_account_tests.rs");\n')
    for name in ('motchi.rs','motchi_conversation.rs','motchi_accounts.rs'):
        shutil.copy2(HERE / 'upstream-overlay' / name, native / 'src' / name)
    (native / 'src/main.rs').write_text('''#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod motchi;
mod motchi_conversation;
mod motchi_accounts;
fn main() {
    motchi::configure_storage();
    let options=agent_hud_host::HostOptions { canonical_executable: motchi::installed_executable() };
    agent_hud_host::run_with_options(tauri::generate_context!(), Some(std::sync::Arc::new(motchi::Motchi::default())),options);
}
''')
    with (native / 'Cargo.toml').open('a') as out:
        out.write('\nserde_json.workspace = true\nagent-hud-platform.workspace = true\n')
    replace(destination / 'Cargo.lock', 'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",',
            'name = "agent-hud"\nversion = "0.1.0"\ndependencies = [\n "agent-hud-host",\n "agent-hud-platform",\n "serde_json",')
    app = destination / 'src/apps/desktop/src'
    shutil.copy2(HERE / 'upstream-overlay/Motchi.tsx', app / 'Motchi.tsx')
    replace(app / 'main.tsx', 'import App from "@agent-hud/app";',
            'import App from "@agent-hud/app";\nimport { motchiPages } from "./Motchi";')
    replace(app / 'main.tsx', '<App />', f'<App productName="Motchi" version="{version}" extensionPages={{motchiPages}} />')
    ui = destination / 'src/packages/app/src'
    shutil.copy2(HERE / 'upstream-overlay/UpdatesPane.tsx', ui / 'settings/UpdatesPane.tsx')
    replace(ui / 'settings/pages.ts', 'Agent HUD updates and beta releases.', 'Paired Motchi HUD and companion releases.')
    replace(ui / 'settings/pages.ts', 'Which agents Agent HUD follows, and their accounts.', 'Connect accounts, review usage and history, then configure agents.')
    shutil.copy2(HERE / 'upstream-overlay/MotchiDock.tsx', ui / 'MotchiDock.tsx')
    shutil.copy2(HERE / 'upstream-overlay/AgentConnections.tsx', ui / 'settings/agents/AgentConnections.tsx')
    shutil.copy2(HERE / 'upstream-overlay/agent-connection-state.ts', ui / 'settings/agents/agent-connection-state.ts')
    shutil.copy2(HERE / 'upstream-overlay/AgentDetail.tsx', ui / 'settings/agents/AgentDetail.tsx')

    shutil.copy2(HERE / 'motion/motchi-pet.js', ui / 'motchi-pet.js')
    meter = destination / 'src/packages/hud/src/usage-meter'
    shutil.copy2(HERE / 'upstream-overlay/UnavailableUsageRing.tsx', meter / 'UnavailableUsageRing.tsx')
    replace(meter / 'mark-usage.tsx', 'import { UsageRing } from "./UsageRing";',
            'import { UsageRing } from "./UsageRing";\nimport { UnavailableUsageRing } from "./UnavailableUsageRing";')
    replace(meter / 'mark-usage.tsx', '  return (\n    <UsageRing',
            '  if (!items.length) return <UnavailableUsageRing size={size} width={ringWidth} light={light}/>;\n  return (\n    <UsageRing')
    replace(ui / 'HUDSurface.tsx', 'import { HUDScene }', 'import { MotchiDock } from "./MotchiDock";\nimport { HUDScene }')
    replace(ui / 'HUDSurface.tsx', '    <HUDScene\n', '    <>\n    <MotchiDock edge={shownConfig.edge} geometry={geometry} primary={primary} look={shownConfig} />\n    <HUDScene\n')
    replace(ui / 'HUDSurface.tsx', '      flights={flights}\n    />', '      flights={flights}\n    />\n    </>')
    pointer = ui / 'lib/use-hud-pointer.ts'
    pointer.write_text(pointer.read_text().replace('.hud-dock-end"', '.hud-dock-end, .motchi-dock-target"'))
    (destination / 'MOTCHI-MODIFICATIONS.md').write_text(
        'Based on Agent HUD '+revision+' (Apache-2.0). Original licenses/notices retained.\n'
        'Motchi adds product branding, isolated storage and a companion extension.\n'
        'Restricted Clawd sprite artwork is excluded; provider marks retain their notices.\n'
        'No agent hooks, cross-agent messages or remote service are enabled by preparation.\n')
    settings_assets(destination)
    extension = destination / 'src/crates/host/src/extension.rs'
    replace(extension, 'pub use agent_hud_runtime::{delivery,', 'pub use agent_hud_runtime::{conversation_feed, delivery,')
    shutil.copy2(HERE / 'upstream-overlay/useMotchiConversation.ts', ui / 'useMotchiConversation.ts')
    replace(ui / 'App.tsx', 'import { useHUD }', 'import { useMotchiConversation } from "./useMotchiConversation";\nimport { useHUD }')
    replace(ui / 'App.tsx', 'snapshot: collectedSnapshot,', 'snapshot: rawSnapshot,')
    replace(ui / 'App.tsx', '  const extensionRequest =', '  const collectedSnapshot=useMotchiConversation(rawSnapshot);\n  const extensionRequest =')
    with extension.open('a') as out:
        out.write('\n/// Motchi: use the existing single Settings window and its page delivery.\npub fn show_product_settings(app: &tauri::AppHandle, page: &str) { crate::auxiliary::show_settings_page(app, page.to_owned()); }\n')
    codex_question_receipts(destination)
    conversation_messages(destination)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.source.resolve(), args.destination.resolve()))
