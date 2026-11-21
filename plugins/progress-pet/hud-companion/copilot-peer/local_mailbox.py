"""Local bridge for the user's selected Copilot mailbox."""
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_mailbox import COPILOT_REPLY_PREFIX, Mailbox
from agent_store import AgentStore, default_root, state


def call(store, args):
    mailbox = Mailbox(store)
    project = store.project(args['project'])
    account = state.digest(args['account'].lower())[:16]
    scope = dict(project_id=project['id'], agent_id='copilot',
                 conversation_id=COPILOT_REPLY_PREFIX + account, run_id='included')
    action = args['action']
    if action == 'open':
        return mailbox.open(scope)
    recipient = mailbox.identity(scope)[0]
    with store.connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS copilot_plane_attempts (
            message TEXT PRIMARY KEY, status TEXT NOT NULL, evidence TEXT)''')
        if action == 'list':
            return [dict(row) for row in db.execute('''SELECT p.id, m.agent AS from_agent, p.status,
                a.status AS attempt FROM paper_planes p JOIN agent_mailboxes m ON m.id=p.sender
                LEFT JOIN copilot_plane_attempts a ON a.message=p.id
                WHERE p.recipient=? AND p.project=? ORDER BY p.created DESC LIMIT 60''',
                (recipient, project['id']))]
        message_id = args['message']
        plane = db.execute('''SELECT p.*, m.conversation FROM paper_planes p
            JOIN agent_mailboxes m ON m.id=p.sender
            WHERE p.id=? AND p.recipient=? AND p.project=?''',
                           (message_id, recipient, project['id'])).fetchone()
        if not plane:
            raise ValueError('The paper plane does not belong to this account and project mailbox.')
        if plane['conversation'].startswith('workflow:'):
            raise ValueError('This connection handles message replies without file tools. Use a workspace-capable host for workflow stages.')
        attempt = db.execute('SELECT status, evidence FROM copilot_plane_attempts WHERE message=?', (message_id,)).fetchone()
        if action == 'claim':
            if attempt or plane['status'] != 'queued':
                raise ValueError('This paper plane already has an attempt or receipt. Inspect it before sending a new request.')
            active_sender = db.execute('SELECT 1 FROM agent_mailboxes WHERE id=? AND expires>?',
                                       (plane['sender'], time.time())).fetchone()
            if not active_sender:
                raise ValueError('The sender is offline. Reconnect before asking Copilot to draft a reply.')
            db.execute('INSERT INTO copilot_plane_attempts VALUES(?,?,NULL)', (message_id, 'claimed'))
            db.execute("UPDATE paper_planes SET status='received' WHERE id=?", (message_id,))
            return {'text': plane['body']}
        if action in ('reply', 'quota-stop'):
            if not attempt or attempt['status'] != 'claimed':
                raise ValueError('No active attempt owns this paper plane.')
            if action == 'quota-stop':
                evidence = args['evidence']
                if evidence.get('code') not in ('quota_exceeded', 'session_quota_exceeded'):
                    raise ValueError('Expected a provider-confirmed quota stop.')
                state.text(evidence.get('completionEventId'), 'Copilot completion event', 200)
                db.execute('UPDATE copilot_plane_attempts SET status=?, evidence=? WHERE message=?',
                           ('quota-stopped', json.dumps(evidence), message_id))
                route = state.identity(scope)
                notice = 'Copilot ran out of included allowance while answering a Paper Plane. Its reply is waiting.'
                operation = 'copilot-quota:' + message_id
                db.execute('INSERT OR IGNORE INTO companion_messages VALUES(?,?,?,?,?,?,?,?)',
                           (operation, *route, notice, state.digest([route, notice]), time.time()))
                return {'status': 'quota-stopped'}
            reply = state.text(args['text'], 'reply', 8000)
            db.execute('UPDATE copilot_plane_attempts SET status=?, evidence=? WHERE message=?',
                       ('reply-ready', reply, message_id))
        elif action == 'deliver':
            if not attempt or attempt['status'] not in ('reply-ready', 'replied'):
                raise ValueError('There is no completed reply to deliver for this paper plane.')
            if attempt['status'] == 'replied':
                return {'status': 'replied', 'receipt': attempt['evidence']}
            reply = attempt['evidence']
        else:
            raise ValueError('Unknown Copilot mailbox action.')

    mailbox.open(scope)
    receipt = mailbox.send({**scope, 'operation_id': 'copilot-reply:' + message_id,
                            'reply_to': message_id, 'text': reply})
    with store.connect() as db:
        db.execute('UPDATE copilot_plane_attempts SET status=?, evidence=? WHERE message=?',
                   ('replied', receipt['id'], message_id))
    return {'status': 'replied', 'receipt': receipt['id']}


if __name__ == '__main__':
    try:
        args = json.load(sys.stdin)
        print(json.dumps(call(AgentStore(default_root()), args)))
    except (KeyError, ValueError) as error:
        sys.exit(str(error))
