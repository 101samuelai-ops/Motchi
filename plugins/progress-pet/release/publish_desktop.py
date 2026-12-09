"""Publish only a complete, signed set of Motchi desktop release artifacts."""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


REPO = '101samuelai-ops/Motchi-Hub-Downloads'
ASSETS = f'https://api.github.com/repos/{REPO}/releases/assets'
TARGETS = {
    'darwin-aarch64': 'macOS-arm64.app.tar.gz',
    'windows-x86_64': 'windows-x64.exe',
    'linux-x86_64': 'linux-x64.AppImage',
}


def gh(*args):
    return subprocess.check_output(['gh', *args, '--repo', REPO], text=True)


def prepare(tag, directory):
    if not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise ValueError('Use a numeric release tag such as v0.23.2.')
    version = tag[1:]
    names = {platform: f'Motchi-Hub-{version}-{suffix}' for platform, suffix in TARGETS.items()}
    bootstrap = f'Motchi-Hub-{version}-macOS-arm64.zip'
    files = [bootstrap, *names.values(), *(name + '.sig' for name in names.values())]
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


def publish(tag, files, names, signatures):
    gh('release', 'create', tag, '--draft', '--title', f'Motchi Hub {tag[1:]} Beta',
       '--notes-file', str(Path(__file__).with_name('DESKTOP_BETA.md')), *(str(path) for path in files))
    uploaded = json.loads(gh('release', 'view', tag, '--json', 'assets'))['assets']
    assets = {asset['name']: asset for asset in uploaded if asset['state'] == 'uploaded'}
    sizes = {name: asset['size'] for name, asset in assets.items()}
    if sizes != {path.name: path.stat().st_size for path in files}:
        raise ValueError('The draft is missing a desktop asset or the upload is incomplete.')
    with tempfile.TemporaryDirectory(prefix='motchi-beta-manifest-') as temporary:
        manifest = Path(temporary) / 'updates.json'
        manifest.write_text(json.dumps({'version': tag[1:], 'platforms': {
            platform: {'url': f"{ASSETS}/{int(assets[name]['apiUrl'].rsplit('/', 1)[-1])}",
                       'signature': signatures[platform]} for platform, name in names.items()
        }}, indent=2), encoding='utf-8')
        gh('release', 'upload', tag, str(manifest))
    gh('release', 'edit', tag, '--draft=false', '--latest')


if __name__ == '__main__':
    tag = sys.argv[1]
    files, names, signatures = prepare(tag, Path(sys.argv[2]))
    if sys.argv[3:] == ['--publish']:
        publish(tag, files, names, signatures)
