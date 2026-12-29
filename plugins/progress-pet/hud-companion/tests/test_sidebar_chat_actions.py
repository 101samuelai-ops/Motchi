"""Isolated tests for sidebar chat metadata, project move, branch without replay, archive, deletion, and centered rings."""
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))

from agent_mailbox import Mailbox
from agent_store import AgentStore
from chat_runtime import ChatStore, GENERAL_CHAT
from workbench import Workbench


class SidebarChatActionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = AgentStore(self.root / 'agents')
        self.work = Workbench(self.store)
        self.chat = ChatStore(self.store.folder / 'conversations.sqlite3', shared_general=True, paper_planes=self.store.db)
        self.proj_a_dir = self.root / 'Projects' / 'Alpha'
        self.proj_b_dir = self.root / 'Projects' / 'Beta'
        self.proj_a_dir.mkdir(parents=True)
        self.proj_b_dir.mkdir(parents=True)
        self.proj_a = self.work.call('register', {'path': str(self.proj_a_dir)})['id']
        self.proj_b = self.work.call('register', {'path': str(self.proj_b_dir)})['id']

    def _turn(self, thread, idx, question=None, answer=None, *, result=None, replay=None):
        q = question or f'Question {idx}'
        row = self.chat.begin(thread, f'req-{thread}-{idx}', q)
        self.chat.finish(row['id'], result or {'text': answer or f'Answer {idx}'}, replay=replay)
        return row['id']

    def test_rename_pin_unread_move_archive_persist_across_reload(self):
        self._turn(GENERAL_CHAT, 0, 'General question')
        self._turn('chat-recent-1', 0, 'Initial title', 'Initial answer')
        self._turn('chat-keep', 0, 'Neighbor chat', 'Neighbor answer')

        self.work.call('chat_meta', {
            'thread': 'chat-recent-1',
            'title': 'Renamed Workspace Chat',
            'pinned': True,
            'unread': True,
            'projectId': self.proj_a,
        })

        # Reload Workbench on same sqlite store -> metadata survives restart cleanly.
        reloaded = Workbench(AgentStore(self.store.folder)).snapshot()
        meta = reloaded['chatViews']['chat-recent-1']['meta']
        self.assertEqual(meta['title'], 'Renamed Workspace Chat')
        self.assertTrue(meta['pinned'])
        self.assertTrue(meta['unread'])
        self.assertFalse(meta['archived'])
        self.assertEqual(meta['projectId'], self.proj_a)

        # Move to project B, mark read, archive, then unarchive -> neighbor & folders stay intact.
        self.work.call('chat_meta', {'thread': 'chat-recent-1', 'projectId': self.proj_b, 'unread': False, 'archived': True})
        snap2 = Workbench(AgentStore(self.store.folder)).snapshot()
        meta2 = snap2['chatViews']['chat-recent-1']['meta']
        self.assertEqual(meta2['projectId'], self.proj_b)
        self.assertFalse(meta2['unread'])
        self.assertTrue(meta2['archived'])
        self.assertEqual([t['question'] for t in snap2['chatViews']['chat-recent-1']['turns']], ['Initial title'])
        self.assertEqual([t['question'] for t in snap2['chatViews']['chat-keep']['turns']], ['Neighbor chat'])

        # Unlink back to Recent Chats and unarchive cleanly.
        self.work.call('chat_meta', {'thread': 'chat-recent-1', 'projectId': '', 'archived': False})
        snap3 = Workbench(AgentStore(self.store.folder)).snapshot()
        self.assertEqual(snap3['chatViews']['chat-recent-1']['meta']['projectId'], '')
        self.assertFalse(snap3['chatViews']['chat-recent-1']['meta']['archived'])

        # Legacy / non-project actions must leave projectId unset (None), distinct from explicit unlink ('').
        self._turn('legacy-proj-chat', 0, 'Legacy project turn', 'Legacy answer')
        before_legacy = Workbench(AgentStore(self.store.folder)).snapshot()
        self.assertIsNone(before_legacy['chatViews']['legacy-proj-chat']['meta']['projectId'])

        self.work.call('chat_meta', {'thread': 'legacy-proj-chat', 'title': 'Renamed Legacy', 'pinned': True, 'unread': True, 'archived': True})
        after_nonproj = Workbench(AgentStore(self.store.folder)).snapshot()
        legacy_meta = after_nonproj['chatViews']['legacy-proj-chat']['meta']
        self.assertEqual(legacy_meta['title'], 'Renamed Legacy')
        self.assertTrue(legacy_meta['pinned'])
        self.assertIsNone(legacy_meta['projectId'])

        # Explicit empty projectId records explicit unlink (''), distinct from missing project metadata (None).
        self.work.call('chat_meta', {'thread': 'legacy-proj-chat', 'projectId': ''})
        after_unlink = Workbench(AgentStore(self.store.folder)).snapshot()
        self.assertEqual(after_unlink['chatViews']['legacy-proj-chat']['meta']['projectId'], '')

        # Older NOT NULL DEFAULT '' chat_meta schema migrates cleanly to nullable project_id.
        legacy_db = self.root / 'legacy_meta.sqlite3'
        with sqlite3.connect(legacy_db) as raw:
            raw.executescript('''
                CREATE TABLE chat_meta(
                    thread TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT '',
                    pinned INTEGER NOT NULL DEFAULT 0,
                    unread INTEGER NOT NULL DEFAULT 0,
                    archived INTEGER NOT NULL DEFAULT 0,
                    project_id TEXT NOT NULL DEFAULT '',
                    updated REAL NOT NULL DEFAULT 0
                );
                INSERT INTO chat_meta(thread, title, project_id) VALUES('untouched-legacy', 'Keep Proj', '');
                INSERT INTO chat_meta(thread, title, project_id) VALUES('explicit-proj', 'In Alpha', 'p1');
            ''')
        migrated = ChatStore(legacy_db, shared_general=True)
        self.assertIsNone(migrated.meta('untouched-legacy')['projectId'])
        self.assertEqual(migrated.meta('explicit-proj')['projectId'], 'p1')

        # General Chat preserves pinned identity: refuse archiving or linking to a project.
        with self.assertRaises(ValueError):
            self.work.call('chat_meta', {'thread': GENERAL_CHAT, 'archived': True})
        with self.assertRaises(ValueError):
            self.work.call('chat_meta', {'thread': GENERAL_CHAT, 'projectId': self.proj_a})

    def test_branch_chat_copies_context_without_replaying_prior_actions_or_receipts(self):
        hermes = dict(project_id=self.proj_a, agent_id='hermes', conversation_id='h1', run_id='r1')
        Mailbox(self.store).open(hermes)
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'setupComplete': True,
            'roles': {'personal_assistant': 'hermes'},
            'sessions': [{'id': 'codex-1', 'client': 'codex', 'reachable': True}],
        })
        self.work.call('chat_meta', {'thread': 'orig-chat', 'title': 'Original thread', 'projectId': self.proj_a})
        self._turn(
            'orig-chat',
            0,
            'Which School 42 projects remain?',
            'Hermes reported: cub3D remains.',
            result={
                'text': 'Hermes reported: cub3D remains.',
                'deliveryStatus': 'replied',
                'chatHandoff': {'project': self.proj_a, 'agent': 'Hermes', 'sender': 'motchi', 'recipient': 'hermes'},
                'pendingFolder': {'token': 'tok-1', 'name': 'Evil'},
            },
            replay={'question': 'Which School 42 projects remain?', 'context': {'scope': 'project'}},
        )

        branched = self.work.call('chat_branch', {'thread': 'orig-chat'})
        branch_id = branched['thread']
        self.assertNotEqual(branch_id, 'orig-chat')
        self.assertEqual(branched['meta']['title'], 'Original thread (branch)')
        self.assertEqual(branched['meta']['projectId'], self.proj_a)
        self.assertEqual(len(branched['turns']), 1)
        b_turn = branched['turns'][0]
        self.assertEqual(b_turn['answer'], 'Hermes reported: cub3D remains.')
        self.assertFalse(b_turn['regenerable'])
        self.assertNotIn('chatHandoff', b_turn['result'])
        self.assertNotIn('pendingFolder', b_turn['result'])
        self.assertNotIn('deliveryStatus', b_turn['result'])
        self.assertEqual(b_turn['result']['branchedFrom'], 'orig-chat')
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0], 0)

        # Invalid projectId on chat_branch must fail before creating any partial turns or metadata.
        with self.assertRaises(ValueError):
            self.work.call('chat_branch', {'thread': 'orig-chat', 'newThread': 'partial-branch-fail', 'projectId': 'missing-proj-id'})
        with self.chat.connect() as c:
            self.assertIsNone(c.execute('SELECT 1 FROM chat_memory WHERE thread=?', ('partial-branch-fail',)).fetchone())
            self.assertIsNone(c.execute('SELECT 1 FROM chat_turns WHERE thread=?', ('partial-branch-fail',)).fetchone())
            self.assertIsNone(c.execute('SELECT 1 FROM chat_meta WHERE thread=?', ('partial-branch-fail',)).fetchone())

        # Branching explicitly linked or legacy-project chat assigns project_id atomically.
        with self.assertRaises(ValueError):
            self.chat.set_meta('orig-chat', title='   ')
        atomic = self.work.call('chat_branch', {'thread': 'orig-chat', 'newThread': 'atomic-proj-branch', 'projectId': self.proj_b})
        self.assertEqual(atomic['thread'], 'atomic-proj-branch')
        self.assertEqual(atomic['meta']['projectId'], self.proj_b)

    def test_delete_clears_chat_meta_preserves_general_folders_neighbors_and_receipts(self):
        hermes = dict(project_id=self.proj_a, agent_id='hermes', conversation_id='h1', run_id='r1')
        Mailbox(self.store).open(hermes)
        user_route = self.work.user_route(self.proj_a)
        Mailbox(self.store).open(user_route)
        plane = Mailbox(self.store).send({**user_route, 'to': Mailbox(self.store).identity(hermes)[0], 'operation_id': 'keep-op', 'text': 'Keep'})

        self.work.call('chat_meta', {'thread': 'del-me', 'title': 'Delete target', 'pinned': True, 'projectId': self.proj_a})
        self._turn('del-me', 0, 'To delete')
        self._turn('keep-me', 0, 'Keep neighbor')

        # Active turn guard blocks delete.
        active = self.chat.begin('del-me', 'active-op', 'In progress')
        with self.assertRaisesRegex(ValueError, 'Wait for the current answer'):
            self.work.call('chat_clear', {'thread': 'del-me'})
        self.chat.finish(active['id'], {'text': 'Finished'})

        self.work.call('chat_clear', {'thread': 'del-me'})
        reloaded = Workbench(AgentStore(self.store.folder)).snapshot()
        self.assertEqual(reloaded['chatViews']['del-me']['turns'], [])
        self.assertEqual(reloaded['chatViews']['del-me']['meta']['title'], '')
        self.assertEqual([t['question'] for t in reloaded['chatViews']['keep-me']['turns']], ['Keep neighbor'])
        self.assertEqual(sorted(p['id'] for p in reloaded['projects']), sorted([self.proj_a, self.proj_b]))
        self.assertTrue(any(p['id'] == plane['id'] for p in reloaded['planes']))

    def test_ui_components_have_swipe_right_three_dot_menu_and_centered_context_ring(self):
        nav = (Path(__file__).resolve().parents[1] / 'upstream-overlay/WorkbenchNavigation.tsx').read_text(encoding='utf-8')
        swipe = (Path(__file__).resolve().parents[1] / 'upstream-overlay/sidebar-swipe.ts').read_text(encoding='utf-8')
        wb = (Path(__file__).resolve().parents[1] / 'upstream-overlay/Workbench.tsx').read_text(encoding='utf-8')
        css = (Path(__file__).resolve().parents[1] / 'upstream-overlay/workbench.css').read_text(encoding='utf-8')

        # Centered percentage inside ring and no separate label column.
        self.assertIn('className={`ctx-ring-center ${labelClass}`}', nav)
        self.assertNotIn('ctx-ring-label', nav)
        self.assertNotIn('ctx-ring-label', css)

        # Swipe right gestures + horizontal scroll trackpad + inertia lock + cleanup guards.
        for token in ('beginPointerSwipe', 'movePointerSwipe', 'shouldCommitPointerSwipe', 'stepWheelSwipe', 'resetWheelSwipeState', 'onPointerDown', 'onTouchStart', 'onWheel'):
            self.assertIn(token, nav)
        for token in ('SWIPE_COMMIT_PX', 'SWIPE_REVEAL_PX', 'TRACKPAD_COMMIT_DELTA', 'w.locked = true'):
            self.assertIn(token, swipe)
        self.assertIn('onAction({ type: "delete", chat })', nav)

        # Reference three-dot menu grouping & live Open in new window native/web routing + originating-window streams.
        for label in ('Rename', 'Pin', 'Mark as unread', 'Project', 'Branch chat', 'Copy', 'Open in new window', 'Archive', 'Permanently delete'):
            self.assertIn(label, nav)
        self.assertNotIn('aria-disabled="true"', nav)
        self.assertNotIn('Single window', nav)
        self.assertIn('motchi.workbench.open_window', wb)
        self.assertIn('currentWindowLabel', wb)
        self.assertIn('listenCurrentWindow', wb)
        self.assertIn('hasExplicitProj', wb)
        self.assertIn('targetChat.projectId ? { projectId: targetChat.projectId } : {}', wb)
        self.assertIn('call("chat_meta"', wb)
        self.assertIn('call("chat_branch"', wb)

        motchi_rs = (Path(__file__).resolve().parents[1] / 'upstream-overlay/motchi.rs').read_text(encoding='utf-8')
        wb_rs = (Path(__file__).resolve().parents[1] / 'upstream-overlay/motchi_workbench.rs').read_text(encoding='utf-8')
        prep = (Path(__file__).resolve().parents[1] / 'prepare_upstream.py').read_text(encoding='utf-8')
        self.assertIn('motchi.workbench.open_window', motchi_rs)
        self.assertIn('WebviewWindowBuilder::new', motchi_rs)
        self.assertIn('"reused": reused', motchi_rs)
        self.assertIn('set_focus()', motchi_rs)
        self.assertIn('extract_target_window', wb_rs)
        self.assertIn('emit_to(&target_window, "motchi:enquiry"', wb_rs)
        self.assertIn('"motchi-chat-*"', prep)
        self.assertIn("'sidebar-swipe.ts'", prep)

    def test_real_swipe_handlers_behavior(self):
        node = shutil.which('node') or str(Path.home() / '.local/bin/node')
        if not Path(node).is_file():
            self.skipTest('Node runtime unavailable for TypeScript gesture harness')
        swipe_ts = (Path(__file__).resolve().parents[1] / 'upstream-overlay/sidebar-swipe.ts').resolve().as_uri()
        script = f"""
import assert from 'node:assert/strict';
import {{
  beginPointerSwipe,
  movePointerSwipe,
  resetWheelSwipeState,
  shouldCommitPointerSwipe,
  stepWheelSwipe,
}} from {json.dumps(swipe_ts)};

// 1. Short swipe reveals background without deleting.
const gShort = beginPointerSwipe(1, 100, 50);
const shortMove = movePointerSwipe(gShort, 130, 52);
assert.equal(shortMove.dragging, true);
assert.equal(shortMove.dragX, 30);
assert.equal(shouldCommitPointerSwipe(130 - gShort.startX, 52 - gShort.startY), false);

// 2. Vertical / diagonal scroll aborts cleanly and never triggers Delete.
const gDiag = beginPointerSwipe(2, 100, 50);
const diagMove = movePointerSwipe(gDiag, 120, 75);
assert.equal(diagMove.aborted, true);
assert.equal(diagMove.dragX, 0);
assert.equal(gDiag.aborted, true);

// 3. Leftward swipe never reveals Delete or commits.
const gLeft = beginPointerSwipe(3, 100, 50);
const leftMove = movePointerSwipe(gLeft, 20, 50);
assert.equal(leftMove.dragX, 0);
assert.equal(shouldCommitPointerSwipe(20 - gLeft.startX, 0), false);

// 4. Ordinary click (< reveal) never triggers Delete.
const gClick = beginPointerSwipe(4, 100, 50);
const clickMove = movePointerSwipe(gClick, 102, 51);
assert.equal(clickMove.dragX, 0);
assert.equal(shouldCommitPointerSwipe(2, 1), false);

// 5. Deliberate pointer/touch swipe commits once and Cancel leaves row intact at 0.
const gCommit = beginPointerSwipe(5, 100, 50);
const commitMove = movePointerSwipe(gCommit, 170, 52);
assert.equal(commitMove.dragging, true);
assert.equal(commitMove.dragX, 70);
assert.equal(shouldCommitPointerSwipe(170 - gCommit.startX, 52 - gCommit.startY), true);

// 6. Trackpad wheel: vertical scroll & left scroll ignored; deliberate commit resets dragX and locks momentum.
const w = {{ sum: 0, locked: false, committedAt: 0 }};
assert.equal(stepWheelSwipe(w, -10, 24, 1000).action, 'ignore');
assert.equal(stepWheelSwipe(w, 40, 0, 1010).action, 'ignore');
const s1 = stepWheelSwipe(w, -40, 0, 1020);
assert.equal(s1.action, 'update');
assert.equal(s1.dragX, 40);
const s2 = stepWheelSwipe(w, -40, 0, 1030);
assert.equal(s2.action, 'commit');
assert.equal(s2.dragX, 0);
assert.equal(s2.dragging, false);
// Momentum tail within the same gesture is locked without moving dragX or re-committing.
const mom1 = stepWheelSwipe(w, -65, 0, 1100);
assert.equal(mom1.action, 'locked');
assert.equal(mom1.dragX, 0);
const mom2 = stepWheelSwipe(w, -80, 0, 1250);
assert.equal(mom2.action, 'locked');
// Explicit unlock/reset after quiet period allows next deliberate swipe.
resetWheelSwipeState(w);
assert.equal(stepWheelSwipe(w, -80, 0, 2000).action, 'commit');
"""
        res = subprocess.run([node, '--input-type=module', '-e', script], capture_output=True, text=True, check=True)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_chat_export_and_compact_fork(self):
        self.work.call('chat_meta', {'thread': 'exp-chat', 'title': 'SQLite plan', 'projectId': self.proj_a})
        self._turn('exp-chat', 0, 'Compare SQLite vs Redis')
        self._turn('exp-chat', 1, 'Lock in SQLite event log')

        md = self.work.call('chat_export', {'thread': 'exp-chat', 'format': 'markdown'})
        self.assertEqual(md['format'], 'markdown')
        self.assertIn('# SQLite plan', md['text'])
        self.assertIn('Compare SQLite vs Redis', md['text'])

        comp = self.work.call('chat_export', {'thread': 'exp-chat', 'format': 'compact'})
        self.assertEqual(comp['format'], 'compact')
        self.assertIn('(compact summary)', comp['text'])
        self.assertIn('Lock in SQLite event log', comp['text'])

        cid = self.work.call('chat_export', {'thread': 'exp-chat', 'format': 'id'})
        self.assertEqual(cid['text'], 'exp-chat')

        with self.assertRaises(ValueError):
            self.work.call('chat_export', {'thread': 'exp-chat', 'format': 'xml'})

        compact_fork = self.work.call('chat_branch', {'thread': 'exp-chat', 'newThread': 'exp-compact-fork', 'mode': 'compact'})
        self.assertEqual(compact_fork['thread'], 'exp-compact-fork')
        self.assertEqual(compact_fork['turns'], [])
        self.assertIn('Lock in SQLite event log', compact_fork['memo'])
        self.assertIn('(compact fork)', compact_fork['meta']['title'])

        with self.assertRaises(ValueError):
            self.work.call('chat_branch', {'thread': 'exp-chat', 'newThread': 'bad-mode', 'mode': 'invalid'})


if __name__ == '__main__':
    unittest.main()
