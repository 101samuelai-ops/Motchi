"""Durable, at-most-once native work creation; uncertain sends never replay."""
import fcntl
import hashlib
import json
from pathlib import Path
import re


def once(root, operation, selection, instruction, send):
    if not isinstance(operation, str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,100}', operation):
        raise ValueError('Review the work draft again before sending.')
    folder = Path(root) / 'work-receipts'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / (operation + '.json')
    signature = hashlib.sha256(json.dumps([selection, instruction]).encode()).hexdigest()
    with (folder / (operation + '.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists():
            saved = json.loads(path.read_text())
            if saved['signature'] != signature:
                raise ValueError('This work confirmation was already used for a different instruction.')
            if saved['status'] == 'delivered':
                return saved['result']
            raise ValueError('Delivery is unconfirmed. Check Codex before creating another instruction; nothing was resent.')
        def write(value):
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps(dict(signature=signature, **value)))
            temporary.chmod(0o600)
            temporary.replace(path)
        write({'status': 'sending'})
        # A crash or exception leaves a durable uncertain receipt. It must not
        # create a second chat when a client retries after losing its response.
        result = send()
        write({'status': 'delivered', 'result': result})
        return result
