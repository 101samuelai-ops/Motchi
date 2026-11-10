#!/usr/bin/env python3
"""Install separately downloaded, pinned local speaker and neural voice assets.

No microphone capture, cloud requests, enrollment or system voice changes.
Model download sources and licenses are documented in SPEAKER_VOICE.md.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile

TTS_SHA256 = '259c9c8bc906d6078e4e0570421885dabb68b539c2f970fcbb890a58eeaf3e9c'
SPEAKER_SHA256 = 'aa3cfc16963a10586a9393f5035d6d6b57e98d358b347f80c2a30bf4f00ceba2'


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def configure(root, python, speaker, archive):
    # Preserve the venv interpreter symlink; resolving it loses its packages.
    python = Path(python).expanduser().absolute()
    root, speaker, archive = map(lambda p: Path(p).expanduser().resolve(), (root, speaker, archive))
    if not python.is_file(): raise ValueError('Choose the existing local speech Python interpreter.')
    if digest(speaker) != SPEAKER_SHA256: raise ValueError('Speaker model does not match the pinned release.')
    if digest(archive) != TTS_SHA256: raise ValueError('Voice archive does not match the pinned release.')
    root.mkdir(parents=True, exist_ok=True)
    model_root = root/'models'/'conversation-voices-v1'
    with tempfile.TemporaryDirectory(prefix='motchi-model-setup-', dir=root) as directory:
        stage = Path(directory)
        with tarfile.open(archive, 'r:bz2') as source:
            members = source.getmembers()
            if sum(m.size for m in members)>700_000_000: raise ValueError('Voice archive is too large.')
            for member in members:
                target = (stage/member.name).resolve()
                if not target.is_relative_to(stage) or not (member.isfile() or member.isdir()):
                    raise ValueError('Voice archive contains an unsupported path.')
            source.extractall(stage, members=members, filter='data')
        bundle = stage/'kokoro-int8-multi-lang-v1_1'
        files = {'model':'model.int8.onnx', 'voices':'voices.bin', 'tokens':'tokens.txt',
                 'english':'lexicon-us-en.txt', 'chinese':'lexicon-zh.txt'}
        for name in files.values():
            if not (bundle/name).is_file(): raise ValueError('The voice bundle is incomplete: '+name)
        shutil.copy2(speaker, bundle/'speaker.onnx')
        if model_root.exists():
            for file in bundle.rglob('*'):
                if file.is_file() and (not (model_root/file.relative_to(bundle)).is_file() or
                        digest(file) != digest(model_root/file.relative_to(bundle))):
                    raise ValueError('An existing model installation differs. Choose a separate setup directory.')
        else:
            model_root.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(bundle), str(model_root))
    def entry(name):
        path=model_root/name
        return {'path':str(path), 'sha256':digest(path)}
    def voice(identity, name, speed): return {'id':identity, 'name':name, 'speed':speed}
    value = {'version':1, 'python':str(python), 'runtime':'sherpa-onnx==2.0.1',
             'speaker':entry('speaker.onnx'), 'tts':{k:entry(v) for k,v in files.items()},
             'tones':{
                 'warm':{'en':voice(0,'af_maple',1.0), 'zh':voice(3,'zf_001',1.0)},
                 'calm':{'en':voice(2,'bf_vale',.94), 'zh':voice(4,'zf_002',.94)},
                 'bright':{'en':voice(1,'af_sol',1.06), 'zh':voice(5,'zf_003',1.06)}}}
    destination = root/'voice-models.json'
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2)+'\n'); temporary.chmod(0o600)
    temporary.replace(destination)
    return destination


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('root','python','speaker','tts-archive'): parser.add_argument('--'+name, required=True)
    args=parser.parse_args()
    configure(args.root,args.python,args.speaker,args.tts_archive)
    print('Local speaker and English/Chinese voices configured. No recording was started.')
