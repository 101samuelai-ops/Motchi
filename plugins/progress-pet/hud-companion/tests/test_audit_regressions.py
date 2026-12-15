import json
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from agent_store import AgentStore
import friends_mailbox
import github_skills
from phone_status import PhoneStatus
import project_discussion
from workbench import Workbench


class AuditRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = AgentStore(self.root / 'state')
        self.w = Workbench(self.store)

    def tearDown(self):
        self.temp.cleanup()

    def _register_project(self, name='demo-proj'):
        proj_dir = self.root / name
        proj_dir.mkdir(parents=True, exist_ok=True)
        self.store.allow_root(str(proj_dir))
        proj = self.store.register({'project_path': str(proj_dir), 'project_name': name})
        return proj, proj_dir

    def test_1_delete_project_cascades_and_snapshot_stays_valid(self):
        proj, _ = self._register_project('cascade-proj')
        pid = proj['id']
        now = time.time()
        sender_id = {'project_id': pid, 'agent_id': 'codex', 'conversation_id': 'c-sender', 'run_id': 'r-0'}
        sender = self.w.mail.open(sender_id)['id']
        mb = self.w.mail.open({'project_id': pid, 'agent_id': 'hermes', 'conversation_id': 'conv-1', 'run_id': 'run-1'})['id']
        plane = self.w.mail.send({**sender_id, 'to': mb, 'operation_id': 'op-cascade-1', 'text': 'hello'})
        plane_id = plane['id']
        with self.store.connect() as db:
            db.execute(
                '''INSERT INTO paper_plane_wakes
                   (plane_id,project,agent,conversation,run,recipient,sender,operation,target_session,adapter,status,attempts,created,updated)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (plane_id, pid, 'hermes', 'conv-1', 'run-1', mb, sender, 'op-cascade-1', 'conv-1',
                 'hermes_gateway_resume', 'queued', 0, now, now),
            )
            db.execute(
                '''INSERT OR REPLACE INTO paper_plane_wake_sessions
                   (mailbox_id,project,agent,conversation,run,provenance,enrolled_by,enrolled_at,revoked_at)
                   VALUES (?,?,?,?,?,?,?,?,NULL)''',
                (mb, pid, 'hermes', 'conv-1', 'run-1', 'user_click', 'user', now),
            )
        self.w.orchestra.save_from_group(pid, 'team-1', 'Alpha', ['codex', 'claude'])
        self.store.setting('project_groups', {pid: [{'id': 'g1', 'name': 'G1', 'agents': ['codex']}]})

        self.w.call('project_groups', {'op': 'delete_project', 'projectId': pid})

        with self.store.connect() as db:
            for tbl, col in (
                ('projects', 'id'),
                ('orchestra_teams', 'project'),
                ('paper_plane_wake_sessions', 'project'),
                ('paper_plane_wakes', 'project'),
                ('paper_planes', 'project'),
                ('agent_mailboxes', 'project'),
            ):
                count = db.execute(f'SELECT COUNT(*) FROM {tbl} WHERE {col}=?', (pid,)).fetchone()[0]
                self.assertEqual(count, 0, f'{tbl} still had rows for deleted project')
            for tbl in ('hub_workflows', 'hub_tasks'):
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone():
                    count = db.execute(f'SELECT COUNT(*) FROM {tbl} WHERE project=?', (pid,)).fetchone()[0]
                    self.assertEqual(count, 0)
        self.assertNotIn(pid, self.store.setting('project_groups') or {})
        snap = self.w.call('snapshot', {})
        self.assertEqual([p['id'] for p in snap['projects']], [])

    def test_2_friends_mailbox_sync_incoming_and_share_folder_validation(self):
        self.store.setting('hub_github_token', 'ghp_test_token')
        self.store.setting('hub_account', {
            'signedIn': True,
            'provider': 'github',
            'githubLogin': 'me-user',
            'handle': 'Me',
            'syncGistId': 'my-gist-1',
            'friends': [
                {
                    'id': 'gh:alice',
                    'name': 'Alice',
                    'githubLogin': 'alice',
                    'gistId': 'alice-gist-9',
                    'trusted': True,
                    'agents': [],
                    'messages': [],
                    'lastSynced': 0,
                }
            ],
        })

        posted = {}

        def fake_api(method, path, token, body=None):
            if method == 'GET' and path == '/gists/alice-gist-9':
                return {'files': {friends_mailbox.GIST_PROFILE_FILE: {'content': json.dumps({
                    'githubLogin': 'alice',
                    'os': 'Linux',
                    'agents': [{'id': 'codex', 'status': 'online'}],
                })}}}
            if method == 'GET' and path.startswith('/gists/my-gist-1/comments'):
                return [
                    {'id': 101, 'user': {'login': 'me-user'}, 'body': json.dumps({'kind': 'chat', 'text': 'self'})},
                    {'id': 102, 'user': {'login': 'alice'}, 'body': json.dumps({'kind': 'handoff', 'text': 'review PR'})},
                ]
            if method == 'POST' and path == '/gists/alice-gist-9/comments':
                posted['body'] = json.loads(body['body'])
                return {'id': 202}
            return {}

        with patch.object(friends_mailbox, '_gh_api', side_effect=fake_api):
            res = friends_mailbox.handle_hub_account(self.w, {'op': 'sync_friends'})
            friend = res['friends'][0]
            self.assertEqual(friend['os'], 'Linux')
            self.assertEqual(len(friend['messages']), 1)
            msg = friend['messages'][0]
            self.assertEqual(msg['direction'], 'incoming')
            self.assertEqual(msg['status'], 'accepted')
            self.assertEqual(msg['text'], 'review PR')

            with self.assertRaises(ValueError):
                friends_mailbox.handle_hub_account(self.w, {
                    'op': 'send_friend_message',
                    'friendId': 'gh:alice',
                    'kind': 'share_folder',
                    'projectId': '',
                })

            friends_mailbox.handle_hub_account(self.w, {
                'op': 'send_friend_message',
                'friendId': 'gh:alice',
                'kind': 'chat',
                'text': 'hi alice',
            })
        self.assertNotIn('direction', posted['body'])
        self.assertNotIn('status', posted['body'])
        self.assertEqual(posted['body']['text'], 'hi alice')

    def test_3_project_discussion_presentation_without_history_or_chat_key(self):
        context = {
            'voiceTurn': False,
            'projects': [
                {
                    'id': 'p1',
                    'name': 'Repo One',
                    'planning': {'summary': {'percent': 50, 'remaining': 1}, 'decisions': [], 'ideas': []},
                },
                {
                    'id': 'p2',
                    'name': 'Repo Two',
                    'history': {'messages': [
                        {'id': 'm1', 'conversation': 'thread-9', 'text': 'Verified cache invalidation on save', 'role': 'user', 'at': 100},
                    ]},
                    'planning': {'summary': {'percent': 100, 'remaining': 0}, 'decisions': [], 'ideas': []},
                },
            ],
        }
        raw = json.dumps({
            'text': 'Cache invalidation is verified cleanly.',
            'evidence': [{'projectId': 'p2', 'chat': 'thread-9', 'messageId': 'm1', 'quote': 'Verified cache invalidation'}],
        })
        out = project_discussion.presentation(raw, context, {'p1', 'p2'})
        self.assertEqual(out['text'], 'Cache invalidation is verified cleanly.')
        self.assertEqual(len(out['evidence']), 1)
        self.assertEqual(out['evidence'][0]['chat'], 'thread-9')

    def test_4_agent_wake_record_receipt_session_precedence_without_to_dict(self):
        proj, _ = self._register_project('wake-proj')
        pid = proj['id']
        now = time.time()
        sender_id = {'project_id': pid, 'agent_id': 'hermes', 'conversation_id': 'c-s', 'run_id': 'r-s'}
        sender = self.w.mail.open(sender_id)['id']
        mb = self.w.mail.open({'project_id': pid, 'agent_id': 'codex', 'conversation_id': 'sess-123', 'run_id': 'run-1'})['id']
        plane_id = self.w.mail.send({**sender_id, 'to': mb, 'operation_id': 'op-wake-1', 'text': 'check build'})['id']
        with self.store.connect() as db:
            db.execute(
                'INSERT INTO paper_plane_wake_grants (plane_id,project,provenance,authorized_by,enrolled_at) VALUES (?,?,?,?,?)',
                (plane_id, pid, 'user_click', 'user', now),
            )
            db.execute(
                '''INSERT INTO paper_plane_wakes
                   (plane_id,project,agent,conversation,run,recipient,sender,operation,target_session,adapter,status,
                    attempts,claim_owner,claim_expires,created,updated)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (plane_id, pid, 'codex', 'sess-123', 'run-1', mb, sender, 'op-wake-1', 'sess-123',
                 'host_send_message', 'claiming', 1, 'host-1', now + 60, now, now),
            )
        rec = self.w.wake.record_receipt(
            plane_id,
            {'state': 'queued', 'id': 'msg-1', 'sessionId': 'sess-123', 'to': None},
            now=now + 1,
            owner='host-1',
            adapter='host_send_message',
        )
        self.assertEqual(rec['status'], 'wake_requested')
        with self.assertRaises(ValueError):
            self.w.wake.record_receipt(
                plane_id,
                {'state': 'queued', 'id': 'msg-2', 'session_id': 'wrong-session', 'to': 'invalid'},
                now=now + 2,
                owner='host-1',
                adapter='host_send_message',
            )

    def test_5_hub_routing_clears_model_when_switching_coordinator_off_codex(self):
        sessions = [
            {'client': 'codex', 'id': 'c1', 'reachable': True},
            {'client': 'hermes', 'id': 'h1', 'reachable': True},
        ]
        self.w.routing.configure({'coordinator': 'codex', 'model': 'gpt-5-codex', 'setupComplete': True, 'sessions': sessions})
        switched = self.w.routing.configure({'coordinator': 'hermes', 'setupComplete': True, 'sessions': sessions})
        self.assertEqual(switched['coordinator'], 'hermes')
        self.assertEqual(switched['model'], '')

    def test_6_github_skills_httperror_and_unauth_download_repository(self):
        err_404 = HTTPError('https://api.github.com/repos/a/b', 404, 'Not Found', {}, None)
        with patch.object(github_skills, 'urlopen', side_effect=err_404), \
             patch.object(github_skills.subprocess, 'check_output') as curl_mock:
            with self.assertRaises(HTTPError):
                github_skills._public_github_get('https://api.github.com/repos/a/b')
        curl_mock.assert_not_called()

        rev = 'b' * 40
        buf = BytesIO()
        with ZipFile(buf, 'w') as zf:
            zf.writestr('repo-main/skills/alpha/SKILL.md', '# Alpha Skill\n')
        zip_bytes = buf.getvalue()

        class FakeResp:
            def __init__(self, data):
                self._data = data
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, n=-1):
                return self._data

        def fake_public(url):
            if url.endswith('/commits/main'):
                return {'sha': rev}
            return {'default_branch': 'main'}

        lib_root = self.root / 'skills-lib'
        with patch.object(github_skills, '_gh_command', side_effect=ValueError('no gh')), \
             patch.object(github_skills, '_public_github_get', side_effect=fake_public), \
             patch.object(github_skills, 'urlopen', return_value=FakeResp(zip_bytes)):
            out = github_skills.download_repository(lib_root, 'owner/repo')
        self.assertEqual(out['revision'], rev)
        self.assertEqual(len(out['skills']), 1)
        self.assertEqual(out['skills'][0]['name'], 'alpha')

    def test_7_phone_status_query_route_and_loopback_origin_post(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        sock.close()
        ps = PhoneStatus(self.root / 'phone', lambda: {'projects': []}, port=port)
        try:
            ps.connect('status')
            ctx = ssl._create_unverified_context()
            req_get = Request(
                f'https://127.0.0.1:{port}/phone/?q=1',
                headers={'Host': f'127.0.0.1:{port}'},
            )
            with urlopen(req_get, context=ctx, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn(b'<!doctype html', resp.read(200).lower())

            req_post = Request(
                f'https://127.0.0.1:{port}/api/pair',
                data=json.dumps({'code': '00000000', 'name': 'Test Phone'}).encode(),
                headers={
                    'Host': f'127.0.0.1:{port}',
                    'Origin': f'https://127.0.0.1:{port}',
                    'Content-Type': 'application/json',
                },
                method='POST',
            )
            with self.assertRaises(HTTPError) as raised:
                urlopen(req_post, context=ctx, timeout=5)
            self.assertEqual(raised.exception.code, 400)
        finally:
            if ps.server:
                ps.server.shutdown()
                ps.server.server_close()

    def test_8_pickup_hermes_plane_clears_claiming_on_timeout(self):
        proj, _ = self._register_project('hermes-proj')
        pid = proj['id']
        now = time.time()
        sender_id = {'project_id': pid, 'agent_id': 'codex', 'conversation_id': 'c-h', 'run_id': 'r-h'}
        sender = self.w.mail.open(sender_id)['id']
        mb = self.w.mail.open({'project_id': pid, 'agent_id': 'hermes', 'conversation_id': 'h-sess-1', 'run_id': 'run-1'})['id']
        plane_id = self.w.mail.send({**sender_id, 'to': mb, 'operation_id': 'op-hermes-1', 'text': 'do task'})['id']
        with self.store.connect() as db:
            db.execute(
                'INSERT INTO paper_plane_wake_grants (plane_id,project,provenance,authorized_by,enrolled_at) VALUES (?,?,?,?,?)',
                (plane_id, pid, 'user_click', 'user', now),
            )
        import local_hermes
        with patch.object(local_hermes, 'gateway_status', return_value={'readyForPickup': True}), \
             patch.object(local_hermes, '_find_matching_session', return_value='h-sess-1'), \
             patch.object(local_hermes, 'pickup_plane', side_effect=subprocess.TimeoutExpired('hermes', 120)):
            res = self.w.pickup_hermes_plane({'plane_id': plane_id})
        self.assertEqual(res['status'], 'timeout')
        self.assertFalse(res['verified'])
        with self.store.connect() as db:
            row = db.execute('SELECT status, failure_kind, claim_owner, claim_expires FROM paper_plane_wakes WHERE plane_id=?', (plane_id,)).fetchone()
        self.assertEqual(row['status'], 'failure')
        self.assertEqual(row['failure_kind'], 'timeout')
        self.assertIsNone(row['claim_owner'])
        self.assertIsNone(row['claim_expires'])

    def test_9_orchestra_full_four_agent_rework_pipeline(self):
        from agent_mcp import Connection
        proj, proj_dir = self._register_project('orch-e2e')
        pid = proj['id']
        team = self.w.call('save_orchestra_team', {
            'id': 'core-delivery',
            'project': pid,
            'name': 'Core Delivery Squad',
            'purpose': 'End-to-end feature delivery',
            'keywords': ['feature', 'release'],
            'roles': {'planning': 'hermes', 'coding': 'codex', 'review': 'claude', 'testing': 'antigravity'},
            'default': True,
        })
        self.assertEqual(team['id'], 'core-delivery')
        conns = {}
        for ag in ('hermes', 'codex', 'claude', 'antigravity'):
            c = Connection(self.store, ag, [proj_dir])
            ctx = {'project_id': pid, 'conversation_id': f'conv-{ag}', 'run_id': f'run-{ag}'}
            c.call('open_mailbox', ctx)
            conns[ag] = (c, ctx)
        wf = self.w.call('coordinate_task', {
            'id': 'wf-rework-e2e',
            'project': pid,
            'text': '@team Core Delivery Squad: Implement and verify hello endpoint',
        })['workflow']
        for phase, ag, outcome, summary in (
            ('planning', 'hermes', 'ready', 'Plan ready.'),
            ('development', 'codex', 'ready', 'Implemented.'),
            ('review', 'claude', 'changes_requested', 'Add status check.'),
            ('fix', 'codex', 'ready', 'Fixed status check.'),
            ('review', 'claude', 'passed', 'Review passed.'),
            ('verification', 'antigravity', 'passed', 'All tests passed.'),
        ):
            self.assertEqual(wf['phase'], phase)
            self.assertEqual(wf['target']['agent'], ag)
            c, ctx = conns[ag]
            inbox = c.call('read_paper_planes', ctx)
            self.assertGreaterEqual(len(inbox), 1)
            c.call('acknowledge_paper_plane', {**ctx, 'message_id': inbox[-1]['id']})
            stage_ctx = {**ctx, 'workflow_id': 'wf-rework-e2e', 'stage_token': wf['token']}
            cp = c.call('workflow_checkpoint', {**stage_ctx, 'paths': []})
            wf = c.call('report_workflow_stage', {
                **stage_ctx,
                'checkpoint': cp['revision'],
                'outcome': outcome,
                'summary': summary,
                'evidence': [f'{ag} verified {phase}'],
            })
        self.assertEqual(wf['status'], 'completed')

    def test_10_direct_agent_tab_mailbox_round_trip_all_agents(self):
        from agent_mcp import Connection
        proj, proj_dir = self._register_project('direct-e2e')
        pid = proj['id']
        conns = {}
        for ag in ('codex', 'hermes', 'antigravity', 'deepseek', 'opencode'):
            c = Connection(self.store, ag, [proj_dir])
            ctx = {'project_id': pid, 'conversation_id': f'conv-{ag}', 'run_id': f'run-{ag}'}
            c.call('open_mailbox', ctx)
            conns[ag] = (c, ctx)
        for ag in ('codex', 'hermes', 'antigravity', 'deepseek', 'opencode'):
            self.w.call('enquire', {
                'id': f'enq-direct-{ag}',
                'thread': f'agent:{ag}',
                'project': pid,
                'text': f'Ping {ag}',
                'targetAgent': ag,
            })
            c, ctx = conns[ag]
            inbox = c.call('read_paper_planes', ctx)
            self.assertEqual(len(inbox), 1, f'{ag} did not receive direct Paper Plane')
            p = inbox[0]
            c.call('acknowledge_paper_plane', {**ctx, 'message_id': p['id']})
            c.call('send_paper_plane', {
                **ctx,
                'to': p['sender'],
                'reply_to': p['id'],
                'operation_id': f'reply-{ag}-1',
                'text': f'Reply from {ag}',
            })
            snap = self.w.call('snapshot', {})
            turns = (snap.get('chatViews') or {}).get(f'agent:{ag}', {}).get('turns') or []
            self.assertTrue(any(f'Reply from {ag}' in (t.get('answer') or '') for t in turns))


if __name__ == '__main__':
    unittest.main()
