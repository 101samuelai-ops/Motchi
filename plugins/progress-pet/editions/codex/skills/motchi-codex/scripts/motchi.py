#!/usr/bin/env python3
"""Run Motchi's native Codex companion from its local source skill."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def runtime_dir():
    here = Path(__file__).resolve()
    bundled = here.parents[1] / 'runtime'
    source = here.parents[5] / 'skills/completion-pet/scripts' if len(here.parents) > 5 else None
    for path in (bundled, source):
        if path is not None and (path / 'completion_pet.py').is_file():
            return path
    raise ValueError('Motchi runtime missing. Use the complete Codex source skill package.')


def watcher_running():
    if sys.platform != 'darwin':
        return False
    import fcntl
    lock = Path(tempfile.gettempdir()) / f'progress-pet-desktop-{os.getuid()}/hub.lock'
    try:
        with lock.open('r+') as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
    except FileNotFoundError:
        pass
    return False


def diagnostics():
    runtime = runtime_dir()
    support = Path.home() / 'Library/Application Support/Mochi/codex'
    return {'edition': 'codex', 'supportedPlatform': sys.platform == 'darwin',
            'python': sys.version.split()[0], 'swiftAvailable': bool(shutil.which('swiftc')),
            'codexAvailable': bool(shutil.which('codex')), 'runtime': str(runtime),
            'existingCompanionRunning': watcher_running(),
            'existingCompanionEdition': 'unknown; reuse does not migrate it',
            'voiceSetup': {name: (support / name).is_file() for name in
                          ('qwen.json', 'wake.json', 'smart-turn.json')},
            'calendarListener': 'disabled in new Codex-edition launches',
            'microphone': 'off on first setup; enable in the dog menu'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('doctor', 'prepare', 'open', 'show', 'snapshot'))
    parser.add_argument('--project', type=Path)
    args = parser.parse_args()
    if args.action == 'doctor':
        print(json.dumps(diagnostics(), indent=2)); return
    if sys.platform != 'darwin':
        parser.error('This Codex companion uses the verified native Mac implementation. Windows is a separate prototype.')
    if args.project is None or not args.project.expanduser().resolve().is_dir():
        parser.error('Provide --project with the actual existing project folder.')
    project = str(args.project.expanduser().resolve())
    runtime = runtime_dir()
    if args.action == 'snapshot':
        subprocess.run([sys.executable, str(runtime / 'dog_bridge.py'), '--project', project,
                        '--edition', 'codex', '--snapshot'], check=True)
        return
    if args.action == 'show' or args.action == 'open' and watcher_running():
        if not watcher_running():
            parser.error('Motchi is not running. Use open first.')
        subprocess.run([sys.executable, str(runtime / 'completion_pet.py'), '--project', project,
                        '--edition', 'codex', '--report'], check=True)
        print(json.dumps({'status': 'show-requested', 'reusedExistingCompanion': True,
                          'editionVerified': False, 'microphoneChanged': False}))
        return
    result = subprocess.run([sys.executable, str(runtime / 'completion_pet.py'), '--project', project,
                             '--edition', 'codex', '--prepare-app', '--report-on-start'],
                            text=True, capture_output=True, check=True)
    paths = [line.removeprefix('Desktop app ready: ') for line in result.stdout.splitlines()
             if line.startswith('Desktop app ready: ')]
    if len(paths) != 1:
        raise ValueError('Builder did not return one native helper path.')
    app = Path(paths[0])
    if app.suffix != '.app' or not (app / 'Contents/MacOS/CompletionPet').is_file():
        raise ValueError('Builder returned an incomplete native helper.')
    subprocess.run(['/usr/bin/codesign', '--force', '--deep', '--sign', '-', str(app)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if args.action == 'open':
        subprocess.run(['/usr/bin/open', '-g', str(app)], check=True)
    print(json.dumps({'status': 'launch-requested' if args.action == 'open' else 'prepared',
                      'edition': 'codex', 'app': str(app), 'signing': 'local ad-hoc',
                      'microphoneChanged': False, 'calendarListener': False}))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit('Motchi: ' + str(error))
