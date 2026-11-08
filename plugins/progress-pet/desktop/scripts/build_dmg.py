"""Create a local review DMG with macOS tools; no download-only DMG helper."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--development',action='store_true',help='Apply local ad-hoc signing. This is not trusted public distribution signing.')
    parser.add_argument('--app',type=Path,default=ROOT/'dist/mac-arm64/Motchi Desktop.app')
    parser.add_argument('--output',type=Path,default=ROOT/'dist/Motchi Desktop-0.1.0-arm64-prototype.dmg')
    args=parser.parse_args()
    if sys.platform!='darwin':parser.error('Build the Mac image on macOS.')
    if not (args.app/'Contents/Info.plist').is_file():parser.error('Build the matching ARM64 .app with electron-builder --mac --dir first.')
    if args.development:
        subprocess.run(['codesign','--force','--deep','--sign','-','--entitlements',str(ROOT/'entitlements.mac.plist'),str(args.app)],check=True)
    subprocess.run(['codesign','--verify','--deep','--strict',str(args.app)],check=True)
    with tempfile.TemporaryDirectory(prefix='motchi-installer-') as directory:
        stage=Path(directory)/'image';stage.mkdir()
        subprocess.run(['ditto',str(args.app),str(stage/args.app.name)],check=True)
        (stage/'Applications').symlink_to('/Applications',target_is_directory=True)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run(['hdiutil','create','-ov','-format','UDZO','-volname','Motchi Desktop prototype',
                        '-srcfolder',str(stage),str(args.output)],check=True)
    subprocess.run(['hdiutil','verify',str(args.output)],check=True)
    print('Created prototype image. Public release still requires Developer ID, notarization and release approval.')


if __name__=='__main__':main()
