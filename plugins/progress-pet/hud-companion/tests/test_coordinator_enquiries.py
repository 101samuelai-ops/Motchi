"""Coordinator regressions using isolated project files and original fake hosts."""
from pathlib import Path
import unittest
from unittest.mock import patch
import test_discussion_continuity as fixture
from dog_bridge import checklist
from checklist_sync import Store
from hub_routing import explicit_agents
import project_discussion as discussion


class CoordinatorEnquiryTests(unittest.TestCase):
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
