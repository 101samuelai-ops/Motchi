"""Seed verified official Windows build archives through GitHub's release API.

Some networks return 504 for browser release URLs. electron-builder accepts
these archives in its documented cache and still verifies its own pinned hash.
This script never installs or executes a downloaded tool.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

REPO = 'electron-userland/electron-builder-binaries'
# Correspond to the locked electron-builder 26.18.1 toolsets.
TOOLS = [
    ('7zip@1.0.0', '7zip-win-x64.tar.gz', 'be071f15bd6da2f78fe81c6ddef2009b0c4d8a51f36b780cb806c7e6df95e1b3'),
    ('winCodeSign-2.6.0', 'winCodeSign-2.6.0.7z', 'cdaec7154dda7cc31f88d886e2489379a0625a737d610b5ae7f62a12f16743a4'),
    ('nsis-3.0.4.1', 'nsis-3.0.4.1.7z', '9877df902530f96357d13a7a31ae2b9df67f48b11ffc9a1700a7c961574ec5fa'),
    ('nsis-resources-3.4.1', 'nsis-resources-3.4.1.7z', '593a9a92ef958321293ac6a2ee61e64bf1bd543142a5bd6b3d310709cc924103'),
]


def digest(file):
    with file.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', required=True, type=Path)
    args = parser.parse_args()
    for release, filename, checksum in TOOLS:
        target = args.cache / release / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and digest(target) == checksum:
            print('Verified cached', filename, flush=True)
            continue
        release_info = json.loads(subprocess.check_output([
            'gh', 'api', f'repos/{REPO}/releases/tags/{release}'], timeout=60))
        asset = next(a for a in release_info['assets'] if a['name'] == filename)
        temporary = target.with_suffix(target.suffix + '.partial')
        try:
            for attempt in range(3):
                try:
                    with temporary.open('wb') as output:
                        subprocess.run(['gh', 'api', '-H', 'Accept: application/octet-stream',
                                        f'repos/{REPO}/releases/assets/{asset["id"]}'],
                                       stdout=output, check=True, timeout=180)
                    if digest(temporary) != checksum:
                        raise ValueError(f'Official build archive checksum mismatch: {filename}')
                    temporary.replace(target)
                    print('Verified downloaded', filename, flush=True)
                    break
                except (subprocess.SubprocessError, ValueError):
                    if attempt == 2:
                        raise
                    time.sleep(attempt + 1)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
