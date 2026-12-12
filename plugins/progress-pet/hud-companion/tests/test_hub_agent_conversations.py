"""Focused regression tests for multi-agent Workbench conversations, General Chat
inline reads & project transitions, scoped reversible actions, exact session routing,
deduplication/restart/uncertain handling, and Hermes local gateway bootstrap & pickup.
Uses isolated temporary directories and fixtures only.
"""
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))

from agent_mailbox import CHAT_RETURN_PREFIX, Mailbox
from agent_store import AgentStore
from chat_runtime import GENERAL_CHAT
import local_hermes
from workbench import Workbench


class _FakeHermesEnv:
    """Isolated fake ~/.hermes directory with gateway state, unix socket, config.yaml, and state.db."""
    def __init__(self, root: Path, *, running=True, covered_projects=(), sessions=()):
        self.home = root / 'hermes-home'
        self.home.mkdir(parents=True, exist_ok=True)
        self.sock_server = None
        if running:
            sock_path = self.home / 'gateway.sock'
            self.sock_server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock_server.bind(str(sock_path))
            (self.home / 'gateway_state.json').write_text(
                json.dumps({'pid': os.getpid(), 'gateway_state': 'running'}),
                encoding='utf-8',
            )
        else:
            (self.home / 'gateway_state.json').write_text(
                json.dumps({'pid': 99999999, 'gateway_state': 'stopped'}),
                encoding='utf-8',
            )
        if covered_projects:
            args = ['--mcp', '--agent', 'hermes']
            for proj in covered_projects:
                args.extend(['--project', str(proj)])
            (self.home / 'config.yaml').write_text(
                'mcp_servers:\n'
                '  motchi_paper_plane:\n'
                '    command: "/fixture/motchi-workbench"\n'
                f'    args: {json.dumps(args)}\n',
                encoding='utf-8',
            )
        db = sqlite3.connect(self.home / 'state.db')
        try:
            db.execute('CREATE TABLE sessions(id TEXT PRIMARY KEY, source TEXT, cwd TEXT, title TEXT, parent_session_id TEXT)')
            for sid, src, cwd, title in sessions:
                db.execute('INSERT INTO sessions VALUES(?,?,?,?,NULL)', (sid, src, str(cwd), title))
            db.commit()
        finally:
            db.close()

    def close(self):
        if self.sock_server is not None:
            self.sock_server.close()


class HubAgentConversationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = AgentStore(self.root / 'agents')
        self.work = Workbench(self.store)
        self.mail = Mailbox(self.store)
        self.projects_root = self.store.folder.parent / 'Projects'
        self.general_dir = self.projects_root / 'General tasks'
        self.general_dir.mkdir(parents=True)
        self.general_id = self.work.call('register', {'path': str(self.general_dir)})['id']

        self.alpha_dir = self.projects_root / 'AlphaApp'
        self.alpha_dir.mkdir(parents=True)
        self.alpha_id = self.work.call('register', {'path': str(self.alpha_dir)})['id']

        self.beta_dir = self.projects_root / 'BetaSuite'
        self.beta_dir.mkdir(parents=True)
        self.beta_id = self.work.call('register', {'path': str(self.beta_dir)})['id']

    def _open_box(self, project_id, agent, conversation, run='run-1'):
        route = dict(project_id=project_id, agent_id=agent, conversation_id=conversation, run_id=run)
        box_id = self.mail.open(route)['id']
        return route, box_id

    def test_separate_tab_histories_replies_and_expired_return_lease_validation(self):
        hermes_route, hermes_box = self._open_box(self.general_id, 'hermes', 'local-hermes-001', 'gw')
        other_route, _ = self._open_box(self.alpha_id, 'hermes', 'local-hermes-other', 'gw')

        hermes_thread = f'agent:general:hermes:mailbox:{hermes_box}'
        with patch('discussion_session.DiscussionSessions') as provider:
            h_turn = self.work.enquire({
                'id': 'tab-hermes-1',
                'thread': hermes_thread,
                'targetAgent': 'hermes',
                'targetDestination': {'kind': 'mailbox', 'id': hermes_box, 'project': self.general_id, 'label': 'Hermes · local-hermes-001'},
                'text': 'Check unread summary in General tab',
            })
            provider.assert_not_called()
        self.assertEqual(h_turn['deliveryStatus'], 'waiting')
        self.assertEqual(h_turn['chatHandoff']['recipient'], hermes_box)
        self.assertEqual(h_turn['chatHandoff']['project'], self.general_id)

        # User switches to General Chat (Motchi) and asks an unrelated question while Hermes is still waiting.
        class _FakeSession:
            def __init__(self, *a, **kw): pass
            def close(self): pass
            def answer(self, *a, **kw): return json.dumps({'text': 'Motchi general reply.'})

        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', _FakeSession):
            g_turn = self.work.enquire({
                'id': 'tab-general-1',
                'thread': GENERAL_CHAT,
                'text': 'Hello Motchi in General Chat',
            })
        self.assertEqual(g_turn['answer'], 'Motchi general reply.')

        # Expire Motchi's return mailbox lease (`chat-return:<gen>`) to verify durable return delivery.
        with self.store.connect() as db:
            db.execute("UPDATE agent_mailboxes SET expires=0 WHERE agent='motchi' AND conversation=?", (CHAT_RETURN_PREFIX + h_turn['id'],))

        incoming, = self.mail.read(hermes_route)
        self.assertIn('Check unread summary in General tab', incoming['body'])

        # Wrong project / wrong sender trying to reply to incoming plane MUST be rejected.
        with self.assertRaises(ValueError):
            self.mail.send({**other_route, 'reply_to': incoming['id'], 'operation_id': 'bad-reply-1', 'text': 'Spoofed reply'})

        # Exact Hermes recipient acknowledges and replies with exact reply_to even after Motchi's return lease expired.
        self.mail.acknowledge({**hermes_route, 'message_id': incoming['id']})
        reply_plane = self.mail.send({
            **hermes_route,
            'reply_to': incoming['id'],
            'operation_id': 'hermes-tab-reply-1',
            'text': 'Unread summary: 2 fixture items.',
        })

        # Restart Workbench and verify reply attached ONLY to Hermes tab turn, leaving General Chat isolated.
        restarted = Workbench(AgentStore(self.store.folder))
        snap = restarted.snapshot()
        hermes_turns = snap['chatViews'][hermes_thread]['turns']
        general_turns = snap['chatViews'][GENERAL_CHAT]['turns']
        self.assertEqual(len(hermes_turns), 1)
        self.assertEqual(hermes_turns[0]['result']['deliveryStatus'], 'replied')
        self.assertEqual(hermes_turns[0]['result']['chatHandoff']['replyId'], reply_plane['id'])
        self.assertEqual(hermes_turns[0]['answer'], 'Unread summary: 2 fixture items.')
        self.assertEqual(len(general_turns), 1)
        self.assertEqual(general_turns[0]['answer'], 'Motchi general reply.')

    def test_ambiguous_multi_session_exact_routing_and_offline_no_fallback(self):
        _, box1 = self._open_box(self.alpha_id, 'codex', 'codex-sess-1', 'r1')
        _, box2 = self._open_box(self.alpha_id, 'codex', 'codex-sess-2', 'r2')
        thread = f'agent:project:{self.alpha_id}:codex'

        # Ambiguous (2 sessions, no binding) -> needs_choice, zero planes sent, no Codex impersonation.
        with patch('discussion_session.DiscussionSessions') as provider:
            ambig = self.work.enquire({
                'id': 'ambig-1',
                'thread': thread,
                'project': self.alpha_id,
                'targetAgent': 'codex',
                'text': 'Inspect build failure',
            })
            provider.assert_not_called()
        self.assertEqual(ambig['deliveryStatus'], 'needs_choice')
        self.assertEqual(len(ambig['pendingRoute']['choices']), 2)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes').fetchone()[0], 0)

        # User picks exact session 2 via routeChoice -> routes ONLY to box2.
        choice2 = next(c for c in ambig['pendingRoute']['choices'] if c['destinationId'] == box2)
        chosen = self.work.enquire({
            'id': 'ambig-choose-2',
            'thread': thread,
            'project': self.alpha_id,
            'targetAgent': 'codex',
            'text': choice2['label'],
            'routeChoice': {
                'token': ambig['pendingRoute']['token'],
                'action': 'confirm',
                'agent': 'codex',
                'kind': choice2['kind'],
                'destinationId': choice2['destinationId'],
                'projectId': self.alpha_id,
            },
        })
        self.assertEqual(chosen['deliveryStatus'], 'waiting')
        self.assertEqual(chosen['chatHandoff']['recipient'], box2)

        # Now expire box2 (and remove durable wake enrollment) while box1 stays live -> bound tab MUST report offline, never substitute box1!
        with self.store.connect() as db:
            db.execute('UPDATE agent_mailboxes SET expires=0 WHERE id=?', (box2,))
            db.execute('DELETE FROM paper_plane_wake_sessions WHERE mailbox_id=?', (box2,))
        with patch('discussion_session.DiscussionSessions') as provider:
            offline = self.work.enquire({
                'id': 'bound-offline-2',
                'thread': f'agent:project:{self.alpha_id}:codex:mailbox:{box2}',
                'project': self.alpha_id,
                'targetAgent': 'codex',
                'targetDestination': {'kind': 'mailbox', 'id': box2, 'project': self.alpha_id, 'label': 'Codex · codex-sess-2'},
                'text': 'Follow up on box2',
            })
            provider.assert_not_called()
        self.assertEqual(offline['deliveryStatus'], 'blocked')
        self.assertIn('offline', offline['answer'].lower())
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes WHERE recipient=?', (box1,)).fetchone()[0], 0)

    def test_direct_native_session_draft_approval_and_exact_reply_reconciliation(self):
        sessions = [{'id': 'codex-native-99', 'client': 'codex', 'project': str(self.alpha_dir), 'state': 'idle', 'reachable': True, 'title': 'Alpha Codex'}]
        thread = f'agent:project:{self.alpha_id}:codex:native:codex-native-99'

        # With autoDispatchTasks=False -> creates editable approval draft without nativeDispatch autoSend.
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'setupComplete': True,
            'autoDispatchTasks': False,
            'roles': {'coding': 'codex'},
            'sessions': sessions,
        })
        draft_turn = self.work.enquire({
            'id': 'native-draft-1',
            'thread': thread,
            'project': self.alpha_id,
            'targetAgent': 'codex',
            'targetDestination': {'kind': 'native', 'id': 'codex-native-99', 'project': self.alpha_id, 'label': 'Codex · Alpha Codex'},
            'sessions': sessions,
            'text': 'Run unit tests in AlphaApp',
        })
        self.assertEqual(draft_turn['deliveryStatus'], 'awaiting_confirmation')
        self.assertIn('workbenchDraft', draft_turn)
        self.assertNotIn('nativeDispatch', draft_turn)
        op_id = draft_turn['nativeHandoff']['operationId']

        # User approves & sends draft -> native receipt recorded -> exact native reply reconciles into originating turn.
        claimed = self.work.call('claim', {'id': op_id, 'revision': 1, 'sessions': sessions})
        self.work.call('receipt', {'id': claimed['id'], 'receipt': {'id': 'msg-99', 'state': 'done', 'turnId': 'turn-99'}})
        snap = self.work.snapshot({
            'sessions': sessions,
            'agentReplies': {
                'codex:codex-native-99': {'key': 'codex:codex-native-99:turn-99', 'source': 'codex', 'session': 'codex-native-99', 'turn': 'turn-99', 'text': 'All 12 AlphaApp tests passed.'},
            },
        })
        settled = next(e for e in snap['enquiries'] if e['id'] == draft_turn['id'])
        self.assertEqual(settled['deliveryStatus'], 'replied')
        self.assertIn('All 12 AlphaApp tests passed.', settled['answer'])

    def test_general_chat_inline_project_read_stays_inline_with_navigation_link(self):
        class _FakeSession:
            def __init__(self, *a, **kw): pass
            def close(self): pass
            def answer(self, *a, **kw): return json.dumps({'text': 'AlphaApp has 0 open blockers.'})

        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', _FakeSession):
            read_turn = self.work.enquire({
                'id': 'inline-read-1',
                'thread': GENERAL_CHAT,
                'text': 'What is the status of AlphaApp?',
            })
        self.assertEqual(read_turn['answer'], 'AlphaApp has 0 open blockers.')
        self.assertEqual(read_turn['linkedProject']['projectId'], self.alpha_id)
        self.assertEqual(read_turn['linkedProject']['projectName'], 'AlphaApp')
        self.assertTrue(read_turn['linkedProject']['threadId'])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes').fetchone()[0], 0)

    def test_explicit_reversible_checklist_edit_and_undo_and_ambiguity(self):
        # Record a real task in AlphaApp so we can toggle and undo it.
        self.store.event('record_update', {
            'project_id': self.alpha_id,
            'agent_id': 'codex',
            'conversation_id': 'seed',
            'run_id': 'r0',
            'event_id': 'ev-seed-1',
            'messages': [{'id': 'm1', 'role': 'user', 'text': 'Add dark mode toggle'}],
            'tasks': [{
                'title': 'Add dark mode toggle',
                'acceptance': 'Toggle switches theme cleanly',
                'status': 'pending',
                'evidence': {'message_id': 'm1', 'quote': 'Add dark mode toggle'},
            }],
        })
        # Ambiguous project reference across AlphaApp and BetaSuite changes nothing.
        ambig = self.work.enquire({
            'id': 'chk-ambig-1',
            'thread': GENERAL_CHAT,
            'text': 'Mark Add dark mode toggle as done in AlphaApp or BetaSuite',
        })
        self.assertEqual(ambig['deliveryStatus'], 'needs_choice')
        self.assertEqual(self.store.project(self.alpha_id)['tasks'][0]['status'], 'pending')

        # Exact project reference updates checklist, persists turn in exact project chat, and returns autoOpen transition + Undo action.
        applied = self.work.enquire({
            'id': 'chk-edit-1',
            'thread': GENERAL_CHAT,
            'text': 'Mark Add dark mode toggle as done in AlphaApp',
        })
        self.assertEqual(applied['deliveryStatus'], 'applied')
        self.assertEqual(applied['undoAction']['kind'], 'checklist')
        self.assertEqual(applied['undoAction']['projectId'], self.alpha_id)
        self.assertTrue(applied['projectTransition']['autoOpen'])
        self.assertEqual(applied['projectTransition']['targetAgent'], 'motchi')
        self.assertIsNone(applied['projectTransition']['targetDestination'])
        proj_thread = applied['projectTransition']['targetThread']
        proj_turn_id = applied['projectTransition']['targetTurnId']
        snap_after_mark = self.work.snapshot()
        proj_turns = snap_after_mark['chatViews'][proj_thread]['turns']
        self.assertTrue(any(t['id'] == proj_turn_id and t['result']['deliveryStatus'] == 'applied' for t in proj_turns))
        self.assertEqual(self.store.project(self.alpha_id)['tasks'][0]['status'], 'completed')

        # Undo restores original status.
        self.work.call('undo_checklist_change', {
            'project_id': applied['undoAction']['projectId'],
            'revision': applied['undoAction']['revision'],
        })
        self.assertEqual(self.store.project(self.alpha_id)['tasks'][0]['status'], 'pending')

        # Ambiguous task match inside AlphaApp prompts choice, and confirming applies + transitions once.
        self.store.event('record_update', {
            'project_id': self.alpha_id,
            'agent_id': 'codex',
            'conversation_id': 'seed-2',
            'run_id': 'r1',
            'event_id': 'ev-seed-2',
            'messages': [{'id': 'm2', 'role': 'user', 'text': 'Add dark mode docs'}],
            'tasks': [{
                'title': 'Add dark mode docs',
                'acceptance': 'Docs mention dark mode',
                'status': 'pending',
                'evidence': {'message_id': 'm2', 'quote': 'Add dark mode docs'},
            }],
        })
        ambig_task = self.work.enquire({
            'id': 'chk-ambig-task-1',
            'thread': GENERAL_CHAT,
            'text': 'Mark dark mode as done in AlphaApp',
        })
        self.assertEqual(ambig_task['deliveryStatus'], 'needs_choice')
        self.assertEqual(len(ambig_task['pendingRoute']['choices']), 2)
        pick = ambig_task['pendingRoute']['choices'][1]
        chosen_task = self.work.enquire({
            'id': 'chk-ambig-task-confirm',
            'thread': GENERAL_CHAT,
            'text': pick['label'],
            'routeChoice': {
                'token': ambig_task['pendingRoute']['token'],
                'action': 'scoped_action',
                'projectId': pick['projectId'],
                'qualifier': pick['qualifier'],
            },
        })
        self.assertEqual(chosen_task['deliveryStatus'], 'applied')
        self.assertTrue(chosen_task['projectTransition']['autoOpen'])
        self.assertEqual(chosen_task['projectTransition']['targetThread'], proj_thread)

        # Explicit private note from General Chat persists once in exact project chat, auto-opens, survives reload & interruption safely.
        note_res = self.work.enquire({
            'id': 'note-op-1',
            'thread': GENERAL_CHAT,
            'text': 'Save a private note in AlphaApp: verify project continuity.',
        })
        self.assertEqual(note_res['deliveryStatus'], 'applied')
        self.assertTrue(note_res['projectTransition']['autoOpen'])
        self.assertEqual(note_res['projectTransition']['targetThread'], proj_thread)
        self.assertEqual(note_res['projectTransition']['targetAgent'], 'motchi')
        note_target_id = note_res['projectTransition']['targetTurnId']
        with self.store.connect() as db:
            notes = db.execute('SELECT body FROM comments WHERE project=?', (self.alpha_id,)).fetchall()
        self.assertEqual(len(notes), 1)
        self.assertIn('verify project continuity', notes[0]['body'])
        # Reload & replay same request ID (turn dedup) AND new request ID with same operationId (transition dedup) -> zero duplicate notes or turns!
        restarted = Workbench(AgentStore(self.store.folder))
        note_same_turn = restarted.enquire({
            'id': 'note-op-1',
            'thread': GENERAL_CHAT,
            'text': 'Save a private note in AlphaApp: verify project continuity.',
        })
        self.assertEqual(note_same_turn['projectTransition']['targetTurnId'], note_target_id)
        note_replay = restarted.enquire({
            'id': 'note-op-1-retry',
            'operationId': 'note-op-1',
            'thread': GENERAL_CHAT,
            'text': 'Save a private note in AlphaApp: verify project continuity.',
        })
        self.assertTrue(note_replay.get('idempotentReplay'))
        self.assertFalse(note_replay['projectTransition']['autoOpen'])
        self.assertEqual(note_replay['projectTransition']['targetTurnId'], note_target_id)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM comments WHERE project=?', (self.alpha_id,)).fetchone()[0], 1)
        # Interrupted pending transition row -> reports uncertain, never auto-replays the mutation!
        from chat_workbench import conversation_store
        chat = conversation_store(restarted)
        with chat.connect() as db:
            db.execute(
                "INSERT INTO chat_project_transitions VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                ('note-interrupted-1', GENERAL_CHAT, 'turn-int', self.alpha_id, proj_thread, 'motchi', '', 'Save a private note in AlphaApp: interrupted', 'pending', '{}', 1.0),
            )
        int_res = restarted.enquire({
            'id': 'note-interrupted-1',
            'thread': GENERAL_CHAT,
            'text': 'Save a private note in AlphaApp: interrupted',
        })
        self.assertEqual(int_res['deliveryStatus'], 'uncertain')
        self.assertFalse(int_res['projectTransition']['autoOpen'])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM comments WHERE project=?', (self.alpha_id,)).fetchone()[0], 1)

    def test_general_to_project_transition_dedup_restart_and_uncertain_no_replay(self):
        alpha_route, alpha_box = self._open_box(self.alpha_id, 'codex', 'alpha-codex-1', 'r1')
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'setupComplete': True,
            'roles': {'coding': 'codex'},
            'sessions': [],
        })
        # Seed existing General Chat turn (must NOT be copied into project handoff!)
        class _FakeSession:
            def __init__(self, *a, **kw): pass
            def close(self): pass
            def answer(self, *a, **kw): return json.dumps({'text': 'Private general note.'})
        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', _FakeSession):
            self.work.enquire({'id': 'gen-secret-1', 'thread': GENERAL_CHAT, 'text': 'SECRET_GENERAL_HISTORY_DO_NOT_COPY'})

        # Explicit edit / continue project from General Chat
        tr = self.work.enquire({
            'id': 'proj-trans-op-1',
            'thread': GENERAL_CHAT,
            'text': 'Continue editing AlphaApp: fix the navbar spacing',
        })
        self.assertEqual(tr['projectTransition']['projectId'], self.alpha_id)
        self.assertEqual(tr['projectTransition']['targetAgent'], 'motchi')
        self.assertTrue(tr['projectTransition']['autoOpen'])
        target_thread = tr['projectTransition']['targetThread']
        target_turn_id = tr['projectTransition']['targetTurnId']
        self.assertTrue(target_turn_id)

        # Verify ONLY current request + project context reached AlphaApp mailbox, NOT General Chat history!
        incoming = self.mail.read(alpha_route)
        self.assertEqual(len(incoming), 1)
        self.assertIn('fix the navbar spacing', incoming[0]['body'])
        self.assertNotIn('SECRET_GENERAL_HISTORY_DO_NOT_COPY', incoming[0]['body'])

        # Reload / restart and repeat same operation ID -> idempotent, zero duplicate planes or target turns!
        restarted = Workbench(AgentStore(self.store.folder))
        replay = restarted.enquire({
            'id': 'proj-trans-op-1',
            'thread': GENERAL_CHAT,
            'text': 'Continue editing AlphaApp: fix the navbar spacing',
        })
        self.assertEqual(replay['projectTransition']['targetTurnId'], target_turn_id)
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes WHERE recipient=?', (alpha_box,)).fetchone()[0], 1)

        # Verify uncertain transition never auto-replays!
        from chat_workbench import conversation_store
        chat = conversation_store(restarted)
        with chat.connect() as db:
            db.execute(
                "INSERT INTO chat_project_transitions VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                ('uncertain-op-9', GENERAL_CHAT, 'turn-u', self.alpha_id, target_thread, 'codex', 'tgt-u', 'Uncertain task', 'uncertain', '{}', 1.0),
            )
        uncertain_res = restarted.enquire({
            'id': 'uncertain-op-9',
            'thread': GENERAL_CHAT,
            'text': 'Continue editing AlphaApp: uncertain task',
        })
        self.assertEqual(uncertain_res['deliveryStatus'], 'uncertain')
        self.assertFalse(uncertain_res['projectTransition']['autoOpen'])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes WHERE recipient=?', (alpha_box,)).fetchone()[0], 1)

    def test_hermes_gateway_bootstrap_resume_automatic_pickup_and_offline_truth(self):
        fake_ok = _FakeHermesEnv(
            self.root,
            running=True,
            covered_projects=[self.general_dir],
            sessions=[('local-hermes-gw-1', 'oneshot', self.general_dir, 'Motchi Hub Gateway')],
        )
        self.addCleanup(fake_ok.close)

        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'):
            st_ok = local_hermes.gateway_status(str(self.general_dir), home=fake_ok.home)
            st_uncovered = local_hermes.gateway_status(str(self.alpha_dir), home=fake_ok.home)
        self.assertTrue(st_ok['readyForPickup'])
        self.assertTrue(st_ok['gatewayRunning'])
        self.assertTrue(st_ok['mcpCoversProject'])
        self.assertFalse(st_uncovered['readyForPickup'])
        self.assertFalse(st_uncovered['mcpCoversProject'])

        # Bootstrap/resume invokes real CLI flags without --yolo or --model and is idempotent per operation ID.
        invoked = []
        def fake_run(cmd, **kw):
            invoked.append(cmd)
            self.assertNotIn('--yolo', cmd)
            self.assertNotIn('-m', cmd)
            self.assertNotIn('--model', cmd)
            # Simulate real Hermes calling open_mailbox via MCP during bootstrap
            self.mail.open({'project_id': self.general_id, 'agent_id': 'hermes', 'conversation_id': 'local-hermes-gw-1', 'run_id': 'gateway'})
            return subprocess.CompletedProcess(cmd, 0, stdout='Mailbox opened.', stderr='')

        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'):
            boot1 = local_hermes.bootstrap_session(
                self.root, 'boot-op-1234', str(self.general_dir),
                project_id=self.general_id, session_id='local-hermes-gw-1',
                run=fake_run, home=fake_ok.home,
            )
            boot2 = local_hermes.bootstrap_session(
                self.root, 'boot-op-1234', str(self.general_dir),
                project_id=self.general_id, session_id='local-hermes-gw-1',
                run=fake_run, home=fake_ok.home,
            )
        self.assertEqual(boot1['status'], 'ok')
        self.assertEqual(boot1, boot2)
        self.assertEqual(len(invoked), 1)
        self.assertIn('--resume', invoked[0])
        self.assertIn('local-hermes-gw-1', invoked[0])

        # Send a Paper Plane to Hermes and verify eligible pickup + single automatic pickup execution!
        hermes_box = self.mail.identity({'project_id': self.general_id, 'agent_id': 'hermes', 'conversation_id': 'local-hermes-gw-1', 'run_id': 'gateway'})[0]
        turn = self.work.enquire({
            'id': 'hermes-auto-1',
            'thread': f'agent:general:hermes:mailbox:{hermes_box}',
            'targetAgent': 'hermes',
            'targetDestination': {'kind': 'mailbox', 'id': hermes_box, 'project': self.general_id, 'label': 'Hermes · local-hermes-gw-1'},
            'text': 'Ping Hermes gateway pickup',
        })
        plane_id = turn['chatHandoff']['messageId']
        pickup_cmds = []
        def fake_pickup_run(cmd, **kw):
            pickup_cmds.append(cmd)
            route = {'project_id': self.general_id, 'agent_id': 'hermes', 'conversation_id': 'local-hermes-gw-1', 'run_id': 'gateway'}
            self.mail.acknowledge({**route, 'message_id': plane_id})
            self.mail.send({**route, 'reply_to': plane_id, 'operation_id': 'gw-reply-1', 'text': 'Gateway automatic pickup succeeded.'})
            return subprocess.CompletedProcess(cmd, 0, stdout='Replied.', stderr='')

        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch.object(local_hermes, 'hermes_home', return_value=fake_ok.home), \
             patch('subprocess.run', side_effect=fake_pickup_run):
            snap_before = self.work.snapshot()
            self.assertEqual([p['plane_id'] for p in snap_before['hermesPickups']], [plane_id])
            res = self.work.call('pickup_hermes_plane', {'plane_id': plane_id, 'hermesHome': str(fake_ok.home)})
            self.assertEqual(res['status'], 'replied')
            self.assertTrue(res['verified'])
            # Second call is a no-op (never duplicates pickup!)
            res2 = self.work.call('pickup_hermes_plane', {'plane_id': plane_id, 'hermesHome': str(fake_ok.home)})
            self.assertIn(res2['status'], ('already_handled', 'already_attempted'))
        self.assertEqual(len(pickup_cmds), 1)
        snap_after = self.work.snapshot()
        settled = next(e for e in snap_after['enquiries'] if e['id'] == turn['id'])
        self.assertEqual(settled['deliveryStatus'], 'replied')
        self.assertEqual(settled['answer'], 'Gateway automatic pickup succeeded.')

        # Offline gateway returns truthful unavailable status without launching CLI.
        fake_off = _FakeHermesEnv(self.root / 'off', running=False, covered_projects=[self.general_dir])
        self.addCleanup(fake_off.close)
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'):
            off_res = local_hermes.bootstrap_session(
                self.root, 'boot-off-1234', str(self.general_dir),
                project_id=self.general_id, home=fake_off.home,
            )
        self.assertEqual(off_res['status'], 'unavailable')
        self.assertIn('gateway is not running', off_res['reason'].lower())

    def test_general_chat_never_routes_to_other_project_mailbox_or_native(self):
        # 1. Hermes mailbox exists ONLY under AlphaApp, NOT General tasks.
        _, alpha_hermes_box = self._open_box(self.alpha_id, 'hermes', 'local-alpha-only', 'gw')
        with patch('discussion_session.DiscussionSessions') as provider:
            blocked_mb = self.work.enquire({
                'id': 'gen-cross-proj-mb-1',
                'thread': 'agent:general:hermes',
                'targetAgent': 'hermes',
                'text': 'Check General tasks inbox',
            })
            provider.assert_not_called()
        self.assertEqual(blocked_mb['deliveryStatus'], 'blocked')
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes WHERE recipient=?', (alpha_hermes_box,)).fetchone()[0], 0)

        # 2. Codex native session is bound ONLY to AlphaApp -> General Chat MUST NOT route to it!
        alpha_sessions = [{'id': 'codex-alpha-only', 'client': 'codex', 'project': str(self.alpha_dir), 'state': 'idle', 'reachable': True, 'title': 'Alpha Codex'}]
        with patch('discussion_session.DiscussionSessions') as provider:
            blocked_nat = self.work.enquire({
                'id': 'gen-cross-proj-nat-1',
                'thread': 'agent:general:codex',
                'targetAgent': 'codex',
                'sessions': alpha_sessions,
                'text': 'Run general check',
            })
            provider.assert_not_called()
        self.assertEqual(blocked_nat['deliveryStatus'], 'blocked')
        self.assertNotIn('nativeHandoff', blocked_nat)

    def test_hermes_duplicate_title_rejected_and_unconfirmed_exit_not_delivered(self):
        dup_env = _FakeHermesEnv(
            self.root / 'dup',
            running=True,
            covered_projects=[self.general_dir],
            sessions=[
                ('local-dup-1', 'oneshot', self.general_dir, 'Same title'),
                ('local-dup-2', 'oneshot', self.general_dir, 'Same title'),
            ],
        )
        self.addCleanup(dup_env.close)

        # Duplicate title lookup MUST return None — only authoritative session IDs resolve.
        self.assertIsNone(local_hermes._find_matching_session('Same title', str(self.general_dir), home=dup_env.home))
        self.assertEqual(local_hermes._find_matching_session('local-dup-2', str(self.general_dir), home=dup_env.home), 'local-dup-2')

        # Bootstrap without session_id MUST NOT pass -c / --create-if-missing, passes --pass-session-id instead.
        seen_cmds = []
        def fake_boot(cmd, **kw):
            seen_cmds.append(cmd)
            self.assertNotIn('-c', cmd)
            self.assertNotIn('--create-if-missing', cmd)
            self.assertIn('--pass-session-id', cmd)
            db = sqlite3.connect(dup_env.home / 'state.db')
            try:
                db.execute('INSERT INTO sessions VALUES(?,?,?,?,NULL)', ('local-new-auth-9', 'oneshot', str(self.general_dir), 'Same title'))
                db.commit()
            finally:
                db.close()
            self.mail.open({'project_id': self.general_id, 'agent_id': 'hermes', 'conversation_id': 'local-new-auth-9', 'run_id': 'gateway'})
            return subprocess.CompletedProcess(cmd, 0, stdout='Opened mailbox for local-new-auth-9', stderr='')

        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run', side_effect=fake_boot):
            boot_res = self.work.call('bootstrap_hermes_session', {
                'id': 'boot-auth-id-1234',
                'project': self.general_id,
                'hermesHome': str(dup_env.home),
            })
        self.assertEqual(boot_res['status'], 'ok')
        self.assertTrue(boot_res['verified'])
        self.assertEqual(boot_res['sessionId'], 'local-new-auth-9')

        # Pickup where CLI exits 0 WITHOUT acknowledging or replying MUST report unconfirmed (verified=False).
        hermes_box = boot_res['mailbox']['id']
        turn = self.work.enquire({
            'id': 'hermes-unconf-1',
            'thread': f'agent:general:hermes:mailbox:{hermes_box}',
            'targetAgent': 'hermes',
            'targetDestination': {'kind': 'mailbox', 'id': hermes_box, 'project': self.general_id, 'label': 'Hermes · local-new-auth-9'},
            'text': 'Unconfirmed ping',
        })
        plane_id = turn['chatHandoff']['messageId']
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run', return_value=subprocess.CompletedProcess(['hermes'], 0, stdout='Done without MCP', stderr='')):
            unconf = self.work.call('pickup_hermes_plane', {'plane_id': plane_id, 'hermesHome': str(dup_env.home)})
        self.assertEqual(unconf['status'], 'unconfirmed')
        self.assertFalse(unconf['verified'])
        self.assertEqual(unconf['planeStatus'], 'queued')

        # Unidentified fresh bootstrap attempt MUST NOT verify against a preexisting different mailbox, and run_id must match!
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run', return_value=subprocess.CompletedProcess(['hermes'], 0, stdout='No new session created', stderr='')):
            unid_boot = self.work.call('bootstrap_hermes_session', {
                'id': 'boot-unidentified-1234',
                'project': self.general_id,
                'hermesHome': str(dup_env.home),
            })
        self.assertEqual(unid_boot['status'], 'unconfirmed')
        self.assertFalse(unid_boot['verified'])
        self.assertIsNone(unid_boot['mailbox'])

        def fake_wrong_run(cmd, **kw):
            db = sqlite3.connect(dup_env.home / 'state.db')
            try:
                db.execute('INSERT INTO sessions VALUES(?,?,?,?,NULL)', ('local-wrong-run-7', 'oneshot', str(self.general_dir), 'Wrong run'))
                db.commit()
            finally:
                db.close()
            # Opens mailbox under run_id='gateway' instead of requested run_id='custom-run'
            self.mail.open({'project_id': self.general_id, 'agent_id': 'hermes', 'conversation_id': 'local-wrong-run-7', 'run_id': 'gateway'})
            return subprocess.CompletedProcess(cmd, 0, stdout='Opened for local-wrong-run-7', stderr='')

        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run', side_effect=fake_wrong_run):
            wrong_run_boot = self.work.call('bootstrap_hermes_session', {
                'id': 'boot-wrong-run-1234',
                'project': self.general_id,
                'runId': 'custom-run',
                'hermesHome': str(dup_env.home),
            })
        self.assertEqual(wrong_run_boot['status'], 'unconfirmed')
        self.assertFalse(wrong_run_boot['verified'])
        self.assertIsNone(wrong_run_boot['mailbox'])

    def test_hermes_pickup_enforces_wake_grant_preferences_lease_and_eligibility_without_subprocess(self):
        env = _FakeHermesEnv(
            self.root / 'grantcheck',
            running=True,
            covered_projects=[self.general_dir],
            sessions=[('local-hermes-grant-1', 'oneshot', self.general_dir, 'Grant Test')],
        )
        self.addCleanup(env.close)
        codex_route, _ = self._open_box(self.general_id, 'codex', 'codex-sender-1', 'r1')
        _, hermes_box = self._open_box(self.general_id, 'hermes', 'local-hermes-grant-1', 'gateway')

        # 1. Cooperative Mailbox.send from Codex -> Hermes WITHOUT AgentWake.enroll: MUST reject with zero subprocess calls!
        ungranted = self.mail.send({
            **codex_route,
            'to': hermes_box,
            'operation_id': 'coop-no-grant-1',
            'text': 'Unauthorized cooperative ping without wake grant',
        })
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run') as subproc:
            with self.assertRaisesRegex(ValueError, 'user-authorized wake provenance'):
                self.work.wake.claim(ungranted['id'], 'local-hermes-grant-1', 'hermes_gateway_resume')
            with self.assertRaisesRegex(ValueError, 'user-authorized wake provenance'):
                self.work.call('pickup_hermes_plane', {'plane_id': ungranted['id'], 'hermesHome': str(env.home)})
            subproc.assert_not_called()

        # 2. With explicit wake grant, Hermes disabled in preferences MUST reject with zero subprocess calls!
        self.work.wake.enroll(ungranted['id'], 'explicit_enrollment', authorized_by='user-test')
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run') as subproc:
            with self.assertRaisesRegex(ValueError, 'disabled'):
                self.work.call('pickup_hermes_plane', {
                    'plane_id': ungranted['id'],
                    'hermesHome': str(env.home),
                    'legacySettings': {'agentRoles': {'hermes': {'enabled': False}}},
                })
            subproc.assert_not_called()

        # 3. Expired mailbox lease without durable wake enrollment MUST reject with zero subprocess calls!
        with self.store.connect() as db:
            db.execute('UPDATE agent_mailboxes SET expires=0 WHERE id=?', (hermes_box,))
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run') as subproc:
            with self.assertRaisesRegex(ValueError, 'expired without durable wake enrollment'):
                self.work.call('pickup_hermes_plane', {'plane_id': ungranted['id'], 'hermesHome': str(env.home)})
            subproc.assert_not_called()

        # 4. Restored lease, but ineligible blocked wake status MUST reject with zero subprocess calls!
        with self.store.connect() as db:
            db.execute('UPDATE agent_mailboxes SET expires=? WHERE id=?', (9999999999.0, hermes_box))
            db.execute(
                '''INSERT INTO paper_plane_wakes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (ungranted['id'], self.general_id, 'hermes', 'local-hermes-grant-1', 'gateway', hermes_box,
                 ungranted['sender'], ungranted['operation'], 'local-hermes-grant-1', 'hermes_gateway_resume',
                 'failure', 'offline', '{}', None, 'Blocked offline', '', None, None, 0, None, None, 1.0, 1.0),
            )
        with patch.object(local_hermes, 'executable', return_value='/fixture/hermes'), \
             patch('subprocess.run') as subproc:
            with self.assertRaisesRegex(ValueError, 'already claimed, requested, acknowledged, or blocked'):
                self.work.call('pickup_hermes_plane', {'plane_id': ungranted['id'], 'hermesHome': str(env.home)})
            subproc.assert_not_called()

    def test_native_reply_requires_exact_turn_correlation_ignores_older_messages(self):
        sessions = [{'id': 'codex-corr-1', 'client': 'codex', 'project': str(self.alpha_dir), 'state': 'idle', 'reachable': True, 'title': 'Alpha Codex'}]
        thread = f'agent:project:{self.alpha_id}:codex:native:codex-corr-1'
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'setupComplete': True,
            'autoDispatchTasks': False,
            'roles': {'coding': 'codex'},
            'sessions': sessions,
        })

        # Case 1: Receipt has NO turnId -> older same-session reply MUST NOT attach.
        t1 = self.work.enquire({
            'id': 'nat-corr-noturn',
            'thread': thread,
            'project': self.alpha_id,
            'targetAgent': 'codex',
            'targetDestination': {'kind': 'native', 'id': 'codex-corr-1', 'project': self.alpha_id, 'label': 'Codex · Alpha Codex'},
            'sessions': sessions,
            'text': 'Check without turn receipt',
        })
        op1 = t1['nativeHandoff']['operationId']
        self.work.call('claim', {'id': op1, 'revision': 1, 'sessions': sessions})
        self.work.call('receipt', {'id': op1, 'receipt': {'state': 'done'}})
        snap1 = self.work.snapshot({
            'sessions': sessions,
            'agentReplies': {
                'codex:codex-corr-1:old': {'key': 'old-1', 'source': 'codex', 'session': 'codex-corr-1', 'turn': 'turn-old', 'text': 'STALE_OLD_MESSAGE'},
                'codex:codex-corr-1:noturn': {'key': 'noturn-1', 'source': 'codex', 'session': 'codex-corr-1', 'text': 'UNCORRELATED_MESSAGE'},
            },
        })
        row1 = next(e for e in snap1['enquiries'] if e['id'] == t1['id'])
        self.assertEqual(row1['deliveryStatus'], 'waiting')
        self.assertNotIn('STALE_OLD_MESSAGE', row1['answer'])
        self.assertNotIn('UNCORRELATED_MESSAGE', row1['answer'])

        # Case 2: Receipt HAS turnId='turn-new' -> older turn & missing-turn message MUST NOT attach; exact turn DOES attach.
        t2 = self.work.enquire({
            'id': 'nat-corr-exact',
            'thread': thread,
            'project': self.alpha_id,
            'targetAgent': 'codex',
            'targetDestination': {'kind': 'native', 'id': 'codex-corr-1', 'project': self.alpha_id, 'label': 'Codex · Alpha Codex'},
            'sessions': sessions,
            'text': 'Check with exact turn receipt',
        })
        op2 = t2['nativeHandoff']['operationId']
        self.work.call('claim', {'id': op2, 'revision': 1, 'sessions': sessions})
        self.work.call('receipt', {'id': op2, 'receipt': {'id': 'msg-new', 'state': 'done', 'turnId': 'turn-new'}})
        snap2_before = self.work.snapshot({
            'sessions': sessions,
            'agentReplies': {
                'codex:codex-corr-1:old': {'key': 'old-1', 'source': 'codex', 'session': 'codex-corr-1', 'turn': 'turn-old', 'text': 'STALE_OLD_MESSAGE'},
                'codex:codex-corr-1:noturn': {'key': 'noturn-1', 'source': 'codex', 'session': 'codex-corr-1', 'text': 'MISSING_TURN_MESSAGE'},
            },
        })
        row2_before = next(e for e in snap2_before['enquiries'] if e['id'] == t2['id'])
        self.assertEqual(row2_before['deliveryStatus'], 'waiting')
        self.assertNotIn('STALE_OLD_MESSAGE', row2_before['answer'])
        self.assertNotIn('MISSING_TURN_MESSAGE', row2_before['answer'])

        snap2_after = self.work.snapshot({
            'sessions': sessions,
            'agentReplies': {
                'codex:codex-corr-1:old': {'key': 'old-1', 'source': 'codex', 'session': 'codex-corr-1', 'turn': 'turn-old', 'text': 'STALE_OLD_MESSAGE'},
                'codex:codex-corr-1:exact': {'key': 'exact-2', 'source': 'codex', 'session': 'codex-corr-1', 'turn': 'turn-new', 'text': 'EXACT_TURN_REPLY'},
            },
        })
        row2_after = next(e for e in snap2_after['enquiries'] if e['id'] == t2['id'])
        self.assertEqual(row2_after['deliveryStatus'], 'replied')
        self.assertEqual(row2_after['answer'], 'EXACT_TURN_REPLY')

    def test_hermes_lauren_brain_enquiry_uses_stdin_and_strips_session_id(self):
        self.store.setting('hub_routing', {'brainAgent': 'hermes', 'brainProfile': 'lauren'})
        captured = {}

        def fake_run(cmd, **kw):
            captured['cmd'] = cmd
            captured['input'] = kw.get('input')
            return subprocess.CompletedProcess(
                cmd, 0,
                stdout='Hello from Lauren!\n\nsession_id: local-abc123\n',
                stderr='',
            )

        with patch('shutil.which', return_value='/fixture/hermes'), \
             patch('subprocess.run', side_effect=fake_run):
            row = self.work.enquire({
                'id': 'hermes-brain-1',
                'thread': 'general',
                'text': 'what can you do',
            })
        self.assertEqual(row['status'], 'answered')
        self.assertEqual(row['answer'], 'Hello from Lauren!')
        self.assertEqual(captured['cmd'][:6], ['/fixture/hermes', '-p', 'lauren', 'chat', '--query-file', '-'])
        self.assertIn('what can you do', captured['input'])

    def test_claude_code_cli_route_and_direct_dispatch_without_affecting_desktop(self):
        import hub_routing
        from chat_coordination import inspect_agent_route

        with patch.object(hub_routing, 'claude_cli_executable', return_value='/fixture/claude'):
            claude_route = inspect_agent_route(self.store, self.work.routing, 'claude')
            desktop_route = inspect_agent_route(self.store, self.work.routing, 'claude-desktop')
            snap = self.work.routing.snapshot()
        self.assertTrue(claude_route['reachable'])
        self.assertEqual(claude_route['routeKind'], 'claude_cli')
        self.assertTrue(claude_route['localLaunchAvailable'])
        self.assertIsNone(claude_route['blocker'])
        self.assertIn('claude', snap['connectedAgents'])
        # Claude Desktop must still require its own mailbox and never fall back to Claude CLI.
        self.assertFalse(desktop_route['reachable'])
        self.assertEqual(desktop_route['routeKind'], 'none')

        captured_cli = {}

        def fake_claude_run(cmd, **kw):
            captured_cli['cmd'] = cmd
            captured_cli['input'] = kw.get('input')
            return subprocess.CompletedProcess(cmd, 0, stdout='CLI reply OK', stderr='')

        with patch.object(hub_routing, 'claude_cli_executable', return_value='/fixture/claude'), \
             patch('subprocess.run', side_effect=fake_claude_run):
            turn = self.work.enquire({
                'id': 'claude-cli-direct-1',
                'thread': 'agent:general:claude',
                'targetAgent': 'claude',
                'text': '--say hi via CLI',
            })
        self.assertEqual(turn['deliveryStatus'], 'answered')
        self.assertEqual(turn['answer'], 'CLI reply OK')
        self.assertEqual(turn['coordination']['routeKind'], 'claude_cli')
        self.assertEqual(captured_cli['cmd'], ['/fixture/claude', '-p'])
        self.assertEqual(captured_cli['input'], '--say hi via CLI')

        # Error path: non-zero exit returns blocked truthfully.
        with patch.object(hub_routing, 'claude_cli_executable', return_value='/fixture/claude'), \
             patch('subprocess.run', return_value=subprocess.CompletedProcess(['/fixture/claude'], 1, stdout='', stderr='Not authenticated')):
            failed = self.work.enquire({
                'id': 'claude-cli-direct-2',
                'thread': 'agent:general:claude',
                'targetAgent': 'claude',
                'text': 'Fail cleanly',
            })
        self.assertEqual(failed['deliveryStatus'], 'blocked')
        self.assertIn('Not authenticated', failed['answer'])

        # Brain timeout path: Claude brain timeout raises AnswerUnavailable cleanly instead of crashing.
        self.store.setting('hub_routing', {'brainAgent': 'claude'})
        with patch('shutil.which', return_value='/fixture/claude'), \
             patch('subprocess.run', side_effect=subprocess.TimeoutExpired(['/fixture/claude', '-p'], 120)):
            timed_out = self.work.enquire({
                'id': 'claude-brain-timeout-1',
                'thread': 'general',
                'text': 'Timeout test',
            })
        self.assertEqual(timed_out['status'], 'failed')
        self.assertIn('Claude brain failed', timed_out['answer'])

    def test_device_connection_dialog_prevents_expiry_flicker(self):
        dialog = (Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts/dialog.html').read_text(encoding='utf-8')
        # Countdown tick must match initial render text (no One-use length jump) and skip no-op embed-refresh rebuilds.
        self.assertNotIn("'One-use · '+(phoneInvitation.pairingScope", dialog)
        self.assertIn("el.textContent='Expires in '+formatPairRemaining(rem)", dialog)
        self.assertIn("connectionsRenderSig()===lastConnectionsSig", dialog)
        self.assertIn("fontVariantNumeric='tabular-nums'", dialog)
        self.assertIn("qr.width=176;qr.height=176;", dialog)
        self.assertIn("link,qr:qrSrc", dialog)


if __name__ == '__main__':
    unittest.main()
