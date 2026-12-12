"""Cooperative paper planes. Tools never inject, interrupt or grant permissions.

An agent opts into a project/run mailbox and polls between its own work steps.
Account entitlement belongs to the host; the local transport consumes no API.
"""
import json
import time
from agent_store import state
from paper_plane_format import FORMAT, babeltele

LEASE_SECONDS = 300
RENEW_BEFORE_SECONDS = 90
COPILOT_REPLY_PREFIX = 'copilot-included:'
CHAT_RETURN_PREFIX = 'chat-return:'


class MailboxUnavailable(ValueError):
    pass


class Mailbox:
    def __init__(self, store):
        self.store = store
        with store.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS agent_mailboxes(id TEXT PRIMARY KEY, project TEXT,
                agent TEXT, conversation TEXT, run TEXT, expires REAL);
            CREATE TABLE IF NOT EXISTS paper_planes(id TEXT PRIMARY KEY, operation TEXT,
                project TEXT, sender TEXT, recipient TEXT, body TEXT, reply_to TEXT,
                depth INTEGER, digest TEXT, status TEXT, created REAL,
                UNIQUE(sender,operation));
            ''')

    @staticmethod
    def identity(args):
        key = state.identity(args)
        return 'mailbox:' + state.digest(key)[:32], key

    def open(self, args, *, force_renew=True):
        identity, key = self.identity(args)
        with self.store.connect() as c:
            self.store._project(c, key[0])
            now = time.time()
            c.execute('''INSERT INTO agent_mailboxes VALUES(?,?,?,?,?,?)
                         ON CONFLICT(id) DO UPDATE SET expires=excluded.expires
                         WHERE ? OR agent_mailboxes.expires<=?''',
                      (identity, *key, now + LEASE_SECONDS, force_renew, now + RENEW_BEFORE_SECONDS))
        return {'id': identity, 'lease_seconds': LEASE_SECONDS,
                'delivery': 'cooperative polling; never interrupts the recipient'}

    def list(self, project):
        with self.store.connect() as c:
            self.store._project(c, project)
            return [dict(r) for r in c.execute('SELECT * FROM agent_mailboxes WHERE project=? AND expires>? ORDER BY agent,conversation', (project, time.time()))]

    def renew(self, args):
        identity, key = self.identity(args)
        now = time.time()
        with self.store.connect() as c:
            c.execute('UPDATE agent_mailboxes SET expires=? WHERE id=? AND expires>? AND expires<=?',
                      (now + LEASE_SECONDS, identity, now, now + RENEW_BEFORE_SECONDS))
            return c.execute('SELECT 1 FROM agent_mailboxes WHERE id=? AND project=? AND expires>?',
                             (identity, key[0], now)).fetchone() is not None

    def send(self, args):
        sender, key = self.identity(args)
        operation = state.text(args.get('operation_id'), 'operation_id', 200)
        body = state.text(args.get('text'), 'text', 8000)
        reply_to = args.get('reply_to') or None
        if reply_to: state.text(reply_to, 'reply_to', 200)
        with self.store.connect() as c:
            if key[1]=='motchi' and key[2].startswith('workflow:'):
                workflow=c.execute('SELECT data FROM hub_workflows WHERE id=?',(key[2][9:],)).fetchone()
                workflow=json.loads(workflow[0]) if workflow else {}
                if workflow.get('status') not in ('pending','waiting','awaiting_report') or operation!='workflow:'+workflow.get('token',''):
                    raise ValueError('The workflow is cancelled or this stage is no longer active.')
            self.store._project(c, key[0])
            previous = c.execute('SELECT * FROM paper_planes WHERE id=?', (reply_to,)).fetchone() if reply_to else None
            if reply_to and (not previous or previous['recipient'] != sender or previous['project'] != key[0]):
                raise ValueError('Only the exact recipient can reply to this paper plane.')
            target = state.text(args.get('to') or (previous['sender'] if previous else None), 'to', 200)
            if previous and target != previous['sender']:
                raise ValueError('A reply must return to its original sender.')
            hashed = state.digest([key, target, body, reply_to])
            old = c.execute('SELECT * FROM paper_planes WHERE sender=? AND operation=?', (sender, operation)).fetchone()
            if old:
                if old['digest'] != hashed: raise ValueError('Operation identity conflict.')
                return dict(old)
            for identity in (sender, target):
                row = c.execute('SELECT * FROM agent_mailboxes WHERE id=? AND project=?', (identity, key[0])).fetchone()
                # A linked reply to a saved Motchi turn can arrive while its window is closed.
                durable_return = (row and previous is not None and identity == target and row['agent'] == 'motchi'
                                  and row['conversation'] == CHAT_RETURN_PREFIX + previous['operation'] and row['run'] == 'user')
                # A durably enrolled native-wake session may receive user-authorized Motchi sends
                # without renewing or modifying the other agent's cooperative lease timestamp.
                durable_wake = False
                if (row and row['expires'] <= time.time() and not durable_return and identity == target
                        and key[1] == 'motchi'
                        and (key[2] == 'workbench-user' or key[2].startswith(CHAT_RETURN_PREFIX) or key[2].startswith('workflow:'))):
                    has_sessions = c.execute("SELECT 1 FROM sqlite_master WHERE name='paper_plane_wake_sessions'").fetchone()
                    if has_sessions:
                        srow = c.execute(
                            '''SELECT 1 FROM paper_plane_wake_sessions
                               WHERE mailbox_id=? AND project=? AND agent=? AND conversation=? AND run=? AND revoked_at IS NULL''',
                            (row['id'], row['project'], row['agent'], row['conversation'], row['run']),
                        ).fetchone()
                        if srow:
                            from agent_wake import capability_for
                            durable_wake = bool(capability_for(row['agent'])['wakeSupported'])
                if not row or (row['expires'] <= time.time() and not durable_return and not durable_wake):
                    raise MailboxUnavailable('Mailbox is offline. Reconnect the exact agent/run before sending.')
            if target == sender: raise ValueError('Choose another mailbox.')
            depth = previous['depth'] + 1 if previous else 0
            if depth >= 10: raise ValueError('Ten message passes reached. Ask the user before starting another exchange.')
            if c.execute("SELECT count(*) FROM paper_planes WHERE sender=? AND status='queued'", (sender,)).fetchone()[0] >= 60:
                raise MailboxUnavailable('Mailbox queue is full. Wait for existing receipts.')
            identity = 'plane:' + state.digest([sender, operation])[:32]
            c.execute('INSERT INTO paper_planes VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                      (identity, operation, key[0], sender, target, body, reply_to, depth, hashed, 'queued', time.time()))
            if previous: c.execute("UPDATE paper_planes SET status='replied' WHERE id=?", (reply_to,))
            return dict(c.execute('SELECT * FROM paper_planes WHERE id=?', (identity,)).fetchone())

    def read(self, args):
        target, key = self.identity(args)
        with self.store.connect() as c:
            self.store._project(c, key[0])
            c.execute('UPDATE agent_mailboxes SET expires=? WHERE id=?', (time.time()+LEASE_SECONDS, target))
            rows = c.execute('''SELECT p.*,m.agent AS from_agent,m.conversation AS from_conversation
                FROM paper_planes p JOIN agent_mailboxes m ON m.id=p.sender
                WHERE p.recipient=? AND p.project=?
                ORDER BY (p.status='queued') DESC,
                    CASE WHEN p.status='queued' THEN p.created END ASC, p.created DESC, p.id
                LIMIT 60''', (target, key[0]))
            messages = []
            for row in rows:
                message = dict(row)
                original = message['body']
                text, encoded = babeltele(original)
                message['text'] = text
                if encoded:
                    message['format'] = FORMAT
                    if not args.get('include_original'):
                        del message['body']
                messages.append(message)
            return messages

    def acknowledge(self, args):
        target, key = self.identity(args)
        identity = state.text(args.get('message_id'), 'message_id', 200)
        with self.store.connect() as c:
            row = c.execute('SELECT * FROM paper_planes WHERE id=? AND recipient=? AND project=?', (identity, target, key[0])).fetchone()
            if not row: raise ValueError('Paper plane belongs to another agent/conversation/run.')
            if row['status'] == 'queued': c.execute("UPDATE paper_planes SET status='received' WHERE id=?", (identity,))
            return dict(c.execute('SELECT * FROM paper_planes WHERE id=?', (identity,)).fetchone())
