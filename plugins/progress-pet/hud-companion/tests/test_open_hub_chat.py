"""Open Hub conversation regression: isolated folders and fake agent transport only."""
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch
import test_discussion_continuity as fixture
from agent_store import native_store
import project_discussion as D


class OpenHubChatTests(unittest.TestCase):
    def setUp(self):
        self.case = fixture.ContinuityTests(); self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.bridge = self.case.bridge
        self.bridge.items = {r['id']:r for r in self.case.rows}
        self.sent = []
        def launch(cwd, title, text):
            self.sent.append((cwd, text))
            return {'selection':'new-owned-chat', 'text':'Task started.'}
        self.bridge.control = SimpleNamespace(start_task=launch)
        native_store(self.bridge).setting('hub_routing', {
            'coordinator':'codex', 'roles':{'coding':'codex','research':'codex','writing':'codex'},
            'setupComplete':True, 'autoDispatchTasks':True})

    def ask(self, text, **extra):
        return self.bridge.discuss_result(dict(text=text, conversationScope='open',
                                              operationId='open-task-12345', **extra))

    def pending(self):
        self.bridge.discussion_contexts = {'general':{'at':time.monotonic(), 'pending':{
            'id':'old-choice','question':'Fix the header','at':time.monotonic(),
            'projects':[p['id'] for p in self.case.projects]}}}

    def test_screenshot_scope_correction_escapes_choice_without_sending(self):
        self.pending()
        result = self.ask('this is a general task, not a current project that we have')
        self.assertEqual(result['scope'], 'general')
        self.assertNotIn('choices', result)
        self.assertNotIn('pending', self.bridge.discussion_contexts['general'])
        self.assertFalse(self.sent)

    def test_screenshot_creates_named_project_and_survives_repeated_request(self):
        self.pending()
        result = self.ask('can you create a new project name general task?')
        self.assertEqual(result.get('answerSource'), 'projectCreated')
        projects = native_store(self.bridge).list_projects()
        self.assertEqual([p['name'] for p in projects], ['general task'])
        self.assertTrue(Path(projects[0]['path']).is_dir())
        self.assertNotIn('choices', result)
        self.assertFalse(self.sent)
        self.ask('can you create a new project name general task?')
        self.assertEqual(len(native_store(self.bridge).list_projects()), 1)

    def test_general_task_starts_in_own_workspace_without_full_discovery(self):
        self.bridge.snapshot = lambda: self.fail('Full snapshot blocks conversation')
        result = self.ask('Research local speech recognition tools')
        self.assertEqual(result.get('deliveryStatus'), 'accepted')
        self.assertEqual(len(self.sent), 1)
        self.assertNotIn(self.sent[0][0], [p['cwd'] for p in self.case.projects])
        self.assertEqual(self.sent[0][1].split('\n\n',1)[0], 'Research local speech recognition tools')

    def test_polite_new_chat_needs_task_not_existing_project(self):
        self.pending()
        first = self.ask('Can you open a new chat?')
        self.assertTrue(first.get('awaitingAnswer'))
        self.assertNotIn('choices', first)
        result = self.ask('Research local speech recognition tools')
        self.assertEqual(result.get('deliveryStatus'), 'accepted')
        self.assertEqual(len(self.sent), 1)

    def test_new_project_next_task_uses_that_folder(self):
        self.ask('Create a new project called Travel notes')
        result = self.ask('Write a packing checklist')
        self.assertEqual(result.get('deliveryStatus'), 'accepted')
        self.assertEqual(Path(self.sent[0][0]).name, 'Travel notes')

    def test_general_chat_after_creation_does_not_start_work(self):
        self.ask('Create a new project called Travel notes')
        result = self.ask('What is the difference between a train and a tram?')
        self.assertEqual(result['scope'], 'general')
        self.assertFalse(self.sent)

    def test_new_chat_does_not_reuse_old_task_or_passive_selection(self):
        self.bridge.discussion_contexts = {'general':{'at':time.monotonic(), 'lastWork':{
            'cwd':self.case.projects[0]['cwd'],'text':'Delete old files','at':time.monotonic()}}}
        result = self.ask('Open a new chat', selection='alpha-chat')
        self.assertTrue(result.get('awaitingAnswer'))
        self.assertFalse(self.sent)

    def test_general_scope_and_inventory_use_cached_catalog(self):
        self.bridge.snapshot = lambda: self.fail('Full snapshot blocks conversation')
        self.assertEqual(self.ask('What projects do we have?')['scope'], 'overview')
        self.assertEqual(self.ask('How can you help me?')['scope'], 'general')

    def test_question_explanation_never_creates_project(self):
        self.ask('Create a new project called Never', _questionExplanation=True)
        self.assertFalse(native_store(self.bridge).list_projects())
        self.assertFalse(self.sent)

    def test_names_are_not_paths_or_shell_commands(self):
        for name in ('../escape', '/tmp/escape', 'a\\b', '.', 'CON', '$(touch bad)'):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    self.ask('Create a new project called '+name)
        self.assertFalse(self.sent)

    def test_creation_questions_and_quotes_are_not_actions(self):
        for text in ('How do I create a new project called Trip?', 'Do not create a new project called Trip',
                     'Explain "create a new project called Trip"', 'Maybe create a new project called Trip'):
            with self.subTest(text=text):
                self.ask(text)
                self.assertFalse(native_store(self.bridge).list_projects())

    def test_chinese_creation_and_general_scope(self):
        self.pending()
        self.assertEqual(self.ask('这是一个普通聊天，不属于现有项目')['scope'], 'general')
        result = self.ask('帮我创建一个新项目，叫旅行计划')
        self.assertEqual(result.get('answerSource'), 'projectCreated')
        self.assertEqual(native_store(self.bridge).list_projects()[0]['name'], '旅行计划')

    def test_existing_project_task_keeps_exact_recipient_policy(self):
        result = self.ask('Fix the Alpha header')
        self.assertNotIn('choices', result)
        self.assertFalse(self.sent)  # No reachable Alpha destination in this fixture.
        self.assertFalse(native_store(self.bridge).setting('hub_general_project'))

    def test_manual_mode_needs_explicit_confirmation_for_new_task(self):
        store=native_store(self.bridge)
        store.setting('hub_routing',dict(store.setting('hub_routing'),autoDispatchTasks=False))
        result=self.ask('Write a packing checklist')
        self.assertTrue(result.get('awaitingAnswer'));self.assertFalse(self.sent)
        self.assertEqual(self.ask('What is a checklist?')['scope'],'general')
        self.assertFalse(self.sent)
        self.assertEqual(self.ask('send task')['deliveryStatus'],'accepted')
        self.assertEqual(self.sent[0][1].split('\n\n',1)[0],'Write a packing checklist')

    def test_helper_named_projects_do_not_capture_general_help(self):
        for row in self.case.rows:row['progress']['name']='help';row['title']='help'
        result=self.ask('can you help me research local transcription?')
        self.assertEqual(result.get('deliveryStatus'),'accepted')
        self.assertNotIn('choices',result)

    def test_asking_while_choosing_project_name_does_not_create_that_sentence(self):
        self.ask('Create a new project')
        self.assertEqual(self.ask('How are you today')['scope'],'general')
        self.assertFalse(native_store(self.bridge).list_projects())

    def test_new_project_link_cannot_escape_hub_projects(self):
        parent=native_store(self.bridge).folder.parent/'Projects';parent.mkdir()
        (parent/'Escape').symlink_to(self.case.rows[0]['cwd'],target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'link'):
            self.ask('Create a new project called Escape')
        self.assertFalse(native_store(self.bridge).list_projects())


if __name__ == '__main__': unittest.main()
