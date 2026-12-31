"""Build a prepared Mac host, with original engine/MCP resources and notices.

Requires Node, pnpm, Bun and Rust on PATH. Dependencies use upstream lockfiles.
Writes a new .app only; install/restart and hook opt-in are separate operations.
"""
import argparse
from importlib.metadata import distribution
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile


def bundle_companion(contents):
    script = Path(__file__).resolve().parents[1] / 'skills/completion-pet/scripts/completion_pet.py'
    with tempfile.TemporaryDirectory(prefix='motchi-service-build-') as temporary:
        env = dict(os.environ, TMPDIR=temporary)
        output = subprocess.check_output(
            [sys.executable, str(script), '--project', temporary, '--hud', '--prepare-app'],
            cwd=temporary, env=env, text=True,
        )
        prepared = Path(next(line.removeprefix('Desktop app ready: ') for line in output.splitlines()
                             if line.startswith('Desktop app ready: ')))
        helper = contents / 'Helpers/Motchi Service.app'
        shutil.copytree(prepared, helper)
        (helper / 'Contents/Resources/launch.json').unlink()
        info_path = helper / 'Contents/Info.plist'
        info = plistlib.loads(info_path.read_bytes())
        icon = Path(__file__).resolve().parent / 'upstream-overlay/icons/icon.icns'
        if icon.is_file():
            shutil.copy2(icon, helper / 'Contents/Resources/icon.icns')
            info['CFBundleIconFile'] = 'icon.icns'
        info.update(CFBundleIdentifier='io.motchi.hud.service', CFBundleName='Motchi Service')
        info_path.write_bytes(plistlib.dumps(info))
    pdf = distribution('pypdf')
    for entry in pdf.files or ():
        if entry.parts[0] in ('pypdf', f'pypdf-{pdf.version}.dist-info') and '..' not in entry.parts and entry.suffix != '.pyc':
            source = pdf.locate_file(entry)
            if source.is_file():
                target = helper / 'Contents/Resources' / entry
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)


def _version_tuple(raw):
    parts = []
    for chunk in str(raw or '').split('.'):
        digits = ''.join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def check_version_floor(build_version, installed_app=None):
    installed = Path(installed_app) if installed_app else Path.home() / 'Applications/Motchi Hub.app'
    plist = installed / 'Contents/Info.plist'
    if not plist.is_file():
        return
    current = plistlib.loads(plist.read_bytes()).get('CFBundleShortVersionString', '')
    if current and _version_tuple(build_version) < _version_tuple(current):
        raise ValueError(
            f'Refusing to build version {build_version} below installed Motchi Hub {current}. '
            'Rebase onto the latest Hub release branch first.'
        )


def build(source, app, debug=False):
    if app.exists():
        raise ValueError('Choose a new output app; existing installations are preserved.')
    if not (source / 'MOTCHI-MODIFICATIONS.md').is_file():
        raise ValueError('Run prepare_upstream.py first.')
    version = json.loads((Path(__file__).resolve().parents[1] / 'plugin.json').read_text())['version']
    check_version_floor(version)
    profile = 'debug' if debug else 'release'
    cargo_flags = [] if debug else ['--release']
    env = dict(os.environ, CARGO_PROFILE_DEV_DEBUG='0', CARGO_PROFILE_RELEASE_DEBUG='0',
               CARGO_PROFILE_RELEASE_STRIP='symbols',
               CARGO_INCREMENTAL='0',
               CARGO_BUILD_JOBS=os.environ.get('CARGO_BUILD_JOBS', '3' if os.environ.get('CI') else '1'))
    if debug:
        env['TAURI_ENV_DEBUG'] = 'true'
    else:
        env.pop('TAURI_ENV_DEBUG', None)
    def run(*args):
        subprocess.run(args, cwd=source, env=env, check=True)
    pnpm = shutil.which('pnpm')
    pnpm_cmd = [pnpm] if pnpm else ['npx', '--yes', 'pnpm']
    run(*pnpm_cmd, 'install', '--frozen-lockfile')
    run(*pnpm_cmd, 'run', 'typecheck')
    run(*pnpm_cmd, 'run', 'build')
    # Free node_modules disk space before Rust compilation once Vite dist/ is emitted.
    # Keep node_modules on CI so the subsequent `tauri signer sign` step can run.
    if not os.environ.get('CI'):
        shutil.rmtree(source / 'node_modules', ignore_errors=True)
    native = source / 'src/apps/desktop/src-tauri'
    (native / 'resources').mkdir(exist_ok=True)
    installed_engine = Path.home() / 'Applications/Motchi Hub.app/Contents/Resources/agent-hud-engine'
    if installed_engine.is_file():
        shutil.copy2(installed_engine, native / 'resources/agent-hud-engine')
    else:
        run('cargo', 'build', *cargo_flags, '-p', 'agent-hud-engine')
        shutil.copy2(source / 'target' / profile / 'agent-hud-engine', native / 'resources/agent-hud-engine')
    # Build standalone pure-Rust motchi-workbench (for external --mcp clients) in the shared target dir.
    run('cargo', 'build', *cargo_flags, '--manifest-path', 'src/crates/motchi-core/Cargo.toml',
        '--target-dir', 'target', '--bin', 'motchi-workbench')
    wb_dir = native / 'resources/motchi-workbench'
    if wb_dir.exists():
        shutil.rmtree(wb_dir)
    wb_dir.mkdir(parents=True)
    exe_name = 'motchi-workbench.exe' if os.name == 'nt' else 'motchi-workbench'
    shutil.copy2(source / 'target' / profile / exe_name, wb_dir / exe_name)
    # Remove file at target/<profile>/motchi-workbench so tauri-build can stage resources/motchi-workbench/ dir.
    (source / 'target' / profile / exe_name).unlink(missing_ok=True)
    installed_mcp = Path.home() / 'Applications/Motchi Hub.app/Contents/Resources/agent-hud-mcp'
    bun_bin = shutil.which('bun')
    if bun_bin:
        with tempfile.TemporaryDirectory(prefix='motchi-mcp-build-') as temporary:
            temporary=Path(temporary)
            run('node', str(Path(__file__).with_name('bundle_mcp.mjs')),str(source),str(temporary/'relay.mjs'))
            subprocess.run([bun_bin,'build','--compile','relay.mjs','--outfile','agent-hud-mcp'],
                           cwd=temporary,env=env,check=True,timeout=90)
            shutil.copy2(temporary/'agent-hud-mcp',native/'resources/agent-hud-mcp')
    elif installed_mcp.is_file():
        shutil.copy2(installed_mcp, native / 'resources/agent-hud-mcp')
    # Embed production frontend assets; no dev server or exposed preview needed.
    run('cargo', 'build', *cargo_flags, '-p', 'agent-hud', '--features', 'tauri/custom-protocol')
    contents = app / 'Contents'
    (contents / 'MacOS').mkdir(parents=True)
    resources = contents / 'Resources'
    shutil.copytree(native / 'resources', resources)
    shutil.copy2(source / 'target' / profile / 'agent-hud', contents / 'MacOS/Motchi HUD')
    shutil.copy2(native / 'icons/icon.icns', resources / 'icon.icns')
    notices = resources / 'Notices'
    notices.mkdir()
    for name in ('LICENSE', 'NOTICE', 'MOTCHI-MODIFICATIONS.md'):
        if (source / name).is_file(): shutil.copy2(source / name, notices / name)
    # Include every upstream notice file, retaining relative locations.
    for directory, folders, files in os.walk(source):
        folders[:] = [n for n in folders if n not in ('node_modules','target','.git','dist')]
        for name in files:
            if any(word in name.lower() for word in ('license','notice','attribution')):
                item=Path(directory)/name
                dest=notices/item.relative_to(source);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(item,dest)
    version = json.loads((Path(__file__).resolve().parents[1] / 'plugin.json').read_text())['version']
    with (contents / 'Info.plist').open('wb') as f:
        plistlib.dump({'CFBundleExecutable':'Motchi HUD','CFBundleIdentifier':'io.motchi.hud',
            'CFBundleName':'Motchi Hub','CFBundleDisplayName':'Motchi Hub','CFBundlePackageType':'APPL',
            'CFBundleShortVersionString':version,'CFBundleVersion':version,'CFBundleIconFile':'icon.icns',
            'LSMinimumSystemVersion':'12.0','NSHighResolutionCapable':True,'LSUIElement':True},f)
    run('codesign', '--force', '--deep', '--sign', '-', str(app))
    run('codesign', '--verify', '--deep', '--strict', str(app))
    return app


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--app',type=Path,required=True)
    parser.add_argument('--debug',action='store_true')
    args=parser.parse_args()
    print(build(args.source.resolve(),args.app.resolve(),debug=args.debug))
