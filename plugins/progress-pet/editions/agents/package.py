#!/usr/bin/env python3
"""Deterministic text-only Agensi candidate or separate local source runtime."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT.parents[1]
SKILL = ROOT / 'skills/motchi-agent-companion'
NAME = 'motchi-agent-companion'
VERSION = '0.5.0'
TEXT = ('SKILL.md', 'LICENSE.txt', 'references/connection.md', 'references/workflow.md',
        'references/features.md', 'references/tools.md')
spec = importlib.util.spec_from_file_location('motchi_codex_export', ROOT.parent/'codex/package.py')
codex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(codex)


def members(format='agensi'):
    if format not in ('agensi', 'source'):
        raise ValueError('Choose agensi or source.')
    files = {NAME+'/'+name: codex.read_source(SKILL/name) for name in TEXT}
    if format == 'source':
        files[NAME+'/SETUP.md'] = codex.read_source(ROOT/'SETUP.md')
        for name, data in codex.members('skill').items():
            relative = name.removeprefix('motchi-codex/')
            if relative.startswith('runtime/'):
                files[NAME+'/'+relative] = data
        files[NAME+'/scripts/native.py'] = codex.read_source(codex.SKILL/'scripts/motchi.py')
        for name in ('scripts/motchi.py', 'agents/openai.yaml'):
            files[NAME+'/'+name] = codex.read_source(SKILL/name)
    return files


def package(output, format='agensi'):
    output = Path(output).resolve()
    if output.suffix != '.zip' or output.is_relative_to(PLUGIN):
        raise ValueError('Write a .zip outside the plugin source tree.')
    if output.exists() or output.with_suffix('.manifest.json').exists():
        raise ValueError('Archive or manifest already exists; choose a new output name.')
    files = members(format)
    if format == 'agensi' and (len(files) > 100 or sum(map(len, files.values())) > 5_000_000):
        raise ValueError('Package exceeds text/file limits.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        archive_path = Path(temp)/'source.zip'
        with zipfile.ZipFile(archive_path, 'w') as archive:
            for name, data in sorted(files.items()):
                info = zipfile.ZipInfo(name, (2026,11,9,0,0,0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info,data)
        archive_path.replace(output)
    manifest = dict(edition='agents',format=format,version=VERSION,protocol=2,
        sha256=hashlib.sha256(output.read_bytes()).hexdigest(),bytes=output.stat().st_size,
        files=sorted(files),file_sha256={n:hashlib.sha256(d).hexdigest() for n,d in files.items()},
        runtimeIncluded=format=='source',customerInstaller=False,
        agensiStatus='review candidate; required-runtime eligibility unconfirmed')
    output.with_suffix('.manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--format',choices=('agensi','source'),default='agensi')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(package(args.output,args.format),indent=2))
