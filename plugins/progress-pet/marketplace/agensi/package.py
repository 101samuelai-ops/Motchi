"""Build only the Agensi skill, never the app, repo or private runtime data."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / 'skill/motchi-project-companion'
FILES = ['SKILL.md', 'LICENSE.txt', 'references/tools.md']


def package(output):
    for name in FILES:
        file = SKILL / name
        if file.is_symlink() or not file.is_file():
            raise ValueError('Missing or unsafe package member: ' + name)
        data = file.read_bytes()
        if len(data) > 150000 or b'\0' in data:
            raise ValueError('Only bounded text files are allowed.')
        data.decode('utf8')
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name in FILES:
            item = zipfile.ZipInfo('motchi-project-companion/' + name, (2026, 11, 8, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            archive.writestr(item, (SKILL / name).read_bytes())
    if output.stat().st_size > 5_000_000:
        raise ValueError('Package exceeds agent upload limits.')
    manifest = {'skill_version': '0.1.0', 'status': 'development; marketplace review pending',
                'sha256': hashlib.sha256(output.read_bytes()).hexdigest(), 'files': FILES}
    output.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    print(json.dumps(package(parser.parse_args().output), indent=2))
