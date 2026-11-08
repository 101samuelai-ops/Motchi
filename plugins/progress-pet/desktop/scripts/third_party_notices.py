"""Collect installed runtime license texts without including private paths/state."""
from importlib import metadata
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    sections=['Motchi Desktop third-party notices\n\nOriginal Motchi source and artwork are proprietary. '
              'Third-party components retain their own licenses. Electron/Chromium notices are also shipped by Electron. '
              'Speech models and their separate runtimes are installed outside this distribution.\n']
    folders=subprocess.check_output(['npm.cmd' if sys.platform=='win32' else 'npm','ls','--omit=dev','--all','--parseable'],cwd=ROOT,text=True,stderr=subprocess.DEVNULL).splitlines()
    for folder in sorted(folders[1:],key=lambda p:Path(p).name):
        base=Path(folder)
        try:value=json.loads((base/'package.json').read_text())
        except (ValueError,OSError):continue
        texts=[]
        for f in sorted(base.iterdir()):
            if f.is_file() and f.name.upper().startswith(('LICENSE','LICENCE','COPYING','NOTICE')) and f.stat().st_size<300000:
                texts.append(f.read_text(errors='replace'))
        sections.append('\n\n=== '+value.get('name',base.name)+' '+value.get('version','')+' ===\nLicense: '+str(value.get('license','see upstream'))+'\n'+'\n'.join(texts))
    for dist in sorted(metadata.distributions(),key=lambda d:d.metadata['Name'].lower()):
        texts=[]
        for file in dist.files or []:
            if '.dist-info/' in str(file) and file.name.upper().startswith(('LICENSE','LICENCE','COPYING','NOTICE')):
                location=dist.locate_file(file)
                if location.is_file() and location.stat().st_size<300000:texts.append(location.read_text(errors='replace'))
        sections.append('\n\n=== Python dependency: '+dist.metadata['Name']+' '+dist.version+' ===\n'+'\n'.join(texts))
    for file in (Path(sys.base_prefix)/'LICENSE',Path(sys.base_prefix)/'LICENSE.txt'):
        if file.is_file():sections.append('\n\n=== Python runtime ===\n'+file.read_text());break
    output=ROOT/'renderer/assets/THIRD_PARTY_NOTICES.txt'
    output.write_text(''.join(sections),encoding='utf8')
    print('Collected runtime notices:',len(sections),'sections.')


if __name__=='__main__':main()
