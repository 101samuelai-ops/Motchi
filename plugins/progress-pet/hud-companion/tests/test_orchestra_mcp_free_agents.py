"""End-to-end tests for Orchestra team settings, MCP multi-agent tools, and free-agent Paper Plane handoffs."""
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import agent_mcp
import agent_store
import workbench


class OrchestraMcpFreeAgentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.project_dir = self.root / 'demo-project'
        self.project_dir.mkdir()
        (self.project_dir / 'app.py').write_text('print("v1")\n', encoding='utf-8')
        self.store = agent_store.AgentStore(self.root / 'store')
        self.wb = workbench.Workbench(self.store)

    def tearDown(self):
        self.tmp.cleanup()

    def test_free_and_paid_agents_mcp_mailboxes_and_paper_plane_round_trips(self):
        agents = [
            'codex', 'claude', 'claude-desktop', 'antigravity', 'hermes',
            'deepseek', 'qwen', 'opencode', 'cursor', 'copilot', 'gemini-free', 'ollama-local',
        ]
        conns = {ag: agent_mcp.Connection(self.store, ag, [str(self.project_dir)]) for ag in agents}
        proj_id = conns['hermes'].call('register_project', {'project_path': str(self.project_dir), 'project_name': 'Demo'})['id']
        mailboxes = {}
        for ag, conn in conns.items():
            caps = conn.call('get_capabilities', {})
            self.assertEqual(caps['agent_id'], ag)
            self.assertGreaterEqual(caps['tool_count'], 25)
            mailboxes[ag] = conn.call('open_mailbox', {'project_id': proj_id, 'conversation_id': f'chat-{ag}', 'run_id': f'run-{ag}'})

        visible = conns['deepseek'].call('list_mailboxes', {'project_id': proj_id})
        self.assertTrue(set(agents).issubset({m['agent'] for m in visible}))

        for idx, (sender, receiver) in enumerate([('deepseek', 'qwen'), ('hermes', 'claude'), ('antigravity', 'codex'), ('opencode', 'gemini-free')]):
            sent = conns[sender].call('send_paper_plane', {
                'project_id': proj_id, 'conversation_id': f'chat-{sender}', 'run_id': f'run-{sender}',
                'operation_id': f'op-send-{idx}', 'to': mailboxes[receiver]['id'],
                'text': f'Handoff {sender} -> {receiver}',
            })
            self.assertEqual(sent['status'], 'queued')
            inbox = conns[receiver].call('read_paper_planes', {'project_id': proj_id, 'conversation_id': f'chat-{receiver}', 'run_id': f'run-{receiver}'})
            self.assertTrue(any(m['id'] == sent['id'] for m in inbox))
            ack = conns[receiver].call('acknowledge_paper_plane', {
                'project_id': proj_id, 'conversation_id': f'chat-{receiver}', 'run_id': f'run-{receiver}', 'message_id': sent['id'],
            })
            self.assertEqual(ack['status'], 'received')
            reply = conns[receiver].call('send_paper_plane', {
                'project_id': proj_id, 'conversation_id': f'chat-{receiver}', 'run_id': f'run-{receiver}',
                'operation_id': f'op-reply-{idx}', 'reply_to': sent['id'], 'text': f'{sender}, done!',
            })
            self.assertEqual(reply['reply_to'], sent['id'])

    def test_orchestra_full_four_stage_free_agent_workflow_and_delete(self):
        agents = ['hermes', 'deepseek', 'qwen', 'opencode']
        conns = {ag: agent_mcp.Connection(self.store, ag, [str(self.project_dir)]) for ag in agents}
        proj_id = conns['hermes'].call('register_project', {'project_path': str(self.project_dir), 'project_name': 'Demo'})['id']
        for ag, conn in conns.items():
            conn.call('open_mailbox', {'project_id': proj_id, 'conversation_id': f'chat-{ag}', 'run_id': f'run-{ag}'})

        team = self.wb.call('save_orchestra_team', {
            'project': proj_id, 'id': 'free-dream-team', 'name': 'Free Dream Team',
            'purpose': 'Coordinate free/open agents', 'keywords': ['free', 'prototype'],
            'roles': {'planning': 'hermes', 'coding': 'deepseek', 'review': 'qwen', 'testing': 'opencode'},
            'default': True,
        })
        self.assertEqual(team['id'], 'free-dream-team')

        started = self.wb.call('coordinate_task', {'id': 'wf-free-1', 'project': proj_id, 'text': '@team Free Dream Team: Upgrade app.py'})
        wf = started['workflow']
        self.assertEqual((wf['phase'], wf['target']['agent']), ('planning', 'hermes'))

        cp1 = conns['hermes'].call('workflow_checkpoint', {'project_id': proj_id, 'conversation_id': 'chat-hermes', 'run_id': 'run-hermes', 'workflow_id': wf['id'], 'stage_token': wf['token'], 'paths': ['app.py']})
        r1 = conns['hermes'].call('report_workflow_stage', {'project_id': proj_id, 'conversation_id': 'chat-hermes', 'run_id': 'run-hermes', 'workflow_id': wf['id'], 'stage_token': wf['token'], 'checkpoint': cp1['revision'], 'outcome': 'ready', 'summary': 'Planned', 'evidence': ['app.py:1']})
        self.assertEqual((r1['phase'], r1['target']['agent']), ('development', 'deepseek'))

        (self.project_dir / 'app.py').write_text('print("v2")\n', encoding='utf-8')
        cp2 = conns['deepseek'].call('workflow_checkpoint', {'project_id': proj_id, 'conversation_id': 'chat-deepseek', 'run_id': 'run-deepseek', 'workflow_id': wf['id'], 'stage_token': r1['token'], 'paths': ['app.py']})
        r2 = conns['deepseek'].call('report_workflow_stage', {'project_id': proj_id, 'conversation_id': 'chat-deepseek', 'run_id': 'run-deepseek', 'workflow_id': wf['id'], 'stage_token': r1['token'], 'checkpoint': cp2['revision'], 'outcome': 'ready', 'summary': 'Implemented', 'evidence': ['app.py:1']})
        self.assertEqual((r2['phase'], r2['target']['agent']), ('review', 'qwen'))

        snap = conns['qwen'].call('read_review_snapshot', {'project_id': proj_id, 'conversation_id': 'chat-qwen', 'run_id': 'run-qwen', 'workflow_id': wf['id'], 'stage_token': r2['token'], 'path': 'app.py'})
        self.assertIn('v2', snap.get('text', ''))
        cp3 = conns['qwen'].call('workflow_checkpoint', {'project_id': proj_id, 'conversation_id': 'chat-qwen', 'run_id': 'run-qwen', 'workflow_id': wf['id'], 'stage_token': r2['token'], 'paths': ['app.py']})
        r3 = conns['qwen'].call('report_workflow_stage', {'project_id': proj_id, 'conversation_id': 'chat-qwen', 'run_id': 'run-qwen', 'workflow_id': wf['id'], 'stage_token': r2['token'], 'checkpoint': cp3['revision'], 'outcome': 'passed', 'summary': 'Reviewed', 'evidence': ['app.py:1']})
        self.assertEqual((r3['phase'], r3['target']['agent']), ('verification', 'opencode'))

        cp4 = conns['opencode'].call('workflow_checkpoint', {'project_id': proj_id, 'conversation_id': 'chat-opencode', 'run_id': 'run-opencode', 'workflow_id': wf['id'], 'stage_token': r3['token'], 'paths': ['app.py']})
        r4 = conns['opencode'].call('report_workflow_stage', {'project_id': proj_id, 'conversation_id': 'chat-opencode', 'run_id': 'run-opencode', 'workflow_id': wf['id'], 'stage_token': r3['token'], 'checkpoint': cp4['revision'], 'outcome': 'passed', 'summary': 'Verified', 'evidence': ['app.py:1']})
        self.assertEqual(r4['status'], 'completed')

        # Delete team cleans up both Orchestra and Project Group Chat sync
        self.wb.call('project_groups', {'op': 'delete_orchestra_team', 'projectId': proj_id, 'teamId': 'free-dream-team'})
        self.assertFalse(any(t['id'] == 'free-dream-team' for t in self.wb.orchestra.list()))

    def test_resilience_reserved_names_cascade_deletes_and_routing_caps(self):
        import os
        old_home = os.environ.get('HOME')
        os.environ['HOME'] = str(self.root)
        try:
            base = (self.root / 'Documents' / 'Motchi Hub').resolve()
            # 1. Windows reserved names, path traversal, and CJK display names stay contained
            p_con = self.wb.call('register', {'name': 'CON'})
            self.assertTrue(base in Path(p_con['path']).resolve().parents)
            self.assertNotEqual(Path(p_con['path']).name.upper(), 'CON')
            p_trav = self.wb.call('register', {'name': '../../evil'})
            self.assertTrue(base in Path(p_trav['path']).resolve().parents)
            p_cjk = self.wb.call('register', {'name': '我的项目 🚀'})
            self.assertTrue(base in Path(p_cjk['path']).resolve().parents)
            self.assertIn('我的项目', Path(p_cjk['path']).name)

            # 2. 1-agent group sync keeps coding != review so Orchestra saves cleanly
            self.wb.call('project_groups', {'op': 'create', 'projectId': p_cjk['id'], 'name': 'Solo', 'agents': ['codex']})
            solo = next(t for t in self.wb.orchestra.list() if t['project'] == p_cjk['id'] and t['id'] == 'solo')
            self.assertNotEqual(solo['roles']['coding'], solo['roles']['review'])

            # 3. Group delete cascades to Orchestra; project delete cascades to Orchestra teams
            self.wb.call('project_groups', {'op': 'delete', 'projectId': p_cjk['id'], 'teamId': 'solo'})
            self.assertFalse(any(t['project'] == p_cjk['id'] and t['id'] == 'solo' for t in self.wb.orchestra.list()))
            self.wb.call('save_orchestra_team', {
                'project': p_cjk['id'], 'id': 'cascade-t', 'name': 'Cascade',
                'purpose': 'Cascade check', 'keywords': [],
                'roles': {'planning': 'codex', 'coding': 'codex', 'review': 'claude', 'testing': 'hermes'},
                'default': True,
            })
            self.wb.call('project_groups', {'op': 'delete_project', 'projectId': p_cjk['id']})
            self.assertFalse(any(t['project'] == p_cjk['id'] for t in self.wb.orchestra.list()))

            # 4. configure_routing caps globalAgentsMd at <= 8000 and rejects invalid modes
            self.wb.call('configure_routing', {
                'executionMode': 'INVALID',
                'thinkingProfile': 'INVALID',
                'globalAgentsMd': 'x' * 20000,
                'voiceConfig': 'not-a-dict',
            })
            s = self.wb.routing.settings()
            self.assertEqual(s['executionMode'], 'smart_safety')
            self.assertEqual(s['thinkingProfile'], 'concise_senior')
            self.assertLessEqual(len(s['globalAgentsMd']), 8000)

            # 5. Friends share_folder blocks traversal and reserved Windows filenames
            acc = self.wb.call('hub_account', {'op': 'add_friend', 'name': 'SecTest', 'inviteCode': 'motchi-gh:sec:999'})
            fid = acc['friends'][0]['id']
            raw_acc = self.store.setting('hub_account')
            raw_acc['friends'][0]['messages'].append({
                'id': 'sec-msg-1', 'kind': 'share_folder', 'from': 'sec',
                'folderName': '../../EVIL_SHARE',
                'files': [{'name': '../../.bashrc', 'content': 'bad'}, {'name': 'CON', 'content': 'bad'}, {'name': 'ok.txt', 'content': 'ok'}],
                'status': 'pending',
            })
            self.store.setting('hub_account', raw_acc)
            self.wb.call('hub_account', {'op': 'respond_handoff', 'friendId': fid, 'messageId': 'sec-msg-1', 'decision': 'accept'})
            self.assertFalse((self.root / 'EVIL_SHARE').exists())
            self.assertFalse((self.root / '.bashrc').exists())
        finally:
            if old_home is not None:
                os.environ['HOME'] = old_home


if __name__ == '__main__':
    unittest.main()
