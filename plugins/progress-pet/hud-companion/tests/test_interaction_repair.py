"""User-command regressions; never opens a real app or sends agent work."""
import unittest
from unittest.mock import Mock
import test_discussion_continuity as fixture
from checklist_sync import Store
import project_discussion as discussion

class InteractionTests(unittest.TestCase):
    def test_project_actions_use_the_shared_checklist_store(self):
        case = fixture.ContinuityTests()
        case.setUp()
        self.addCleanup(case.tearDown)
        case.bridge.items = {row['id']: row for row in case.rows}
        project = case.rows[0]
        store = Store(project['cwd'])

        planning = case.bridge.handle_action({'action': 'projectPlanning', 'selection': project['id']})
        self.assertIn('planning', planning)

        impact = case.bridge.handle_action({
            'action': 'workImpact', 'selection': project['id'], 'text': 'Update the conversation',
        })
        self.assertIn('impact', impact)
        self.assertEqual(impact['expectedDestination']['status'], 'idle')

        case.bridge.handle_action({
            'action': 'setTaskLifecycle', 'selection': project['id'], 'kind': 'defer',
            'taskId': 'hud', 'revision': store.read().get('revision', 0),
        })
        self.assertEqual(store.read()['tasks'][0]['lifecycle'], 'deferred')

    def test_acknowledgment_never_becomes_a_literal_task(self):
        for text in ['对。','是的','yes','okay','谢谢','第二个','好的']:
            with self.subTest(text=text):
                self.assertIsNone(discussion.work_proposal(text,model_intent='draftWork'))
        self.assertEqual(discussion.work_proposal('Make this easier to read',model_intent='draftWork')['text'],'Make this easier to read')

    def test_literal_hub_commands_skip_project_and_model_lookup(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        case.bridge.snapshot=Mock(side_effect=AssertionError('Navigation cannot require project history'))
        case.bridge.open_local_ui=Mock()
        for text,section in [('打开 Motchi Hub','hud-general'),('帮我打开默契盒。','hud-general'),
                ('Motchi, open Motchi Hub','hud-general'),('打开Motchi Hub的角色','agents'),
                ('show Motchi Hub display','hud-display')]:
            with self.subTest(text=text):
                result=case.ask(text,conversationScope='open')
                self.assertEqual(result['localUIRequested'],section)
                case.bridge.open_local_ui.assert_called_with(section)
                self.assertNotIn('workProposal',result)
        self.assertFalse(case.calls)

    def test_navigation_is_not_inferred_from_discussion_or_agent_work(self):
        for text in ['不要打开 Motchi Hub','怎么打开 Motchi Hub？','Can Motchi Hub open files?',
                     '让 Codex 打开 Motchi Hub','对。','“打开 Motchi Hub”是什么意思？',
                     'Open Motchi Hub and delete the project']:
            with self.subTest(text=text):self.assertIsNone(discussion.local_ui_request(text))

    def test_production_command_does_not_resolve_the_previous_agent_chat(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        case.bridge.agents=Mock()
        case.bridge.resolve=Mock(side_effect=AssertionError('Unrelated chat lookup'))
        case.bridge.snapshot=Mock(side_effect=AssertionError('Unrelated project refresh'))
        case.bridge.open_local_ui=Mock()
        result=case.bridge.handle_action({'action':'ask','text':'打开 Motchi Hub',
            'conversationScope':'open','selection':'previous-agent-chat'})
        self.assertEqual(result['localUIRequested'],'hud-general')
        case.bridge.open_local_ui.assert_called_once_with('hud-general')
        case.bridge.agents.handle.assert_not_called()
        # The same open-scope flag cannot change an actual question's owner.
        with self.assertRaisesRegex(AssertionError,'Unrelated chat lookup'):
            case.bridge.handle_action({'action':'replyQuestion','text':'yes',
                'conversationScope':'open','selection':'previous-agent-chat','questionId':'agent-question:q'})

    def test_standard_voice_is_consistent_and_skips_heavy_models(self):
        from natural_speech import NaturalSpeech
        from companion_settings import Settings
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as root:
            settings=Settings(root);say=Mock(return_value=b'RIFFcomplete')
            speech=NaturalSpeech(root,settings,say)
            speech.expressive.call=Mock(side_effect=AssertionError('heavy model'))
            speech.model.call=Mock(side_effect=AssertionError('heavy model'))
            speech.warm()
            self.assertFalse(speech.stream('你好',Mock()))
            self.assertEqual(speech.speak('你好'),b'RIFFcomplete')
            self.assertEqual(speech.snapshot()['engine'],'system')
            say.assert_called_once_with('你好')

    def test_general_chat_does_not_wait_for_project_discovery(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        case.bridge.items={row['id']:row for row in case.rows}
        case.bridge.project=case.rows[0]['cwd']
        case.bridge.snapshot=Mock(side_effect=AssertionError('Blocked project scan'))
        for text in ['Hello, how are you?', 'How does photosynthesis work?', '你好，今天心情很好', 'tell me more']:
            with self.subTest(text=text):
                result=case.ask(text,conversationScope='open')
                self.assertEqual(result['scope'],'general')
                self.assertEqual(case.calls[-1][1]['projects'],[])
                self.assertNotIn('workProposal',result)
        case.bridge.snapshot.assert_not_called()
        self.assertTrue(case.calls[-1][2], 'General follow-ups retain their own history')

    def test_explicit_projects_keep_history_without_a_full_snapshot(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        case.bridge.items={row['id']:row for row in case.rows}
        case.bridge.project=case.rows[0]['cwd']
        case.review.history.ingest(case.rows[0]['cwd'],'alpha-chat',[
            {'id':'indexed-update','role':'assistant','text':'Alpha export tested.','at':1}])
        case.bridge.snapshot=Mock(side_effect=AssertionError('Blocked project scan'))
        result=case.ask('Explain Alpha',conversationScope='open')
        self.assertEqual(result['scope'],'project')
        self.assertEqual(case.calls[-1][1]['projects'][0]['history']['messages'][0]['text'],'Alpha export tested.')
        self.assertEqual(case.ask('Show all projects',conversationScope='open')['scope'],'overview')
        case.bridge.snapshot.assert_not_called()

    def test_general_chat_before_catalog_and_exact_question_owner(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        case.bridge.items={};case.bridge.project=case.rows[0]['cwd']
        case.bridge.snapshot=Mock(side_effect=AssertionError('Full owner lookup'))
        self.assertEqual(case.ask('Hello',conversationScope='open')['scope'],'general')
        with self.assertRaisesRegex(AssertionError,'Full owner lookup'):
            case.ask('Explain this question',conversationScope='open',_questionExplanation=True)

    def test_voice_keeps_open_conversation_scope(self):
        from android_host import AndroidPortal
        from types import SimpleNamespace
        import threading
        portal=object.__new__(AndroidPortal)
        captured=[]
        portal.bridge=SimpleNamespace(discuss_result=lambda body:captured.append(body) or {'text':'ok'})
        portal.discussion_slots=threading.BoundedSemaphore(2)
        portal.discuss({'text':'查看所有项目','_voice':True,'conversationScope':'open','selection':'unrelated-old-chat'})
        self.assertEqual(captured[0]['conversationScope'],'open')

    def test_cancelled_navigation_never_emits_ui_action(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        case.bridge.open_local_ui=Mock()
        def stopped():raise ValueError('dismissed')
        with self.assertRaisesRegex(ValueError,'dismissed'):
            case.ask('打开 Motchi Hub',_permitted=stopped)
        case.bridge.open_local_ui.assert_not_called()

if __name__=='__main__':unittest.main()
