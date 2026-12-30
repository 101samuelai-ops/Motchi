"""Build the 100% Rust `motchi-workbench` binary (zero Python / zero PyInstaller)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
CRATE_DIR = HERE / 'motchi-core'


def build(destination, work):
    if destination.exists() or work.exists():
        raise ValueError('Choose new build/output folders.')
    work.mkdir(parents=True)
    env = dict(
        os.environ,
        CARGO_TARGET_DIR=str(work / 'target'),
        CARGO_PROFILE_RELEASE_DEBUG='0',
        CARGO_INCREMENTAL='0',
        CARGO_BUILD_JOBS='2',
    )
    subprocess.run(
        ['cargo', 'build', '--release', '--bin', 'motchi-workbench'],
        cwd=CRATE_DIR,
        env=env,
        check=True,
    )
    exe_name = 'motchi-workbench.exe' if os.name == 'nt' else 'motchi-workbench'
    built = work / 'target' / 'release' / exe_name
    destination.mkdir(parents=True)
    shutil.copy2(built, destination / exe_name)
    digest = hashlib.sha256((destination / exe_name).read_bytes()).hexdigest()
    (destination / 'source-manifest.json').write_text(
        json.dumps({'engine': 'motchi-core-rust', exe_name: digest}, indent=2) + '\n',
        encoding='utf-8',
    )
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    print(build(args.output.resolve(), args.work.resolve()))
