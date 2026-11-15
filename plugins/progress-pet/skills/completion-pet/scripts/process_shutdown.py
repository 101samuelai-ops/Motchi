"""Bounded helper shutdown. Signal now, reap off the voice/UI control path."""
import subprocess
import threading


def terminate(process, grace=.12):
    if not process: return
    try:
        process.terminate()
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        try: process.kill()
        except OSError: pass
        def reap():
            try: process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired): pass
        threading.Thread(target=reap, daemon=True, name='motchi-helper-reap').start()
    except OSError:
        pass  # The process already exited; never prevent pausing another helper.
