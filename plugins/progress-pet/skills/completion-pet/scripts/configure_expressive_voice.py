#!/usr/bin/env python3
"""Select separately downloaded, pinned Qwen CustomVoice assets on Apple Silicon.

No downloads, recording, cloned voices or cloud requests. The model and existing
MLX speech interpreter stay in private application support, outside the skill.
"""
import argparse
import json
from pathlib import Path
import platform
from expressive_voice_worker import verified_model


def configure(root, python, model):
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise ValueError('This expressive voice runtime requires an Apple Silicon Mac.')
    # Keep the venv symlink: resolving it would lose its installed packages.
    python = Path(python).expanduser().absolute()
    if not python.is_file():
        raise ValueError('Choose the existing MLX speech Python interpreter.')
    manifest = json.loads(Path(__file__).with_name('expressive-voice-model.json').read_text())
    value = {'version': 1, 'python': str(python),
             'model': str(Path(model).expanduser().resolve()),
             'source': manifest['model'], 'revision': manifest['revision'],
             'license': manifest['license'], 'files': manifest['files']}
    verified_model(value)
    root = Path(root).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = root/'expressive-voice.json'
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2)+'\n')
    temporary.chmod(0o600)
    temporary.replace(destination)
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'python', 'model'):
        parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    configure(args.root, args.python, args.model)
    print('Expressive local voice configured. No recording was started.')
