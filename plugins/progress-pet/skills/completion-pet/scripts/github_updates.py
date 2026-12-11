"""Check the Motchi release channel through GitHub CLI's existing login."""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path


REPO = '101samuelai-ops/Motchi-Hub-Downloads'
PAGE = f'https://github.com/{REPO}/releases'
VERSION = re.compile(r'v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})')


def version(value):
    matched = VERSION.fullmatch(value) if isinstance(value, str) else None
    return tuple(map(int, matched.groups())) if matched else None


def select_release(rows, installed, system, machine):
    current = version(installed)
    if current is None:
        raise ValueError('The installed version could not be read.')
    arch = {'aarch64': 'arm64', 'amd64': 'x64', 'x86_64': 'x64'}.get(machine, machine)
    candidates = []
    for release in rows:
        tag = release['tag_name']
        number = version(tag)
        if number is None or number <= current or release.get('draft'):
            continue
        tag_version = tag.removeprefix('v')
        target = {'Darwin': 'macos', 'Windows': 'windows', 'Linux': 'linux'}.get(system)
        suffix = {'Darwin': 'app.tar.gz', 'Windows': 'exe', 'Linux': 'appimage'}.get(system)
        name = f'motchi-hub-{tag_version}-{target}-{arch}.{suffix}'
        assets = {a['name'].lower(): a for a in release.get('assets', []) if a.get('state') == 'uploaded'}
        asset = assets.get(name, {})
        manifest = assets.get('updates.json', {})
        ready = bool(asset.get('id') and manifest.get('id'))
        candidates.append((number, {
            'status': 'available' if ready else 'no_installer',
            'installed': installed, 'version': tag_version,
            'prerelease': bool(release.get('prerelease')),
            'url': f'{PAGE}/tag/{tag}', 'asset': asset.get('name'),
            'assetId': asset.get('id'), 'manifestId': manifest.get('id'),
        }))
    # An installable release remains useful when a newer tag contains only sources.
    eligible = [row for row in candidates if row[1]['status'] == 'available'] or candidates
    return max(eligible, key=lambda row: row[0])[1] if eligible else {'status': 'current', 'installed': installed}


def _fetch_public_releases():
    import urllib.request
    rows = []
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'Motchi-Hub-Updater'}
    for url in (f'https://api.github.com/repos/{REPO}/releases?per_page=100',
                f'https://api.github.com/repos/{REPO}/releases/latest'):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                if isinstance(data, list):
                    rows.extend(data)
                elif isinstance(data, dict) and data.get('tag_name'):
                    rows.append(data)
        except Exception:
            continue
    return rows


def check(installed):
    common = [Path('/opt/homebrew/bin/gh'), Path('/usr/local/bin/gh')]
    if sys.platform == 'win32':
        common = [Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'GitHub CLI/gh.exe']
    command = shutil.which('gh') or next((str(path) for path in common if path.is_file()), None)
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
    rows = None
    if command:
        try:
            response = subprocess.run([command, 'api', '--hostname', 'github.com', f'repos/{REPO}/releases?per_page=100'],
                                      capture_output=True, text=True, timeout=12, **flags)
            if response.returncode == 0:
                rows = json.loads(response.stdout)
                latest = subprocess.run([command, 'api', '--hostname', 'github.com', f'repos/{REPO}/releases/latest'],
                                        capture_output=True, text=True, timeout=12, **flags)
                if latest.returncode == 0:
                    rows.append(json.loads(latest.stdout))
        except (OSError, subprocess.TimeoutExpired, TypeError, KeyError, ValueError):
            rows = None
    if not rows:
        rows = _fetch_public_releases()
    if not rows:
        return {'status': 'unavailable' if command else 'cli_missing', 'installed': installed}
    try:
        return select_release(rows, installed, platform.system(), platform.machine().lower())
    except (TypeError, KeyError, ValueError):
        return {'status': 'unavailable', 'installed': installed}
