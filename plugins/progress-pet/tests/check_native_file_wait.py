"""A blocked project receipt must not block native startup or the Stop control.

Run on macOS with --binary pointing to a freshly built CompletionPet helper.
The isolated fixture has no bridge, microphone or real project connection.
"""
import argparse
import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import time

parser=argparse.ArgumentParser();parser.add_argument('--binary',required=True)
args=parser.parse_args()
with tempfile.TemporaryDirectory(prefix='motchi-file-wait-') as temp:
    root=Path(temp); lock=root/'test.lock'
    (root/'.progress-pet.json').write_text(json.dumps({'name':'Isolated wait test','tasks':[{'id':'test','title':'Pending work','done':False}]}))
    os.mkfifo(root/'.progress-pet-completion.json',0o600)
    proc=subprocess.Popen([str(Path(args.binary).resolve()),'--project',str(root),'--lock',str(lock)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    lines=queue.Queue()
    def read():
        for line in proc.stdout:lines.put(line)
    threading.Thread(target=read,daemon=True).start()
    try:
        deadline=time.monotonic()+8;active=False
        while time.monotonic()<deadline:
            try:line=lines.get(timeout=.2)
            except queue.Empty:continue
            if 'active: primary screen top-right' in line:active=True;break
        assert active,'Native startup blocked on a receipt read before its event loop'
        # Give the background completion reader time to enter the FIFO open.
        time.sleep(.5);began=time.monotonic();Path(str(lock)+'.stop').touch()
        assert proc.wait(timeout=3)==0,'Native Stop did not exit cleanly'
        print(f'Native blocked-file test passed: app started, Stop responded in {time.monotonic()-began:.2f}s while receipt open remained blocked.')
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=3)
