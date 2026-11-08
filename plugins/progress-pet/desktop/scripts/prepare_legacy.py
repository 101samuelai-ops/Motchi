"""Copy unchanged runtime dependencies; never package unrelated pending edits."""
from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path(__file__).resolve().parents[4]
DEST = Path(__file__).resolve().parents[1] / 'service/legacy'
NAMES = ['voice_companion.py', 'wake_detector.py', 'wake_worker.py', 'qwen_speech.py',
         'qwen_worker.py', 'doubao_speech.py', 'smart_turn.py', 'smart_turn_worker.py']


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name in NAMES:
        path = 'plugins/progress-pet/skills/completion-pet/scripts/' + name
        data = subprocess.check_output(['git', 'show', 'HEAD:' + path], cwd=ROOT)
        (DEST / name).write_bytes(data)
        manifest[name] = hashlib.sha256(data).hexdigest()
    (DEST / 'PROVENANCE.json').write_text(json.dumps({
        'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'files': manifest}, indent=2) + '\n')
    print('Prepared', len(manifest), 'committed legacy dependencies; pending edits excluded.')


if __name__ == '__main__':
    main()
