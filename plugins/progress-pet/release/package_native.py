#!/usr/bin/env python3
"""Package a clean, production-signed HUD/companion pair. Never install or restart."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import tempfile

PLUGIN = Path(__file__).resolve().parents[1]


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def bundle_fingerprint(app):
    """Bind evidence to bundle paths, file modes, symlink targets and file bytes."""
    app = Path(app).resolve()
    inventory = []
    for path in sorted(app.rglob('*')):
        entry = {'path': path.relative_to(app).as_posix(),
                 'mode': stat.S_IMODE(path.lstat().st_mode)}
        if path.is_symlink():
            entry['symlink'] = str(path.readlink())
        elif path.is_file():
            entry['sha256'] = sha256_file(path)
        elif path.is_dir():
            entry['directory'] = True
        else:
            raise ValueError('Unsupported special file in app bundle')
        inventory.append(entry)
    return hashlib.sha256(json.dumps(inventory, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def inspect_bundle(app, expected_version):
    app = Path(app).resolve()
    info = plistlib.loads((app/'Contents/Info.plist').read_bytes())
    if info.get('CFBundleShortVersionString') != expected_version:
        raise ValueError('Both apps must have release version '+expected_version)
    if (app/'Contents/Resources/launch.json').exists():
        raise ValueError('Personal launch.json is not distributable. Complete portable first-run setup before production packaging.')
    for p in app.rglob('*'):
        if p.is_symlink() and not p.resolve().is_relative_to(app):
            raise ValueError('External symlink in app bundle')
        if p.name in {'auth.json', '.env', 'companion-settings.json', 'managed-codex.json', 'motchi-question-receipts.json'}:
            raise ValueError('Private runtime data in app bundle: '+p.name)
    executable = app/'Contents/MacOS'/info['CFBundleExecutable']
    if not executable.is_file(): raise ValueError('Missing native executable')
    return info


def production_signature(app):
    subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True,capture_output=True)
    result = subprocess.run(['codesign','--display','--verbose=4',str(app)],check=True,capture_output=True,text=True)
    lines = result.stderr.splitlines()
    team = next((s.split('=',1)[1] for s in lines if s.startswith('TeamIdentifier=')), '')
    if not team or team == 'not set' or not any(s.startswith('Authority=Developer ID Application:') for s in lines):
        raise ValueError('Apple Developer ID Application signing is required; ad-hoc builds are review-only')
    if not any('runtime' in s for s in lines if s.startswith('CodeDirectory ')):
        raise ValueError('Hardened runtime is required')
    subprocess.run(['xcrun','stapler','validate',str(app)],check=True,capture_output=True)
    subprocess.run(['spctl','--assess','--type','execute',str(app)],check=True,capture_output=True)
    return team


def package(companion, hud, output):
    version = json.loads((PLUGIN/'plugin.json').read_text())['version']
    output = Path(output).resolve()
    if output.suffix != '.zip' or output.is_relative_to(PLUGIN) or output.exists() or output.with_suffix('.manifest.json').exists():
        raise ValueError('Choose a new .zip outside the source tree')
    apps = [('Mochi.app',Path(companion).resolve()),('Motchi HUD.app',Path(hud).resolve())]
    infos = [inspect_bundle(p,version) for _,p in apps]
    expected_ids = ['io.motchi.companion', 'io.motchi.hud']
    if [info.get('CFBundleIdentifier') for info in infos] != expected_ids:
        raise ValueError('Production bundles require stable io.motchi.companion and io.motchi.hud identities')
    for (_, app), info in zip(apps, infos):
        for binary in (app/'Contents/MacOS').iterdir():
            if binary.is_file():
                archs = subprocess.check_output(['lipo', '-archs', str(binary)], text=True).split()
                if 'arm64' not in archs: raise ValueError('This release requires Apple Silicon executables')
    teams = [production_signature(p) for _,p in apps]
    if len(set(teams)) != 1: raise ValueError('Both apps must be signed by the same publisher')
    fingerprints = [bundle_fingerprint(p) for _,p in apps]
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        temp = Path(temporary); pair = temp/'Motchi'
        pair.mkdir()
        for name,app in apps:
            subprocess.run(['ditto',str(app),str(pair/name)],check=True)
        # Validate what will be archived, including any mutation during copying.
        for (name, _), info, team, fingerprint in zip(apps, infos, teams, fingerprints):
            staged = pair/name
            if (inspect_bundle(staged,version) != info or production_signature(staged) != team
                    or bundle_fingerprint(staged) != fingerprint):
                raise ValueError('Copied bundle changed during packaging')
        manifest = {'product':'Motchi','version':version,'platform':'macos-arm64',
            'components':[{'bundle':name,'identifier':info['CFBundleIdentifier'],'version':version,
                           'treeSha256':bundle_fingerprint(pair/name)}
                          for (name,_),info in zip(apps,infos)],
            'protocol':{'min':2,'max':2},'publisherTeam':teams[0],
            'distribution':'paired-bundles','customerInstaller':False,
            'customerAcceptance':'Not established by signing or packaging; see release/READINESS.md',
            'installation':'paired; preserve user data; defer while tasks/questions/drafts are active'}
        (pair/'release.json').write_text(json.dumps(manifest,indent=2)+'\n')
        subprocess.run(['ditto','-c','-k','--sequesterRsrc','--keepParent',str(pair),str(temp/'release.zip')],check=True)
        shutil.move(temp/'release.zip',output)
    manifest['sha256']=sha256_file(output)
    manifest['bytes']=output.stat().st_size
    output.with_suffix('.manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--companion',type=Path,required=True)
    parser.add_argument('--hud',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    try: print(json.dumps(package(args.companion,args.hud,args.output),indent=2))
    except (ValueError,OSError,subprocess.CalledProcessError) as error: parser.exit(1,str(error)+'\n')
