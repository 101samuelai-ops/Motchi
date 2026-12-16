"""One authenticated envelope for direct TLS and opaque remote relay transport.

Pairing secrets are high-entropy QR fragments, never short internet passwords.
The relay has neither device keys nor the ability to issue agent actions.
"""
import base64
import hashlib
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import ssl
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HELPER = Path(os.environ.get('MOTCHI_PHONE_CRYPTO') or Path(__file__).with_name('PhoneCrypto'))
MAX_PACKET = 4_000_000
MAX_PAYLOAD = 3_000_000


def encode(data):
    return base64.urlsafe_b64encode(data).decode().rstrip('=')


def decode(text, maximum=MAX_PAYLOAD):
    if not isinstance(text, str) or len(text) > maximum*2 or not re.fullmatch(r'[A-Za-z0-9_-]*', text):
        raise ValueError('Invalid encrypted message.')
    try:
        result = base64.urlsafe_b64decode(text + '='*((-len(text)) % 4))
    except ValueError:
        raise ValueError('Invalid encrypted message.') from None
    if len(result) > maximum:
        raise ValueError('Encrypted message is too large.')
    return result


def crypt(action, key, nonce, payload, aad, direction):
    if len(key) != 32 or len(nonce) != 12 or len(payload) > MAX_PAYLOAD:
        raise ValueError('Invalid encrypted message.')
    if not HELPER.is_file():
        raise ValueError('Install the paired Motchi update to enable encrypted phone connections.')
    b64 = lambda value: base64.b64encode(value).decode()
    row = dict(action=action, key=b64(key), nonce=b64(nonce), payload=b64(payload), aad=b64(aad.encode()), direction=direction)
    result = subprocess.run([str(HELPER)], input=json.dumps(row).encode(), capture_output=True, timeout=8)
    if result.returncode:
        raise ValueError('Encrypted phone message could not be verified.')
    return base64.b64decode(result.stdout.strip(), validate=True)


def seal(key, channel, value, direction='request', request_nonce=None):
    nonce = secrets.token_bytes(12)
    aad = 'motchi-phone-v1|'+direction+'|'+channel + ('|'+request_nonce if request_nonce else '')
    data = crypt('seal', key, nonce, json.dumps(value, separators=(',', ':'), ensure_ascii=False).encode(), aad, direction)
    return dict(version=1, channel=channel, nonce=encode(nonce), ciphertext=encode(data))


def unseal(key, packet, direction='request', request_nonce=None):
    channel = packet.get('channel')
    if packet.get('version') != 1 or not isinstance(channel, str) or not re.fullmatch(r'[a-f0-9]{24,64}', channel):
        raise ValueError('Invalid encrypted channel.')
    aad = 'motchi-phone-v1|'+direction+'|'+channel + ('|'+request_nonce if request_nonce else '')
    value = json.loads(crypt('open', key, decode(packet.get('nonce'), 12), decode(packet.get('ciphertext')), aad, direction))
    if not isinstance(value, dict):
        raise ValueError('Invalid encrypted request.')
    return value


def local_address():
    address = '127.0.0.1'
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(('192.0.2.1', 9))  # Select interface; UDP connect sends no data.
            address = sock.getsockname()[0]
        except OSError:
            pass
    if address.startswith(('127.', '169.254.', '198.18.', '198.19.')):
        for iface in ('en0', 'en1', 'en2'):
            try:
                out = subprocess.run(['/usr/sbin/ipconfig', 'getifaddr', iface], capture_output=True, text=True, timeout=2)
                cand = out.stdout.strip()
                if out.returncode == 0 and cand and not cand.startswith(('127.', '169.254.', '198.18.', '198.19.')):
                    return cand
            except OSError:
                break
    return address


def tls_identity(root):
    root = Path(root)
    cert, key = root/'phone-tls.pem', root/'phone-tls.key'
    if not cert.exists() or not key.exists():
        # Never replace one half of an existing identity: that would break pins.
        if cert.exists() or key.exists():
            raise ValueError('The saved phone TLS identity is incomplete. Restore its backup before pairing.')
        temporary = root/('tls-'+secrets.token_hex(8))
        temporary.mkdir(mode=0o700)
        try:
            subprocess.run(['/usr/bin/openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-sha256', '-nodes',
                '-days', '365', '-subj', '/CN=Motchi', '-keyout', str(temporary/'key'), '-out', str(temporary/'cert')],
                check=True, capture_output=True, timeout=20)
            (temporary/'key').chmod(0o600)
            (temporary/'cert').chmod(0o600)
            (temporary/'key').replace(key)
            (temporary/'cert').replace(cert)
        finally:
            for file in temporary.iterdir(): file.unlink()
            temporary.rmdir()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
    return context, fingerprint


def pairing_qr(link):
    if not HELPER.is_file():return None
    result=subprocess.run([str(HELPER)],input=json.dumps({'action':'qr','value':link}).encode(),capture_output=True,timeout=8)
    return 'data:image/png;base64,'+result.stdout.decode().strip() if result.returncode==0 else None


def relay_origin(value):
    value = str(value or '').strip().rstrip('/')
    if not value: return ''
    parsed = urlparse(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path:
        raise ValueError('Use the relay HTTPS origin, without a path, login or query.')
    try:
        address = ipaddress.ip_address(parsed.hostname)
        if not address.is_global: raise ValueError('Use a public HTTPS relay address.')
    except ValueError as error:
        if 'public' in str(error): raise
        if parsed.hostname in ('localhost',) or parsed.hostname.endswith(('.local', '.localhost')):
            raise ValueError('Use a public HTTPS relay address.') from None
    return value


def https_download_url(value):
    value = str(value or '').strip()
    if not value: return ''
    if len(value) > 500:
        raise ValueError('Use a shorter HTTPS download address.')
    parsed = urlparse(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.path or parsed.path == '/':
        raise ValueError('Use a direct public HTTPS artifact URL without login, query or fragment.')
    try:
        address = ipaddress.ip_address(parsed.hostname)
        if not address.is_global: raise ValueError('Use a public HTTPS artifact URL.')
    except ValueError as error:
        if 'public' in str(error): raise
        if parsed.hostname in ('localhost',) or parsed.hostname.endswith(('.local', '.localhost')):
            raise ValueError('Use a public HTTPS artifact URL.') from None
    return value


class SecurePhone:
    def __init__(self, owner):
        self.owner = owner
        self.slots = threading.BoundedSemaphore(4)
        self.pending = set()
        with owner.lock, owner.db:
            owner.db.executescript('''
                CREATE TABLE IF NOT EXISTS secure_invites (id TEXT PRIMARY KEY,key TEXT,expires REAL,scope TEXT,used INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS secure_channels (id TEXT PRIMARY KEY,key TEXT);
                CREATE TABLE IF NOT EXISTS secure_receipts (channel TEXT,id TEXT,fingerprint TEXT,response TEXT,at REAL,PRIMARY KEY(channel,id));
            ''')
            row = owner.db.execute("SELECT value FROM config WHERE key='hostId'").fetchone()
            self.host_id = row[0] if row else secrets.token_hex(16)
            owner.db.execute("INSERT OR IGNORE INTO config VALUES ('hostId',?)", (self.host_id,))

    def invite(self, scope):
        channel, key = secrets.token_hex(16), secrets.token_bytes(32)
        with self.owner.lock, self.owner.db:
            self.owner.db.execute('DELETE FROM secure_invites WHERE used=0 OR expires<?', (time.time(),))
            self.owner.db.execute('INSERT INTO secure_invites VALUES (?,?,?,?,0)', (channel, encode(key), time.time()+300, scope))
        return dict(version=1, hostId=self.host_id, channel=channel, key=encode(key),
            endpoint=self.owner.origin, certificateSHA256=self.owner.fingerprint, relay=self.owner.relay_url, scope=scope)

    def handle(self, packet):
        if not isinstance(packet, dict) or not self.slots.acquire(blocking=False):
            raise ValueError('Phone connection is busy. Check the existing receipt before retrying.')
        try:
            return self._handle(packet)
        finally:
            self.slots.release()

    def _handle(self, packet):
        channel = packet.get('channel')
        if not isinstance(channel, str): raise ValueError('Pair this phone first.')
        owner, now = self.owner, time.time()
        with owner.lock:
            invite = owner.db.execute('SELECT key,expires,scope,used FROM secure_invites WHERE id=?', (channel,)).fetchone()
            device = owner.db.execute('SELECT c.key,d.expires,d.scope FROM secure_channels c JOIN devices d ON d.id=c.id WHERE c.id=?', (channel,)).fetchone()
        row = invite or device
        if not row or row[1] <= now: raise ValueError('Phone pairing expired or was revoked.')
        key = decode(row[0], 32)
        request = unseal(key, packet)
        identity, stamp = request.get('id'), request.get('at')
        if (not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9-]{8,100}', identity)
                or type(stamp) not in (float, int) or not math.isfinite(stamp) or abs(now-stamp)>120):
            raise ValueError('Phone request expired. Check the clocks on both devices.')
        fingerprint = hashlib.sha256(json.dumps(packet, sort_keys=True).encode()).hexdigest()
        with owner.lock, owner.db:
            owner.db.execute('DELETE FROM secure_receipts WHERE at<?', (now-300,))
            old = owner.db.execute('SELECT fingerprint,response FROM secure_receipts WHERE channel=? AND id=?', (channel, identity)).fetchone()
            if old:
                if old[0] != fingerprint: raise ValueError('Request identity was reused for different content.')
                if old[1]: return json.loads(old[1])
                raise ValueError('Request is pending or delivery is uncertain. Check its operation receipt.')
            if invite and invite[3]: raise ValueError('Pairing link was already used.')
            count = owner.db.execute('SELECT count(*) FROM secure_receipts WHERE channel=? AND at>?', (channel, now-60)).fetchone()[0]
            if count >= 60: raise ValueError('Too many phone requests. Wait a minute.')
            owner.db.execute('INSERT INTO secure_receipts VALUES (?,?,?,?,?)', (channel, identity, fingerprint, None, now))
        status = 200
        try:
            if invite:
                if request.get('method')!='POST' or request.get('path')!='/api/pair':
                    raise ValueError('Finish pairing before using this connection.')
                name = request.get('body', {}).get('name', 'Phone')
                device_id, device_key = secrets.token_hex(16), secrets.token_bytes(32)
                with owner.lock, owner.db:
                    paired_at=time.time();expiry=paired_at+30*86400
                    if not owner.db.execute('UPDATE secure_invites SET used=1 WHERE id=? AND used=0 AND expires>?', (channel, paired_at)).rowcount:
                        raise ValueError('Pairing link was already used or expired.')
                    owner.db.execute('INSERT INTO devices (id,token,name,expires,scope) VALUES (?,?,?,?,?)',
                        (device_id, hashlib.sha256(secrets.token_bytes(32)).hexdigest(), str(name)[:80], expiry, row[2]))
                    owner.db.execute('INSERT INTO secure_channels VALUES (?,?)', (device_id, encode(device_key)))
                result = dict(paired=True, scope=row[2], channel=device_id, key=encode(device_key), expiresAt=expiry)
            else:
                def permitted():
                    with owner.lock:
                        found=owner.db.execute('SELECT scope FROM devices WHERE id=? AND expires>?', (channel,time.time())).fetchone()
                    if not found or found[0]!=row[2]: raise ValueError('Phone access was revoked.')
                permitted()
                result = self.dispatch(channel, row[2], request, permitted)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            status, result = 400, dict(error=str(error)[:300])
        except Exception:
            status, result = 503, dict(error='The Mac connection could not finish. Check the saved operation receipt before sending again.')
        response = seal(key, channel, dict(id=identity, status=status, body=result), 'response', packet['nonce'])
        with owner.lock, owner.db:
            owner.db.execute('UPDATE secure_receipts SET response=? WHERE channel=? AND id=?', (json.dumps(response), channel, identity))
        return response

    def dispatch(self, identity, scope, request, permitted):
        owner = self.owner
        path, method, body = request.get('path'), request.get('method'), request.get('body')
        if method=='GET' and path=='/api/status':
            from phone_status import project_status
            result=project_status(owner.snapshot());permitted();return result
        if scope!='control' or not owner.control: raise ValueError('This phone has status-only access.')
        if method=='GET' and path=='/api/control':
            from phone_status import project_status
            result={**owner.control.state(), 'device':identity, 'projects':project_status(owner.snapshot())['projects']}
            permitted();return result
        if method=='GET' and isinstance(path,str) and urlparse(path).path=='/api/result':
            result=owner.control.result(identity, parse_qs(urlparse(path).query).get('operation',[''])[0], seal_missing=True)
            permitted();return result
        if method=='GET' and isinstance(path,str) and urlparse(path).path=='/api/history':
            qs=parse_qs(urlparse(path).query)
            result=owner.control.history(qs.get('thread',[''])[0], int(qs.get('limit',['30'])[0] or 30))
            permitted();return result
        if method=='POST' and path=='/api/chat-action' and isinstance(body,dict):
            result=owner.control.chat_action(body, permitted)
            permitted();return result
        if method=='POST' and path=='/api/control' and isinstance(body,dict):
            from chat_attachments import strip_internal_fields
            return owner.control.submit(identity, strip_internal_fields(body), permitted)
        if method=='POST' and path=='/api/transcribe' and isinstance(body,dict):
            result = owner.control.transcribe(identity, decode(body.get('audio'),1_920_044), permitted)
            permitted()
            return dict(text=result)
        raise ValueError('Unsupported phone action. Tool approvals stay with their original owner.')
