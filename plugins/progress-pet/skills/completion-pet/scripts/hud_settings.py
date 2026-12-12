"""User-local settings transport for the native HUD. No network listener.

Only the existing settings and project-preference controls are exposed. No
question delivery, task execution, permissions or audio payloads. Account actions
use official Codex OAuth in an isolated home; credentials never cross this socket.
"""
import json
import os
import socket
import socketserver
import threading
from account_connections import AccountConnections


class SettingsServer:
    def __init__(self, bridge, desktop, emit):
        self.bridge, self.desktop, self.emit = bridge, desktop, emit
        self.path = desktop.portal.root.parent / 'hud-settings.sock'
        self.server = None
        self.accounts = AccountConnections(getattr(bridge, "codex", "/opt/homebrew/bin/codex"), desktop.portal.root.parent)
        bridge.account_connections = self.accounts

    def request(self, body):
        if not isinstance(body, dict): raise ValueError('Invalid settings request.')
        action = body.get('action')
        if action in ('ready', 'follow', 'editing', 'select'):
            return {'type': 'noop'}
        if action in ('snapshot', 'refresh'):
            return {'type': 'snapshot', **self.bridge.snapshot()}
        if action == 'accountConnection':
            operation = body.get('operation', 'status')
            if operation == 'status': return self.accounts.snapshot()
            if operation == 'refresh': return self.accounts.refresh()
            if operation == 'login': return self.accounts.start_login()
            if operation == 'cancel': return self.accounts.cancel()
            if operation in ('select', 'logout'):
                # Never interrupt speech/answer generation or an existing agent owner.
                with self.bridge.discussion_init_lock:
                    session = getattr(self.bridge, 'discussion_sessions', None)
                    if session and not session.serial.acquire(blocking=False):
                        raise ValueError('Wait for Motchi to finish its current answer before changing connection.')
                    try:
                        result = self.accounts.logout() if operation == 'logout' else self.accounts.select(body.get('mode'))
                        if session: session.close()
                        self.bridge.discussion_sessions = None
                    finally:
                        if session: session.serial.release()
                return result
            raise ValueError('Unknown account action.')
        if action == 'desktopVoice':
            if set(body) - {'action', 'enabled', 'dismissConversation', 'requestId'}:
                raise ValueError('Only microphone and end-conversation controls are available here.')
            return self.desktop.control(body)
        if action not in ('phoneStatus', 'settings', 'projectMemory', 'projectPlanning', 'attentionAction', 'preferenceSuggestion'):
            raise ValueError('This window only changes Motchi settings and project preferences.')
        result = {'type': 'answer', 'action': action, 'requestId': body.get('requestId'),
                  'selection': body.get('selection'), **self.bridge.handle_action(body)}
        self.emit(result)
        return result

    def start(self):
        if self.path.is_symlink(): raise ValueError('Invalid settings socket.')
        if self.path.exists():
            probe = socket.socket(socket.AF_UNIX)
            try:
                probe.settimeout(.2)
                probe.connect(str(self.path))
            except (ConnectionRefusedError, FileNotFoundError):
                self.path.unlink(missing_ok=True)
            else:
                raise ValueError('Another Motchi service owns settings.')
            finally: probe.close()
        owner = self
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(5)
                try:
                    raw = self.rfile.readline(32769)
                    if len(raw) > 32768 or not raw.endswith(b'\n'): raise ValueError('Settings request too large.')
                    body = json.loads(raw)
                    result = owner.request(body)
                except Exception as error:
                    result = {'error': str(error)[:300] if isinstance(error, ValueError) else 'Settings service unavailable.'}
                    if 'body' in locals() and isinstance(body, dict):
                        result.update(type='desktopVoice' if body.get('action')=='desktopVoice' else 'answer', action=body.get('action'),requestId=body.get('requestId'))
                self.wfile.write(json.dumps(result, ensure_ascii=False).encode() + b'\n')
        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True
        self.server = Server(str(self.path), Handler)
        os.chmod(self.path, 0o600)
        self.inode = self.path.stat().st_ino
        threading.Thread(target=self.server.serve_forever, daemon=True, name='motchi-settings').start()
        return self

    def close(self):
        self.accounts.close()
        if self.server:
            self.server.shutdown(); self.server.server_close()
            if self.path.exists() and self.path.stat().st_ino == self.inode: self.path.unlink()
