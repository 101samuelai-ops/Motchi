"""Tests for shared idle-agent wake capabilities, Antigravity/Codex/Claude/DeepSeek/Hermes routing, concurrency, and durability."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_mailbox import Mailbox
from agent_mcp import Connection
from agent_store import AgentStore
import agent_wake
from agent_wake import AgentWake, build_wake_instruction, capabilities as wake_capabilities
from chat_controller import ChatController
from chat_runtime import GENERAL_CHAT
from workbench import Workbench


class AgentWakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.proj_dir = self.root / 'repo'
        self.proj_dir.mkdir()
        self.store = AgentStore(self.root / 'state')
        self.work = Workbench(self.store)
        self.project = self.work.call('register', {'path': str(self.proj_dir)})['id']
        self.mail = Mailbox(self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def _open_box(self, agent, conv, run='run-1'):
        route = {'project_id': self.project, 'agent_id': agent, 'conversation_id': conv, 'run_id': run}
        box_id = self.mail.open(route)['id']
        return route, box_id

    def _send_from_user(self, target_box, text, op_id):
        draft = self.work.call('draft', {
            'id': op_id,
            'text': text,
            'target': {'kind': 'mailbox', 'id': target_box, 'label': 'Target', 'project': self.project},
        })
        claimed = self.work.call('claim', {'id': draft['id'], 'revision': draft['revision']})
        return self.work.call('send_mailbox', {'draft': claimed})

    def test_capability_matrix_covers_supported_and_unsupported_agents(self):
        caps_darwin = {c['agent']: c for c in wake_capabilities({'sessions': [], 'observedSessions': []}, platform='darwin')}
        self.assertTrue(caps_darwin['antigravity']['wakeSupported'])
        self.assertTrue(caps_darwin['antigravity']['liveVerified'])
        self.assertEqual(caps_darwin['antigravity']['qualificationStatus'], 'live_verified_macos')
        self.assertEqual(caps_darwin['antigravity']['wakeMechanism'], 'native_local_service')
        self.assertTrue(caps_darwin['codex']['wakeSupported'])
        self.assertFalse(caps_darwin['codex']['liveVerified'])
        self.assertEqual(caps_darwin['codex']['qualificationStatus'], 'host_contract_only')
        self.assertTrue(caps_darwin['claude']['wakeSupported'])
        self.assertFalse(caps_darwin['claude']['liveVerified'])
        self.assertEqual(caps_darwin['claude']['qualificationStatus'], 'plugin_contract_conditional')
        self.assertTrue(caps_darwin['deepseek']['wakeSupported'])
        self.assertFalse(caps_darwin['deepseek']['liveVerified'])
        self.assertFalse(caps_darwin['hermes']['wakeSupported'])
        self.assertTrue(caps_darwin['hermes']['needsSeparateAdapter'])
        self.assertEqual(caps_darwin['hermes']['qualificationStatus'], 'unavailable_needs_adapter')
        for obs in ('opencode', 'pi'):
            self.assertFalse(caps_darwin[obs]['wakeSupported'])
            self.assertEqual(caps_darwin[obs]['qualificationStatus'], 'unverified_observer_only')
            self.assertTrue(caps_darwin[obs]['needsSeparateAdapter'])
        for coop in ('claude-desktop', 'copilot', 'cursor', 'kimi-desktop', 'trae', 'qoder', 'zcode', 'qwen'):
            self.assertFalse(caps_darwin[coop]['wakeSupported'])
            self.assertTrue(caps_darwin[coop]['needsSeparateAdapter'])

        caps_linux = {c['agent']: c for c in wake_capabilities({}, platform='linux')}
        self.assertFalse(caps_linux['antigravity']['liveVerified'])
        self.assertEqual(caps_linux['antigravity']['qualificationStatus'], 'host_contract_unverified_linux')

        caps_win = {c['agent']: c for c in wake_capabilities({}, platform='win32')}
        self.assertFalse(caps_win['antigravity']['wakeSupported'])
        self.assertFalse(caps_win['antigravity']['platformSupported'])

    def test_antigravity_idle_wake_end_to_end_and_conversation_return(self):
        ag_uuid = '11111111-1111-4111-8111-111111111111'
        ag_route, _ag_box = self._open_box('antigravity', ag_uuid, 'orch-ag')

        # Also plant an unrelated queued plane in a separate project to prove it stays untouched by synthetic runs.
        other_dir = self.root / 'other-repo'
        other_dir.mkdir()
        other_project = self.work.call('register', {'path': str(other_dir)})['id']
        other_box = self.mail.open({'project_id': other_project, 'agent_id': 'antigravity', 'conversation_id': '22222222-2222-4222-8222-222222222222', 'run_id': 'other-run'})['id']
        untouched_sender = {'project_id': other_project, 'agent_id': 'codex', 'conversation_id': 'codex-orig', 'run_id': 'r0'}
        self.mail.open(untouched_sender)
        untouched_plane = self.mail.send({
            **untouched_sender, 'to': other_box, 'operation_id': 'keep-real-plane',
            'text': 'Unrelated queued plane must stay intact',
        })

        # Originating Motchi Workbench conversation delegates to Antigravity (via chat_workbench.enquiry -> chat_handoff.send)
        turn = self.work.enquire({
            'id': 'gen-ag-1', 'thread': GENERAL_CHAT, 'project': self.project,
            'text': 'Ask antigravity to inspect wake flow',
        })
        self.assertEqual(turn['answer'], 'Waiting for Antigravity…')
        self.assertEqual(turn['deliveryStatus'], 'waiting')

        # First host snapshot while Antigravity is idle (`reachable: None` from list_sessions!)
        snap = self.work.snapshot({
            'sessions': [{
                'id': f'antigravity:{ag_uuid}',
                'client': 'antigravity',
                'project': str(self.proj_dir),
                'state': 'idle',
                'reachable': None,
            }],
        })
        actions = [a for a in snap['wakeActions'] if a['conversation'] == ag_uuid]
        self.assertEqual(len(actions), 1)
        action = actions[0]
        self.assertEqual(action['session_id'], f'antigravity:{ag_uuid}')
        self.assertEqual(action['adapter'], 'native_local_service')
        self.assertIn(self.project, action['text'])
        self.assertIn(ag_uuid, action['text'])
        self.assertIn('orch-ag', action['text'])
        self.assertIn(action['plane_id'], action['text'])
        self.assertEqual(action['text'], build_wake_instruction(self.project, ag_uuid, 'orch-ag', action['plane_id']))

        # Claim -> native send -> record receipt -> separated state `wake_requested`
        self.work.call('claim_wake', {
            'plane_id': action['plane_id'],
            'session_id': action['session_id'],
            'adapter': action['adapter'],
        })
        self.work.call('wake_receipt', {
            'plane_id': action['plane_id'],
            'receipt': {'id': 'native-msg-ag-1', 'state': 'queued'},
        })
        snap_req = self.work.snapshot({})
        turn_req = snap_req['chatViews'][GENERAL_CHAT]['turns'][-1]
        enq_req = next(e for e in snap_req['enquiries'] if e['id'] == turn_req['id'])
        self.assertEqual(turn_req['answer'], 'Waiting for Antigravity…')
        self.assertEqual(turn_req['result']['chatHandoff']['wakeStatus'], 'wake_requested')
        self.assertEqual(enq_req['chatHandoff']['wakeStatus'], 'wake_requested')

        # Routine wake does not re-queue a second wake or noisy island popup
        snap2 = self.work.snapshot({
            'sessions': [{'id': f'antigravity:{ag_uuid}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None}],
        })
        self.assertEqual([a for a in snap2['wakeActions'] if a['plane_id'] == action['plane_id']], [])

        # Agent reads, acknowledges, and replies via Motchi Link with reply_to
        inbox = self.mail.read(ag_route)
        self.assertEqual([m['id'] for m in inbox], [action['plane_id']])
        self.mail.acknowledge({**ag_route, 'message_id': action['plane_id']})
        snap_ack = self.work.snapshot({})
        ack_row = next(w for w in snap_ack['wakes'] if w['planeId'] == action['plane_id'])
        self.assertEqual(ack_row['status'], 'agent_acknowledged')
        self.assertEqual(snap_ack['chatViews'][GENERAL_CHAT]['turns'][-1]['result']['chatHandoff']['wakeStatus'], 'agent_acknowledged')
        ack_enq = next(e for e in snap_ack['enquiries'] if e['id'] == turn_req['id'])
        self.assertEqual(ack_enq['chatHandoff']['wakeStatus'], 'agent_acknowledged')

        reply = self.mail.send({
            **ag_route, 'reply_to': action['plane_id'], 'operation_id': 'ag-reply-1',
            'text': 'Antigravity verified wake and finished task.',
        })
        snap_done = self.work.snapshot({})
        done_row = next(w for w in snap_done['wakes'] if w['planeId'] == action['plane_id'])
        self.assertEqual(done_row['status'], 'result')
        self.assertEqual(done_row['replyPlaneId'], reply['id'])
        self.assertEqual(done_row['replyBody'], 'Antigravity verified wake and finished task.')

        answered_turn = snap_done['chatViews'][GENERAL_CHAT]['turns'][-1]
        answered_enq = next(e for e in snap_done['enquiries'] if e['id'] == turn_req['id'])
        self.assertEqual(answered_turn['answer'], 'Antigravity reported:\n\nAntigravity verified wake and finished task.')
        self.assertEqual(answered_turn['result']['deliveryStatus'], 'replied')
        self.assertEqual(answered_turn['result']['chatHandoff']['wakeStatus'], 'result')
        self.assertEqual(answered_enq['deliveryStatus'], 'replied')
        self.assertEqual(answered_enq['chatHandoff']['wakeStatus'], 'result')

        # Unrelated queued plane kept exact ID & queued status
        with self.store.connect() as c:
            kept = c.execute('SELECT id, status FROM paper_planes WHERE id=?', (untouched_plane['id'],)).fetchone()
        self.assertEqual((kept['id'], kept['status']), (untouched_plane['id'], 'queued'))

    def test_codex_claude_deepseek_and_hermes_route_rules(self):
        _, codex_box = self._open_box('codex', '33333333-3333-4333-8333-333333333333', 'r-cx')
        _, claude_box = self._open_box('claude', '44444444-4444-4444-8444-444444444444', 'r-cl')
        _, deepseek_box = self._open_box('deepseek', 'session-5555', 'r-ds')
        hermes_route, hermes_box = self._open_box('hermes', 'hermes-main', 'r-hm')

        p_cx = self._send_from_user(codex_box, 'Run Codex check', 'op-cx')
        p_cl = self._send_from_user(claude_box, 'Run Claude check', 'op-cl')
        p_ds = self._send_from_user(deepseek_box, 'Run DeepSeek check', 'op-ds')
        p_hm = self._send_from_user(hermes_box, 'Ask Hermes inbox', 'op-hm')

        snap = self.work.snapshot({
            'sessions': [
                {'id': '33333333-3333-4333-8333-333333333333', 'client': 'codex', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': True},
                {'id': '44444444-4444-4444-8444-444444444444', 'client': 'claude', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': False, 'reason': 'Claude plugin not loaded'},
                {'id': 'deepseek:session-5555', 'client': 'deepseek', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': True},
            ],
            'observedSessions': [
                {'id': 'hermes-main', 'source': 'hermes', 'cwd': str(self.proj_dir), 'state': 'idle'},
            ],
        })
        by_plane = {w['planeId']: w for w in snap['wakes']}
        action_ids = {a['plane_id'] for a in snap['wakeActions']}
        self.assertIn(p_cx['id'], action_ids)
        self.assertIn(p_ds['id'], action_ids)
        self.assertEqual(by_plane[p_cl['id']]['status'], 'failure')
        self.assertEqual(by_plane[p_cl['id']]['failureKind'], 'offline')
        self.assertEqual(by_plane[p_hm['id']]['status'], 'failure')
        self.assertEqual(by_plane[p_hm['id']]['failureKind'], 'unsupported_provider')
        self.assertIn('Motchi Link mailbox', by_plane[p_hm['id']]['recommendedAction'])

        # Once Claude plugin checks in, it becomes eligible on next snapshot (no attempts made yet).
        snap_cl_ok = self.work.snapshot({
            'sessions': [
                {'id': '44444444-4444-4444-8444-444444444444', 'client': 'claude', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': True},
            ],
        })
        self.assertIn(p_cl['id'], {a['plane_id'] for a in snap_cl_ok['wakeActions']})

        # Even if Hermes has no wake adapter, manual cooperative pickup & reply still reaches `result`.
        self.mail.acknowledge({**hermes_route, 'message_id': p_hm['id']})
        self.mail.send({**hermes_route, 'reply_to': p_hm['id'], 'operation_id': 'hm-reply', 'text': 'Hermes manual pickup succeeded.'})
        snap_hm_done = self.work.snapshot({})
        self.assertEqual(next(w for w in snap_hm_done['wakes'] if w['planeId'] == p_hm['id'])['status'], 'result')

    def test_concurrent_claims_and_restart_during_claiming_never_replay(self):
        ag_id = '66666666-6666-4666-8666-666666666666'
        _, box = self._open_box('antigravity', ag_id, 'run-c')
        plane = self._send_from_user(box, 'Check concurrency', 'op-conc')
        sessions = [{'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None}]
        snap = self.work.snapshot({'sessions': sessions})
        action = next(a for a in snap['wakeActions'] if a['plane_id'] == plane['id'])

        wins, errors = [], []
        barrier = threading.Barrier(6)
        owner = f'pid:{os.getpid()}:host-live'

        def racer():
            barrier.wait()
            try:
                wins.append(AgentWake(self.store, boot_token=owner).claim(
                    action['plane_id'], action['session_id'], action['adapter'], now=1000.0,
                ))
            except ValueError as err:
                errors.append(str(err))

        threads = [threading.Thread(target=racer) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(wins), 1)
        self.assertEqual(len(errors), 5)

        # Concurrent snapshot from another process while host owner is alive & within lease keeps `claiming` intact!
        concurrent_reader = AgentWake(AgentStore(self.store.folder), boot_token=f'pid:{os.getpid()}:concurrent-reader')
        mid_flight = concurrent_reader.reconcile({'sessions': sessions}, now=1005.0)
        self.assertEqual(mid_flight['wakeActions'], [])
        self.assertEqual(next(w for w in mid_flight['wakes'] if w['planeId'] == plane['id'])['status'], 'claiming')

        # After conservative durable lease expires (or owning host PID dies), row recovers to `uncertain` without auto-replay!
        reconciled = concurrent_reader.reconcile({'sessions': sessions}, now=1035.0)
        self.assertEqual(reconciled['wakeActions'], [])
        row = next(w for w in reconciled['wakes'] if w['planeId'] == plane['id'])
        self.assertEqual(row['status'], 'failure')
        self.assertEqual(row['failureKind'], 'uncertain')
        self.assertEqual(row['attempts'], 1)
        # Re-reconciling still refuses auto-retry.
        self.assertEqual(concurrent_reader.reconcile({'sessions': sessions}, now=1040.0)['wakeActions'], [])

        # Simulate dead PID crash during claiming -> immediate recovery even before lease expiry!
        _, box2 = self._open_box('antigravity', '66666666-6666-4666-8666-666666666667', 'run-c2')
        plane2 = self._send_from_user(box2, 'Check dead PID crash', 'op-conc-2')
        sess2 = [{'id': 'antigravity:66666666-6666-4666-8666-666666666667', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None}]
        snap2 = concurrent_reader.reconcile({'sessions': sess2}, now=1045.0)
        act2 = next(a for a in snap2['wakeActions'] if a['plane_id'] == plane2['id'])
        AgentWake(self.store, boot_token='pid:99999999:crashed').claim(act2['plane_id'], act2['session_id'], act2['adapter'], now=1045.0)
        crashed = concurrent_reader.reconcile({'sessions': sess2}, now=1046.0)
        self.assertEqual(next(w for w in crashed['wakes'] if w['planeId'] == plane2['id'])['failureKind'], 'uncertain')

    def test_active_turn_waits_for_idle_and_skips_if_picked_up_during_turn(self):
        cx_id = '77777777-7777-4777-8777-777777777777'
        route, box = self._open_box('codex', cx_id, 'r-active')
        p1 = self._send_from_user(box, 'First queued item', 'op-active-1')
        p2 = self._send_from_user(box, 'Second queued item', 'op-active-2')

        # Active running turn -> waits without interrupting!
        running = [{'id': cx_id, 'client': 'codex', 'project': str(self.proj_dir), 'state': 'running', 'reachable': True}]
        snap = self.work.snapshot({'sessions': running})
        self.assertEqual(snap['wakeActions'], [])
        for pid in (p1['id'], p2['id']):
            self.assertEqual(next(w for w in snap['wakes'] if w['planeId'] == pid)['status'], 'waiting_idle')

        # Agent picks up p1 during its active turn before becoming idle
        self.mail.acknowledge({**route, 'message_id': p1['id']})

        # Turn finishes -> idle -> ONLY p2 is woken (p1 is already agent_acknowledged!)
        idle = [{'id': cx_id, 'client': 'codex', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': True}]
        snap_idle = self.work.snapshot({'sessions': idle})
        self.assertEqual([a['plane_id'] for a in snap_idle['wakeActions']], [p2['id']])

    def test_approvals_limits_wrong_project_refusal_and_turn_end_without_ack(self):
        ag_id = '88888888-8888-4888-8888-888888888888'
        _, box = self._open_box('antigravity', ag_id, 'r-guard')
        plane = self._send_from_user(box, 'Guarded task', 'op-guard')

        # Wrong project folder -> must never substitute another project's cascade
        wrong_proj = [{'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.root / 'other'), 'state': 'idle', 'reachable': None}]
        snap_wrong = self.work.snapshot({'sessions': wrong_proj})
        self.assertEqual(snap_wrong['wakeActions'], [])
        self.assertEqual(snap_wrong['wakes'][0]['failureKind'], 'offline')

        # Pending native approval blocks without substituting
        right_sess = [{'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None}]
        snap_appr = self.work.snapshot({
            'sessions': right_sess,
            'approvals': [{'id': 'perm-1', 'kind': 'permission', 'sessionId': f'antigravity:{ag_id}'}],
        })
        self.assertEqual(snap_appr['wakeActions'], [])
        self.assertEqual(snap_appr['wakes'][0]['failureKind'], 'approval_required')

        # Exhausted quota blocks without switching models/providers
        snap_limit = self.work.snapshot({
            'sessions': right_sess,
            'quotas': [{'vendor': 'antigravity', 'name': 'Quota', 'usedPercent': 100, 'status': 'exhausted'}],
        })
        self.assertEqual(snap_limit['wakeActions'], [])
        self.assertEqual(snap_limit['wakes'][0]['failureKind'], 'account_limit')

        # Once clear -> ready -> claim -> wake_requested -> turn ends without ack -> explicit failure notice
        snap_ready = self.work.snapshot({'sessions': right_sess})
        self.assertEqual(len(snap_ready['wakeActions']), 1)
        self.work.call('claim_wake', {
            'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_local_service',
        })
        self.work.call('wake_receipt', {'plane_id': plane['id'], 'receipt': {'id': 'm-ag-2', 'state': 'started'}})
        done_no_ack = self.work.call('wake_receipt', {'plane_id': plane['id'], 'receipt': {'id': 'm-ag-2', 'state': 'done'}})
        self.assertEqual(done_no_ack['status'], 'failure')
        self.assertEqual(done_no_ack['failureKind'], 'turn_ended_without_ack')
        # Preserves original queued row in paper_planes
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT status FROM paper_planes WHERE id=?', (plane['id'],)).fetchone()[0], 'queued')

    def test_real_linked_git_worktree_matches_and_missing_or_unrelated_provenance_rejected(self):
        env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE')}
        main_repo = self.root / 'git-main'
        linked_wt = self.root / 'git-linked-wt'
        unrelated_repo = self.root / 'git-unrelated'
        main_repo.mkdir()
        unrelated_repo.mkdir()
        subprocess.run(['git', '-C', str(main_repo), 'init'], check=True, capture_output=True, env=env)
        subprocess.run(['git', '-C', str(main_repo), 'config', 'user.email', 'test@example.com'], check=True, capture_output=True, env=env)
        subprocess.run(['git', '-C', str(main_repo), 'config', 'user.name', 'Test'], check=True, capture_output=True, env=env)
        (main_repo / 'README.md').write_text('hello\n', encoding='utf-8')
        subprocess.run(['git', '-C', str(main_repo), 'add', 'README.md'], check=True, capture_output=True, env=env)
        subprocess.run(['git', '-C', str(main_repo), 'commit', '-m', 'init'], check=True, capture_output=True, env=env)
        subprocess.run(['git', '-C', str(main_repo), 'worktree', 'add', '-b', 'wt-branch', str(linked_wt)], check=True, capture_output=True, env=env)

        subprocess.run(['git', '-C', str(unrelated_repo), 'init'], check=True, capture_output=True, env=env)

        git_project = self.work.call('register', {'path': str(main_repo)})['id']
        ag_uuid = '99999999-9999-4999-8999-999999999999'
        box = self.mail.open({'project_id': git_project, 'agent_id': 'antigravity', 'conversation_id': ag_uuid, 'run_id': 'orch-wt'})['id']
        draft = self.work.call('draft', {'id': 'op-wt', 'text': 'Inspect linked worktree', 'target': {'kind': 'mailbox', 'id': box, 'label': 'AG', 'project': git_project}})
        claimed = self.work.call('claim', {'id': draft['id'], 'revision': draft['revision']})
        plane = self.work.call('send_mailbox', {'draft': claimed})

        # Missing session project provenance -> MUST reject
        snap_missing = self.work.snapshot({'sessions': [{'id': f'antigravity:{ag_uuid}', 'client': 'antigravity', 'state': 'idle', 'reachable': None}]})
        self.assertEqual([a for a in snap_missing['wakeActions'] if a['plane_id'] == plane['id']], [])

        # Unrelated git repository -> MUST reject
        snap_other = self.work.snapshot({'sessions': [{'id': f'antigravity:{ag_uuid}', 'client': 'antigravity', 'project': str(unrelated_repo), 'state': 'idle', 'reachable': None}]})
        self.assertEqual([a for a in snap_other['wakeActions'] if a['plane_id'] == plane['id']], [])

        # Confirmed linked git worktree (shares git common dir with main_repo) -> MUST match & wake!
        snap_linked = self.work.snapshot({'sessions': [{'id': f'antigravity:{ag_uuid}', 'client': 'antigravity', 'project': str(linked_wt), 'state': 'idle', 'reachable': None}]})
        matched = [a for a in snap_linked['wakeActions'] if a['plane_id'] == plane['id']]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]['session_id'], f'antigravity:{ag_uuid}')

    def test_two_process_workbench_claim_rechecks_eligibility_and_rejects_stale_or_wrong_receipts(self):
        ag_id = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa'
        _, box = self._open_box('antigravity', ag_id, 'r-2proc')
        plane = self._send_from_user(box, 'Two process fixture task', 'op-2proc')

        # Unknown / missing / unverified session states MUST NEVER wake
        for bad_state in (None, '', 'unknown', 'unverified'):
            snap_bad = self.work.snapshot({'sessions': [{'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.proj_dir), **({'state': bad_state} if bad_state is not None else {}), 'reachable': None}]})
            self.assertEqual(snap_bad['wakeActions'], [])
            self.assertEqual(next(w for w in snap_bad['wakes'] if w['planeId'] == plane['id'])['failureKind'], 'unknown_state')

        # Run two real Workbench Python subprocesses with distinct host owners
        script = str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts/workbench.py')
        live_sessions = [{'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None}]

        def wb_call(method, params, host_owner):
            env = {**os.environ, 'MOTCHI_WORKBENCH_TEST_ROOT': str(self.root / 'state'), 'MOTCHI_HOST_OWNER': host_owner}
            proc = subprocess.run(
                [sys.executable, script, '--test'],
                input=json.dumps({'method': method, 'params': params}).encode('utf-8'),
                capture_output=True, check=True, env=env,
            )
            res = json.loads(proc.stdout.decode('utf-8'))
            return res

        # 1. Receipt before claim MUST fail
        before_claim = wb_call('wake_receipt', {'plane_id': plane['id'], 'receipt': {'id': 'm-early', 'state': 'queued'}}, f'pid:{os.getpid()}:wb1')
        self.assertIn('error', before_claim)

        # 2. Subprocess #1 snapshots idle so row enters `queued`, then stale claim (`running` right before claim) MUST fail without incrementing attempts
        snap_ready = wb_call('snapshot', {'sessions': live_sessions}, f'pid:{os.getpid()}:wb1')
        self.assertIn(plane['id'], [a['plane_id'] for a in snap_ready['result']['wakeActions']])
        stale_claim = wb_call('claim_wake', {
            'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_local_service',
            'sessions': [{'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'running', 'reachable': None}],
        }, f'pid:{os.getpid()}:wb1')
        self.assertIn('error', stale_claim)
        self.assertEqual(self.work.wake.get(plane['id'])['attempts'], 0)
        self.assertEqual(self.work.wake.get(plane['id'])['status'], 'queued')

        # 3. Genuine idle claim by subprocess #1 succeeds cleanly
        ok_claim = wb_call('claim_wake', {
            'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_local_service',
            'sessions': live_sessions,
        }, f'pid:{os.getpid()}:wb1')
        self.assertNotIn('error', ok_claim)
        self.assertEqual(ok_claim['result']['status'], 'claiming')

        # 4. Concurrent subprocess #2 snapshot does NOT break active claim, and concurrent claim by #2 fails
        snap_wb2 = wb_call('snapshot', {'sessions': live_sessions}, f'pid:{os.getpid()}:wb2')
        self.assertEqual(next(w for w in snap_wb2['result']['wakes'] if w['planeId'] == plane['id'])['status'], 'claiming')
        claim_wb2 = wb_call('claim_wake', {
            'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_local_service',
            'sessions': live_sessions,
        }, f'pid:{os.getpid()}:wb2')
        self.assertIn('error', claim_wb2)

        # 5. Wrong owner / wrong session / wrong adapter receipts MUST fail
        wrong_owner = wb_call('wake_receipt', {'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_local_service', 'receipt': {'id': 'm-1', 'state': 'queued'}}, f'pid:{os.getpid()}:wb2')
        self.assertIn('error', wrong_owner)
        wrong_sess = wb_call('wake_receipt', {'plane_id': plane['id'], 'session_id': 'antigravity:wrong-id', 'adapter': 'native_local_service', 'receipt': {'id': 'm-1', 'state': 'queued'}}, f'pid:{os.getpid()}:wb1')
        self.assertIn('error', wrong_sess)
        wrong_adp = wb_call('wake_receipt', {'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_desktop_ipc_or_daemon_queue', 'receipt': {'id': 'm-1', 'state': 'queued'}}, f'pid:{os.getpid()}:wb1')
        self.assertIn('error', wrong_adp)

        # 6. Exact owner + identity records `wake_requested`, then rejects mismatched message ID
        ok_rec = wb_call('wake_receipt', {'plane_id': plane['id'], 'session_id': f'antigravity:{ag_id}', 'adapter': 'native_local_service', 'receipt': {'id': 'm-1', 'state': 'queued'}}, f'pid:{os.getpid()}:wb1')
        self.assertEqual(ok_rec['result']['status'], 'wake_requested')
        wrong_msg = wb_call('wake_receipt', {'plane_id': plane['id'], 'receipt': {'id': 'm-other', 'state': 'done'}}, f'pid:{os.getpid()}:wb1')
        self.assertIn('error', wrong_msg)

    def test_provenance_grants_pre_upgrade_isolation_and_no_starvation_behind_250_results(self):
        ag_id = 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb'
        _, ag_box = self._open_box('antigravity', ag_id, 'r-prov')
        other_sender = {'project_id': self.project, 'agent_id': 'copilot', 'conversation_id': 'cp-sender', 'run_id': 'r-sx'}
        self.mail.open(other_sender)

        # 1. Pre-upgrade / agent-to-agent planes without wake grant: stay visible & untouched at unattended startup!
        pre_upgrade = self.mail.send({**other_sender, 'to': ag_box, 'operation_id': 'pre-upgrade-1', 'text': 'Pre-upgrade agent mail'})
        with self.store.connect() as c:
            c.execute("INSERT INTO workbench_queue VALUES('pre-draft',?,?,1,'queued','{}',?)", (
                json.dumps({'kind': 'mailbox', 'id': ag_box, 'label': 'AG', 'project': self.project}),
                'Pre-upgrade pending workbench mail',
                time.time(),
            ))

        # 2. Authorized Workbench workflow IS enrolled (`authorized_workflow`), whereas raw agent-to-agent is NOT
        codex_id = 'cccccccc-cccc-4ccc-8ccc-cccccccccccc'
        self._open_box('codex', codex_id, 'r-wf-dev')
        self._open_box('claude', 'dddddddd-dddd-4ddd-8ddd-dddddddddddd', 'r-wf-rev')
        self._open_box('deepseek', 'session-wf-test', 'r-wf-test')
        self.work.call('configure_routing', {
            'coordinator': 'codex',
            'roles': {'coding': 'codex', 'review': 'claude', 'testing': 'deepseek'},
            'sessions': [],
        })
        wf = self.work.call('start_workflow', {'id': 'wf-auth-1', 'project': self.project, 'text': 'Build authorized feature', 'sessions': []})
        self.assertEqual(wf['status'], 'awaiting_report')

        sess_list = [
            {'id': f'antigravity:{ag_id}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None},
            {'id': codex_id, 'client': 'codex', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': True},
        ]
        snap_unattended = self.work.snapshot({'sessions': sess_list})
        # Pre-upgrade plane NOT woken, NOT given a wake row, still visible in planes & untouched `queued`!
        self.assertNotIn(pre_upgrade['id'], {a['plane_id'] for a in snap_unattended['wakeActions']})
        self.assertNotIn(pre_upgrade['id'], {w['planeId'] for w in snap_unattended['wakes']})
        self.assertIn(pre_upgrade['id'], {p['id'] for p in snap_unattended['planes']})
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT status FROM paper_planes WHERE id=?', (pre_upgrade['id'],)).fetchone()[0], 'queued')
        # Authorized workflow plane IS woken!
        self.assertIn(wf['receipt']['id'], {a['plane_id'] for a in snap_unattended['wakeActions']})

        # 3. Explicit enrollment activates wake for the previously un-enrolled queued plane
        self.work.call('enroll_wake', {'plane_id': pre_upgrade['id']})
        snap_enrolled = self.work.snapshot({'sessions': sess_list})
        self.assertIn(pre_upgrade['id'], {a['plane_id'] for a in snap_enrolled['wakeActions']})

        # 4. Starvation guard: insert 250 newer historical `replied` planes; older enrolled queued plane still wakes!
        with self.store.connect() as c:
            future = time.time() + 1000.0
            for i in range(250):
                pid = f'plane:hist-{i:03d}'
                c.execute('INSERT INTO paper_planes VALUES(?,?,?,?,?,?,?,?,?,?,?)', (
                    pid, f'hist-op-{i}', self.project, 'mailbox:user', ag_box,
                    f'Historical {i}', None, 0, f'dig-{i}', 'replied', future + i,
                ))
                c.execute('INSERT INTO paper_plane_wakes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
                    pid, self.project, 'antigravity', ag_id, 'r-prov', ag_box, 'mailbox:user', f'hist-op-{i}',
                    None, None, 'result', None, '{}', None, '', '', None, 'done', 0, None, None, future + i, future + i,
                ))
        snap_starv = self.work.snapshot({'sessions': sess_list})
        self.assertIn(pre_upgrade['id'], {a['plane_id'] for a in snap_starv['wakeActions']})

    def test_updated_linked_reply_after_blocker_updates_chat_handoff_and_clears_transient_reasons(self):
        ag_uuid = 'eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee'
        ag_route, _ = self._open_box('antigravity', ag_uuid, 'orch-upd')
        turn = self.work.enquire({
            'id': 'gen-upd-1', 'thread': GENERAL_CHAT, 'project': self.project,
            'text': 'Ask antigravity to complete review fixes',
        })
        self.assertEqual(turn['deliveryStatus'], 'waiting')

        # First put wake into transient `waiting_idle` (populates wakeReason)
        running_sess = [{'id': f'antigravity:{ag_uuid}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'running', 'reachable': None}]
        snap_wait = self.work.snapshot({'sessions': running_sess})
        handoff_wait = snap_wait['chatViews'][GENERAL_CHAT]['turns'][-1]['result']['chatHandoff']
        self.assertEqual(handoff_wait['wakeStatus'], 'waiting_idle')
        self.assertTrue(handoff_wait.get('wakeReason'))
        plane_id = handoff_wait['messageId']

        # Agent first returns a blocker reply linked with `reply_to`
        blocker = self.mail.send({
            **ag_route, 'reply_to': plane_id, 'operation_id': 'ag-blocker-1',
            'text': 'Blocker: switched back to Neon; please switch to Hydrogen High.',
        })
        snap_blocker = self.work.snapshot({})
        t1 = snap_blocker['chatViews'][GENERAL_CHAT]['turns'][-1]
        self.assertEqual(t1['answer'], 'Antigravity reported:\n\nBlocker: switched back to Neon; please switch to Hydrogen High.')
        self.assertEqual(t1['result']['deliveryStatus'], 'replied')
        self.assertEqual(t1['result']['chatHandoff']['replyId'], blocker['id'])
        self.assertNotIn('wakeReason', t1['result']['chatHandoff'])
        self.assertNotIn('wakeAction', t1['result']['chatHandoff'])
        self.assertNotIn('wakeFailure', t1['result']['chatHandoff'])

        # Later, same agent sends an updated final reply on the SAME original receipt (`reply_to=plane_id`)
        time.sleep(0.01)
        updated = self.mail.send({
            **ag_route, 'reply_to': plane_id, 'operation_id': 'ag-final-2',
            'text': 'Fixed all 4 findings on Hydrogen High and all tests pass.',
        })
        snap_updated = self.work.snapshot({})
        t2 = snap_updated['chatViews'][GENERAL_CHAT]['turns'][-1]
        enq2 = next(e for e in snap_updated['enquiries'] if e['id'] == t2['id'])
        self.assertEqual(t2['answer'], 'Antigravity reported:\n\nFixed all 4 findings on Hydrogen High and all tests pass.')
        self.assertEqual(enq2['answer'], 'Antigravity reported:\n\nFixed all 4 findings on Hydrogen High and all tests pass.')
        self.assertEqual(t2['result']['chatHandoff']['replyId'], updated['id'])
        self.assertEqual(t2['result']['chatHandoff']['wakeStatus'], 'result')
        self.assertNotIn('wakeReason', t2['result']['chatHandoff'])
        self.assertNotIn('wakeAction', t2['result']['chatHandoff'])
        self.assertNotIn('wakeFailure', t2['result']['chatHandoff'])
        wake_done = next(w for w in snap_updated['wakes'] if w['planeId'] == plane_id)
        self.assertEqual(wake_done['replyPlaneId'], updated['id'])
        self.assertEqual(wake_done['replyBody'], 'Fixed all 4 findings on Hydrogen High and all tests pass.')

    def test_durable_long_idle_session_delivers_beyond_five_minute_lease_without_renewing_lease(self):
        ag_uuid = 'ffffffff-ffff-4fff-8fff-ffffffffffff'
        ag_route, ag_box = self._open_box('antigravity', ag_uuid, 'orch-long-idle')
        # First active wake automatically records durable exact-session enrollment for wake-supported Antigravity.
        p1 = self._send_from_user(ag_box, 'Initial turn', 'op-long-1')
        sessions = [{'id': f'antigravity:{ag_uuid}', 'client': 'antigravity', 'project': str(self.proj_dir), 'state': 'idle', 'reachable': None}]
        snap1 = self.work.snapshot({'sessions': sessions})
        self.assertEqual(len(snap1['wakeSessions']), 1)
        self.assertEqual(snap1['wakeSessions'][0]['conversation'], ag_uuid)

        # Simulate cooperative 5-minute mailbox lease having expired hours ago (>300s).
        stale_expires = time.time() - 7200.0
        with self.store.connect() as c:
            c.execute('UPDATE agent_mailboxes SET expires=? WHERE id=?', (stale_expires, ag_box))

        # Motchi user send + long-idle wake STILL succeed because exact session is durably enrolled, live, and idle,
        # while the agent's cooperative mailbox lease (`agent_mailboxes.expires`) MUST remain untouched!
        # Also verify Workbench exact recipient selection after cooperative lease expiry (`wakeSessions` + `enquire`).
        snap_before_send = self.work.snapshot({'sessions': sessions})
        self.assertEqual([m for m in snap_before_send['mailboxes'] if m['id'] == ag_box], [])
        self.assertEqual(snap_before_send['wakeSessions'][0]['mailbox_id'], ag_box)

        p2 = self._send_from_user(snap_before_send['wakeSessions'][0]['mailbox_id'], 'Long-idle morning follow-up', 'op-long-2')
        with self.store.connect() as c:
            kept_expires = c.execute('SELECT expires FROM agent_mailboxes WHERE id=?', (ag_box,)).fetchone()[0]
        self.assertAlmostEqual(kept_expires, stale_expires, places=3)

        # Workbench chat handoff (`enquire`) selects the exact enrolled mailbox recipient even after cooperative lease expiry.
        handoff_turn = self.work.enquire({
            'id': 'gen-long-idle-1', 'thread': GENERAL_CHAT, 'project': self.project,
            'text': 'Ask antigravity to inspect the latest build logs',
        })
        self.assertEqual(handoff_turn['deliveryStatus'], 'waiting')
        self.assertEqual(handoff_turn['chatHandoff']['recipient'], ag_box)

        snap2 = self.work.snapshot({'sessions': sessions})
        act2 = next((a for a in snap2['wakeActions'] if a['plane_id'] == p2['id']), None)
        self.assertIsNotNone(act2)
        self.assertTrue(act2['longIdleEnrolled'])
        claimed = self.work.wake.claim(act2['plane_id'], act2['session_id'], act2['adapter'], now=time.time())
        self.assertEqual(claimed['status'], 'claiming')

        # AcceptanceUncertain failure wrapped by native transport must stay `uncertain` and never retry.
        uncertain = self.work.wake.record_receipt(
            act2['plane_id'],
            {'state': 'refused', 'reason': 'AcceptanceUncertain'},
            session_id=act2['session_id'],
            adapter=act2['adapter'],
            now=time.time(),
        )
        self.assertEqual(uncertain['status'], 'failure')
        self.assertEqual(uncertain['failureKind'], 'uncertain')
        self.assertNotIn(act2['plane_id'], {a['plane_id'] for a in self.work.snapshot({'sessions': sessions})['wakeActions']})

        # Revoking exact-session wake enrollment immediately restores 5-minute cooperative lease enforcement:
        # already-queued planes fail closed as `expired_mailbox` and new user sends are refused as offline.
        p3 = self._send_from_user(ag_box, 'Queued right before revoke', 'op-long-3')
        self.work.call('revoke_wake_session', {
            'project_id': self.project, 'agent_id': 'antigravity',
            'conversation_id': ag_uuid, 'run_id': 'orch-long-idle',
        })
        snap3 = self.work.snapshot({'sessions': sessions})
        self.assertNotIn(p3['id'], {a['plane_id'] for a in snap3['wakeActions']})
        w3 = next(w for w in snap3['wakes'] if w['planeId'] == p3['id'])
        self.assertEqual(w3['status'], 'failure')
        self.assertEqual(w3['failureKind'], 'expired_mailbox')
        with self.assertRaises(ValueError):
            self.work.wake.claim(p3['id'], ag_uuid, 'antigravity', now=time.time())
        with self.assertRaises(ValueError):
            self._send_from_user(ag_box, 'Post-revoke send must be refused', 'op-long-4')

    def test_cooperative_and_unenrolled_sessions_stay_capped_at_five_minute_lease(self):
        # Cooperative provider without native wake (`hermes`) never qualifies for long-idle enrollment.
        _, hermes_box = self._open_box('hermes', 'hermes-long', 'r-hm-long')
        stale_expires = time.time() - 600.0
        with self.store.connect() as c:
            c.execute('UPDATE agent_mailboxes SET expires=? WHERE id=?', (stale_expires, hermes_box))

        with self.assertRaises(ValueError):
            self.work.call('enroll_wake_session', {
                'project_id': self.project, 'agent_id': 'hermes',
                'conversation_id': 'hermes-long', 'run_id': 'r-hm-long',
            })
        with self.assertRaises(ValueError):
            self._send_from_user(hermes_box, 'Should fail after expiry', 'op-hm-expired')

        # Un-enrolled wake-supported provider (`antigravity`) that was never enrolled also stays capped at 5 minutes.
        un_uuid = '12121212-1212-4121-8121-121212121212'
        _, un_box = self._open_box('antigravity', un_uuid, 'r-unenrolled')
        with self.store.connect() as c:
            c.execute('UPDATE agent_mailboxes SET expires=? WHERE id=?', (stale_expires, un_box))
        with self.assertRaises(ValueError):
            self._send_from_user(un_box, 'Un-enrolled send fails after expiry', 'op-un-expired')


if __name__ == '__main__':
    unittest.main()
