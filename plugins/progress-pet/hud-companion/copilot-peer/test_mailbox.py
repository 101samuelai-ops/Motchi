import tempfile
import unittest
from pathlib import Path

from local_mailbox import call, AgentStore, Mailbox
from hub_routing import Routing


class CopilotMailboxTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        project_path = root / 'project'
        project_path.mkdir()
        self.store = AgentStore(root / 'state')
        self.store.allow_root(project_path)
        self.project = self.store.register({'project_path': str(project_path)})['id']
        self.args = {'project': self.project, 'account': 'tester'}
        self.recipient = self.call('open')['id']
        self.mail = Mailbox(self.store)
        self.sender = dict(project_id=self.project, agent_id='codex', conversation_id='sender', run_id='run')
        self.mail.open(self.sender)

    def call(self, action, **extra):
        return call(self.store, {**self.args, 'action': action, **extra})

    def send(self, sender):
        return self.mail.send({**sender, 'operation_id': 'unit-test', 'to': self.recipient, 'text': 'Request'})['id']

    def test_exact_reply_and_no_replay(self):
        msg = self.send(self.sender)
        self.assertEqual(self.call('list')[0]['id'], msg)
        self.assertEqual(self.call('claim', message=msg)['text'], 'Request')
        with self.assertRaisesRegex(ValueError, 'already'):
            self.call('claim', message=msg)
        reply = self.call('reply', message=msg, text='Result')
        [received] = self.mail.read(self.sender)
        self.assertEqual((received['id'], received['reply_to']), (reply['receipt'], msg))
        with self.assertRaisesRegex(ValueError, 'No active'):
            self.call('reply', message=msg, text='Retry')

    def test_wrong_account_and_quota_stop(self):
        msg = self.send(self.sender)
        with self.assertRaisesRegex(ValueError, 'does not belong'):
            self.call('claim', message=msg, account='other')
        self.call('claim', message=msg)
        self.call('quota-stop', message=msg, evidence={'code': 'quota_exceeded', 'completionEventId': 'terminal-event'})
        with self.assertRaisesRegex(ValueError, 'already'):
            self.call('claim', message=msg)
        self.assertFalse(self.mail.read(self.sender))
        [notice] = self.store.messages('companion_messages', self.project)
        self.assertIn('Copilot ran out of included allowance', notice['body'])

    def test_reply_mailbox_is_not_a_workflow_destination(self):
        self.assertNotIn(self.recipient, {route['id'] for route in Routing(self.store).destinations(self.project)})

    def test_completed_reply_survives_sender_disconnect_and_delivery_is_idempotent(self):
        msg = self.send(self.sender)
        self.call('claim', message=msg)
        with self.store.connect() as db:
            db.execute("UPDATE agent_mailboxes SET expires=0 WHERE agent='codex'")
        with self.assertRaisesRegex(ValueError, 'offline'):
            self.call('reply', message=msg, text='Saved reply')
        self.assertEqual(self.call('list')[0]['attempt'], 'reply-ready')
        self.mail.open(self.sender)
        result = self.call('deliver', message=msg)
        self.assertEqual(self.call('deliver', message=msg), result)
        self.assertEqual([r['text'] for r in self.mail.read(self.sender)], ['Saved reply'])


if __name__ == '__main__':
    unittest.main()
