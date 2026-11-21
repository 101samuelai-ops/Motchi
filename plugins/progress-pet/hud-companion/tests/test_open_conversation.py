"""New destinations never steal a live request or replay uncertain work."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
import test_discussion_continuity as continuity
from agent_conversation import start
from project_discussion import new_chat_request
import local_hermes


class OpenConversation(unittest.TestCase):
    def setUp(self):
        self.fixture=continuity.ContinuityTests();self.fixture.setUp();self.addCleanup(self.fixture.tearDown)
        self.bridge=self.fixture.bridge;self.bridge.root=Path(self.fixture.temp.name)/'runtime'
        self.bridge.items={r['id']:r for r in self.fixture.rows}
        self.bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'agentRoles':{'codex':{'enabled':True,'tasks':['coding']}}}))
        self.bridge.control=SimpleNamespace(start_task=Mock(return_value={'selection':'new-id','text':'New task started.'}))
    def ask(self,text,**extra):
        return self.fixture.ask(text,conversationScope='open',operationId='operation-new-123',**extra)
    def test_passive_selection_does_not_capture_new_task(self):
        result=self.ask('Please fix the layout')
        self.assertEqual(result['deliveryStatus'],'accepted')
        self.assertNotIn(self.bridge.control.start_task.call_args.args[0],[r['cwd'] for r in self.fixture.rows])
    def test_explicit_chat_routes_and_next_general_topic_is_open(self):
        self.ask('Explain Alpha build')
        self.assertEqual(self.fixture.calls[-1][1]['scope'],'project')
        result=self.ask('Explain what a cache is')
        self.assertEqual(result['scope'],'general')
    def test_new_chat_choice_asks_first_task_then_starts_once(self):
        result=self.ask('No, open a new chat')
        self.assertNotIn('choices',result)
        self.assertIn('What should',result['text'])
        self.assertFalse(self.bridge.control.start_task.called)
        self.assertEqual(self.ask('Why?')['scope'],'general')
        result=self.ask('Fix the button layout')
        self.assertEqual(result['deliveryStatus'],'accepted')
        self.assertEqual(self.bridge.control.start_task.call_count,1)
        self.assertEqual(self.bridge.control.start_task.call_args.args[2].split('\n\n',1)[0],'Fix the button layout')
    def test_open_chat_does_not_send_or_overwrite_a_passively_attached_draft(self):
        draft={'selection':'alpha-chat','text':'Fix the button layout'}
        before=dict(draft)
        result=self.ask('Open a new chat',newChatDraft=draft)
        self.assertTrue(result['awaitingAnswer']);self.assertEqual(draft,before)
        self.ask('Open a new chat',newChatDraft=draft)
        self.assertFalse(self.bridge.control.start_task.called)
    def test_exact_chat_history_excludes_other_chat_in_same_project(self):
        import project_discussion as discussion
        project=self.fixture.projects[0];history=self.fixture.review.history
        history.ingest(project['cwd'],'alpha-chat',[{'id':'own','role':'user','text':'Only Alpha','at':1}])
        history.ingest(project['cwd'],'another-chat',[{'id':'other','role':'user','text':'Private unrelated task','at':2}])
        scoped=discussion.context_for(history,project,'task',chat='alpha-chat')
        self.assertEqual(scoped['availableSections'],1)
        self.assertEqual([m['text'] for m in scoped['messages']],['Only Alpha'])
    def test_addition_after_new_chat_keeps_its_returned_destination(self):
        self.ask('Open a new chat to fix the Alpha layout')
        row=dict(self.fixture.rows[0],id='new-id',title='New task',managedCodex=True,status='active',activity={'turnId':'new-turn'})
        self.fixture.rows.append(row);self.bridge.items[row['id']]=row
        self.bridge.handle_action=Mock(return_value={'text':'Steered','deliveryStatus':'accepted'})
        self.ask('Also add a regression test')
        action=self.bridge.handle_action.call_args.args[0]
        self.assertEqual(action['selection'],'new-id')
        self.assertEqual(action['expectedDestination'],{'status':'active','turnId':'new-turn'})
    def test_discussion_does_not_parse_as_launch(self):
        for text in ['How do I open a new chat?','Do not open a new chat','Maybe start a new chat','The task says open a new chat']:
            self.assertIsNone(new_chat_request(text))
    def test_named_ongoing_chat_uses_add_work_with_exact_turn(self):
        self.fixture.rows[0].update(managedCodex=True,status='active',activity={'turnId':'turn-original'})
        self.bridge.handle_action=Mock(return_value={'text':'Steered','deliveryStatus':'accepted'})
        result=self.ask('Add a regression test to Alpha build')
        action=self.bridge.handle_action.call_args.args[0]
        self.assertEqual(result['deliveryStatus'],'accepted')
        self.assertEqual(action['action'],'addWork');self.assertEqual(action['selection'],'alpha-chat')
        self.assertEqual(action['expectedDestination'],{'status':'active','turnId':'turn-original'})
        self.assertFalse(self.bridge.control.start_task.called)
    def test_named_hermes_task_does_not_steer_selected_managed_codex(self):
        self.fixture.rows[0].update(managedCodex=True,status='active',activity={'turnId':'turn-original'})
        self.bridge.handle_action=Mock(return_value={'deliveryStatus':'wrong-owner'})
        with patch.object(local_hermes,'start',return_value={'deliveryStatus':'launched','text':'Fixture Terminal launch'}) as launch:
            result=self.fixture.ask('Please fix this layout using Hermes',operationId='hermes-route-123')
        self.assertEqual(result['deliveryStatus'],'launched')
        self.assertFalse(self.bridge.handle_action.called)
        self.assertEqual(Path(launch.call_args.args[2]),Path(self.fixture.rows[0]['cwd']).resolve())
        self.assertEqual(launch.call_args.args[3].split('\n\n',1)[0],'Please fix this layout using Hermes')
    def test_unavailable_named_agent_never_steers_selected_managed_codex(self):
        self.fixture.rows[0].update(managedCodex=True,status='active',activity={'turnId':'turn-original'})
        self.bridge.handle_action=Mock(return_value={'deliveryStatus':'wrong-owner'})
        for agent in ['Claude','Copilot','Qwen']:
            with self.subTest(agent=agent):
                self.bridge.handle_action.reset_mock()
                result=self.fixture.ask('Please review this layout using '+agent,operationId=agent.lower()+'-route-123')
                self.assertFalse(self.bridge.handle_action.called)
                self.assertNotEqual(result.get('deliveryStatus'),'wrong-owner')
    def test_disabled_codex_role_never_automatically_steers_selected_chat(self):
        self.fixture.rows[0].update(managedCodex=True,status='active',activity={'turnId':'turn-original'})
        self.bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'agentRoles':{'codex':{'enabled':False}}}))
        self.bridge.handle_action=Mock(return_value={'deliveryStatus':'wrong-owner'})
        self.fixture.ask('Please fix this layout',operationId='disabled-route-123')
        self.assertFalse(self.bridge.handle_action.called)


class NewChatTransport(unittest.TestCase):
    def test_offered_folder_idempotency_and_uncertain_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);sent=[]
            def transport(body):
                if body['method']=='list_sessions':return {'startFolders':{'codex':{'folders':[str(root)]}}}
                sent.append(body);return {'id':'receipt-1','state':'started'}
            adapter=SimpleNamespace(root=root,transport=transport)
            result=start(adapter,root,'operation-start-1','codex','Fix it',root)
            self.assertEqual(start(adapter,root,'operation-start-1','codex','Fix it',root),result)
            self.assertEqual(len(sent),1)
            with self.assertRaises(ValueError):start(adapter,root,'operation-start-2','codex','Fix it',root/'unknown')
            def lost(body):
                if body['method']=='list_sessions':return transport(body)
                sent.append(body);raise OSError('lost acknowledgement')
            adapter.transport=lost
            with self.assertRaises(OSError):start(adapter,root,'operation-lost-1','codex','Fix it',root)
            with self.assertRaises(ValueError):start(adapter,root,'operation-lost-1','codex','Fix it',root)
            self.assertEqual(len(sent),2)
    def test_local_hermes_uses_own_configuration_and_literal_prompt(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(local_hermes,'executable',return_value='/fixture/hermes'):
            root=Path(tmp);run=Mock();prompt='Fix $(touch NEVER) `danger` "quotes"\nand keep config'
            result=local_hermes.start(root,'hermes-operation',root,prompt,run)
            self.assertEqual(result['deliveryStatus'],'launched')
            script=next(root.rglob('*.command')).read_text()
            self.assertNotIn(prompt,script)
            self.assertEqual(next(root.rglob('task.txt')).read_text(),prompt)
            for flag in ['--provider','--model','--yolo','--accept-hooks','--resume','auth']:
                self.assertNotIn(flag,script)
            local_hermes.start(root,'hermes-operation',root,prompt,run)
            self.assertEqual(sum(call.args[0][0]=='/usr/bin/open' for call in run.call_args_list),1)

if __name__=='__main__':unittest.main()
