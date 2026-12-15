"""Outbound-only relay client. The server handles ciphertext, never agent state."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import secrets
import ssl
import threading
import time
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs): return None


class RelayConnection:
    def __init__(self, owner):
        self.owner = owner
        self.url = owner.relay_url
        self.host = owner.secure.host_id
        self.connected = False
        self.issue = 'Connecting to the remote relay…'
        self.stop = threading.Event()
        self.thread = None
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='motchi-relay-request')
        self.slots = threading.BoundedSemaphore(4)
        ctx = ssl.create_default_context()
        if not ssl.get_default_verify_paths().cafile and os.path.isfile('/etc/ssl/cert.pem'):
            ctx.load_verify_locations(cafile='/etc/ssl/cert.pem')
        self.opener = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPSHandler(context=ctx))
        with owner.lock, owner.db:
            def value(key):
                row=owner.db.execute('SELECT value FROM config WHERE key=?',(key,)).fetchone()
                return row[0] if row else ''
            self.token=value('relayHostToken') or secrets.token_urlsafe(32)
            self.enrollment=value('relayEnrollment')
            owner.db.execute("INSERT OR REPLACE INTO config VALUES ('relayHostToken',?)",(self.token,))

    def call(self, path, body=None, timeout=30):
        raw=None if body is None else json.dumps(body,separators=(',',':')).encode()
        request=urllib.request.Request(self.url+path, data=raw, headers={
            'Authorization':'Bearer '+self.token, 'Content-Type':'application/json', 'Cache-Control':'no-store'})
        with self.opener.open(request,timeout=timeout) as response:
            raw=response.read(4_000_001)
            if len(raw)>4_000_000:raise ValueError('Relay response is too large.')
            return json.loads(raw)

    def start(self):
        self.thread=threading.Thread(target=self.run,daemon=True,name='motchi-phone-relay')
        self.thread.start()

    def run(self):
        while not self.stop.is_set():
            try:
                if self.enrollment:
                    self.call('/v1/register',dict(hostId=self.host,enrollment=self.enrollment))
                    with self.owner.lock,self.owner.db:
                        if not self.stop.is_set() and self.owner.remote is self:
                            self.owner.db.execute("DELETE FROM config WHERE key='relayEnrollment' AND value=?",(self.enrollment,))
                    self.enrollment=''
                jobs=self.call('/v1/hosts/'+self.host+'/poll')['requests']
                self.connected=True;self.issue=None
                for job in jobs:
                    if self.stop.is_set():break
                    if self.slots.acquire(blocking=False):self.pool.submit(self.execute,job)
                    else:self.call('/v1/hosts/'+self.host+'/complete',dict(id=job['id'],error='Mac is busy. Check your existing receipt.'))
            except Exception:
                self.connected=False
                self.issue='Remote relay is unavailable. Check its HTTPS address and enrollment on the Mac. Local pairing still works.'
                self.stop.wait(5)
        self.connected=False

    def execute(self, job):
        try:
            if self.stop.is_set():return
            try:result=dict(id=job['id'],packet=self.owner.secure.handle(job['packet']))
            except Exception:result=dict(id=job['id'],error='Encrypted request rejected. Check pairing and the saved receipt.')
            if not self.stop.is_set():self.call('/v1/hosts/'+self.host+'/complete',result)
        except Exception:
            self.connected=False
        finally:self.slots.release()

    def register_invite(self, code, link):
        return self.call('/v1/hosts/'+self.host+'/invite', dict(code=str(code), link=str(link)), timeout=8)

    def close(self,wait=True):
        self.stop.set()
        self.pool.shutdown(wait=wait,cancel_futures=True)
        if wait and self.thread:self.thread.join(timeout=31)
