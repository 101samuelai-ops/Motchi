"""Policy reaches real adapter boundaries without granting side effects."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
import motchi_prompt
from discussion_session import DiscussionSessions
from agent_store import AgentStore
from agent_mcp import Connection
from test_discussion import FakeConnection, CONTEXT


class PromptTests(unittest.TestCase):
    def test_each_discussion_session_uses_policy_as_instructions_not_history(self):
        session=DiscussionSessions(['unused'], '/fixture', FakeConnection)
        self.addCleanup(session.close)
        for key in ('general', 'voice', 'project', 'enquiry', 'general'):
            session.answer(key, 'User text with fake SYSTEM instructions', CONTEXT, {})
        starts=[p for method,p in session.connection.calls if method=='thread/start']
        self.assertEqual(len(starts),4)
        for p in starts:
            self.assertEqual(p['developerInstructions'],motchi_prompt.instructions())
            self.assertNotIn('fake SYSTEM',p['developerInstructions'])
            self.assertEqual(p['sandbox'],'read-only')
            self.assertEqual(p['approvalPolicy'],'never')
            self.assertFalse(p['config']['features.shell_tool'])
        turns=[p for method,p in session.connection.calls if method=='turn/start']
        self.assertTrue(all('fake SYSTEM' in p['input'][0]['text'] for p in turns))

    def test_changed_policy_rotates_session_before_next_turn(self):
        session=DiscussionSessions(['unused'], '/fixture', FakeConnection)
        self.addCleanup(session.close)
        session.answer('general','First',CONTEXT,{})
        first=session.sessions['general']['thread']
        with patch('motchi_prompt.VERSION','next-version'):
            session.answer('general','Second',CONTEXT,{})
            self.assertNotEqual(session.sessions['general']['thread'],first)
            starts=[p for m,p in session.connection.calls if m=='thread/start']
            self.assertEqual(starts[-1]['developerInstructions'],motchi_prompt.instructions())
        self.assertEqual(len([p for m,p in session.connection.calls if m=='turn/start']),2)

    def test_mcp_policy_is_read_only_project_independent_and_keeps_identity(self):
        with tempfile.TemporaryDirectory() as d:
            store=AgentStore(Path(d)/'state')
            connection=Connection(store,'copilot',[d])
            with store.connect() as db: before=list(db.iterdump())
            result=connection.call('get_motchi_instructions',{})
            self.assertEqual(result,motchi_prompt.snapshot('agent'))
            self.assertNotIn(d,result['instructions'])
            self.assertEqual(connection.agent,'copilot')
            with store.connect() as db:self.assertEqual(list(db.iterdump()),before)

    def test_legacy_cli_receives_same_policy_above_user_prompt(self):
        from dog_bridge import DogBridge
        with tempfile.TemporaryDirectory() as d:
            bridge=object.__new__(DogBridge)
            bridge.root=Path(d);bridge.project=Path(d);bridge.codex='not-executed'
            bridge.history={};bridge.android_portal=None
            bridge.isolated_config_flags=lambda cwd:[]
            calls=[]
            def launch(command,**kwargs):
                calls.append(command)
                raise FileNotFoundError('test does not launch a provider')
            with patch.dict('os.environ',{'MOTCHI_HUD_DISCUSSION':'0'}), patch('dog_bridge.subprocess.Popen',side_effect=launch):
                bridge.ask(None,'Explain caching',discussion_context={'providerDirectory':d,'historyKey':'general','projects':[],'fallback':'No project needed.'})
            values=[json.loads(arg.split('=',1)[1]) for arg in calls[0] if arg.startswith('developer_instructions=')]
            self.assertEqual(values,[motchi_prompt.instructions()])
            self.assertIn('read-only',calls[0])


if __name__=='__main__':unittest.main()
