"""Opaque Motchi relay. Deploy behind Caddy HTTPS; no device encryption keys here.

This single-node pilot is bounded, not a licensed multi-tenant billing service.
Only operator-issued enrollment can register a Mac. No request-body/access logs.
"""
import hashlib
import hmac
import ipaddress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

MAX_PACKET=4_000_000


class Relay:
    def __init__(self,path,enrollment,wait=20,deadline=90):
        if len(enrollment)<32:raise ValueError('Use a random relay enrollment key of at least 32 characters.')
        self.enrollment=enrollment;self.wait=wait;self.deadline=deadline
        self.lock=threading.RLock();self.changed=threading.Condition(self.lock)
        self.db=sqlite3.connect(path,check_same_thread=False)
        Path(path).chmod(0o600)
        self.db.execute('CREATE TABLE IF NOT EXISTS hosts (id TEXT PRIMARY KEY,token TEXT,last_seen REAL)');self.db.commit()
        self.jobs={};self.attempts={};self.invites={};self.code_attempts={}

    def limited(self,ip):
        now=time.monotonic()
        with self.lock:
            self.attempts={k:[t for t in v if t>now-60] for k,v in self.attempts.items() if any(t>now-60 for t in v)}
            if len(self.attempts)>=1000 and ip not in self.attempts:return False
            values=self.attempts.setdefault(ip,[])
            if len(values)>=180:return False
            values.append(now);return True

    def authorize(self,host,token):
        with self.lock:
            row=self.db.execute('SELECT token FROM hosts WHERE id=?',(host,)).fetchone()
            return bool(row and hmac.compare_digest(row[0],hashlib.sha256(token.encode()).hexdigest()))

    def register(self,body,token):
        host=body.get('hostId')
        if not hmac.compare_digest(str(body.get('enrollment','')),self.enrollment) or not re.fullmatch(r'[a-f0-9]{32}',str(host)) or not 32<=len(token)<=200:
            raise ValueError('Enrollment rejected.')
        digest=hashlib.sha256(token.encode()).hexdigest()
        with self.lock,self.db:
            old=self.db.execute('SELECT token FROM hosts WHERE id=?',(host,)).fetchone()
            if old and not hmac.compare_digest(old[0],digest):raise ValueError('This host has a different credential.')
            if not old and self.db.execute('SELECT count(*) FROM hosts').fetchone()[0]>=100:raise ValueError('Relay host capacity reached.')
            self.db.execute('INSERT OR REPLACE INTO hosts VALUES (?,?,?)',(host,digest,time.time()))
        return {'registered':True}

    def poll(self,host,token):
        if not self.authorize(host,token):raise PermissionError('Host credential rejected.')
        end=time.monotonic()+self.wait
        with self.changed:
            with self.db:self.db.execute('UPDATE hosts SET last_seen=? WHERE id=?',(time.time(),host))
            while True:
                # One packet per poll bounds aggregate memory and leaves other jobs
                # available if a Mac loses this poll response before processing it.
                rows=[dict(id=k,packet=v['packet']) for k,v in self.jobs.items() if v['host']==host and not v['taken']][:1]
                if rows:
                    for row in rows:self.jobs[row['id']]['taken']=True
                    return {'requests':rows}
                remaining=end-time.monotonic()
                if remaining<=0:return {'requests':[]}
                self.changed.wait(remaining)

    def request(self,host,packet):
        if not isinstance(packet,dict) or packet.get('version')!=1 or not all(isinstance(packet.get(k),str) for k in ('channel','nonce','ciphertext')):
            raise ValueError('Invalid encrypted packet.')
        with self.changed:
            row=self.db.execute('SELECT last_seen FROM hosts WHERE id=?',(host,)).fetchone()
            if not row or row[0]<time.time()-60:raise ValueError('The Mac is offline.')
            if len(self.jobs)>=32 or sum(v['host']==host for v in self.jobs.values())>=4:raise ValueError('Relay queue is full.')
            identity=secrets.token_hex(16)
            job=dict(host=host,packet=packet,taken=False,response=None)
            self.jobs[identity]=job;self.changed.notify_all()
            end=time.monotonic()+self.deadline
            try:
                while job['response'] is None:
                    remaining=end-time.monotonic()
                    if remaining<=0:raise TimeoutError('Delivery is unconfirmed. Check the saved operation receipt; do not resend.')
                    self.changed.wait(remaining)
                response=job['response']
                if 'packet' not in response:raise ValueError('The Mac rejected this encrypted request.')
                return response['packet']
            finally:self.jobs.pop(identity,None)

    def register_invite(self,host,token,body):
        if not self.authorize(host,token):raise PermissionError('Host credential rejected.')
        code=str(body.get('code','')).strip()
        link=str(body.get('link','')).strip()
        if not re.fullmatch(r'\d{6}|\d{9}',code) or not link.startswith('motchi://pair#') or len(link)>10000:
            raise ValueError('Invalid pairing invite.')
        now=time.time()
        digest=hashlib.sha256(code.encode()).hexdigest()
        with self.lock:
            self.invites={k:v for k,v in self.invites.items() if v['expires']>now and v['host']!=host}
            if len(self.invites)>=100:raise ValueError('Too many pending invites.')
            self.invites[digest]={'host':host,'link':link,'expires':now+300}
        return {'registered':True,'expiresIn':300}

    def redeem_code(self,client,body):
        now=time.time()
        mono=time.monotonic()
        with self.lock:
            self.code_attempts={k:[t for t in v if t>mono-300] for k,v in self.code_attempts.items() if any(t>mono-300 for t in v)}
            if len(self.code_attempts)>=1000 and client not in self.code_attempts:raise PermissionError('Too many attempts.')
            tries=self.code_attempts.setdefault(client,[])
            if len(tries)>=10:raise PermissionError('Too many pairing code attempts. Wait five minutes.')
            tries.append(mono)
            self.invites={k:v for k,v in self.invites.items() if v['expires']>now}
            code=str(body.get('code','')).strip().replace(' ','').replace('-','')
            if not re.fullmatch(r'\d{6}|\d{9}',code):raise ValueError('Enter the 6-digit PIN from Motchi.')
            digest=hashlib.sha256(code.encode()).hexdigest()
            entry=self.invites.pop(digest,None)
            if not entry or entry['expires']<=now:raise ValueError('Invalid or expired pairing code. Create a fresh code on your desktop.')
            return {'link':entry['link']}

    def complete(self,host,token,body):
        if not self.authorize(host,token):raise PermissionError('Host credential rejected.')
        with self.changed:
            job=self.jobs.get(body.get('id'))
            if job and job['host']==host and job['taken'] and job['response'] is None:
                job['response']=body;self.changed.notify_all()
            return {'received':True}


def server(relay,address=('127.0.0.1',8080),assets=None):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):super().setup();self.connection.settimeout(12)
        def log_message(self,*args):pass
        def send(self,status,value,mime='application/json'):
            raw=json.dumps(value).encode() if mime=='application/json' else value
            self.send_response(status)
            for key,value in {'Content-Type':mime,'Content-Length':str(len(raw)),'Cache-Control':'no-store',
                'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
                'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                'Permissions-Policy':'microphone=(self), camera=(self)'}.items():self.send_header(key,value)
            self.end_headers();self.wfile.write(raw)
        def execute(self):
            client=self.client_address[0]
            # The deployment binds loopback behind Caddy. Only that trusted hop
            # may identify the real client; public peers cannot spoof this header.
            if ipaddress.ip_address(client).is_loopback:
                forwarded=self.headers.get('X-Forwarded-For','').split(',')[-1].strip()
                try:client=str(ipaddress.ip_address(forwarded))
                except ValueError:pass
            host_route=re.fullmatch(r'/v1/hosts/([a-f0-9]{32})/(poll|complete|invite)',self.path)
            token=self.headers.get('Authorization','').removeprefix('Bearer ')
            if len(token)>200:self.send(403,{'error':'Credential rejected.'});return
            trusted_host=host_route and relay.authorize(host_route[1],token)
            if not trusted_host and not relay.limited(client):self.send(429,{'error':'Please wait before retrying.'});return
            if self.command=='GET' and self.path=='/health':self.send(200,{'ready':True});return
            if self.command=='GET' and self.path.startswith('/phone/') and assets:
                name=self.path[7:] or 'index.html'
                mime={'index.html':'text/html; charset=utf-8','app.js':'application/javascript','secure.js':'application/javascript','qr.js':'application/javascript','voice.js':'application/javascript',
                    'style.css':'text/css','manifest.webmanifest':'application/manifest+json','sw.js':'application/javascript',
                    'icon-192.png':'image/png','icon-512.png':'image/png','icon-180.png':'image/png'}.get(name)
                if not mime:self.send(404,{'error':'Not found.'});return
                self.send(200,(Path(assets)/('phone-'+name)).read_bytes(),mime);return
            try:
                body=None
                if self.command=='POST':
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=MAX_PACKET or self.headers.get_content_type()!='application/json':raise ValueError('Invalid body.')
                    raw=self.rfile.read(length)
                    if len(raw)!=length:raise ValueError('Incomplete body.')
                    body=json.loads(raw)
                    if not isinstance(body,dict):raise ValueError('Invalid body.')
                if self.path=='/v1/register' and self.command=='POST':result=relay.register(body,token)
                elif self.path=='/v1/pair-code' and self.command=='POST':result=relay.redeem_code(client,body)
                elif match:=re.fullmatch(r'/v1/hosts/([a-f0-9]{32})/(poll|complete|invite)',self.path):
                    host,action=match.groups()
                    if action=='poll' and self.command=='GET':result=relay.poll(host,token)
                    elif action=='complete' and self.command=='POST':result=relay.complete(host,token,body)
                    elif action=='invite' and self.command=='POST':result=relay.register_invite(host,token,body)
                    else:raise ValueError('Unsupported method.')
                elif self.command=='POST' and (match:=re.fullmatch(r'/v1/request/([a-f0-9]{32})',self.path)):
                    result=relay.request(match[1],body)
                else:self.send(404,{'error':'Not found.'});return
                self.send(200,result)
            except PermissionError:self.send(403,{'error':'Host authorization failed.'})
            except TimeoutError as error:self.send(504,{'error':str(error)})
            except (ValueError,TypeError,KeyError):self.send(400,{'error':'Request rejected. Check connection and the existing receipt.'})
        do_GET=execute
        do_POST=execute
    class BoundedServer(ThreadingHTTPServer):
        daemon_threads=True
        slots=threading.BoundedSemaphore(64)
        def process_request(self,request,address):
            if not self.slots.acquire(blocking=False):request.close();return
            try:super().process_request(request,address)
            except BaseException:self.slots.release();raise
        def process_request_thread(self,request,address):
            try:super().process_request_thread(request,address)
            finally:self.slots.release()
    return BoundedServer(address,Handler)


if __name__=='__main__':
    root=Path(os.environ.get('MOTCHI_RELAY_DATA','/data'));root.mkdir(parents=True,exist_ok=True,mode=0o700)
    relay=Relay(root/'relay.sqlite3',os.environ.get('MOTCHI_RELAY_ENROLLMENT_KEY',''))
    server(relay,(os.environ.get('MOTCHI_RELAY_BIND','127.0.0.1'),int(os.environ.get('PORT','8080'))),
        os.environ.get('MOTCHI_PHONE_ASSETS')).serve_forever()
