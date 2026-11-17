import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_mcp import Connection
from agent_store import AgentStore

class Mailboxes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = AgentStore(self.root/'state')
        self.a = Connection(self.store, 'codex', [self.root])
        self.b = Connection(self.store, 'free-agent', [self.root])
        self.project = self.a.call('register_project', {'project_path':str(self.root)})['id']
        self.ca = dict(project_id=self.project, conversation_id='a', run_id='1')
        self.cb = dict(project_id=self.project, conversation_id='b', run_id='1')
        self.ma = self.a.call('open_mailbox', self.ca)['id']
        self.mb = self.b.call('open_mailbox', self.cb)['id']
    def tearDown(self): self.temp.cleanup()
    def send(self, **extra):
        return self.a.call('send_paper_plane', {**self.ca, 'operation_id':'plane-a', 'to':self.mb, 'text':'Please check 6 × 7.', **extra})
    def test_round_trip_is_scoped_and_idempotent(self):
        first = self.send()
        self.assertEqual(first['status'], 'queued')
        self.assertEqual(self.send()['id'], first['id'])
        incoming = self.b.call('read_paper_planes', self.cb)
        self.assertEqual(len(incoming), 1)
        self.assertEqual(incoming[0]['text'], 'Please check 6 × 7.')
        self.b.call('acknowledge_paper_plane', {**self.cb, 'message_id':first['id']})
        reply = self.b.call('send_paper_plane', {**self.cb, 'operation_id':'plane-b', 'reply_to':first['id'], 'text':'42'})
        self.assertEqual(self.a.call('read_paper_planes', self.ca)[0]['id'], reply['id'])
        self.assertEqual(self.a.call('read_paper_planes', self.ca)[0]['text'], '42')
        self.assertEqual(self.send()['status'], 'replied')
    def test_cannot_rewrite_operation_or_impersonate_recipient(self):
        first = self.send()
        with self.assertRaises(ValueError): self.send(text='Changed behind the user')
        with self.assertRaises(ValueError): self.a.call('acknowledge_paper_plane', {**self.ca,'message_id':first['id']})
        with self.assertRaises(ValueError): self.a.call('send_paper_plane', {**self.ca,'operation_id':'fake','reply_to':first['id'],'text':'Fake reply'})
    def test_stale_destination_refuses_new_send_and_does_not_redirect(self):
        with patch('agent_mailbox.time.time', return_value=10**12):
            with self.assertRaises(ValueError): self.send()
    def test_other_run_cannot_read_or_answer(self):
        first = self.send()
        self.assertEqual(self.b.call('read_paper_planes',{**self.cb,'run_id':'other'}), [])
        with self.assertRaises(ValueError): self.b.call('acknowledge_paper_plane',{**self.cb,'run_id':'other','message_id':first['id']})
    def test_project_boundary_is_enforced(self):
        elsewhere = self.root/'elsewhere';elsewhere.mkdir()
        outsider = Connection(self.store, 'outsider', [elsewhere])
        with self.assertRaises(ValueError): outsider.call('read_paper_planes', self.cb)

if __name__=='__main__': unittest.main()
