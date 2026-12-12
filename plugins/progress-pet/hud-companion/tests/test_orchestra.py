import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_mcp import Connection
from agent_mailbox import MailboxUnavailable
from agent_store import AgentStore
from hub_workflow import Workflows
from workbench import Workbench


class OrchestraTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.store = AgentStore(root / 'state')
        self.workbench = Workbench(self.store)
        self.folder = root / 'project'
        self.folder.mkdir()
        self.project = self.workbench.call('register', {'path': str(self.folder)})['id']
        self.context = {'project_id': self.project, 'conversation_id': 'planning-chat', 'run_id': 'run-1'}

    def save_team(self, identity, name, keywords, default=False):
        return self.workbench.call('save_orchestra_team', {
            'id': identity, 'project': self.project, 'name': name, 'purpose': f'{name} review work',
            'keywords': keywords, 'default': default,
            'roles': {'planning': 'claude-desktop', 'coding': 'codex', 'review': 'opencode', 'testing': 'copilot'},
        })

    def test_project_default_keyword_and_explicit_team_selection(self):
        self.save_team('design', 'Design Team', ['layout'], default=True)
        self.save_team('trading', 'Research Team', ['market data'])
        select = self.workbench.orchestra.select
        self.assertEqual(select(self.project, 'Analyze market data')[0]['id'], 'trading')
        self.assertEqual(select(self.project, 'Fix the backlog')[0]['id'], 'design')
        team, task = select(self.project, '@team Design Team: Analyze market data')
        self.assertEqual((team['id'], task), ('design', 'Analyze market data'))
        self.assertIsNone(select(self.project, 'Analyze market data', explicit=True)[0])
        self.save_team('another', 'Quality Team', ['market data'])
        with self.assertRaisesRegex(ValueError, 'Several Orchestra teams'):
            select(self.project, 'Analyze market data')

    def test_chat_task_waits_for_planner_then_delivers_once(self):
        self.save_team('design', 'Design Team', ['layout'])
        request = {'id': 'task', 'project': self.project, 'text': 'Design a layout', 'draftOnly': True}
        result = self.workbench.call('coordinate_task', request)['workflow']
        self.assertEqual((result['phase'], result['status']), ('planning', 'waiting'))
        planner = Connection(self.store, 'claude-desktop', [self.folder])
        planner.call('open_mailbox', self.context)
        result = self.workbench.call('coordinate_task', request)['workflow']
        self.assertEqual((result['phase'], result['status']), ('planning', 'awaiting_report'))
        self.workbench.call('coordinate_task', request)
        inbox = planner.call('read_paper_planes', self.context)
        self.assertEqual(len(inbox), 1)
        self.assertIn('Design Team review work', inbox[0]['text'])
        context = {**self.context, 'workflow_id': 'task', 'stage_token': result['token']}
        checkpoint = planner.call('workflow_checkpoint', {**context, 'paths': []})
        result = planner.call('report_workflow_stage', {**context, 'checkpoint': checkpoint['revision'],
            'outcome': 'ready', 'summary': 'Set acceptance criteria and use the current layout.',
            'evidence': ['Observed the current layout.']})
        self.assertEqual((result['phase'], result['status'], result['target']['agent']),
                         ('development', 'waiting', 'codex'))

    def test_heartbeat_is_connection_owned_and_does_not_revive_expired_mail(self):
        owner = Connection(self.store, 'claude-desktop', [self.folder])
        other = Connection(self.store, 'claude-desktop', [self.folder])
        with patch('agent_mailbox.time.time', return_value=100):
            identity = owner.call('open_mailbox', self.context)['id']
        def expiry():
            with self.store.connect() as db:
                return db.execute('SELECT expires FROM agent_mailboxes WHERE id=?', (identity,)).fetchone()[0]
        with patch('agent_mailbox.time.time', return_value=325):
            other.renew_mailboxes()
            self.assertEqual(expiry(), 400)
            owner.renew_mailboxes()
            self.assertEqual(expiry(), 625)
        with patch('agent_mailbox.time.time', return_value=626):
            owner.renew_mailboxes()
            self.assertEqual(expiry(), 625)

    def test_review_uses_the_same_pinned_files_and_rejects_other_chats(self):
        self.save_team('design', 'Design Team', ['layout'])
        clients = {name: Connection(self.store, name, [self.folder])
                   for name in ('claude-desktop', 'codex', 'opencode', 'copilot')}
        for client in clients.values():
            client.call('open_mailbox', self.context)
        fixture = self.folder / 'layout.txt'
        fixture.write_text('Original layout.')
        row = self.workbench.call('coordinate_task', {
            'id': 'review', 'project': self.project, 'text': 'Design a layout',
        })['workflow']
        for agent in ('claude-desktop', 'codex'):
            client = clients[agent]
            inbox = client.call('read_paper_planes', self.context)
            client.call('acknowledge_paper_plane', {**self.context, 'message_id': inbox[0]['id']})
            context = {**self.context, 'workflow_id': row['id'], 'stage_token': row['token']}
            checkpoint = client.call('workflow_checkpoint', {**context, 'paths': ['layout.txt']})
            row = client.call('report_workflow_stage', {**context, 'checkpoint': checkpoint['revision'],
                'outcome': 'ready', 'summary': 'Prepared the layout.', 'evidence': ['layout.txt:1']})
        self.assertEqual(row['phase'], 'review')
        context = {**self.context, 'workflow_id': row['id'], 'stage_token': row['token']}
        reviewer = clients['opencode']
        listed = reviewer.call('read_review_snapshot', context)
        self.assertEqual(listed['revision'], row['revision'])
        self.assertEqual(listed['files'], [{'path': 'layout.txt', 'bytes': len('Original layout.')}])
        with self.assertRaisesRegex(ValueError, 'outside'):
            reviewer.call('read_review_snapshot', {**context, 'path': '../secret.txt'})
        with self.assertRaisesRegex(ValueError, 'conversation/run'):
            reviewer.call('read_review_snapshot', {**context, 'conversation_id': 'other-chat'})
        with self.assertRaisesRegex(ValueError, 'another project, agent or generation'):
            clients['copilot'].call('read_review_snapshot', context)
        fixture.write_text('A later edit.')
        pinned = reviewer.call('read_review_snapshot', {**context, 'path': 'layout.txt'})
        self.assertEqual(pinned['text'], 'Original layout.')
        with self.assertRaisesRegex(ValueError, 'Files changed'):
            reviewer.call('workflow_checkpoint', {**context, 'paths': ['layout.txt']})

    def test_expiry_during_send_and_recovery_after_commit_preserve_one_plane(self):
        self.save_team('design', 'Design Team', ['layout'])
        planner = Connection(self.store, 'claude-desktop', [self.folder])
        planner.call('open_mailbox', self.context)
        request = {'id': 'retry', 'project': self.project, 'text': 'Design a layout'}
        with patch('agent_mailbox.Mailbox.send', side_effect=MailboxUnavailable('Mailbox is offline.')):
            row = self.workbench.call('coordinate_task', request)['workflow']
        self.assertEqual(row['status'], 'waiting')
        flow = Workflows(self.store)
        with patch.object(flow, 'save', side_effect=RuntimeError('Restart after commit')):
            with self.assertRaisesRegex(RuntimeError, 'Restart after commit'):
                flow.tick(row['id'])
        with self.store.connect() as db:
            db.execute("UPDATE agent_mailboxes SET expires=0 WHERE agent='claude-desktop'")
        restored = Workflows(self.store).tick(row['id'])
        self.assertEqual(restored['status'], 'awaiting_report')
        inbox = planner.call('read_paper_planes', self.context)
        self.assertEqual([plane['id'] for plane in inbox], [restored['receipt']['id']])
        planner.call('acknowledge_paper_plane', {**self.context, 'message_id': inbox[0]['id']})
        self.assertEqual(flow.tick(row['id'])['receipt']['status'], 'received')
