import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills' / 'completion-pet' / 'scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from agent_store import AgentStore
from workbench import Workbench
import slash_actions


class FakeSession:
    calls = []
    responses = []

    def __init__(self, command, *args, **kwargs):
        self.command = command

    def answer(self, thread, prompt, context, schema, **kwargs):
        FakeSession.calls.append({'thread': thread, 'prompt': prompt, 'context': context})
        if FakeSession.responses:
            return json.dumps({'text': FakeSession.responses.pop(0)})
        return json.dumps({'text': 'Default fake reply'})

    def close(self):
        pass


class SlashActionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.proj_dir = self.root / 'demo-proj'
        self.proj_dir.mkdir()
        self.w = Workbench(AgentStore(self.root / 'store'))
        self.w.store.allow_root(str(self.root))
        self.proj = self.w.call('register', {'name': 'Demo Project', 'path': str(self.proj_dir)})
        self.pid = self.proj['id']
        FakeSession.calls = []
        FakeSession.responses = []

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_core_8_and_reject_removed_actions(self):
        for cmd in ('btw', 'compact', 'plan', 'grill-me', 'goal', 'teamwork', 'learn', 'boost'):
            parsed, rest = slash_actions.parse_slash_command(f'/{cmd} hello world')
            self.assertEqual(parsed, cmd)
            self.assertEqual(rest, 'hello world')
        for removed in ('schedule', 'browser', 'unknown'):
            parsed, _ = slash_actions.parse_slash_command(f'/{removed} test')
            self.assertIsNone(parsed)

    def test_btw_is_ephemeral_and_does_not_pollute_main_thread(self):
        FakeSession.responses = ['Quick side answer: 42']
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            res = self.w.call('enquire', {'id': 'btw-1', 'thread': 'main-t', 'text': '/btw what is 6*7?'})
        self.assertEqual(res['status'], 'answered')
        self.assertTrue(res.get('ephemeral'))
        self.assertEqual(res.get('localCommand'), '/btw')
        self.assertIn('42', res['answer'])
        # Main thread must remain clean (0 persisted turns)
        snap = self.w.call('snapshot', {})
        turns = (snap.get('chatViews') or {}).get('main-t', {}).get('turns', [])
        self.assertEqual(turns, [])

    def test_plan_extracts_steps_and_apply_saves_to_checklist(self):
        FakeSession.responses = ['Assumptions: none.\n1. Audit existing API\n2. Add unit tests\n3. Ship release']
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            res = self.w.call('enquire', {'id': 'plan-1', 'thread': 'plan-t', 'project': self.pid, 'text': '/plan ship v2'})
        self.assertEqual(res['question'], '/plan ship v2')
        sr = res.get('slashResult') or {}
        self.assertEqual(sr.get('command'), 'plan')
        self.assertTrue(sr.get('canSaveChecklist'))
        self.assertEqual(sr.get('steps'), ['Audit existing API', 'Add unit tests', 'Ship release'])
        saved = self.w.call('apply_slash_action', {
            'action': 'save_checklist',
            'command': 'plan',
            'projectId': self.pid,
            'steps': sr['steps'],
        })
        self.assertEqual(saved['status'], 'ok')
        self.assertEqual(saved['addedCount'], 3)
        proj = self.w.store.project(self.pid)
        titles = [t['title'] for t in proj['tasks']]
        self.assertEqual(titles, ['Audit existing API', 'Add unit tests', 'Ship release'])

    def test_goal_and_grill_me_slash_results(self):
        FakeSession.responses = [
            '1. Build parser (verify with unit tests)\n2. Wire UI button (verify click saves)',
            'Question 1: Which storage backend do you prefer?\n- (Recommended) SQLite\n- JSON file',
        ]
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            goal_res = self.w.call('enquire', {'id': 'goal-1', 'thread': 'goal-t', 'project': self.pid, 'text': '/goal finish parser'})
            grill_res = self.w.call('enquire', {'id': 'grill-1', 'thread': 'grill-t', 'text': '/grill-me design storage'})
        self.assertEqual(goal_res['slashResult']['command'], 'goal')
        self.assertEqual(len(goal_res['slashResult']['steps']), 2)
        self.assertEqual(grill_res['slashResult']['command'], 'grill-me')
        self.assertEqual(grill_res['slashResult']['mode'], 'interview')
        self.assertIn('EXACTLY ONE focused question', FakeSession.calls[1]['prompt'])

    def test_boost_runs_two_passes(self):
        FakeSession.responses = ['Pass 1 draft with edge case X', 'Pass 2 refined & verified final answer']
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            res = self.w.call('enquire', {'id': 'boost-1', 'thread': 'boost-t', 'text': '/boost harden auth'})
        self.assertEqual(len(FakeSession.calls), 2)
        self.assertIn('PASS 1 DRAFT', FakeSession.calls[1]['prompt'])
        self.assertEqual(res['answer'], 'Pass 2 refined & verified final answer')
        self.assertEqual(res['slashResult'], {'command': 'boost', 'passes': 2})

    def test_learn_saves_skill_safely(self):
        FakeSession.responses = ['name: clean-release\ndescription: Release verification checklist\n\n## Steps\n1. Run tests\n2. Tag']
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            res = self.w.call('enquire', {'id': 'learn-1', 'thread': 'learn-t', 'text': '/learn release checklist'})
        sr = res['slashResult']
        self.assertEqual(sr['command'], 'learn')
        self.assertEqual(sr['skillName'], 'clean-release')
        skills_dir = self.root / 'skills-lib'
        saved = self.w.call('apply_slash_action', {
            'action': 'save_skill',
            'skillName': sr['skillName'],
            'description': sr['description'],
            'content': sr['content'],
            'skillsRoot': str(skills_dir),
        })
        self.assertEqual(saved['status'], 'ok')
        skill_path = Path(saved['path'])
        self.assertTrue(skill_path.is_file())
        self.assertIn('name: clean-release', skill_path.read_text(encoding='utf-8'))

    def test_teamwork_dispatches_fail_closed_and_sends_when_mailbox_live(self):
        # Register a live codex mailbox, leave hermes offline
        mb = self.w.mail.open({'project_id': self.pid, 'agent_id': 'codex', 'conversation_id': 'c-1', 'run_id': 'r-1'})
        FakeSession.responses = ['- Codex: Run all unit tests\n- Hermes: Review docs']
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            res = self.w.call('enquire', {'id': 'tw-1', 'thread': 'tw-t', 'project': self.pid, 'text': '/teamwork test and docs'})
        sr = res['slashResult']
        self.assertEqual(sr['command'], 'teamwork')
        by_agent = {d['agent']: d for d in sr['dispatches']}
        self.assertTrue(by_agent['codex']['reachable'])
        self.assertFalse(by_agent['hermes']['reachable'])
        # Live codex mailbox succeeds
        sent = self.w.call('apply_slash_action', {
            'action': 'dispatch_paper_plane',
            'agent': 'codex',
            'text': 'Run all unit tests',
            'projectId': self.pid,
        })
        self.assertEqual(sent['status'], 'sent')
        self.assertEqual(sent['mailboxId'], mb['id'])
        # Offline hermes fails closed (unsent)
        unsent = self.w.call('apply_slash_action', {
            'action': 'dispatch_paper_plane',
            'agent': 'hermes',
            'text': 'Review docs',
            'projectId': self.pid,
        })
        self.assertEqual(unsent['status'], 'unsent')

    def test_compact_command_runs_local_compaction(self):
        with patch('shutil.which', return_value='/usr/bin/codex'), patch('discussion_session.DiscussionSessions', FakeSession):
            res = self.w.call('enquire', {'id': 'cmp-1', 'thread': 'cmp-t', 'text': '/compact'})
        self.assertEqual(res.get('localCommand'), '/compact')
        self.assertIn(res.get('status'), ('nothing_eligible', 'compacted'))

    def test_claude_mode_toggle_cli_vs_desktop(self):
        import subprocess
        from chat_coordination import inspect_agent_route
        with patch('hub_routing.claude_cli_executable', return_value='/fake/claude'):
            self.w.call('configure_routing', {'claudeMode': 'cli'})
            r_cli = inspect_agent_route(self.w.store, self.w.routing, 'claude', project=self.pid)
            self.assertEqual(r_cli['routeKind'], 'claude_cli')
            self.assertTrue(r_cli['reachable'])
            # Explicit ask claude dispatches immediately via CLI without asking confirmation
            with patch('subprocess.run', return_value=subprocess.CompletedProcess(['/fake/claude', '-p'], 0, stdout='CLI_DIRECT_OK', stderr='')):
                res = self.w.call('enquire', {'id': 'cl-1', 'thread': 'cl-t', 'text': 'ask claude to say hi'})
            self.assertEqual(res['answer'], 'CLI_DIRECT_OK')
            # Switch to desktop mode: claude_cli is disabled
            self.w.call('configure_routing', {'claudeMode': 'desktop'})
            r_desk = inspect_agent_route(self.w.store, self.w.routing, 'claude', project=self.pid)
            self.assertNotEqual(r_desk['routeKind'], 'claude_cli')

    def test_hub_account_project_groups_and_agent_modes(self):
        # hub_routing.settings() always retains 'coordinator' key even when only brainAgent was saved
        self.w.store.setting('hub_routing', {'brainAgent': 'hermes', 'brainProfile': 'lauren'})
        cfg = self.w.routing.settings()
        self.assertIn('coordinator', cfg)
        # agentModes normal/cli/both
        self.w.call('configure_routing', {'agentModes': {'claude': 'both', 'codex': 'cli'}})
        self.assertEqual(self.w.routing.settings()['agentModes']['codex'], 'cli')
        # hub_account sign in + contacts
        acc = self.w.call('hub_account', {'op': 'sign_in', 'handle': 'samuel', 'email': 'sam@example.com', 'provider': 'email'})
        self.assertTrue(acc['signedIn'])
        self.assertTrue(acc['mailboxId'].startswith('motchi-mb-'))
        acc2 = self.w.call('hub_account', {'op': 'add_contact', 'name': 'Alex', 'mailboxId': 'motchi-mb-abc123'})
        self.assertEqual(len(acc2['contacts']), 1)
        # project_groups default + custom team
        groups = self.w.call('project_groups', {'op': 'create', 'projectId': self.pid, 'name': 'QA Team'})
        team_ids = [g['id'] for g in groups[self.pid]]
        self.assertIn('general', team_ids)
        self.assertIn('coding', team_ids)
        self.assertIn('design', team_ids)
        self.assertIn('qa-team', team_ids)


if __name__ == '__main__':
    unittest.main()
