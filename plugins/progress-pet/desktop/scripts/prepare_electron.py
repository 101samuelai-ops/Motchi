"""Install the pinned official Electron archive without browser-download URLs."""
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from release_asset import download

ROOT = Path(__file__).resolve().parents[1]


def main():
    version = json.loads((ROOT/'package.json').read_text())['devDependencies']['electron']
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Pin an exact Electron version before preparing its runtime.')
    arch = platform.machine().lower()
    if sys.platform == 'darwin' and arch == 'arm64':
        target, executable = 'darwin-arm64', 'Electron.app/Contents/MacOS/Electron'
    elif sys.platform == 'win32' and arch in ('amd64', 'x86_64'):
        target, executable = 'win32-x64', 'electron.exe'
    else:
        raise ValueError('Prepare on Apple Silicon macOS or x64 Windows.')
    cache = ROOT/'build/electron-upstream'
    manifest = download('electron/electron', 'v'+version, 'SHASUMS256.txt', cache/('SHASUMS256-'+version+'.txt'))
    filename = f'electron-v{version}-{target}.zip'
    checksums = {}
    for line in manifest.read_text().splitlines():
        match = re.fullmatch(r'([a-fA-F0-9]{64})\s+\*?(.+)', line.strip())
        if match:
            checksums[match[2]] = match[1].lower()
    archive = download('electron/electron', 'v'+version, filename, cache/filename, checksums[filename])
    module = ROOT/'node_modules/electron'
    if not (module/'package.json').is_file():
        raise ValueError('Run npm ci before preparing Electron.')
    with tempfile.TemporaryDirectory(prefix='motchi-electron-', dir=module) as directory:
        stage = Path(directory)/'dist'
        stage.mkdir()
        if sys.platform == 'darwin':
            # ditto preserves framework symlinks, empty directories and modes.
            subprocess.run(['ditto', '-x', '-k', str(archive), str(stage)], check=True)
        else:
            with zipfile.ZipFile(archive) as source:
                source.extractall(stage)
        if not (stage/executable).is_file():
            raise ValueError('The verified archive lacks its native executable.')
        shutil.rmtree(module/'dist', ignore_errors=True)
        shutil.move(str(stage), str(module/'dist'))
    (module/'path.txt').write_text(executable)
    print('Prepared verified native Electron', version, target, flush=True)


if __name__ == '__main__':
    main()
