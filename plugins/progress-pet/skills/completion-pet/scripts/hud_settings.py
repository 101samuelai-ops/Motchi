"""User-local settings transport for the native HUD. No network listener.

Only the existing settings and project-preference controls are exposed. No
question delivery, task execution, permissions, credentials or audio payloads.
"""
import json
import os
import socket
import socketserver
import threading


class SettingsServer:
    def __init__(self, bridge, desktop, emit):
        self.bridge, self.desktop, self.emit = bridge, desktop, emit
        self.path = desktop.portal.root.parent / 'hud-settings.sock'
        self.server = None

    def request(self, body):
        if not isinstance(body, dict): raise ValueError('Invalid settings request.')
        action = body.get('action')
        if action in ('ready', 'follow', 'editing', 'select'):
            return {'type': 'noop'}
        if action in ('snapshot', 'refresh'):
            return {'type': 'snapshot', **self.bridge.snapshot()}
        if action == 'desktopVoice':
            if set(body) - {'action', 'enabled', 'dismissConversation'}:
                raise ValueError('Only microphone and end-conversation controls are available here.')
            self.desktop.control(body)
            self.desktop.tick()
            return {'type': 'desktopVoice', 'state': self.desktop.portal.mac_voice.snapshot(), 'events': []}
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
                    result = owner.request(json.loads(raw))
                except Exception as error:
                    result = {'error': str(error)[:300] if isinstance(error, ValueError) else 'Settings service unavailable.'}
                self.wfile.write(json.dumps(result, ensure_ascii=False).encode() + b'\n')
        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True
        self.server = Server(str(self.path), Handler)
        os.chmod(self.path, 0o600)
        self.inode = self.path.stat().st_ino
        threading.Thread(target=self.server.serve_forever, daemon=True, name='motchi-settings').start()
        return self

    def close(self):
        if self.server:
            self.server.shutdown(); self.server.server_close()
            if self.path.exists() and self.path.stat().st_ino == self.inode: self.path.unlink()
