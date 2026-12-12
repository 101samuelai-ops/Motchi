"""Isolated tests for Motchi Hub's Antigravity interactive slash-action backend."""
import json
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_store import AgentStore
import antigravity_slash
from workbench import Workbench


class AntigravitySlashTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.store = AgentStore(self.root / 'state')
        self.w = Workbench(self.store)
        self.project_dir = self.root / 'project-a'
        self.project_dir.mkdir()
        self.other_dir = self.root / 'project-b'
        self.other_dir.mkdir()
        self.project = self.w.call('register', {'path': str(self.project_dir)})['id']
        self.other_project = self.w.call('register', {'path': str(self.other_dir)})['id']
        self.session_uuid = '091c3039-9f98-4ba1-a834-2e81306d67d9'
        self.session_id = f'antigravity:{self.session_uuid}'
        self.session = {
            'id': self.session_id,
            'client': 'antigravity',
            'project': str(self.project_dir),
            'cwd': str(self.project_dir),
            'reachable': True,
            'state': 'idle',
            'title': 'Antigravity Main Chat',
        }
        self.target = {
            'kind': 'native',
            'id': self.session_id,
            'project': self.project,
            'agent': 'antigravity',
            'label': 'antigravity · Antigravity Main Chat',
        }
        self.fake_agy = str(self.root / 'fake-agy')
        Path(self.fake_agy).write_text('#!/bin/sh\nexit 0\n', encoding='utf-8')
        Path(self.fake_agy).chmod(0o755)

    def tearDown(self):
        self.temp.cleanup()

    def _base_args(self, **overrides):
        payload = {
            'id': 'slash-op-10000001',
            'project': self.project,
            'thread': f'project-chat:{self.project}',
            'text': '/plan tighten backend tests',
            'targetDestination': dict(self.target),
            'sessions': [dict(self.session)],
            'providers': [{'id': 'antigravity', 'enabled': True}],
            'legacySettings': {'agentRoles': {'antigravity': {'enabled': True}}},
        }
        payload.update(overrides)
        return payload

    def test_all_ten_commands_open_interactively_with_exact_args_and_no_model_or_print_override(self):
        expected = (
            '/btw',
            '/goal',
            '/compact',
            '/schedule',
            '/browser',
            '/plan',
            '/grill-me',
            '/teamwork',
            '/learn',
            '/boost',
        )
        self.assertEqual(antigravity_slash.ALLOWED_COMMANDS, expected)
        for idx, cmd in enumerate(expected):
            raw_text = f'{cmd} check item {idx}' if idx % 2 == 0 else cmd
            op_id = f'slash-cmd-{idx:06d}'
            with self.subTest(command=cmd):
                with patch('antigravity_slash.sys.platform', 'darwin'), \
                        patch('antigravity_slash.executable', return_value=self.fake_agy), \
                        patch('antigravity_slash.subprocess.run') as mock_run:
                    result = self.w.call('run_antigravity_slash', self._base_args(id=op_id, text=raw_text))
                self.assertEqual(result['status'], 'interactive' if cmd == '/btw' else 'opened')
                self.assertTrue(result['interactive'])
                self.assertFalse(result['executed'])
                self.assertEqual(result['command'], cmd)
                self.assertEqual(result['sessionId'], self.session_uuid)
                self.assertEqual(result['targetId'], self.session_id)
                self.assertEqual(result['project'], self.project)
                self.assertEqual(result['cwd'], str(self.project_dir.resolve()))
                self.assertEqual(result['draft'], raw_text)
                if cmd == '/btw':
                    self.assertIn('Copy the draft', result['text'])

                mock_run.assert_called_once()
                open_cmd = mock_run.call_args.args[0]
                self.assertEqual(open_cmd[:3], ['/usr/bin/open', '-a', 'Terminal'])
                script_path = Path(open_cmd[3])
                self.assertTrue(script_path.is_file())
                self.assertEqual(stat.S_IMODE(script_path.stat().st_mode), 0o700)
                script_text = script_path.read_text(encoding='utf-8')
                lines = script_text.splitlines()
                self.assertEqual(lines[0], '#!/bin/zsh')
                self.assertEqual(lines[1], f'cd -- {shlex.quote(str(self.project_dir.resolve()))} || exit 1')
                self.assertTrue(lines[2].startswith('exec '))
                exec_args = shlex.split(lines[2][len('exec '):])
                expected_args = [self.fake_agy, '--conversation', self.session_uuid]
                if cmd != '/btw':
                    expected_args.extend(('--prompt-interactive', raw_text))
                self.assertEqual(exec_args, expected_args)
                for forbidden in ('--print', '-p', '--model', '--yolo', '--dangerously-skip-permissions'):
                    self.assertNotIn(forbidden, exec_args)

    def test_running_conversation_keeps_btw_interactive_without_opening_another_session(self):
        running = dict(self.session, state='running')
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as launch:
            side_question = self.w.call('run_antigravity_slash', self._base_args(
                text='/btw Quick question', sessions=[running],
            ))
            plan = self.w.call('run_antigravity_slash', self._base_args(sessions=[running]))
        self.assertEqual(side_question['status'], 'interactive')
        self.assertEqual(plan['status'], 'blocked')
        launch.assert_not_called()

    def test_multiline_and_shell_metacharacters_preserve_literal_argv_and_cwd_in_zsh(self):
        tricky_dir = self.root / "proj $HOME 'quoted' dir"
        tricky_dir.mkdir()
        tricky_project = self.w.call('register', {'path': str(tricky_dir)})['id']
        pwned_marker = self.root / 'pwned-should-not-exist'
        capture_file = self.root / 'captured-argv.json'
        spy_agy = self.root / 'spy-agy'
        spy_agy.write_text(
            f'#!{sys.executable}\n'
            'import json, os, sys\n'
            f'open({str(capture_file)!r}, "w", encoding="utf-8").write('
            'json.dumps({"cwd": os.getcwd(), "argv": sys.argv[1:]}))\n',
            encoding='utf-8',
        )
        spy_agy.chmod(0o755)

        tricky_text = (
            f'/plan line one with $(touch {pwned_marker}) and `touch {pwned_marker}`\n'
            'line two with $HOME "$USER" \'single\' "double" ; | && || > /tmp/nope * ? \\ ! ~ #'
        )
        session = {
            **self.session,
            'project': str(tricky_dir),
            'cwd': str(tricky_dir),
        }
        target = {**self.target, 'project': tricky_project}
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=str(spy_agy)), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            result = self.w.call(
                'run_antigravity_slash',
                self._base_args(
                    id='slash-meta-0001',
                    project=tricky_project,
                    text=tricky_text,
                    targetDestination=target,
                    sessions=[session],
                ),
            )
        self.assertEqual(result['status'], 'opened')
        script_path = Path(mock_run.call_args.args[0][3])
        if Path('/bin/zsh').is_file():
            proc = subprocess.run(['/bin/zsh', '-f', str(script_path)], capture_output=True, text=True, timeout=10)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            captured = json.loads(capture_file.read_text(encoding='utf-8'))
            self.assertEqual(captured['cwd'], str(tricky_dir.resolve()))
            self.assertEqual(
                captured['argv'],
                ['--conversation', self.session_uuid, '--prompt-interactive', tricky_text],
            )
            self.assertFalse(pwned_marker.exists())

    def test_unrecognized_and_malformed_commands_are_blocked(self):
        invalid_texts = [
            '',
            '   ',
            'plan something',
            'hello /plan',
            '/unknown foo',
            '/PLAN uppercase',
            '/planner collision',
            '/goals collision',
            '/btw:colon',
            '/plan\x00nul',
            '/plan ' + ('x' * 8001),
            123,
            None,
        ]
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            for idx, bad_text in enumerate(invalid_texts):
                with self.subTest(text=repr(bad_text)[:40]):
                    res = self.w.call('run_antigravity_slash', self._base_args(id=f'slash-bad-{idx:04d}', text=bad_text))
                    self.assertEqual(res['status'], 'blocked')
                    self.assertTrue(res.get('reason'))
        mock_run.assert_not_called()

    def test_disabled_provider_or_role_blocks_without_mutating_settings(self):
        before_settings = self.store.setting('hub_legacy_roles')
        cases = [
            {'legacySettings': {'agentRoles': {'antigravity': {'enabled': False}}}},
            {'legacySettings': {'agentRoles': {'gemini-agy': {'enabled': False}}}},
            {'legacySettings': {'agentRoles': {'antigravity-cli': {'enabled': False}}}},
            {'providers': [{'id': 'antigravity', 'enabled': False}]},
            {'providers': [{'id': 'gemini-agy', 'enabled': False}]},
        ]
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            for idx, override in enumerate(cases):
                with self.subTest(case=idx):
                    res = self.w.call('run_antigravity_slash', self._base_args(id=f'slash-dis-{idx:04d}', **override))
                    self.assertEqual(res['status'], 'blocked')
                    self.assertIn('disabled', res['reason'].lower())
        mock_run.assert_not_called()
        self.assertEqual(self.store.setting('hub_legacy_roles'), before_settings)

    def test_ambiguous_target_and_duplicate_sessions_block_while_exact_target_disambiguates(self):
        second_uuid = '11111111-2222-3333-4444-555555555555'
        second_session = {
            **self.session,
            'id': f'antigravity:{second_uuid}',
            'title': 'Second Chat',
        }
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            # Ambiguous when two Antigravity sessions exist and no explicit targetDestination is provided.
            ambiguous = self.w.call(
                'run_antigravity_slash',
                self._base_args(
                    id='slash-ambig-0001',
                    targetDestination=None,
                    sessions=[self.session, second_session],
                ),
            )
            self.assertEqual(ambiguous['status'], 'blocked')
            self.assertIn('multiple', ambiguous['reason'].lower())

            # Duplicate rows sharing the same bare conversation ID must block even with explicit target.
            dup_bare = {**self.session, 'id': self.session_uuid}
            dup_res = self.w.call(
                'run_antigravity_slash',
                self._base_args(
                    id='slash-ambig-0002',
                    sessions=[self.session, dup_bare],
                ),
            )
            self.assertEqual(dup_res['status'], 'blocked')

            # Duplicate conversation ID advertised in another project must also block.
            cross_dup = {**self.session, 'project': str(self.other_dir), 'cwd': str(self.other_dir)}
            cross_res = self.w.call(
                'run_antigravity_slash',
                self._base_args(
                    id='slash-ambig-0003',
                    sessions=[self.session, cross_dup],
                ),
            )
            self.assertEqual(cross_res['status'], 'blocked')
            mock_run.assert_not_called()

            # Explicit targetDestination cleanly disambiguates two distinct sessions in the same project.
            chosen = self.w.call(
                'run_antigravity_slash',
                self._base_args(
                    id='slash-ambig-0004',
                    sessions=[self.session, second_session],
                    targetDestination={**self.target, 'id': second_session['id']},
                ),
            )
            self.assertEqual(chosen['status'], 'opened')
            self.assertEqual(chosen['sessionId'], second_uuid)
            mock_run.assert_called_once()

    def test_mismatched_scope_non_native_browser_title_only_and_observed_only_blocked(self):
        other_session = {
            **self.session,
            'id': 'antigravity:aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee',
            'project': str(self.other_dir),
            'cwd': str(self.other_dir),
        }
        cases = [
            ('missing_project', {'project': None}),
            ('unregistered_project', {'project': 'unknown-project-id'}),
            ('target_wrong_project', {'targetDestination': {**self.target, 'project': self.other_project}}),
            ('session_in_other_project', {
                'sessions': [other_session],
                'targetDestination': {**self.target, 'id': other_session['id']},
            }),
            ('mailbox_target', {'targetDestination': {**self.target, 'kind': 'mailbox'}}),
            ('new_session_target', {'targetDestination': {**self.target, 'newSession': True}}),
            ('codex_target', {'targetDestination': {**self.target, 'agent': 'codex'}}),
            ('title_only_target', {'targetDestination': {'kind': 'native', 'agent': 'antigravity', 'title': 'Antigravity Main Chat'}}),
            ('observed_only_no_advertised', {'sessions': [], 'observedSessions': [self.session]}),
            ('browser_surface_session', {'sessions': [{**self.session, 'surface': 'browser'}]}),
            ('browser_flag_session', {'sessions': [{**self.session, 'browser': True}]}),
            ('subagent_session', {'sessions': [{**self.session, 'parentId': 'antigravity:parent'}]}),
            ('unreachable_session', {'sessions': [{**self.session, 'reachable': False}]}),
            ('offline_session', {'sessions': [{**self.session, 'state': 'offline'}]}),
            ('inconsistent_cwd_vs_project', {'sessions': [{**self.session, 'cwd': str(self.other_dir)}]}),
        ]
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            for idx, (label, override) in enumerate(cases):
                with self.subTest(case=label):
                    res = self.w.call('run_antigravity_slash', self._base_args(id=f'slash-scope-{idx:04d}', **override))
                    self.assertEqual(res['status'], 'blocked')
                    self.assertTrue(res.get('reason'))
        mock_run.assert_not_called()

    def test_unsafe_ids_paths_missing_agy_and_non_macos_blocked(self):
        unsafe_cases = [
            ('flag_session_id', {
                'sessions': [{**self.session, 'id': 'antigravity:--print'}],
                'targetDestination': {**self.target, 'id': 'antigravity:--print'},
            }),
            ('traversal_session_id', {
                'sessions': [{**self.session, 'id': 'antigravity:../escape'}],
                'targetDestination': {**self.target, 'id': 'antigravity:../escape'},
            }),
            ('shell_session_id', {
                'sessions': [{**self.session, 'id': 'antigravity:abc;id'}],
                'targetDestination': {**self.target, 'id': 'antigravity:abc;id'},
            }),
            ('empty_bare_id', {
                'sessions': [{**self.session, 'id': 'antigravity:'}],
                'targetDestination': {**self.target, 'id': 'antigravity:'},
            }),
            ('wrong_prefix_id', {
                'sessions': [{**self.session, 'id': 'deepseek:12345'}],
                'targetDestination': {**self.target, 'id': 'deepseek:12345'},
            }),
            ('bad_operation_id', {'id': '../bad'}),
            ('short_operation_id', {'id': 'short'}),
            ('traversal_cwd', {'sessions': [{**self.session, 'cwd': str(self.project_dir) + '/../' + self.project_dir.name}]}),
        ]
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            for idx, (label, override) in enumerate(unsafe_cases):
                with self.subTest(case=label):
                    args = {**self._base_args(id=f'slash-unsafe-{idx:04d}'), **override}
                    res = self.w.call('run_antigravity_slash', args)
                    self.assertEqual(res['status'], 'blocked')
        mock_run.assert_not_called()

        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=None), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            missing_agy = self.w.call('run_antigravity_slash', self._base_args(id='slash-no-agy-01'))
            self.assertEqual(missing_agy['status'], 'blocked')
            self.assertIn('agy', missing_agy['reason'])
            mock_run.assert_not_called()

        with patch('antigravity_slash.sys.platform', 'linux'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            non_mac = self.w.call('run_antigravity_slash', self._base_args(id='slash-linux-001'))
            self.assertEqual(non_mac['status'], 'blocked')
            self.assertIn('macOS', non_mac['reason'])
            mock_run.assert_not_called()

    def test_retries_receipt_conflicts_and_uncertain_failure_never_replay(self):
        with patch('antigravity_slash.sys.platform', 'darwin'), \
                patch('antigravity_slash.executable', return_value=self.fake_agy), \
                patch('antigravity_slash.subprocess.run') as mock_run:
            first = self.w.call('run_antigravity_slash', self._base_args(id='slash-once-0001'))
            retry = self.w.call('run_antigravity_slash', self._base_args(id='slash-once-0001'))
            conflict = self.w.call(
                'run_antigravity_slash',
                self._base_args(id='slash-once-0001', text='/boost different command'),
            )
        self.assertEqual(first['status'], 'opened')
        self.assertEqual(retry, first)
        self.assertEqual(conflict['status'], 'blocked')
        self.assertIn('already used', conflict['reason'].lower())
        self.assertEqual(mock_run.call_count, 1)

        # Launch failure leaves a durable uncertain receipt; retries never replay even after restart.
        for label, exc in (
            ('called-err', subprocess.CalledProcessError(1, ['/usr/bin/open'])),
            ('timeout-err', subprocess.TimeoutExpired(['/usr/bin/open'], 15)),
        ):
            op_id = f'slash-fail-{label}'
            with self.subTest(failure=label):
                with patch('antigravity_slash.sys.platform', 'darwin'), \
                        patch('antigravity_slash.executable', return_value=self.fake_agy), \
                        patch('antigravity_slash.subprocess.run', side_effect=exc) as fail_run:
                    failed = self.w.call('run_antigravity_slash', self._base_args(id=op_id))
                self.assertEqual(failed['status'], 'uncertain')
                self.assertFalse(failed['executed'])
                self.assertEqual(fail_run.call_count, 1)

                receipt_path = self.root / 'work-receipts' / f'{op_id}.json'
                self.assertTrue(receipt_path.is_file())
                self.assertEqual(json.loads(receipt_path.read_text(encoding='utf-8'))['status'], 'sending')

                restarted = Workbench(AgentStore(self.store.folder))
                with patch('antigravity_slash.sys.platform', 'darwin'), \
                        patch('antigravity_slash.executable', return_value=self.fake_agy), \
                        patch('antigravity_slash.subprocess.run') as replay_run:
                    second = restarted.call('run_antigravity_slash', self._base_args(id=op_id))
                self.assertEqual(second['status'], 'uncertain')
                self.assertIn('nothing was replayed', second['reason'].lower())
                replay_run.assert_not_called()

        # No workbench queue drafts or history entries were mutated.
        self.assertEqual(self.w.snapshot()['queue'], [])


if __name__ == '__main__':
    unittest.main()
