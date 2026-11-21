"""Freeze the shared workbench/MCP runtime. Run on the destination OS."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
SCRIPTS=HERE.parent/'skills/completion-pet/scripts'
FILES=('workbench.py','agent_mcp.py','agent_mailbox.py','agent_store.py','hub_routing.py','role_profiles.py','discussion_session.py','motchi_prompt.py','chat_runtime.py','chat_tokens.py','chat_controller.py','chat_workbench.py','hub_workflow.py','o200k_base.tiktoken','Tiktoken-LICENSE.txt',
       'project_discussion.py','progress_scope.py','task_lifecycle.py','codex_control.py','provider_access.py',
       'local_hermes.py','work_receipts.py')

def build(destination,work):
    if destination.exists() or work.exists(): raise ValueError('Choose new build/output folders.')
    source=work/'source';source.mkdir(parents=True)
    for name in FILES:shutil.copy2(SCRIPTS/name,source/name)
    shutil.copy2(HERE.parent/'desktop/service/store.py',source/'agent_state.py')
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--clean','--onedir',
        '--name','motchi-workbench','--distpath',str(work/'dist'),'--workpath',str(work/'pyinstaller'),
        '--specpath',str(work),'--add-data',str(source/'agent_state.py')+':.','--add-data',str(source/'o200k_base.tiktoken')+':.','--add-data',str(source/'Tiktoken-LICENSE.txt')+':.','--collect-all','tiktoken','--hidden-import','agent_state','--hidden-import','mcp.server.stdio',
        '--hidden-import','mcp.server.lowlevel','--copy-metadata','mcp',str(source/'workbench.py')],check=True)
    shutil.copytree(work/'dist/motchi-workbench',destination)
    (destination/'source-manifest.json').write_text(json.dumps({name:hashlib.sha256((SCRIPTS/name).read_bytes()).hexdigest() for name in FILES},indent=2)+'\n')
    return destination

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--work',type=Path,required=True)
    a=p.parse_args();print(build(a.output.resolve(),a.work.resolve()))
