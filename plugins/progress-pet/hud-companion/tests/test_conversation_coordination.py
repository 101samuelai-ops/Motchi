"""Isolated regression tests for calibrated conversation coordination, Hermes-first reads,
controlled folder confirmation, and same-turn Orchestra collaboration.
Uses isolated temporary directories and fixture data only — never live user records."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))

from agent_mailbox import Mailbox
from agent_store import AgentStore, native_store
from chat_controller import ChatController
from chat_runtime import GENERAL_CHAT
from hub_workflow import Workflows
from workbench import Workbench
import test_discussion_continuity as fixture


class ConversationCoordinationTests(unittest.TestCase):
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
        self.general_project = self.work.call('register', {'path': str(self.general_dir)})['id']

    def _open_hermes(self, project=None, conversation='hermes-fixture'):
        route = dict(
            project_id=project or self.general_project,
            agent_id='hermes',
            conversation_id=conversation,
            run_id='run-fixture',
        )
        self.mail.open(route)
        return route

    def test_implicit_school42_question_routes_hermes_first_and_returns_in_same_turn(self):
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'setupComplete': True,
            'roles': {'personal_assistant': 'hermes'},
            'sessions': [{'id': 'codex-1', 'client': 'codex', 'reachable': True}],
            'legacySettings': {'agentRoles': {'hermes': {'enabled': True}}},
        })
        # Also open mailbox AFTER or test offline blocker vs reachable! First offline blocker:
        with patch('local_hermes.executable', return_value=None), patch('discussion_session.DiscussionSessions') as provider:
            blocked = self.work.enquire({
                'id': 's42-offline',
                'thread': GENERAL_CHAT,
                'text': 'Which School 42 projects remain?',
            })
            provider.assert_not_called()
        self.assertEqual(blocked['deliveryStatus'], 'blocked')
        self.assertIn('not reachable', blocked['answer'])
        self.assertFalse(blocked['coordination']['routeStatus']['reachable'])

        # Now open active Hermes Paper Plane mailbox and follow up "link to Hermes right now?"
        hermes = self._open_hermes()
        self.assertEqual(len(self.mail.read(hermes)), 0)
        with patch('discussion_session.DiscussionSessions') as provider:
            resumed = self.work.enquire({
                'id': 's42-link-followup',
                'thread': GENERAL_CHAT,
                'text': 'link to Hermes right now?',
            })
            provider.assert_not_called()
        self.assertEqual(resumed['deliveryStatus'], 'waiting')
        self.assertEqual(resumed['answer'], 'Waiting for Hermes…')
        self.assertEqual(resumed['coordination']['mode'], 'link_followup_dispatched')
        self.assertEqual(resumed['coordination']['readSourceMode'], 'fixture')

        # Hermes receives exact scoped enquiry and returns fixture-backed answer via reply_to.
        incoming, = self.mail.read(hermes)
        self.assertIn('Which School 42 projects remain?', incoming['body'])
        self.assertIn('reply_to', incoming['body'])
        self.mail.send({
            **hermes,
            'reply_to': incoming['id'],
            'operation_id': 's42-fixture-reply',
            'text': 'Fixture School 42 remaining projects: cub3D, netpractice.',
        })

        # Simulate restart by creating a fresh Workbench instance on same SQLite folder.
        restarted = Workbench(AgentStore(self.store.folder))
        snap = restarted.snapshot()
        raw_turn = next(t for t in snap['chatViews'][GENERAL_CHAT]['turns'] if t['id'] == resumed['id'])
        answered = next(t for t in snap['enquiries'] if t['id'] == resumed['id'])
        self.assertEqual(raw_turn['result']['deliveryStatus'], 'replied')
        self.assertEqual(answered['deliveryStatus'], 'replied')
        self.assertIn('cub3D, netpractice', answered['answer'])
        self.assertTrue(answered['coordination']['traceCollapsed'])
        with self.store.connect() as db:
            outgoing_count = db.execute("SELECT count(*) FROM paper_planes WHERE operation=?", (resumed['id'],)).fetchone()[0]
        self.assertEqual(outgoing_count, 1)

    def test_authorization_never_inferred_from_open_mailbox_or_confidence_alone(self):
        # Hermes has an open reachable mailbox, NOT assigned to personal_assistant and no sourcePolicies.
        hermes = self._open_hermes()
        with patch('discussion_session.DiscussionSessions') as provider:
            result = self.work.enquire({
                'id': 's42-unauth',
                'thread': GENERAL_CHAT,
                'text': 'Which School 42 projects remain?',
            })
            provider.assert_not_called()
        self.assertEqual(result['deliveryStatus'], 'needs_choice')
        self.assertTrue(result['awaitingAnswer'])
        self.assertEqual(len(self.mail.read(hermes)), 0)
        self.assertFalse(self.work.snapshot()['agentRoutes']['hermes']['authorized'])
        self.assertTrue(self.work.snapshot()['agentRoutes']['hermes']['reachable'])

    def test_low_confidence_and_ask_which_calendar_rule_send_nothing(self):
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'setupComplete': True,
            'sessions': [{'id': 'codex-1', 'client': 'codex', 'reachable': True}],
            'roles': {'personal_assistant': 'hermes'},
        })
        hermes = self._open_hermes()
        with patch('discussion_session.DiscussionSessions') as provider:
            low = self.work.enquire({
                'id': 'low-conf-1',
                'thread': 'recent-chat-1',
                'text': 'what projects remain?',
            })
            provider.assert_not_called()
        self.assertEqual(low['deliveryStatus'], 'needs_choice')
        self.assertLess(low['coordination']['confidence'], 0.90)
        self.assertEqual(len(self.mail.read(hermes)), 0)

        with patch('discussion_session.DiscussionSessions') as provider:
            cal = self.work.enquire({
                'id': 'cal-ambig-1',
                'thread': 'recent-chat-2',
                'text': "What's on my calendar today?",
            })
            provider.assert_not_called()
        self.assertEqual(cal['deliveryStatus'], 'awaiting_confirmation')
        self.assertIn('work calendar or personal calendar', cal['answer'].lower())
        self.assertEqual(len(self.mail.read(hermes)), 0)

        # User clarifies personal calendar -> dispatches cleanly.
        clarified = self.work.enquire({
            'id': 'cal-clarify-1',
            'thread': 'recent-chat-2',
            'text': 'personal calendar',
        })
        self.assertEqual(clarified['deliveryStatus'], 'waiting')
        msg, = self.mail.read(hermes)
        self.assertIn('personal', msg['body'])

    def test_controlled_folder_creation_asks_first_guards_paths_and_is_idempotent(self):
        with patch('discussion_session.DiscussionSessions') as provider:
            preview = self.work.enquire({
                'id': 'folder-req-1',
                'thread': GENERAL_CHAT,
                'text': 'Create a new project folder called StudyNotes',
            })
            provider.assert_not_called()
        self.assertEqual(preview['deliveryStatus'], 'awaiting_confirmation')
        self.assertTrue(preview['awaitingAnswer'])
        self.assertEqual(preview['pendingFolder']['name'], 'StudyNotes')
        self.assertEqual(preview['pendingFolder']['rootPath'], str(self.projects_root))
        self.assertFalse((self.projects_root / 'StudyNotes').exists())

        token = preview['pendingFolder']['token']
        confirmed = self.work.enquire({
            'id': 'folder-confirm-1',
            'thread': GENERAL_CHAT,
            'text': 'Confirm folder StudyNotes',
            'confirmFolder': {'token': token, 'action': 'confirm'},
        })
        self.assertEqual(confirmed['deliveryStatus'], 'confirmed')
        self.assertTrue((self.projects_root / 'StudyNotes').is_dir())
        proj_id = confirmed['projectId']
        proj_path = confirmed['projectPath']
        self.assertEqual(proj_path, os.path.normcase(str((self.projects_root / 'StudyNotes').resolve())))

        # Replay confirmation with same token -> idempotent, reuses exact project ID.
        replay = self.work.call('confirm_project_folder', {'thread': GENERAL_CHAT, 'token': token, 'action': 'confirm'})
        self.assertTrue(replay['idempotentReplay'])
        self.assertEqual(replay['projectId'], proj_id)

        # Path traversal & symlink escapes refused with zero side effects.
        for bad in ('../escape', '/tmp/outside', 'CON', 'a/b'):
            res = self.work.enquire({
                'id': f'folder-bad-{bad}',
                'thread': GENERAL_CHAT,
                'text': f'Create a new project folder called {bad}',
            })
            self.assertEqual(res['deliveryStatus'], 'blocked')
        (self.projects_root / 'SymlinkTrap').symlink_to(self.root, target_is_directory=True)
        sym = self.work.enquire({
            'id': 'folder-sym',
            'thread': GENERAL_CHAT,
            'text': 'Create a new project folder called SymlinkTrap',
        })
        self.assertEqual(sym['deliveryStatus'], 'blocked')
        self.assertIn('symbolic link', sym['answer'])

        # Cancel flow creates nothing.
        pre2 = self.work.enquire({
            'id': 'folder-cancel-req',
            'thread': 'recent-folder-cancel',
            'text': 'Create a new project folder called CancelledProj',
        })
        self.assertEqual(pre2['deliveryStatus'], 'awaiting_confirmation')
        can = self.work.enquire({
            'id': 'folder-cancel-do',
            'thread': 'recent-folder-cancel',
            'text': 'cancel',
        })
        self.assertEqual(can['deliveryStatus'], 'cancelled')
        self.assertFalse((self.projects_root / 'CancelledProj').exists())

    def test_orchestra_workflow_from_conversation_reconciles_same_turn_with_review(self):
        proj_dir = self.projects_root / 'AppWork'
        proj_dir.mkdir()
        (proj_dir / 'app.py').write_text('value = 1\n')
        project_id = self.work.call('register', {'path': str(proj_dir)})['id']
        routes = {}
        for agent in ('codex', 'copilot', 'tester'):
            r = dict(project_id=project_id, agent_id=agent, conversation_id=f'{agent}-chat', run_id='r1')
            self.mail.open(r)
            routes[agent] = r
        self.work.call('save_orchestra_team', {
            'id': 'design-team',
            'project': project_id,
            'name': 'Core Team',
            'purpose': 'Build and review safely',
            'keywords': ['auth'],
            'roles': {'planning': 'codex', 'coding': 'codex', 'review': 'copilot', 'testing': 'tester'},
            'default': True,
        })
        with patch('discussion_session.DiscussionSessions') as provider:
            started = self.work.enquire({
                'id': 'orch-turn-1',
                'thread': 'project-appwork',
                'project': project_id,
                'text': '@team Core Team: Implement auth helper',
            })
            provider.assert_not_called()
        self.assertEqual(started['deliveryStatus'], 'waiting')
        wf_id = started['chatWorkflow']['workflowId']
        self.assertFalse(started['coordination']['traceCollapsed'])

        flow = Workflows(self.store)
        row = flow.get(wf_id)
        for outcome, edit_file_content in [
            ('ready', None),          # planning -> development
            ('ready', 'value = 2\n'), # development -> review
            ('passed', None),         # review -> verification
            ('passed', None),         # verification -> completed
        ]:
            target_agent = row['target']['agent']
            route = routes[target_agent]
            if edit_file_content:
                (proj_dir / 'app.py').write_text(edit_file_content)
            cp = flow.checkpoint({**route, 'workflow_id': row['id'], 'stage_token': row['token'], 'paths': ['app.py']})
            row = flow.report({
                **route,
                'workflow_id': row['id'],
                'stage_token': row['token'],
                'checkpoint': cp['revision'],
                'outcome': outcome,
                'summary': f'{row["phase"]} {outcome}',
                'evidence': [f'app.py checked at {row["phase"]}'],
            })

        restarted = Workbench(AgentStore(self.store.folder))
        snap = restarted.snapshot()
        raw_turn = next(t for t in snap['chatViews']['project-appwork']['turns'] if t['id'] == started['id'])
        turn = next(t for t in snap['enquiries'] if t['id'] == started['id'])
        self.assertEqual(raw_turn['result']['deliveryStatus'], 'replied')
        self.assertEqual(turn['deliveryStatus'], 'replied')
        self.assertIn('Core Team', turn['answer'])
        self.assertIn('review (copilot, passed)', turn['answer'])
        self.assertIn('verification (tester, passed)', turn['answer'])
        self.assertTrue(turn['coordination']['traceCollapsed'])
        self.assertEqual(len(turn['coordination']['trace']), 4)

    def test_dog_bridge_reuses_calibrated_hermes_routing(self):
        case = fixture.ContinuityTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        case.bridge.agent_store_root = self.root / 'bridge-isolated' / 'agents'
        store = native_store(case.bridge)
        store.setting('hub_routing', {'coordinator': 'codex', 'setupComplete': True, 'roles': {'personal_assistant': 'hermes'}})
        case.bridge.chat = ChatController(case.bridge, store.folder / 'conversations.sqlite3', shared_general=True, paper_planes=store.db)
        folder = store.folder.parent / 'Projects' / 'General tasks'
        folder.mkdir(parents=True, exist_ok=True)
        store.allow_root(folder)
        proj_id = store.register({'project_path': str(folder), 'project_name': 'General tasks'})['id']
        hermes = dict(project_id=proj_id, agent_id='hermes', conversation_id='bubble-hermes', run_id='r1')
        Mailbox(store).open(hermes)
        res = case.bridge.discuss_result({'text': 'Which School 42 projects remain?', 'conversationScope': 'open', 'operationId': 'bubble-s42'})
        self.assertEqual(res['deliveryStatus'], 'waiting')
        self.assertEqual(case.calls, [])


if __name__ == '__main__':
    unittest.main()
