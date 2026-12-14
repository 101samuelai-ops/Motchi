"""Scoped phone access over pinned local TLS or end-to-end encrypted remote relay.

Original device scopes and agent delivery owners remain authoritative.
"""
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from urllib.parse import urlparse,parse_qs

PHONE_PORT = 47839
from phone_secure import SecurePhone, encode, tls_identity, local_address, relay_origin, https_download_url, pairing_qr, MAX_PACKET

APPLE_SOURCE_URL = 'https://github.com/101samuelai-ops/Motchi'
GITHUB_HOSTS = ('github.com', 'objects.githubusercontent.com', 'api.github.com')


def project_status(snapshot):
    """Explicit projection: no paths, transcripts, credentials or approval text."""
    def progress(value):
        value = value or {}
        count = {k:value.get(k) for k in ('total','completed')}
        known = all(type(v) is int and v >= 0 for v in count.values()) and count['total'] > 0 and count['completed'] <= count['total']
        tasks = [{'title':str(t.get('title',''))[:300], 'done':t.get('done') is True}
                 for t in value.get('tasks',[])[:200] if isinstance(t,dict)]
        return {**count,'known':known,'scope':value.get('scope','project'),'tasks':tasks}
    return {'updatedAt':snapshot.get('updatedAt'),'loading':snapshot.get('loading',False),
            'issue':snapshot.get('catalogIssue'),
            'projects':[{'id':p['id'],'name':str(p.get('name','Project'))[:200],
                         'active':bool(p.get('active')),'needsInput':bool(p.get('needsInput')),
                         'updatedAt':p.get('updatedAt'), 'progress':progress(p.get('progress')),
                         'overall':progress(p.get('overallProgress'))}
                        for p in snapshot.get('projects',[])[:100]]}


class PhoneStatus:
    def __init__(self, root, snapshot, runner=None, port=PHONE_PORT, control=None):
        self.root, self.snapshot, self.port = Path(root), snapshot, port
        self.control=control
        self.lock = threading.RLock();self.server = None;self.origin = None;self.attempts = []
        self.root.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.fingerprint='';self.tls=None;self.remote=None;self.relay_url='';self.android_download_url=''
        path=self.root/'phone-status.sqlite3'
        self.db=sqlite3.connect(path,check_same_thread=False)
        path.chmod(0o600)
        self.db.executescript('CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, token TEXT UNIQUE, name TEXT, expires REAL); CREATE TABLE IF NOT EXISTS codes (hash TEXT PRIMARY KEY, expires REAL); CREATE TABLE IF NOT EXISTS config (key TEXT PRIMARY KEY, value TEXT);')
        for table in ('devices','codes'):
            if 'scope' not in [r[1] for r in self.db.execute('PRAGMA table_info('+table+')')]:
                self.db.execute("ALTER TABLE "+table+" ADD COLUMN scope TEXT NOT NULL DEFAULT 'status'")
        self.db.commit()
        row=self.db.execute("SELECT value FROM config WHERE key='origin'").fetchone()
        if row:self.origin=row[0]
        row=self.db.execute("SELECT value FROM config WHERE key='relayUrl'").fetchone()
        if row:self.relay_url=row[0]
        row=self.db.execute("SELECT value FROM config WHERE key='androidDownloadUrl'").fetchone()
        raw_android=row[0] if row else os.environ.get('MOTCHI_ANDROID_APK_URL','')
        try:self.android_download_url=https_download_url(raw_android)
        except ValueError:self.android_download_url=''
        self.secure=SecurePhone(self)

    def _distribution(self):
        android_url=self.android_download_url or ''
        android_host=urlparse(android_url).hostname if android_url else ''
        web_install_url=(self.relay_url+'/phone/') if self.relay_url else None
        web_install_qr=pairing_qr(web_install_url) if web_install_url else None
        return {
            'android':{
                'configured':bool(android_url),
                'downloadUrl':android_url or None,
                'installQR':pairing_qr(android_url) if android_url else None,
                'requiresRepoSignIn':bool(android_host in GITHUB_HOSTS),
                'packageId':'io.motchi.phone',
            },
            'apple':{
                'nativeConfigured':False,
                'webInstallAvailable':bool(web_install_url),
                'webInstallUrl':web_install_url,
                'webInstallQR':web_install_qr,
                'sourceUrl':APPLE_SOURCE_URL,
            },
            'web':{
                'configured':bool(web_install_url),
                'installUrl':web_install_url,
                'installQR':web_install_qr,
            },
        }

    def info(self):
        with self.lock:
            return {'running':bool(self.server),'url':self.origin if self.server else None,
                    'devices':[{'id':r[0],'name':r[1],'scope':r[2],'expires':r[3]} for r in self.db.execute('SELECT id,name,scope,expires FROM devices WHERE expires>?',(time.time(),))],
                    'conversationUrl':self.origin+'/phone/' if self.server and self.origin else None,
                    'voiceTranscribing':bool(self.control and self.control.voice_active),
                    'certificateSHA256':self.fingerprint,'relayUrl':self.relay_url,
                    'remoteConnected':bool(self.remote and self.remote.connected),
                    'remoteIssue':self.remote.issue if self.remote else None,
                    'distribution':self._distribution(),
                    'notice':'Keep this Mac awake. Local pairing is encrypted; away-from-home access and Safari home-screen apps require a configured HTTPS relay. Device scopes remain separate.'}

    def connect(self, scope=None):
        if scope is None:
            scope = 'control' if self.control else 'status'
        if scope not in ('status','control') or (scope=='control' and not self.control):raise ValueError('Phone conversation is unavailable.')
        with self.lock:
            self.start()
            self.origin=f'https://{local_address()}:{self.port}'
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO config VALUES ('origin',?)",(self.origin,))
            self.db.execute("INSERT OR REPLACE INTO config VALUES ('enabled','1')")
            self.db.execute('DELETE FROM codes')
            code=f'{secrets.randbelow(100000000):08d}'
            self.db.execute('INSERT INTO codes (hash,expires,scope) VALUES (?,?,?)',(hashlib.sha256(code.encode()).hexdigest(),time.time()+300,scope))
        invitation=self.secure.invite(scope)
        fragment=encode(json.dumps(invitation,separators=(',',':')).encode())
        link='motchi://pair#'+fragment
        local_web=self.origin+'/phone/#'+fragment if self.origin else None
        relay_web=self.relay_url+'/phone/#'+fragment if self.relay_url else None
        return {**self.info(),'code':code,'expiresIn':300,'pairingScope':scope,'pairingLink':link,
                'webPairingLink':relay_web or local_web,
                'localWebPairingLink':local_web,
                'pairingQR':pairing_qr(link),
                'webPairingQR':pairing_qr(relay_web or local_web) if (relay_web or local_web) else None,
                'localWebPairingQR':pairing_qr(local_web) if local_web else None}

    def resume(self):
        with self.lock:
            row=self.db.execute("SELECT value FROM config WHERE key='enabled'").fetchone()
            if row and row[0]=='1':self.start()

    def pair(self, code, name, required_scope=None):
        now=time.time()
        with self.lock, self.db:
            self.attempts=[t for t in self.attempts if now-t<300]
            if len(self.attempts)>=10:raise ValueError('Too many attempts. Wait five minutes, then retry.')
            self.attempts.append(now)
            if not isinstance(code,str) or not re.fullmatch(r'\d{8}',code):raise ValueError('Enter the eight-digit code from Motchi Settings.')
            digest=hashlib.sha256(code.encode()).hexdigest()
            row=self.db.execute('SELECT expires,scope FROM codes WHERE hash=?',(digest,)).fetchone()
            if not row or row[0]<now:raise ValueError('Code expired or already used. Create a new link on the Mac.')
            if required_scope and row[1]!=required_scope:raise ValueError('Create a phone conversation code on the Mac.')
            self.db.execute('DELETE FROM codes WHERE hash=?',(digest,))
            token=secrets.token_urlsafe(32)
            self.db.execute('INSERT INTO devices (id,token,name,expires,scope) VALUES (?,?,?,?,?)',(secrets.token_hex(12),hashlib.sha256(token.encode()).hexdigest(),str(name or 'Android phone')[:80],now+30*86400,row[1]))
            return token

    def authenticated(self, token):
        with self.lock:
            return bool(self.db.execute('SELECT id FROM devices WHERE token=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone())

    def control_identity(self,token):
        with self.lock:
            row=self.db.execute("SELECT id FROM devices WHERE token=? AND expires>? AND scope='control'",(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
            return row[0] if row else None

    def revoke(self, identity):
        with self.lock,self.db:self.db.execute('DELETE FROM devices WHERE id=?',(identity,))
        return self.info()

    def start(self):
        if self.server:return
        owner=self
        if self.tls is None:self.tls,self.fingerprint=tls_identity(self.root)
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def setup(self):super().setup();self.connection.settimeout(8)
            def reply(self,status,payload,mime='application/json',cookie=None):
                data=json.dumps(payload).encode() if mime=='application/json' else payload
                self.send_response(status)
                headers={'Content-Type':mime,'Content-Length':str(len(data)),'Cache-Control':'no-store',
                         'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
                         'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob:; manifest-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                         'Permissions-Policy':'microphone=(self), camera=()' if urlparse(self.path).path.startswith('/phone/') else 'microphone=(), camera=()'}
                if cookie:headers['Set-Cookie']=cookie
                for key,value in headers.items():self.send_header(key,value)
                self.end_headers();self.wfile.write(data)
            def allowed(self):
                allowed_origins = {None, owner.origin, f'https://127.0.0.1:{owner.port}'}
                return (owner.origin and self.headers.get('Host') in (owner.origin[8:],f'127.0.0.1:{owner.port}') and
                        self.headers.get('Sec-Fetch-Site') not in ('cross-site',) and
                        self.headers.get('Origin') in allowed_origins)
            def control_token(self):
                value=self.headers.get('Authorization','')
                if value:return value[7:] if value.startswith('Bearer ') and len(value)<200 else ''
                cookie=SimpleCookie()
                try:cookie.load(self.headers.get('Cookie',''))
                except Exception:return ''
                token=cookie.get('__Secure-motchi_control')
                return token.value if token and len(token.value)<200 else ''
            def control_identity(self):
                if not owner.control or self.headers.get('X-Motchi-Phone')!='1':return None
                return owner.control_identity(self.control_token())
            def do_GET(self):
                if not self.allowed():self.reply(403,{'error':'Open the private Motchi phone link.'});return
                req_path = urlparse(self.path).path
                if req_path in ('/api/control','/api/result'):
                    identity=self.control_identity()
                    if not identity:self.reply(401,{'error':'Create a fresh phone conversation pairing on the Mac.'});return
                    try:
                        if req_path=='/api/control':result={**owner.control.state(),'device':identity,'projects':project_status(owner.snapshot())['projects']}
                        else:result=owner.control.result(identity,parse_qs(urlparse(self.path).query).get('operation',[''])[0],seal_missing=True)
                        self.reply(200,result)
                    except (ValueError,OSError):self.reply(400,{'error':'The agent connection is unavailable. Refresh on the Mac.'})
                    return
                if req_path.startswith('/phone/'):
                    name=req_path[len('/phone/'):] or 'index.html'
                    assets={'index.html':'text/html; charset=utf-8','app.js':'application/javascript','secure.js':'application/javascript','qr.js':'application/javascript','voice.js':'application/javascript',
                            'style.css':'text/css','manifest.webmanifest':'application/manifest+json','sw.js':'application/javascript',
                            'icon-192.png':'image/png','icon-512.png':'image/png','icon-180.png':'image/png'}
                    if name not in assets:self.reply(404,{'error':'Not found.'});return
                    self.reply(200,Path(__file__).with_name('phone-'+name).read_bytes(),assets[name]);return
                if req_path in ('/','/phone-status.js','/phone-status.css'):
                    name='phone-status.html' if req_path=='/' else req_path[1:]
                    mime='text/html; charset=utf-8' if name.endswith('html') else 'text/css' if name.endswith('css') else 'application/javascript'
                    self.reply(200,Path(__file__).with_name(name).read_bytes(),mime);return
                if req_path!='/api/status':self.reply(404,{'error':'Not found.'});return
                cookie=SimpleCookie()
                try:cookie.load(self.headers.get('Cookie',''))
                except Exception:self.reply(401,{'error':'Pair this phone first.'});return
                token=cookie.get('motchi_phone')
                if not token or self.headers.get('X-Motchi-Phone')!='1' or not owner.authenticated(token.value):
                    self.reply(401,{'error':'Pair this phone first.'});return
                self.reply(200,project_status(owner.snapshot()))
            def do_POST(self):
                if self.path=='/v1/phone':
                    try:
                        length=int(self.headers.get('Content-Length','0'))
                        if not 0<length<=MAX_PACKET or self.headers.get_content_type()!='application/json':raise ValueError('Invalid encrypted packet.')
                        raw=self.rfile.read(length)
                        if len(raw)!=length:raise ValueError('Incomplete encrypted packet.')
                        self.reply(200,owner.secure.handle(json.loads(raw)))
                    except (ValueError,TypeError,KeyError):self.reply(400,{'error':'Encrypted phone request rejected. Check pairing, clocks and the existing receipt.'})
                    return
                allowed_origins = {owner.origin, f'https://127.0.0.1:{owner.port}'}
                if not self.allowed() or self.headers.get('Origin') not in allowed_origins:
                    self.reply(403,{'error':'Open the private Motchi phone link.'});return
                if self.path=='/api/transcribe':
                    identity=self.control_identity();token=self.control_token()
                    if not identity:self.reply(401,{'error':'Phone conversation permission is required.'});return
                    try:
                        length=int(self.headers.get('Content-Length','0'))
                        if not 44<length<=1920044 or self.headers.get_content_type()!='audio/wav':raise ValueError('Record up to 60 seconds of mono 16kHz audio.')
                        def permitted():
                            if owner.control_identity(token)!=identity:raise ValueError('Phone access was revoked.')
                        result=owner.control.transcribe(identity,self.rfile.read(length),permitted)
                        permitted();self.reply(200,{'text':result})
                    except (ValueError,OSError) as error:self.reply(400,{'error':str(error)[:300]})
                    except Exception:self.reply(503,{'error':'Local transcription is unavailable. Typing still works.'})
                    return
                if self.path=='/api/control':
                    identity=self.control_identity()
                    if not identity:self.reply(401,{'error':'Phone conversation permission is required.'});return
                    try:
                        length=int(self.headers.get('Content-Length','0'))
                        if not 0<length<=2_500_000 or self.headers.get_content_type()!='application/json':raise ValueError('Invalid action.')
                        body=json.loads(self.rfile.read(length));token=self.control_token()
                        def permitted():
                            if owner.control_identity(token)!=identity:raise ValueError('Phone access was revoked.')
                        result=owner.control.submit(identity,body,permitted);self.reply(200,result)
                    except (ValueError,AttributeError) as error:self.reply(400,{'error':str(error)})
                    return
                if self.path!='/api/pair':self.reply(404,{'error':'Task status is read-only.'});return
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=2048 or self.headers.get_content_type()!='application/json':raise ValueError('Invalid pairing request.')
                    body=json.loads(self.rfile.read(length));browser=body.get('client')=='browser'
                    if browser and self.headers.get('X-Motchi-Phone')!='1':raise ValueError('Open Motchi on this phone.')
                    token=owner.pair(body.get('code'),body.get('name'),required_scope='control' if browser else None)
                    identity=owner.control_identity(token)
                    if browser:
                        self.reply(200,{'paired':True,'scope':'control','device':identity},cookie=f'__Secure-motchi_control={token}; Secure; HttpOnly; SameSite=Strict; Path=/api; Max-Age=2592000')
                    else:
                        self.reply(200,{'paired':True,**({'token':token,'scope':'control'} if identity else {'scope':'status'})},cookie=f'motchi_phone={token}; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')
                except (ValueError,AttributeError):self.reply(400,{'error':'Pairing failed. Check the code or create a fresh one on the Mac.'})
        class TLSServer(ThreadingHTTPServer):
            daemon_threads=True
            slots=threading.BoundedSemaphore(16)
            def process_request(self,request,address):
                if not self.slots.acquire(blocking=False):request.close();return
                try:super().process_request(request,address)
                except BaseException:self.slots.release();raise
            def process_request_thread(self,request,address):
                try:
                    request.settimeout(5)
                    request=owner.tls.wrap_socket(request,server_side=True)
                    self.finish_request(request,address)
                except OSError:pass
                finally:self.shutdown_request(request);self.slots.release()
        self.server=TLSServer(('0.0.0.0',self.port),Handler)
        self.port=self.server.server_port
        self.origin=f'https://{local_address()}:{self.port}'
        threading.Thread(target=self.server.serve_forever,daemon=True,name='motchi-phone-status').start()
        self.start_remote()

    def start_remote(self):
        if not self.relay_url or self.remote:return
        from phone_relay import RelayConnection
        self.remote=RelayConnection(self)
        self.remote.start()

    def configure_relay(self,url,enrollment=''):
        url=relay_origin(url)
        if not isinstance(enrollment,str) or len(enrollment)>300:raise ValueError('Invalid relay enrollment key.')
        if self.control:
            with self.control.lock:
                if self.control.voice_active or self.control.db.execute("SELECT count(*) FROM operations WHERE state='working'").fetchone()[0]:
                    raise ValueError('Wait for the current phone action to finish before changing the relay.')
        if self.remote:self.remote.close(wait=False);self.remote=None
        with self.lock,self.db:
            self.relay_url=url
            self.db.execute("INSERT OR REPLACE INTO config VALUES ('relayUrl',?)",(url,))
            if enrollment:self.db.execute("INSERT OR REPLACE INTO config VALUES ('relayEnrollment',?)",(str(enrollment)[:300],))
        if self.server:self.start_remote()
        return self.info()

    def configure_distribution(self,android_download_url=''):
        url=https_download_url(android_download_url)
        with self.lock,self.db:
            self.android_download_url=url
            self.db.execute("INSERT OR REPLACE INTO config VALUES ('androidDownloadUrl',?)",(url,))
        return self.info()

    def close(self):
        if self.remote:self.remote.close();self.remote=None
        if self.server:self.server.shutdown();self.server.server_close();self.server=None
        with self.lock:self.db.close()
