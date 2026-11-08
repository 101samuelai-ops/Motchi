"""Explicit local speech setup. Models and runtimes stay outside source control."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import tarfile
import tempfile
import urllib.request
import venv

MODEL='sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20'
WAKE_URL='https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/'+MODEL+'.tar.bz2'
WAKE_SHA='68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6'
VAD_REV='bfdc0193023f121ea5b3cc7b176dbed570a68a59'
VAD_SHA='1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3'
KEYWORDS='''HH EY1 M OW1 CH IY0 @HEY_MOTCHI
HH EY1 M AA1 CH IY0 @HEY_MOTCHI
M OW1 CH IY0 @MOTCHI
M AA1 CH IY0 @MOTCHI
n ǐ h ǎo m ò q í @你好莫奇
m ò q í @莫奇
'''


def save(root,name,value):
    file=root/name
    temp=file.with_suffix('.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=True,indent=2)+'\n',encoding='utf8')
    if os.name!='nt':temp.chmod(0o600)
    temp.replace(file)


def download(url, file, sha):
    if not url.startswith('https://'):
        raise ValueError('Only HTTPS model downloads are supported.')
    import truststore
    truststore.inject_into_ssl()
    with urllib.request.urlopen(url,timeout=90) as response,file.open('wb') as output:
        size=0
        while chunk:=response.read(1024*1024):
            size+=len(chunk)
            if size>150_000_000:raise ValueError('Unexpected model download size.')
            output.write(chunk)
    if hashlib.sha256(file.read_bytes()).hexdigest()!=sha:
        raise ValueError('Model checksum mismatch. Configuration was not changed.')


def environment(root):
    folder=root/'speech-python'
    python=folder/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not python.is_file():venv.create(folder,with_pip=True)
    return python.resolve()


def install_wake(root):
    python=environment(root)
    subprocess.run([str(python),'-m','pip','install','sherpa-onnx==2.0.1','onnxruntime==1.31.1'],check=True)
    target=root/'models/sherpa-kws';target.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='motchi-setup-') as directory:
        archive=Path(directory)/'wake.tar.bz2';download(WAKE_URL,archive,WAKE_SHA)
        with tarfile.open(archive) as source:
            for name in ('encoder-epoch-13-avg-2-chunk-16-left-64.int8.onnx','decoder-epoch-13-avg-2-chunk-16-left-64.onnx','joiner-epoch-13-avg-2-chunk-16-left-64.int8.onnx','tokens.txt'):
                member=source.getmember(MODEL+'/'+name)
                if not member.isfile() or member.size>20_000_000:raise ValueError('Unexpected wake model archive.')
                (target/name).write_bytes(source.extractfile(member).read())
        vad=root/'models/silero-vad.onnx'
        temp=Path(directory)/'silero.onnx'
        download('https://raw.githubusercontent.com/snakers4/silero-vad/'+VAD_REV+'/src/silero_vad/data/silero_vad.onnx',temp,VAD_SHA)
        vad.write_bytes(temp.read_bytes())
    (target/'motchi-keywords.txt').write_text(KEYWORDS,encoding='utf8')
    save(root,'wake.json',dict(python=str(python),model=str(target),source=WAKE_URL,sha256=WAKE_SHA,
         vadModel=str(vad),vadSha256=VAD_SHA,vadRevision=VAD_REV))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True,help='A private model/configuration directory selected in Motchi Settings.')
    parser.add_argument('--install-wake',action='store_true',help='Download the pinned bilingual keyword/VAD models and local CPU runtimes.')
    parser.add_argument('--install-qwen',action='store_true',help='Apple Silicon only: download the pinned multilingual Qwen model and MLX runtime.')
    parser.add_argument('--whisper-executable',type=Path)
    parser.add_argument('--whisper-model',type=Path,help='Multilingual ggml-small.bin; not the English-only .en model.')
    parser.add_argument('--whisper-sha256',help='Trusted upstream SHA-256 of the selected model.')
    args=parser.parse_args();root=args.root.expanduser().resolve();root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if args.install_wake:install_wake(root)
    if args.install_qwen:
        if platform.system()!='Darwin' or platform.machine()!='arm64':parser.error('Qwen MLX requires an Apple Silicon Mac.')
        python=environment(root);model=root/'models/qwen3-asr-0.6b-8bit'
        subprocess.run([str(python),'-m','pip','install','mlx-audio[stt]==0.6.3','truststore==0.10.5'],check=True)
        revision='89e96d92ba34aca20b3e29fb10cc284097d1219f'
        code='import truststore;truststore.inject_into_ssl();from huggingface_hub import snapshot_download;import sys;snapshot_download(sys.argv[1],local_dir=sys.argv[2],revision=sys.argv[3],allow_patterns=["*.json","*.safetensors","*.txt","*.model"],max_workers=3)'
        subprocess.run([str(python),'-c',code,'mlx-community/Qwen3-ASR-0.6B-8bit',str(model),revision],check=True)
        save(root,'qwen.json',dict(python=str(python),model=str(model),revision=revision,source='mlx-community/Qwen3-ASR-0.6B-8bit'))
    if args.whisper_executable or args.whisper_model:
        if not args.whisper_executable or not args.whisper_model or not args.whisper_sha256:
            parser.error('Specify the whisper executable, multilingual model and trusted model SHA-256 together.')
        exe,model=args.whisper_executable.resolve(strict=True),args.whisper_model.resolve(strict=True)
        if not exe.is_file() or not model.is_file() or '.en.' in model.name or hashlib.sha256(model.read_bytes()).hexdigest()!=args.whisper_sha256.lower():
            parser.error('Whisper executable/model is invalid, English-only, or does not match its trusted checksum.')
        save(root,'whisper.json',dict(executable=str(exe),model=str(model),sha256=args.whisper_sha256.lower()))
    print('Configuration prepared. Select this directory in Motchi → Settings → Voice, then explicitly enable the microphone. Human voice acceptance remains required.')


if __name__=='__main__':main()
