"""Regression tests for self-healing Hermes, Claude Code, and Codex connections."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[2] / 'skills' / 'completion-pet' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from agent_state import Store  # noqa: E402
import chat_coordination  # noqa: E402
from hub_routing import Routing  # noqa: E402
import local_hermes  # noqa: E402


class AgentConnectionsTest(unittest.TestCase):
    def test_ensure_mcp_project_adds_new_root_idempotently(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'hermes-home'
            home.mkdir()
            proj_a = Path(tmp) / 'proj-a'
            proj_b = Path(tmp) / 'proj-b'
            proj_a.mkdir()
            proj_b.mkdir()
            cfg = home / 'config.yaml'
            cfg.write_text(
                'mcp_servers:\n'
                '  motchi_paper_plane:\n'
                '    command: "/usr/bin/motchi-workbench"\n'
                f'    args: ["--mcp", "--agent", "hermes", "--project", "{proj_a}"]\n',
                encoding='utf-8',
            )
            self.assertTrue(local_hermes.ensure_mcp_project(str(proj_b), home=home))
            roots = local_hermes.mcp_project_roots(home=home)
            self.assertIn(local_hermes._canonical_dir(str(proj_a)), roots)
            self.assertIn(local_hermes._canonical_dir(str(proj_b)), roots)
            # Second call is a no-op
            self.assertFalse(local_hermes.ensure_mcp_project(str(proj_b), home=home))

    def test_run_oneshot_prefers_desktop_session_and_falls_back_on_resume_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / 'hermes-home'
            home.mkdir()
            proj = Path(tmp) / 'project'
            proj.mkdir()
            db = home / 'state.db'
            with sqlite3.connect(str(db)) as c:
                c.execute('CREATE TABLE sessions(id TEXT, parent_session_id TEXT, source TEXT, cwd TEXT, title TEXT)')
                c.execute('INSERT INTO sessions VALUES(?,?,?,?,?)', ('cli-1', None, 'cli', str(proj.resolve()), 'CLI'))
                c.execute('INSERT INTO sessions VALUES(?,?,?,?,?)', ('desk-1', None, 'desktop', str(proj.resolve()), 'Desktop'))

            calls = []

            def fake_run(cmd, **_kwargs):
                calls.append(cmd)
                if '--resume' in cmd:
                    return subprocess.CompletedProcess(cmd, 1, '', 'session locked')
                return subprocess.CompletedProcess(cmd, 0, 'HERMES_OK', '')

            with mock.patch.object(local_hermes, 'executable', return_value='/usr/local/bin/hermes'):
                res = local_hermes.run_oneshot('ping', project_path=str(proj), home=home, run=fake_run)
            self.assertTrue(res['ok'])
            self.assertEqual(res['text'], 'HERMES_OK')
            self.assertEqual(len(calls), 2)
            self.assertIn('--resume', calls[0])
            self.assertIn('desk-1', calls[0])
            self.assertNotIn('--resume', calls[1])

    def test_inspect_agent_route_marks_hermes_claude_and_codex_reachable_via_local_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'store')
            routing = Routing(store)
            # Even with legacy claudeMode="desktop" and zero mailboxes, all 3 CLIs stay reachable.
            store.setting('hub_routing', {'coordinator': 'codex', 'claudeMode': 'desktop'})
            with mock.patch.object(local_hermes, 'executable', return_value='/usr/local/bin/hermes'), \
                 mock.patch('hub_routing.claude_cli_executable', return_value='/usr/local/bin/claude'), \
                 mock.patch('hub_routing.codex_cli_executable', return_value='/opt/homebrew/bin/codex'):
                h = chat_coordination.inspect_agent_route(store, routing, 'hermes')
                c = chat_coordination.inspect_agent_route(store, routing, 'claude')
                x = chat_coordination.inspect_agent_route(store, routing, 'codex')
            self.assertTrue(h['reachable'])
            self.assertEqual(h['routeKind'], 'local_hermes')
            self.assertTrue(c['reachable'])
            self.assertEqual(c['routeKind'], 'claude_cli')
            self.assertTrue(x['reachable'])
            self.assertEqual(x['routeKind'], 'codex_cli')


if __name__ == '__main__':
    unittest.main()
