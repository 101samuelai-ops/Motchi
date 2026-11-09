"""Build only the Agensi skill, never the app, repo or private runtime data."""
import argparse
import hashlib
import json
from pathlib import Path
import posixpath
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / 'skill/motchi-project-companion'
FILES = ['SKILL.md', 'LICENSE.txt', 'references/tools.md',
         'references/companion.md', 'references/examples.md']


def validated_files():
    """Explicit allowlist: never walk the repo or include incidental files."""
    members = {}
    for name in FILES:
        file = SKILL / name
        parents = [file, *file.parents][:len(Path(name).parts) + 1]
        if any(p.is_symlink() for p in parents) or not file.is_file():
            raise ValueError('Missing or unsafe package member: ' + name)
        data = file.read_bytes()
        if len(data) > 150000 or b'\0' in data:
            raise ValueError('Only bounded text files are allowed.')
        text = data.decode('utf8')
        # Markdown references must resolve inside the text-only upload.
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', text):
            if target.startswith(('https://', '#')):
                continue
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(name), target.split('#')[0]))
            if resolved not in FILES:
                raise ValueError('Reference is not in the package: ' + target)
        members[name] = data
    entry = members['SKILL.md'].decode('utf8')
    frontmatter = re.match(r'^---\n(.*?)\n---\n', entry, re.S)
    if not frontmatter or not re.search(r'^name: motchi-project-companion$', frontmatter[1], re.M):
        raise ValueError('Expected one Motchi SKILL.md with frontmatter.')
    if not re.search(r'^description: .+', frontmatter[1], re.M):
        raise ValueError('Describe the skill before packaging.')
    version = re.search(r'^  version: "(\d+\.\d+\.\d+)"$', frontmatter[1], re.M)
    protocol = re.search(r'^  protocol: "(\d+)"$', frontmatter[1], re.M)
    if not version or not protocol:
        raise ValueError('Version and protocol metadata are required.')
    return members, version[1], int(protocol[1])


def package(output):
    members, version, protocol = validated_files()
    output = Path(output).resolve()
    if output.suffix != '.zip' or output.is_relative_to(SKILL.resolve()):
        raise ValueError('Write a .zip outside the skill source directory.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='motchi-skill-', dir=output.parent) as directory:
        staged = Path(directory) / 'skill.zip'
        with zipfile.ZipFile(staged, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in members.items():
                item = zipfile.ZipInfo('motchi-project-companion/' + name, (2026, 11, 9, 0, 0, 0))
                item.compress_type = zipfile.ZIP_DEFLATED
                item.create_system = 3
                item.external_attr = 0o100644 << 16
                archive.writestr(item, data)
        if staged.stat().st_size > 5_000_000 or len(members) > 100:
            raise ValueError('Package exceeds agent upload limits.')
        staged.replace(output)
    manifest = {'skill_version': version, 'protocol': protocol,
                'status': 'seller review package; Agensi eligibility and publication pending',
                'sha256': hashlib.sha256(output.read_bytes()).hexdigest(), 'bytes': output.stat().st_size,
                'files': FILES, 'file_sha256': {name: hashlib.sha256(data).hexdigest() for name, data in members.items()}}
    output.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    print(json.dumps(package(parser.parse_args().output), indent=2))
