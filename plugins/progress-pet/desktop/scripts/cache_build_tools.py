"""Seed verified official Windows build archives through GitHub's release API.

Some networks return 504 for browser release URLs. electron-builder accepts
these archives in its documented cache and still verifies its own pinned hash.
This script never installs or executes a downloaded tool.
"""
import argparse
from pathlib import Path
from release_asset import download

REPO = 'electron-userland/electron-builder-binaries'
# Correspond to the locked electron-builder 26.18.1 toolsets.
TOOLS = [
    ('7zip@1.0.0', '7zip-win-x64.tar.gz', 'be071f15bd6da2f78fe81c6ddef2009b0c4d8a51f36b780cb806c7e6df95e1b3'),
    ('winCodeSign-2.6.0', 'winCodeSign-2.6.0.7z', 'cdaec7154dda7cc31f88d886e2489379a0625a737d610b5ae7f62a12f16743a4'),
    ('nsis-3.0.4.1', 'nsis-3.0.4.1.7z', '9877df902530f96357d13a7a31ae2b9df67f48b11ffc9a1700a7c961574ec5fa'),
    ('nsis-resources-3.4.1', 'nsis-resources-3.4.1.7z', '593a9a92ef958321293ac6a2ee61e64bf1bd543142a5bd6b3d310709cc924103'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', required=True, type=Path)
    args = parser.parse_args()
    for release, filename, checksum in TOOLS:
        download(REPO, release, filename, args.cache / release / filename, checksum)


if __name__ == '__main__':
    main()
