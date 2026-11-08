"""Fetch fixed upstream build assets through GitHub's API, with integrity checks."""
import hashlib
import json
from pathlib import Path
import subprocess
import time


def digest(file):
    with Path(file).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def download(repo, release, filename, target, checksum=None):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if checksum and target.is_file() and digest(target) == checksum:
        print('Verified cached', filename, flush=True)
        return target
    info = json.loads(subprocess.check_output([
        'gh', 'api', f'repos/{repo}/releases/tags/{release}'], timeout=60))
    asset = next(a for a in info['assets'] if a['name'] == filename)
    temporary = target.with_suffix(target.suffix + '.partial')
    try:
        for attempt in range(3):
            try:
                with temporary.open('wb') as output:
                    subprocess.run(['gh', 'api', '-H', 'Accept: application/octet-stream',
                                    f'repos/{repo}/releases/assets/{asset["id"]}'],
                                   stdout=output, check=True, timeout=600)
                if checksum and digest(temporary) != checksum:
                    raise ValueError(f'Official build archive checksum mismatch: {filename}')
                temporary.replace(target)
                print('Verified downloaded' if checksum else 'Downloaded manifest', filename, flush=True)
                return target
            except (subprocess.SubprocessError, ValueError):
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
    finally:
        temporary.unlink(missing_ok=True)
