"""Prepare the pinned complete Agent HUD source with a narrow Motchi overlay.

Only writes a new build directory. Never changes agent settings or starts capture.
Upstream remains pinned; generated dependencies and binaries stay out of Git.
"""
import argparse
import io
import json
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
    values=json.loads(defaults.read_text());values['showsNumbers']=False
    defaults.write_text(json.dumps(values,indent=2)+'\n')
    replace(destination / 'src/packages/hud/src/BotMark.tsx',
            'key === "claude" ? loadClawd().catch(() => null) : null,', 'null, // Motchi: restricted sprite artwork excluded.')
    replace(destination / 'src/packages/hud/src/BotMark.tsx', 'import { loadClawd } from "./bots/clawd-sheet";\n', '')
    sheet = destination / 'src/packages/hud/src/bots/clawd-sheet.ts'
    s = sheet.read_text(); start = s.index('export function loadClawd()'); end = s.index('\n/**', start)
    sheet.write_text((s[:start] + 'export function loadClawd(): Promise<ClawdSheet> {\n  return Promise.resolve({});\n}\n' + s[end:]).replace('let loading: Promise<ClawdSheet> | undefined;\n', ''))
    native = destination / 'src/apps/desktop/src-tauri'
    config = json.loads((native / 'tauri.conf.json').read_text())
    config.update(productName=LOCK['product'], mainBinaryName=LOCK['product'], identifier=LOCK['identifier'])
    config['app']['windows'][0]['title'] = 'Motchi — Agent HUD settings'
    (native / 'tauri.conf.json').write_text(json.dumps(config, indent=2)+'\n')
    for name in ('motchi.rs',):
        shutil.copy2(HERE / 'upstream-overlay' / name, native / 'src' / name)
    (native / 'src/main.rs').write_text('''#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod motchi;
fn main() {
    motchi::configure_storage();
    let options=agent_hud_host::HostOptions { canonical_executable: motchi::installed_executable() };
    agent_hud_host::run_with_options(tauri::generate_context!(), Some(std::sync::Arc::new(motchi::Motchi::default())),options);
}
''')
    with (native / 'Cargo.toml').open('a') as out:
        out.write('\nserde_json.workspace = true\n')
    app = destination / 'src/apps/desktop/src'
    shutil.copy2(HERE / 'upstream-overlay/Motchi.tsx', app / 'Motchi.tsx')
    replace(app / 'main.tsx', 'import App from "@agent-hud/app";',
            'import App from "@agent-hud/app";\nimport { motchiPages } from "./Motchi";')
    replace(app / 'main.tsx', '<App />', '<App productName="Motchi" extensionPages={motchiPages} />')
    ui = destination / 'src/packages/app/src'
    shutil.copy2(HERE / 'upstream-overlay/MotchiDock.tsx', ui / 'MotchiDock.tsx')
    replace(ui / 'HUDSurface.tsx', 'import { HUDScene }', 'import { MotchiDock } from "./MotchiDock";\nimport { HUDScene }')
    replace(ui / 'HUDSurface.tsx', '    <HUDScene\n', '    <>\n    <MotchiDock edge={shownConfig.edge} geometry={geometry} primary={primary} />\n    <HUDScene\n')
    replace(ui / 'HUDSurface.tsx', '      flights={flights}\n    />', '      flights={flights}\n    />\n    </>')
    pointer = ui / 'lib/use-hud-pointer.ts'
    pointer.write_text(pointer.read_text().replace('.hud-dock-end"', '.hud-dock-end, .motchi-dock-target"'))
    (destination / 'MOTCHI-MODIFICATIONS.md').write_text(
        'Based on Agent HUD '+revision+' (Apache-2.0). Original licenses/notices retained.\n'
        'Motchi adds product branding, isolated storage and a companion extension.\n'
        'Restricted Clawd sprite artwork is excluded; provider marks retain their notices.\n'
        'No agent hooks, cross-agent messages or remote service are enabled by preparation.\n')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    print(prepare(args.source.resolve(), args.destination.resolve()))
