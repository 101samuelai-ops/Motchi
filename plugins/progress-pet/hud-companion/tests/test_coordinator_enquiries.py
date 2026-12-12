"""Coordinator regressions using isolated project files and original fake hosts."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import test_discussion_continuity as fixture
from dog_bridge import checklist
from checklist_sync import Store
from hub_routing import explicit_agents
from agent_mailbox import Mailbox
from agent_store import AgentStore, native_store
from chat_controller import ChatController
from chat_runtime import GENERAL_CHAT
from workbench import Workbench
import project_discussion as discussion


class CoordinatorEnquiryTests(unittest.TestCase):
    def test_general_chat_delegates_an_indirect_question_to_hermes(self):
        with tempfile.TemporaryDirectory() as root:
            case = fixture.ContinuityTests()
            case.setUp()
            self.addCleanup(case.tearDown)
            case.bridge.agent_store_root = Path(root) / 'agents'
            store = native_store(case.bridge)
            chat_path = store.folder / 'conversations.sqlite3'
            case.bridge.chat = ChatController(case.bridge, chat_path, shared_general=True, paper_planes=store.db)
            work = Workbench(store)
            folder = store.folder.parent / 'Projects' / 'General tasks'
            folder.mkdir(parents=True)
            project = work.call('register', {'path': str(folder)})['id']
            text = 'help me ask hermes what are my unread outlook emails'
            request = {'text': text, 'conversationScope': 'open', 'operationId': 'hermes-enquiry-fixture'}
            with patch('local_hermes.start') as launch:
                offline = case.bridge.discuss_result({**request, 'operationId': 'offline-enquiry-fixture'})
                self.assertIn('intended Hermes chat', offline['text'])
                mail = Mailbox(store)
                hermes = dict(project_id=project, agent_id='hermes', conversation_id='hermes-test', run_id='bound-run')
                mail.open(hermes)
                result = case.bridge.discuss_result(request)
                launch.assert_not_called()
            self.assertEqual(result['deliveryStatus'], 'waiting')
            self.assertEqual(case.calls, [])
            original, = mail.read(hermes)
            self.assertTrue(original['body'].startswith(text))
            self.assertIn('reply_to', original['body'])
            self.assertEqual(case.bridge.discuss_result(request)['generationId'], result['generationId'])
            self.assertEqual(len(mail.read(hermes)), 1)
            mail.send({**hermes, 'to': original['sender'], 'operation_id': 'progress-only', 'text': 'Looking it up.'})
            waiting = work.snapshot()['chatViews'][GENERAL_CHAT]['turns'][-1]
            self.assertEqual(waiting['answer'], 'Waiting for Hermes…')
            with store.connect() as db:
                db.execute('UPDATE agent_mailboxes SET expires=0 WHERE id=?', (original['sender'],))
            returned = mail.send({**hermes, 'reply_to': original['id'], 'operation_id': 'fixture-reply',
                                  'text': 'Two fixture messages are unread.'})
            restarted = Workbench(AgentStore(store.folder)).snapshot()
            answered = restarted['chatViews'][GENERAL_CHAT]['turns'][-1]
            self.assertEqual(answered['answer'], 'Hermes reported:\n\nTwo fixture messages are unread.')
            self.assertEqual(answered['result']['chatHandoff']['replyId'], returned['id'])
            self.assertEqual(case.bridge.chat.store.view('general')['turns'][-1]['answer'], answered['answer'])
            self.assertFalse(any(m['id'] in ('paper-plane:' + returned['id'],) for m in restarted['messages']))

    def test_workbench_delegation_uses_its_linked_project(self):
        with tempfile.TemporaryDirectory() as root:
            store = AgentStore(Path(root) / 'agents')
            work = Workbench(store)
            project = work.call('register', {'path': root})['id']
            route = dict(project_id=project, agent_id='hermes', conversation_id='project-test', run_id='run')
            mail = Mailbox(store)
            mail.open(route)
            question = 'Ask Hermes what remains'
            with patch('discussion_session.DiscussionSessions') as provider:
                result = work.enquire(dict(id='workbench-question', thread='fixture-chat', project=project, text=question))
                provider.assert_not_called()
            self.assertEqual(result['answer'], 'Waiting for Hermes…')
            original, = mail.read(route)
            mail.send({**route, 'reply_to': original['id'], 'operation_id': 'project-answer', 'text': 'One fixture task remains.'})
            view = work.snapshot()['chatViews']['fixture-chat']
            self.assertEqual([row['answer'] for row in view['turns']], ['Hermes reported:\n\nOne fixture task remains.'])

    def test_chinese_spoken_delegation_keeps_explicit_recipient(self):
        for text, agent in [
            ('莫奇，莫奇，帮我传给OpenCode一个信息，让他帮我跑一个测试。', 'opencode'),
            ('帮我让Codex测试 Alpha 的登录流程', 'codex'),
            ('把 Alpha 的界面修复任务交给 unknown-agent', 'unknown-agent'),
            ('Motchi, ask Copilot to test Alpha.', 'copilot'),
        ]:
            with self.subTest(text=text):
                self.assertEqual(discussion.work_request(text), text)
                self.assertEqual(explicit_agents(text), {agent})
        self.assertEqual(discussion.work_request('帮我跑一下测试'), '帮我跑一下测试')

    def test_enquiries_and_negated_examples_remain_read_only(self):
        for text in ('查一下所有项目的进度', '查询 Alpha 的历史', 'OpenCode 能做什么？',
                     '不要让 Codex 测试 Alpha', '如果让Codex修复会怎样？',
                     'How can I ask Codex to run tests?', 'What is the price using Codex?',
                     'How can I ask Hermes what email is unread?',
                     'help me ask my colleague what email is unread',
                     'Research Codex pricing'):
            with self.subTest(text=text):
                if text == 'Research Codex pricing':
                    self.assertFalse(explicit_agents(text))
                else:self.assertIsNone(discussion.work_request(text))

    def test_stat_permission_failure_becomes_unknown_never_zero_percent(self):
        original=Path.exists
        def denied(path):
            if path.name=='.progress-pet.json':raise PermissionError('private path')
            return original(path)
        with patch.object(Path,'exists',denied):result=checklist('/fixture/restricted')
        self.assertTrue(result['accessDenied'])
        self.assertIsNone(result['percent'])
        self.assertNotIn('private path',result['issue'])

    def test_denied_project_does_not_block_other_projects_or_saved_history(self):
        case=fixture.ContinuityTests();case.setUp();self.addCleanup(case.tearDown)
        alpha=case.rows[0]['cwd'];before=Path(alpha,'.progress-pet.json').read_bytes()
        case.review.history.ingest(alpha,'alpha-chat',[{'id':'evidence','role':'user','text':'Keep the existing theme.'}])
        original=Store.read
        def denied(store):
            if store.project==Path(alpha).resolve():raise PermissionError('private path')
            return original(store)
        with patch.object(Store,'read',denied):result=case.ask('Explain all projects')
        context=case.calls[-1][1]
        self.assertEqual(len(context['projects']),2)
        first,second=context['projects']
        self.assertTrue(first['sourceIssues'])
        self.assertEqual(first['history']['messages'][0]['text'],'Keep the existing theme.')
        self.assertIn('issue',first['projectMemory'])
        self.assertEqual(second['overallChecklist']['total'],1)
        self.assertTrue(result['caveat'])
        self.assertNotIn('private path',result['text']+result['caveat'])
        self.assertEqual(Path(alpha,'.progress-pet.json').read_bytes(),before)


if __name__=='__main__':unittest.main()
