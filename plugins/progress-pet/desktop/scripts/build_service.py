"""Build on each target OS. Cross-compilation is not platform verification."""
from pathlib import Path
import json
import hashlib
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
subprocess.run([sys.executable, str(ROOT/'scripts/prepare_legacy.py')], check=True)
for entry, name in [('bridge.py', 'motchi-service'), ('mcp_server.py', 'motchi-mcp'), ('pointer.py', 'motchi-pointer')]:
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
                    '--name', name, '--distpath', str(ROOT/'build/service'),
                    '--workpath', str(ROOT/'build/pyinstaller'), '--specpath', str(ROOT/'build'),
                    '--collect-submodules', 'mcp.server', '--collect-submodules', 'mcp.client',
                    '--copy-metadata', 'mcp', '--add-data', str(ROOT/'service/legacy')+':legacy',
                    str(ROOT/'service'/entry)], cwd=ROOT, check=True)
(ROOT/'build/service/runtime.json').write_text(json.dumps({
    'platform':sys.platform, 'arch':{'AMD64':'x64','x86_64':'x64','aarch64':'arm64'}.get(platform.machine(),platform.machine()),
    'protocol':1, 'version':'0.1.0',
    'source_sha256':hashlib.sha256(b''.join(p.name.encode()+b'\0'+p.read_bytes()
        for p in sorted((ROOT/'service').glob('*.py')))).hexdigest()},indent=2)+'\n')
