#!/usr/bin/env python3
"""Export the Codex source skill, optional plugin wrapper, or Agensi text only."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
PLUGIN = ROOT.parents[1]
SKILL = ROOT / 'skills/motchi-codex'
RUNTIME = PLUGIN / 'skills/completion-pet/scripts'
TEXT = ('SKILL.md', 'LICENSE.txt', 'references/setup.md',
        'references/workflow.md', 'references/connections.md')
PNG_ASSETS = {'phone-icon-192.png', 'phone-icon-512.png', 'phone-icon-180.png'}


def read_file(path):
    if any(p.is_symlink() for p in (path, *path.parents)) or not path.is_file():
        raise ValueError('Missing or symlinked source: ' + str(path))
    return path.read_bytes()


def read_source(path):
    data = read_file(path)
    data.decode('utf-8')
    if b'\0' in data:
        raise ValueError('Only UTF-8 source is packaged.')
    return data


def read_runtime(path):
    if path.name not in PNG_ASSETS:
        return read_source(path)
    data = read_file(path)
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Invalid bundled phone icon: ' + path.name)
    return data


def members(format='skill'):
    if format not in ('skill', 'plugin', 'agensi'):
        raise ValueError('Unknown distribution format.')
    prefix = 'motchi-codex/' if format != 'plugin' else 'motchi-codex/skills/motchi-codex/'
    files = {prefix + name: read_source(SKILL / name) for name in TEXT}
    if format == 'agensi':
        return files
    for name in ('agents/openai.yaml', 'scripts/motchi.py'):
        files[prefix + name] = read_source(SKILL / name)
    tree = ast.parse(read_source(RUNTIME / 'completion_pet.py'))
    assets = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'RUNTIME_ASSETS' for t in node.targets):
            assets.extend(ast.literal_eval(node.value))
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and node.target.id == 'RUNTIME_ASSETS':
            assets.extend(ast.literal_eval(node.value))
    for name in (*assets, 'completion_pet.py', 'CompletionPet.swift', 'MacMicrophone.swift',
                 'mochi_mcp.py', 'install_approval_hook.py'):
        if Path(name).name != name:
            raise ValueError('Runtime assets must be direct source files.')
        files[prefix + 'runtime/' + name] = read_runtime(PLUGIN / 'hud-companion/motion/motchi-pet.js' if name == 'motchi-pet.js' else PLUGIN / 'hud-companion' / name if name in ('hud.css','hud.js','hud-agents.js','hud-agent-artwork.js','HUD-THIRD-PARTY-NOTICES.txt','AgentHUD-LICENSE.txt') else RUNTIME / name)
    files[prefix + 'runtime/progress_pet.py'] = read_source(PLUGIN / 'skills/progress-pet/scripts/progress_pet.py')
    if format == 'plugin':
        manifest = {'name': 'motchi-codex', 'version': '0.2.0', 'description':
                    'Motchi native dog, voice and project companion for Codex. Calendar edition is separate.',
                    'skills': './skills/', 'mcpServers': './.mcp.json'}
        mcp = {'mcpServers': {'mochi': {'command': 'python3', 'args':
               ['${PLUGIN_ROOT}/skills/motchi-codex/runtime/mochi_mcp.py']}}}
        files['motchi-codex/.codex-plugin/plugin.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
        files['motchi-codex/.mcp.json'] = (json.dumps(mcp, indent=2)+'\n').encode()
    return files


def package(output, format='skill'):
    output = Path(output).resolve()
    if output.suffix != '.zip' or output.is_relative_to(PLUGIN):
        raise ValueError('Write a .zip outside the plugin source tree.')
    if output.exists() or output.with_suffix('.manifest.json').exists():
        raise ValueError('Archive or manifest already exists; choose a new output name.')
    files = members(format)
    if format == 'agensi' and (len(files) > 100 or sum(map(len, files.values())) > 5_000_000):
        raise ValueError('Agensi package exceeds the text upload limits.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        archive_path = Path(temp) / 'source.zip'
        with zipfile.ZipFile(archive_path, 'w') as archive:
            for name, data in sorted(files.items()):
                info = zipfile.ZipInfo(name, (2026, 11, 9, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, data)
        archive_path.replace(output)
    manifest = {'edition': 'codex', 'format': format, 'version': '0.2.0',
                'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
                'bytes': output.stat().st_size, 'files': sorted(files),
                'file_sha256': {n: hashlib.sha256(d).hexdigest() for n, d in files.items()},
                'runtimeIncluded': format != 'agensi',
                'customerInstaller': False,
                'agensiStatus': 'text-only review candidate; local-runtime eligibility not confirmed'}
    output.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--format', choices=('skill', 'plugin', 'agensi'), default='skill')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(package(args.output, args.format), indent=2))
