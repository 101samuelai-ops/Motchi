"""Freeze the shared workbench/MCP runtime. Run on the destination OS."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / 'skills/completion-pet/scripts'
FILES = json.loads((SCRIPTS / 'workbench-runtime.json').read_text(encoding='utf-8'))
DATA = ('agent_state.py', 'o200k_base.tiktoken', 'Tiktoken-LICENSE.txt', 'babeltele_fields.tsv')

def build(destination, work):
    if destination.exists() or work.exists():
        raise ValueError('Choose new build/output folders.')
    source = work / 'source'
    source.mkdir(parents=True)
    for name in FILES:
        shutil.copy2(SCRIPTS / name, source / name)
    orch_dir = SCRIPTS / 'motchi_orchestration'
    if orch_dir.is_dir():
        shutil.copytree(orch_dir, source / 'motchi_orchestration', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    data_args = [option for name in DATA for option in ('--add-data', f'{source / name}:.')]
    subprocess.run([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
        '--name', 'motchi-workbench', '--distpath', str(work / 'dist'),
        '--workpath', str(work / 'pyinstaller'), '--specpath', str(work), *data_args,
        '--collect-all', 'tiktoken', '--collect-submodules', 'motchi_orchestration',
        '--hidden-import', 'agent_state',
        '--hidden-import', 'agent_run_stream',
        '--hidden-import', 'slash_actions',
        '--hidden-import', 'friends_mailbox',
        '--hidden-import', 'mcp.server.stdio', '--hidden-import', 'mcp.server.lowlevel',
        '--collect-data', 'jsonschema_specifications',
        '--copy-metadata', 'mcp', '--copy-metadata', 'pypdf', str(source / 'workbench.py'),
    ], check=True)
    shutil.copytree(work / 'dist/motchi-workbench', destination)
    hashes = {name: hashlib.sha256((source / name).read_bytes()).hexdigest()
              for name in FILES}
    (destination / 'source-manifest.json').write_text(json.dumps(hashes, indent=2) + '\n')
    return destination

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    print(build(args.output.resolve(), args.work.resolve()))
