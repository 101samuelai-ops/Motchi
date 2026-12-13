"""Publish signed Motchi desktop release artifacts (macOS first, Windows/Linux merged when ready)."""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = '101samuelai-ops/motchi-hub'
# Keep the GitHub redirect alias in updates.json so <=0.23.11 apps (macOS/Windows/Linux)
# pass their strict URL check; >=0.23.15 motchi_updater.rs accepts both repo names.
ASSETS = 'https://api.github.com/repos/101samuelai-ops/Motchi-Hub-Downloads/releases/assets'
TARGETS = {
    'darwin-aarch64': 'macOS-arm64.app.tar.gz',
    'windows-x86_64': 'windows-x64.exe',
    'linux-x86_64': 'linux-x64.AppImage',
}


def gh(*args):
    return subprocess.check_output(['gh', *args, '--repo', REPO], text=True)


def _selected_platforms(tag, directory, requested=None, available_only=False):
    version = tag[1:]
    if requested:
        unknown = [p for p in requested if p not in TARGETS]
        if unknown:
            raise ValueError(f'Unknown platform(s): {", ".join(unknown)}')
        return list(requested)
    if available_only:
        present = [p for p, suffix in TARGETS.items() if (directory / f'Motchi-Hub-{version}-{suffix}').is_file()]
        if not present:
            raise ValueError('No desktop release assets found to publish.')
        return present
    return list(TARGETS.keys())


def prepare(tag, directory, *, platforms=None, available_only=False):
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise ValueError('Use a numeric release tag such as v0.23.2.')
    version = tag[1:]
    selected = _selected_platforms(tag, directory, requested=platforms, available_only=available_only)
    names = {platform: f'Motchi-Hub-{version}-{TARGETS[platform]}' for platform in selected}
    files = []
    if 'darwin-aarch64' in names:
        files.append(f'Motchi-Hub-{version}-macOS-arm64.zip')
    files.extend(names.values())
    files.extend(name + '.sig' for name in names.values())
    for name in files:
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing or empty release asset: {name}')
    signatures = {platform: (directory / (name + '.sig')).read_text(encoding='utf-8').strip()
                  for platform, name in names.items()}
    if not all(signatures.values()):
        raise ValueError('Every platform needs an updater signature.')
    with tempfile.TemporaryDirectory(prefix='motchi-signatures-') as temporary:
        key = Path(temporary) / 'public.key'
        key.write_bytes(base64.b64decode(os.environ['MOTCHI_UPDATER_PUBLIC_KEY'].strip(), validate=True))
        signature = key.with_suffix('.sig')
        for platform, name in names.items():
            signature.write_bytes(base64.b64decode(signatures[platform], validate=True))
            subprocess.run(['minisign', '-Vm', str(directory / name), '-p', str(key),
                            '-x', str(signature)], check=True)

    return [directory / name for name in files], names, signatures


def _release_exists(tag):
    return subprocess.run(['gh', 'release', 'view', tag, '--repo', REPO],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def publish(tag, files, names, signatures):
    exists = _release_exists(tag)
    if not exists:
        gh('release', 'create', tag, '--draft', '--title', f'Motchi Hub {tag[1:]} Beta',
           '--notes-file', str(Path(__file__).with_name('DESKTOP_BETA.md')), *(str(path) for path in files))
    else:
        gh('release', 'upload', tag, '--clobber', *(str(path) for path in files))
    uploaded = json.loads(gh('release', 'view', tag, '--json', 'assets'))['assets']
    assets = {asset['name']: asset for asset in uploaded if asset['state'] == 'uploaded'}
    for path in files:
        if path.name not in assets or assets[path.name]['size'] != path.stat().st_size:
            raise ValueError(f'Release asset missing or incomplete: {path.name}')
    merged_platforms = {}
    if exists and 'updates.json' in assets:
        with tempfile.TemporaryDirectory(prefix='motchi-prev-manifest-') as prev_tmp:
            if subprocess.run(['gh', 'release', 'download', tag, '-p', 'updates.json', '-D', prev_tmp, '--repo', REPO],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
                try:
                    prev = json.loads((Path(prev_tmp) / 'updates.json').read_text(encoding='utf-8'))
                    if isinstance(prev.get('platforms'), dict):
                        merged_platforms.update(prev['platforms'])
                except (OSError, ValueError):
                    pass
    for platform, name in names.items():
        merged_platforms[platform] = {
            'url': f"{ASSETS}/{int(assets[name]['apiUrl'].rsplit('/', 1)[-1])}",
            'signature': signatures[platform],
        }
    with tempfile.TemporaryDirectory(prefix='motchi-beta-manifest-') as temporary:
        manifest = Path(temporary) / 'updates.json'
        manifest.write_text(json.dumps({'version': tag[1:], 'platforms': merged_platforms}, indent=2), encoding='utf-8')
        gh('release', 'upload', tag, '--clobber', str(manifest))
    gh('release', 'edit', tag, '--draft=false', '--latest')


if __name__ == '__main__':
    tag = sys.argv[1]
    directory = Path(sys.argv[2])
    rest = sys.argv[3:]
    do_publish = '--publish' in rest
    available_only = '--available' in rest
    platforms = []
    i = 0
    while i < len(rest):
        if rest[i] == '--platform' and i + 1 < len(rest):
            platforms.append(rest[i + 1])
            i += 2
        else:
            i += 1
    files, names, signatures = prepare(tag, directory, platforms=platforms or None, available_only=available_only)
    if do_publish:
        publish(tag, files, names, signatures)
