#!/usr/bin/env python3
"""Register the quota sink for one explicitly installed Chrome extension."""
import argparse,json,re,shutil,sys
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--extension-id',required=True);args=p.parse_args()
if not re.fullmatch('[a-p]{32}',args.extension_id):p.error('Use the ID shown in chrome://extensions.')
root=Path.home()/'Library/Application Support/Mochi/claude-free-observer';root.mkdir(parents=True,exist_ok=True)
host=root/'native_host.py';shutil.copy2(Path(__file__).with_name('native_host.py'),host)
# Absolute Python path: native hosts do not inherit an interactive shell PATH.
host.write_text('#!'+sys.executable+'\n'+'\n'.join(host.read_text().splitlines()[1:])+'\n');host.chmod(0o700)
folder=Path.home()/'Library/Application Support/Google/Chrome/NativeMessagingHosts';folder.mkdir(parents=True,exist_ok=True)
manifest=folder/'io.motchi.claude_quota.json'
manifest.write_text(json.dumps({'name':'io.motchi.claude_quota','description':'Motchi local quota observations','path':str(host),'type':'stdio','allowed_origins':['chrome-extension://'+args.extension_id+'/']},indent=2));manifest.chmod(0o600)
print('Quota observer registered. Reload your Claude browser tab to read account and usage metadata; ordinary messages may supply additional Free allowance metadata.')
