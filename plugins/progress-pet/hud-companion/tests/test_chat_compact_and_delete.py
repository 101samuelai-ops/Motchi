"""Isolated regressions for on-demand /compact (Hub + bubble) and sidebar Delete chat."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))

from agent_mailbox import Mailbox
from agent_store import AgentStore, native_store
from chat_controller import ChatController
from chat_runtime import ChatStore, GENERAL_CHAT
from workbench import Workbench
import test_discussion_continuity as fixture


class ChatCompactAndDeleteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = AgentStore(self.root / 'agents')
        self.work = Workbench(self.store)
        self.chat = ChatStore(self.store.folder / 'conversations.sqlite3', shared_general=True, paper_planes=self.store.db)

    def _seed_turn(self, thread, idx, question=None, answer=None, *, result=None):
        q = question or f'Short turn {idx}'
        row = self.chat.begin(thread, f'req-{thread}-{idx}', q)
        payload = result if result is not None else {'text': answer or f'Short answer {idx}'}
        self.chat.finish(row['id'], payload, replay={'question': q, 'context': {'scope': 'general'}})
        return row['id']

    def test_hub_on_demand_compact_below_threshold_preserves_recent_archive_and_scope(self):
        # 6 short turns (~60 tokens total, well below 2000-token auto threshold).
        for i in range(6):
            self._seed_turn(GENERAL_CHAT, i, f'Decision {i}: keep SQLite', f'Recorded decision {i}')
        for i in range(6):
            self._seed_turn('other-recent', i, f'Other {i}', f'Other ans {i}')

        prompts = []

        class FakeSession:
            def __init__(self, *args, **kwargs):
                pass
            def close(self):
                pass
            def answer(self, key, prompt, context, schema, **kwargs):
                prompts.append((key, prompt))
                if key.startswith('memo:'):
                    return json.dumps({'text': 'Decisions: keep SQLite across decisions 0 and 1.'})
                return json.dumps({'intent': 'answer', 'scope': 'general', 'projectId': None,
                                   'text': 'Following memo: SQLite is kept.', 'details': [],
                                   'nextStep': '', 'caveat': '', 'evidence': [], 'priorities': []})

        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            # Trigger via /compact through enquire (must handle locally without creating a turn or Paper Plane).
            res = self.work.enquire({'id': 'cmd-compact-1', 'thread': GENERAL_CHAT, 'text': '  /compact  '})
        self.assertEqual(res['status'], 'compacted')
        self.assertEqual(res['compactedTurns'], 2)
        self.assertEqual(res['localCommand'], '/compact')
        self.assertEqual(len(prompts), 1)
        self.assertIn('Decision 0', prompts[0][1])

        # Verify /compact did not persist as a chat_turns row and kept archive/recent/other threads intact.
        view = self.chat.view(GENERAL_CHAT)
        self.assertEqual(view['memo'], 'Decisions: keep SQLite across decisions 0 and 1.')
        self.assertEqual([t['question'] for t in view['turns']], [f'Short turn {i}' if False else f'Decision {i}: keep SQLite' for i in range(2, 6)])
        self.assertEqual(len(self.chat.archive(GENERAL_CHAT)), 6)
        self.assertEqual(self.chat.view('other-recent')['memo'], '')
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0], 0)

        # Restart and ask a follow-up: subsequent turn receives stored memo and uses it.
        restarted = Workbench(AgentStore(self.store.folder))
        prompts.clear()
        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            follow = restarted.enquire({'id': 'after-compact', 'thread': GENERAL_CHAT, 'text': 'Which DB did we decide on?'})
        self.assertEqual(follow['answer'], 'Following memo: SQLite is kept.')
        self.assertIn('Decisions: keep SQLite across decisions 0 and 1.', prompts[0][1])

    def test_compact_nothing_eligible_and_pending_handoff_preservation(self):
        # Fewer than 5 turns -> nothing older to compact.
        for i in range(4):
            self._seed_turn('short-chat', i)
        with patch('discussion_session.DiscussionSessions') as provider:
            empty_res = self.work.call('chat_compact', {'thread': 'short-chat'})
            provider.assert_not_called()
        self.assertEqual(empty_res['status'], 'nothing_eligible')

        # Oldest turn is a pending Paper Plane handoff -> must be preserved, nothing compacted.
        self._seed_turn('pending-chat', 0, 'Ask Hermes', 'Waiting for Hermes…', result={'text': 'Waiting for Hermes…', 'deliveryStatus': 'waiting'})
        for i in range(1, 6):
            self._seed_turn('pending-chat', i)
        with patch('discussion_session.DiscussionSessions') as provider:
            pending_res = self.work.call('chat_compact', {'thread': 'pending-chat'})
            provider.assert_not_called()
        self.assertEqual(pending_res['status'], 'nothing_eligible')
        self.assertEqual(len(self.chat.archive('pending-chat')), 6)

    def test_compact_failure_recovery_preserves_existing_memo_and_turns(self):
        for i in range(6):
            self._seed_turn('fail-chat', i)
        # First compact succeeds and saves an initial memo.
        class OkSession:
            def __init__(self, *args, **kwargs): pass
            def close(self): pass
            def answer(self, *args, **kwargs):
                return json.dumps({'text': 'Initial durable memo'})

        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', OkSession):
            ok = self.work.call('chat_compact', {'thread': 'fail-chat'})
        self.assertEqual(ok['status'], 'compacted')

        # Add 1 more turn so another older turn becomes eligible, then fail summarization.
        self._seed_turn('fail-chat', 6)

        class FailSession:
            def __init__(self, *args, **kwargs): pass
            def close(self): pass
            def answer(self, *args, **kwargs):
                raise TimeoutError('provider timeout')

        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', FailSession):
            failed = self.work.call('chat_compact', {'thread': 'fail-chat'})
        self.assertEqual(failed['status'], 'failed')
        self.assertIn('unavailable', failed['text'].lower())
        reloaded = ChatStore(self.store.folder / 'conversations.sqlite3', shared_general=True).view('fail-chat')
        self.assertEqual(reloaded['memo'], 'Initial durable memo')
        self.assertTrue(reloaded['compressionIssue'])
        self.assertEqual(len(self.chat.archive('fail-chat')), 7)

        # Retry succeeds cleanly and clears compressionIssue.
        with patch('shutil.which', return_value='/fixture/codex'), patch('discussion_session.DiscussionSessions', OkSession):
            recovered = self.work.call('chat_compact', {'thread': 'fail-chat'})
        self.assertEqual(recovered['status'], 'compacted')
        self.assertEqual(recovered['chat']['compressionIssue'], '')

    def test_shared_bubble_compact_reuses_runtime_and_preserves_general_and_scoped_threads(self):
        case = fixture.ContinuityTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        case.bridge.agent_store_root = self.root / 'bubble-agents'
        store = native_store(case.bridge)
        case.bridge.chat = ChatController(case.bridge, store.folder / 'conversations.sqlite3', shared_general=True, paper_planes=store.db)
        for i in range(6):
            r = case.bridge.chat.store.begin(GENERAL_CHAT, f'b-gen-{i}', f'Bubble Q{i}')
            case.bridge.chat.store.finish(r['id'], {'text': f'Bubble A{i}'})
        for i in range(6):
            r = case.bridge.chat.store.begin('scoped-bubble-chat', f'b-sc-{i}', f'Scoped Q{i}')
            case.bridge.chat.store.finish(r['id'], {'text': f'Scoped A{i}'})

        class FakeSession:
            def __init__(self, *args, **kwargs):
                self.active = False
            def close(self): pass
            def answer(self, *args, **kwargs):
                return json.dumps({'text': 'Bubble compacted Q0 and Q1 cleanly.'})

        with patch('discussion_session.DiscussionSessions', FakeSession):
            case.bridge.codex = '/fixture/codex'
            res = case.bridge.discuss_result({'text': '/compact', 'conversationScope': 'open', 'operationId': 'op-bubble-compact'})
        self.assertEqual(res['status'], 'compacted')
        self.assertEqual(res['compactedTurns'], 2)
        view = case.bridge.chat.store.view('general')
        self.assertEqual(view['memo'], 'Bubble compacted Q0 and Q1 cleanly.')
        self.assertEqual(case.bridge.chat.store.view('scoped-bubble-chat')['memo'], '')
        with patch('discussion_session.DiscussionSessions', FakeSession):
            scoped_res = case.bridge.discuss_result({'text': '/compact', 'conversationScope': 'chat', 'selection': 'scoped-bubble-chat', 'operationId': 'op-bubble-scoped'})
        self.assertEqual(scoped_res['status'], 'compacted')
        self.assertEqual(case.bridge.chat.store.view('scoped-bubble-chat')['memo'], 'Bubble compacted Q0 and Q1 cleanly.')
        self.assertEqual(len(case.bridge.chat.store.archive('general')), 6)
        self.assertNotIn('/compact', [t['question'] for t in case.bridge.chat.store.archive('general')])
        self.assertEqual(case.calls, [])

    def test_delete_chat_removes_only_target_chat_keeps_project_other_chats_and_receipts(self):
        proj_dir = self.root / 'Projects' / 'SampleProj'
        proj_dir.mkdir(parents=True)
        proj = self.work.call('register', {'path': str(proj_dir)})
        proj_id = proj['id']
        hermes = dict(project_id=proj_id, agent_id='hermes', conversation_id='h1', run_id='r1')
        Mailbox(self.store).open(hermes)
        user_route = self.work.user_route(proj_id)
        Mailbox(self.store).open(user_route)
        sent = Mailbox(self.store).send({**user_route, 'to': Mailbox(self.store).identity(hermes)[0], 'operation_id': 'keep-receipt', 'text': 'Keep me'})

        self._seed_turn(GENERAL_CHAT, 0, 'Keep General')
        self._seed_turn('proj-chat-a', 0, 'Delete Project Chat A')
        self._seed_turn('proj-chat-b', 0, 'Keep Project Chat B')
        self._seed_turn('recent-chat-x', 0, 'Delete Recent Chat X')

        # Active running turn guard blocks deletion.
        running = self.chat.begin('proj-chat-a', 'active-run', 'Running question')
        with self.assertRaisesRegex(ValueError, 'Wait for the current answer'):
            self.work.call('chat_clear', {'thread': 'proj-chat-a'})
        self.chat.finish(running['id'], {'text': 'Done'})

        # Delete proj-chat-a and recent-chat-x; verify project, other chats, and receipt survive reload.
        self.work.call('chat_clear', {'thread': 'proj-chat-a'})
        self.work.call('chat_clear', {'thread': 'recent-chat-x'})

        reloaded = Workbench(AgentStore(self.store.folder)).snapshot()
        self.assertEqual([p['id'] for p in reloaded['projects']], [proj_id])
        self.assertEqual([t['question'] for t in reloaded['chatViews'][GENERAL_CHAT]['turns']], ['Keep General'])
        self.assertEqual([t['question'] for t in reloaded['chatViews']['proj-chat-b']['turns']], ['Keep Project Chat B'])
        self.assertEqual(reloaded['chatViews']['proj-chat-a']['turns'], [])
        self.assertEqual(reloaded['chatViews']['recent-chat-x']['turns'], [])
        self.assertTrue(any(p['id'] == sent['id'] for p in reloaded['planes']))

    def test_frontend_sidebar_delete_and_compact_wiring_present(self):
        nav = (Path(__file__).resolve().parents[1] / 'upstream-overlay/WorkbenchNavigation.tsx').read_text(encoding='utf-8')
        wb = (Path(__file__).resolve().parents[1] / 'upstream-overlay/Workbench.tsx').read_text(encoding='utf-8')
        bubble = (Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts/dialog.html').read_text(encoding='utf-8')
        self.assertIn('aria-label={`Chat actions for ${chat.title}`}', nav)
        self.assertNotIn('nav-chat-delete-btn', nav)
        self.assertIn('ctx-ring-center', nav)
        self.assertIn('Permanently delete', nav)
        self.assertIn('chatAction?: (action: SidebarChatAction) => void;', nav)
        self.assertIn('call("chat_compact"', wb)
        self.assertIn('Delete “${deleteTarget?.title', wb)
        self.assertIn("trimmedText.toLowerCase()==='/compact'", bubble)
        self.assertIn("action:'compactChat'", bubble)


if __name__ == '__main__':
    unittest.main()
