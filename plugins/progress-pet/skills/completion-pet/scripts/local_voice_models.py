"""Bounded private-pipe clients for optional local speaker and speech models.

Model paths are local installation settings, never supplied by an HTTP caller.
No audio, voice reference or answer text is written to disk by these clients.
"""
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time


class LocalVoiceModel:
    def __init__(self, root, kind):
        self.path = Path(root) / ('expressive-voice.json' if kind == 'expressive' else 'voice-models.json') if root else None
        self.kind = kind
        self.lock = threading.Lock()
        self.process = None
        self.responses = None

    @property
    def configured(self):
        return bool(self.path and self.path.is_file())

    def start(self, permitted):
        if self.process and self.process.poll() is None: return
        if not self.configured: raise ValueError('Local voice models are not installed.')
        settings = json.loads(self.path.read_text())
        python = Path(settings['python'])
        if not python.is_absolute() or not python.is_file():
            raise ValueError('Local voice Python is unavailable.')
        script = 'expressive_voice_worker.py' if self.kind == 'expressive' else 'local_voice_worker.py'
        self.process = subprocess.Popen(
            [str(python), '-u', str(Path(__file__).with_name(script)),
             self.kind, str(self.path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True,
            env={**os.environ, 'HF_HUB_OFFLINE':'1', 'TRANSFORMERS_OFFLINE':'1', 'TOKENIZERS_PARALLELISM':'false'})
        process, responses = self.process, queue.Queue(maxsize=16)
        self.responses = responses
        def receive():
            try:
                while True:
                    line = process.stdout.readline(5_500_000)
                    if not line or not line.endswith('\n'): break
                    responses.put(json.loads(line), timeout=1)
            except (OSError, ValueError, queue.Full): pass
            finally:
                try: responses.put_nowait({'error': 'Local voice worker stopped.'})
                except queue.Full: pass
        threading.Thread(target=receive, daemon=True, name='motchi-'+self.kind).start()
        if not self.receive(permitted, 60 if self.kind == 'expressive' else 25).get('ready'):
            raise ValueError('Local voice worker did not start.')

    def receive(self, permitted, seconds):
        deadline = time.monotonic()+seconds
        while time.monotonic() < deadline:
            permitted()
            try: result = self.responses.get(timeout=.05)
            except queue.Empty: continue
            if result.get('error'): raise ValueError(result['error'])
            permitted()
            return result
        raise ValueError('Local voice worker timed out.')

    def call(self, body, permitted=lambda: None, on_chunk=None):
        # Poll while waiting for another caller, so cancelled notices cannot
        # form a queue in front of the actual answer.
        while not self.lock.acquire(timeout=.05): permitted()
        try:
            permitted()
            self.start(permitted)
            self.process.stdin.write(json.dumps(body, ensure_ascii=False)+'\n')
            self.process.stdin.flush()
            deadline=time.monotonic()+(125 if self.kind == 'expressive' else 60 if self.kind == 'tts' else 5)
            while True:
                value=self.receive(permitted,max(0,deadline-time.monotonic()))
                if not value.get('chunk'):return value
                if on_chunk is None:raise ValueError('Unexpected streaming audio.')
                on_chunk(value)
        except BaseException:
            self.close()
            raise
        finally: self.lock.release()

    def warm(self):
        if not self.configured: return
        self.call({'warm': True})

    def close(self):
        process, self.process = self.process, None
        if process:
            try: process.terminate(); process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try: process.kill(); process.wait(timeout=2)
                except OSError: pass
