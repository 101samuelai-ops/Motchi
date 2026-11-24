"""Optional Codex account for Motchi. The official CLI owns OAuth credentials.

A dedicated CODEX_HOME keeps the existing API configuration and live agents intact.
Only public account/limit fields cross the settings socket. No credentials are read.
"""
import copy
import json
import math
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit
from codex_control import CodexConnection


def account_environment(home):
    env = dict(os.environ)
    # An inherited key/token must never override the explicitly selected login.
    for name in ('OPENAI_API_KEY', 'CODEX_API_KEY', 'CODEX_ACCESS_TOKEN', 'OPENAI_BASE_URL', 'OPENAI_ORG_ID'):
        env.pop(name, None)
    env['CODEX_HOME'] = str(home)
    return env


def quota_windows(response):
    """Project real provider percentages, retaining unknown and reset metadata."""
    groups = response.get('rateLimitsByLimitId')
    if not isinstance(groups, dict) or not groups:
        groups = {'codex': response.get('rateLimits') or {}}
    result = []
    for key, group in groups.items():
        if not isinstance(group, dict): continue
        for slot in ('primary', 'secondary'):
            value = group.get(slot)
            if not isinstance(value, dict): continue
            used = value.get('usedPercent')
            valid = isinstance(used, (float, int)) and not isinstance(used, bool) and math.isfinite(used) and 0 <= used <= 100
            reset, minutes = value.get('resetsAt'), value.get('windowDurationMins')
            result.append({'id': str(key) + ':' + slot, 'name': str(group.get('limitName') or key)[:100],
                           'windowMinutes': minutes if isinstance(minutes, int) and minutes > 0 else None,
                           'remainingPercent': round(100-used, 2) if valid else None,
                           'resetAt': reset if isinstance(reset, (int,float)) and math.isfinite(reset) and reset > 0 else None})
    return result


class AccountConnections:
    def __init__(self, codex, root, factory=CodexConnection):
        self.codex, self.root, self.factory = str(codex), Path(root), factory
        self.home = self.root / 'accounts' / 'codex-chatgpt'
        self.path = self.root / 'conversation-connection.json'
        try: self.mode = json.loads(self.path.read_text()).get('mode', 'configured')
        except (OSError, ValueError, AttributeError): self.mode = 'configured'
        if self.mode not in ('configured', 'account'): self.mode = 'configured'
        self.lock = threading.RLock()
        self.connection = None
        self.login_id = None
        self.generation = 0
        self.busy = False
        self.read_after = False
        self.closed = False
        self.data = {'status': 'notConnected', 'windows': [], 'checkedAt': None}

    def connection_factory(self, command, event, disconnected):
        return self.factory(command, event, disconnected, environment=account_environment(self.home), cwd=str(self.home))

    def _connection(self):
        with self.lock:
            if self.closed: raise RuntimeError('Account service closed.')
            if self.connection is None or self.connection.closed:
                self.connection = self.connection_factory([self.codex, '-c', 'model_provider="openai"',
                    '-c', 'cli_auth_credentials_store="file"', 'app-server', '--stdio'], self._event, lambda: None)
            return self.connection

    def _event(self, event):
        if event.get('method') != 'account/login/completed': return
        p = event.get('params', {})
        with self.lock:
            if not self.login_id or p.get('loginId') != self.login_id: return
            self.login_id = None
            self.data.pop('authUrl', None)
            if not p.get('success'):
                self.data.update(status='error', notice='Sign-in did not complete. Try again when ready.')
                return
            self.data['status'] = 'checking'
            self.read_after = self.busy
        # Never issue a blocking RPC on CodexConnection's reader thread.
        self._schedule(self._read)

    def snapshot(self):
        with self.lock:
            return {**copy.deepcopy(self.data), 'mode': self.mode, 'home': str(self.home), 'busy': self.busy}

    def _schedule(self, task):
        with self.lock:
            if self.busy or self.closed: return self.snapshot()
            self.busy = True
            generation = self.generation
        def run():
            try:
                value = task()
                with self.lock:
                    if generation == self.generation and value: self.data.update(value)
            except Exception:
                with self.lock:
                    if generation == self.generation:
                        self.data.update(status='error', notice='The Codex account connection is unavailable. Check sign-in or retry.', windows=[])
                        self.data.pop('authUrl', None)
            finally:
                with self.lock:
                    self.busy = False
                    again = self.read_after
                    self.read_after = False
                if again: self._schedule(self._read)
        threading.Thread(target=run, daemon=True, name='motchi-account').start()
        return self.snapshot()

    def _read(self):
        result = self._connection().call('account/read', {'refreshToken': False}, timeout=5)
        account = result.get('account') or {}
        if account.get('type') != 'chatgpt':
            return {'status': 'notConnected', 'plan': None, 'label': None, 'windows': [], 'checkedAt': time.time(), 'notice': None}
        value = {'status': 'connected', 'plan': account.get('planType') or 'unknown',
                 'label': account.get('email'), 'checkedAt': time.time(), 'notice': None, 'windows': []}
        try:
            value['windows'] = quota_windows(self._connection().call('account/rateLimits/read', {}, timeout=5))
            if not value['windows']: value['notice'] = 'This account did not report a remaining allowance.'
        except Exception:
            value['notice'] = 'Signed in. Remaining allowance is currently unavailable.'
        return value

    def refresh(self):
        if not self.home.is_dir(): return self.snapshot()
        if self.login_id: return self.snapshot()
        return self._schedule(self._read)

    def start_login(self):
        with self.lock:
            if self.busy or self.login_id: return self.snapshot()
            if self.data['status'] == 'connected': raise ValueError('This account is already connected.')
            self.home.mkdir(parents=True, mode=0o700, exist_ok=True)
            os.chmod(self.home, 0o700)
            # Owned, isolated configuration; no existing auth/config files copied.
            config = self.home / 'config.toml'
            if not config.exists():
                with config.open('x') as f:
                    os.chmod(config, 0o600)
                    f.write('model_provider = "openai"\ncli_auth_credentials_store = "file"\n')
            self.data.update(status='starting', notice=None)
        def start():
            result = self._connection().call('account/login/start', {'type': 'chatgpt'}, timeout=10)
            url = result.get('authUrl', '')
            parsed = urlsplit(url)
            if parsed.scheme != 'https' or parsed.hostname != 'auth.openai.com' or parsed.username or parsed.password or parsed.port not in (None,443):
                raise ValueError('Unexpected sign-in destination.')
            identity = result.get('loginId')
            if not isinstance(identity,str) or not identity: raise ValueError('Missing sign-in identity.')
            with self.lock: self.login_id = identity
            return {'status': 'awaitingSignIn', 'authUrl': url, 'notice': 'Complete sign-in in your browser.'}
        return self._schedule(start)

    def cancel(self):
        with self.lock:
            if self.busy: raise ValueError('Sign-in is starting. Wait a moment before cancelling.')
            login = self.login_id
        if not login: return self.snapshot()
        def cancel():
            self._connection().call('account/login/cancel', {'loginId': login}, timeout=5)
            with self.lock:
                self.login_id = None
                self.data.pop('authUrl', None)
            return {'status': 'notConnected', 'notice': None}
        return self._schedule(cancel)

    def logout(self):
        with self.lock:
            if self.busy or self.login_id:
                raise ValueError('Wait for the current account operation to finish.')
            if self.data['status'] != 'connected':
                return self.snapshot()
            self._connection().call('account/logout', {}, timeout=5)
            self.data = {'status': 'notConnected', 'windows': [], 'checkedAt': time.time()}
            return self.snapshot()

    def select(self, mode):
        if mode not in ('configured','account'): raise ValueError('Unknown conversation connection.')
        with self.lock:
            if mode == 'account' and self.data['status'] != 'connected': raise ValueError('Sign in and check the account before selecting it.')
            self.root.mkdir(parents=True, mode=0o700, exist_ok=True)
            temp = self.path.with_suffix('.tmp')
            with temp.open('w') as f:
                os.chmod(temp,0o600);json.dump({'mode':mode}, f)
            temp.replace(self.path);self.mode=mode
        return self.snapshot()

    def close(self):
        with self.lock:
            self.closed=True;self.generation+=1
            connection=self.connection
        if connection: connection.close()
