"""Start the user's installed Hermes with its own configuration and approval UI.

This is a local task launch, not a Nous account login or a conversation-provider
switch. A launch acknowledgement never claims that the agent accepted the task.
"""
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
from work_receipts import once


def executable():
    for path in [shutil.which('hermes'), str(Path.home()/'.local/bin/hermes'), '/opt/homebrew/bin/hermes']:
        if path and Path(path).is_file() and os.access(path, os.X_OK):
            return str(Path(path).absolute())
    return None


def start(root, operation, directory, text, run=subprocess.run):
    program=executable()
    if not program:raise ValueError('The local Hermes executable is unavailable. Install or repair Hermes, then refresh its connection.')
    cwd=Path(directory).resolve()
    if not cwd.is_dir():raise ValueError('Choose an existing project folder for Hermes.')
    if not isinstance(text,str) or not 1<=len(text.strip())<=3000:raise ValueError('Describe the task for Hermes first.')
    def launch():
        notice=''
        try:
            # Introspection only: hook execution and consent remain in Hermes.
            inspection=run([program,'hooks','list'],check=True,timeout=5,
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            listing=inspection.stdout if isinstance(inspection.stdout,str) else ''
            pending=len(re.findall(r'^\s+- .+ \(timeout=\d+s, ✗ not allowlisted\)$',listing,re.M))
            if pending:
                notice=f'Hermes reports {pending} hook(s) without saved consent. Review its permission prompts in Terminal; startup may wait there before any answer appears. '
        except (OSError,subprocess.SubprocessError):
            pass  # Older Hermes versions may not expose hook introspection.
        folder=Path(root)/'hermes-tasks'/operation
        folder.mkdir(parents=True,mode=0o700)
        prompt=folder/'task.txt';prompt.write_text(text.strip());prompt.chmod(0o600)
        script=folder/'Start Hermes.command'
        # No credentials, model overrides, trust switches or prompt interpolation.
        command=[program,'chat','--in',str(cwd),'--query-file',str(prompt)]
        script.write_text('#!/bin/zsh\nexec '+shlex.join(command)+'\n')
        script.chmod(0o700)
        run(['/usr/bin/open','-a','Terminal',str(script)],check=True,timeout=15,
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        return {'scope':'project','deliveryStatus':'launched',
            'text':'Opened a new task with your local Hermes setup in Terminal. Its model and credentials are unchanged. '
                   'Hermes keeps its own permission prompts; Motchi monitors the local history it exposes. '
                   +notice+'The launch is confirmed; task acceptance is not yet confirmed.'}
    return once(root,operation,'new:hermes:'+str(cwd),text.strip(),launch)
