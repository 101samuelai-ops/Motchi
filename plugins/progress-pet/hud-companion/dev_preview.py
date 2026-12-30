#!/usr/bin/env python3
"""Persistent symlinked Vite HMR dev preview for the REAL React Motchi Hub app.

Maintains `~/.cache/motchi-dev-upstream` (survives macOS reboots) with
`--symlink-overlay` so edits in `upstream-overlay/` hot-reload in Chrome in <100ms
at `http://127.0.0.1:1420/?preview=1`.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LOCK = json.loads((HERE / 'upstream.lock.json').read_text(encoding='utf-8'))
DEV_ROOT = Path.home() / '.cache/motchi-dev-upstream'
UPSTREAM_CACHE = Path.home() / '.cache/motchi-upstream-pinned'


def ensure_upstream_pinned():
    rev = LOCK['revision']
    repo = LOCK['repository']
    if (UPSTREAM_CACHE / '.git').is_dir():
        head = subprocess.run(
            ['git', '-C', str(UPSTREAM_CACHE), 'rev-parse', 'HEAD'],
            capture_output=True, text=True,
        ).stdout.strip()
        if head == rev:
            return UPSTREAM_CACHE
    shutil.rmtree(UPSTREAM_CACHE, ignore_errors=True)
    UPSTREAM_CACHE.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', '-C', str(UPSTREAM_CACHE), 'init', '-q'], check=True)
    subprocess.run(['git', '-C', str(UPSTREAM_CACHE), 'remote', 'add', 'origin', repo], check=True)
    subprocess.run(['git', '-C', str(UPSTREAM_CACHE), 'fetch', '--depth', '1', 'origin', rev], check=True)
    subprocess.run(['git', '-C', str(UPSTREAM_CACHE), 'checkout', '-q', 'FETCH_HEAD'], check=True)
    return UPSTREAM_CACHE


def prepare_dev_workspace(force=False):
    if force and DEV_ROOT.exists():
        shutil.rmtree(DEV_ROOT)
    if not (DEV_ROOT / 'MOTCHI-MODIFICATIONS.md').is_file():
        upstream = ensure_upstream_pinned()
        DEV_ROOT.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                sys.executable,
                str(HERE / 'prepare_upstream.py'),
                '--source', str(upstream),
                '--destination', str(DEV_ROOT),
                '--symlink-overlay',
            ],
            check=True,
        )
    pnpm = shutil.which('pnpm')
    pnpm_cmd = [pnpm] if pnpm else ['npx', '--yes', 'pnpm']
    if not (DEV_ROOT / 'node_modules').is_dir():
        subprocess.run([*pnpm_cmd, 'install', '--frozen-lockfile'], cwd=DEV_ROOT, check=True)
    return DEV_ROOT, pnpm_cmd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--force', action='store_true', help='Recreate ~/.cache/motchi-dev-upstream')
    parser.add_argument('--port', type=int, default=1420)
    args = parser.parse_args()
    dev_root, pnpm_cmd = prepare_dev_workspace(force=args.force)
    print(f'Motchi dev workspace ready: {dev_root}')
    print(f'Live React preview URL: http://127.0.0.1:{args.port}/?preview=1')
    if args.prepare_only:
        return
    subprocess.run(
        [*pnpm_cmd, '--filter', '@agent-hud/desktop', 'exec', 'vite', '--host', '127.0.0.1', '--port', str(args.port)],
        cwd=dev_root,
        check=True,
    )


if __name__ == '__main__':
    main()
