"""Conversational replies stay with the question, using isolated projects only."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from dog_bridge import DogBridge, checklist
from checklist_sync import Checklists
import project_discussion as D
from discussion_session import prompt_context
from voice_companion import VoiceCompanion


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.rows = []
        for key in ('alpha', 'beta'):
            folder = root / key; folder.mkdir()
            (folder / '.progress-pet.json').write_text(json.dumps({'name': key.title(), 'tasks': [
                {'id':'hud','title':'Agent HUD conversation','done':False}]}))
            self.rows.append({'id':key+'-chat','cwd':str(folder),'title':key.title()+' build',
                'status':'idle','progress':checklist(folder)})
        self.review = Checklists(history_path=root/'private.sqlite3')
        self.bridge = object.__new__(DogBridge)
        self.bridge.root = root
        self.bridge.checklists = self.review
        self.bridge.ask_locks = {}; self.bridge.history = {}
        self.bridge.snapshot = lambda: {'items':self.rows}
        self.calls = []
        def answer(target, question, **options):
            context = options['discussion_context']
            history = self.bridge.history.get(context['historyKey'], [])
            self.calls.append((question, context, list(history)))
            return json.dumps({'scope':context['scope'],
                'projectId':context['projects'][0]['id'] if context['scope']=='project' else None,
                'text':'Do you mean Agent HUD or Agent Hunt?', 'details':'', 'nextStep':'', 'caveat':'', 'evidence':[]})
        self.bridge.ask = answer
        self.projects = D.grouped(self.rows)

    def tearDown(self):
        self.review.close(); self.review.history.close(); self.temp.cleanup()

    def ask(self, text, selection='alpha-chat', **extra):
        return self.bridge.ask_result({'action':'ask','text':text,'selection':selection, **extra})

    def test_short_answer_does_not_route_shared_topic_again(self):
        self.ask('Explain the differences between agent tools')
        for reply in ('Agent HUD', 'H, U, D.', 'the first one', 'Why?'):
            result = self.ask(reply)
            self.assertEqual(result['scope'], 'general')
            self.assertIn('Agent HUD or Agent Hunt', self.calls[-1][2][-1]['text'])
            self.assertEqual(self.calls[-1][0], reply)

    def test_project_answer_and_explicit_switch(self):
        self.ask('Explain Alpha')
        result = self.ask('Agent HUD')
        self.assertEqual(result['projectId'], self.projects[0]['id'])
        result = self.ask('Explain Beta')
        self.assertEqual(result['projectId'], self.projects[1]['id'])
        self.assertEqual(self.calls[-1][2], [])
        result = self.ask('H, U, D.', selection='beta-chat')
        self.assertEqual(result['projectId'], self.projects[1]['id'])
        self.assertTrue(self.calls[-1][2])
        self.assertEqual(self.ask('Hello, how are you?', selection='beta-chat')['scope'], 'general')

    def test_project_choice_resumes_original_and_token_is_single_use(self):
        initial = self.ask('Agent HUD')
        self.assertEqual(initial['scope'], 'choice')
        self.assertEqual(len(initial['choices']), 2)
        result = self.ask('Beta', projectChoice=self.projects[1]['id'], clarificationId=initial['clarificationId'])
        self.assertEqual(result['projectId'], self.projects[1]['id'])
        self.assertEqual(self.calls[-1][0], 'Agent HUD')
        with self.assertRaisesRegex(ValueError, 'expired'):
            self.ask('Beta', projectChoice=self.projects[1]['id'], clarificationId=initial['clarificationId'])

    def test_project_progress_with_attachment_reaches_the_answer_model(self):
        question = 'What is the current progress on Alpha based on the attachment?'
        attachment_text = b'Synthetic progress evidence: 7 of 12 tasks done.'
        attachment = {'name': 'progress.txt', 'data': base64.b64encode(attachment_text).decode('ascii')}
        original = self.bridge.ask
        with patch.object(self.bridge, 'ask', wraps=original) as ask:
            self.assertEqual(self.ask(question)['scope'], 'project')
            ask.assert_not_called()
            self.assertEqual(self.ask(question, attachments=[attachment])['scope'], 'project')
            ask.assert_called_once()
        self.assertEqual(ask.call_args.args[1], question)
        bundle = ask.call_args.kwargs['attachments']
        self.assertEqual(bundle['documents'][0]['text'], attachment_text.decode('ascii'))

    def test_voice_and_typing_share_choice_without_query_concatenation(self):
        voice = VoiceCompanion(lambda _: '', lambda:self.projects, lambda *a:None,
            lambda _:True, discuss=self.bridge.discuss_result)
        request = {'generation':'generation-fixture', 'activated':True, 'selection':'alpha-chat'}
        first = voice.run('fixture', request, b'', transcript='Agent HUD')
        self.assertEqual(first['scope'], 'choice')
        self.assertTrue(voice.choice_pending('fixture', request['generation']))
        result = voice.run('fixture', {**request, 'session':first['session']}, b'', transcript='the second one')
        self.assertEqual(result['projectId'], self.projects[1]['id'])
        self.assertEqual(self.calls[-1][0], 'Agent HUD')
        self.assertFalse(voice.choice_pending('fixture', request['generation']))

    def test_choice_rejects_stale_unknown_and_other_chat(self):
        first = self.ask('Agent HUD')
        for extra in ({'projectChoice':'unknown','clarificationId':first['clarificationId']},
                      {'projectChoice':self.projects[0]['id'],'clarificationId':'stale'}):
            with self.assertRaises(ValueError): self.ask('Alpha', **extra)
        with self.assertRaises(ValueError):
            self.ask('Alpha', selection='beta-chat', projectChoice=self.projects[0]['id'], clarificationId=first['clarificationId'])
        self.assertEqual(self.ask('not sure')['clarificationId'], first['clarificationId'])
        result = self.ask('the second one')
        self.assertEqual(result['projectId'], self.projects[1]['id'])

    def test_choice_expiry_cancellation_and_new_topic(self):
        first = self.ask('Agent HUD')
        self.bridge.discussion_contexts['alpha-chat']['pending']['at'] -= 601
        with self.assertRaisesRegex(ValueError, 'expired'):
            self.ask('Alpha', projectChoice=self.projects[0]['id'], clarificationId=first['clarificationId'])
        self.ask('Agent HUD')
        self.assertNotIn('choices', self.ask('cancel'))
        self.ask('Agent HUD')
        self.assertEqual(self.ask('Explain what a cache is')['scope'], 'general')
        self.assertEqual(self.calls[-1][0], 'Explain what a cache is')

    def test_cancelled_answer_preserves_original_choice(self):
        first = self.ask('Agent HUD')
        original = self.bridge.ask
        def cancelled(*args, **kwargs): raise ValueError('Superseded')
        self.bridge.ask = cancelled
        with self.assertRaises(ValueError): self.ask('second')
        self.bridge.ask = original
        self.assertEqual(self.ask('first')['projectId'], self.projects[0]['id'])
        self.assertEqual(self.calls[-1][0], 'Agent HUD')

    def test_recent_history_replay_is_scoped_and_bounded(self):
        self.ask('Explain what a cache is')
        for n in range(18): self.ask('Tell me more about that '+str(n))
        history = self.calls[-1][2]
        replay = prompt_context({'projects':[], 'conversation':history})['conversation']
        self.assertEqual(replay, history)
        self.assertEqual(len(replay), 24)
        self.assertIn('about that 5', replay[0]['text'])
        self.ask('Explain what a cache is', selection='beta-chat')
        self.assertFalse(self.calls[-1][2])
        huge = [{'role':'user','text':'x'*3000} for _ in range(40)]
        bounded = D.recent_conversation(huge)
        self.assertLessEqual(sum(len(m['text']) for m in bounded), 16000)
        self.assertTrue(all(len(m['text'])==3000 for m in bounded))

    def test_new_work_is_a_draft_never_a_continuation_answer(self):
        self.ask('Explain Alpha')
        result = self.ask('Please fix the layout')
        self.assertIn('Assign an agent', result['text'])
        self.assertNotIn('workProposal', result)
        self.assertEqual(len(self.calls), 1)  # No provider/selected-chat fallback.


if __name__ == '__main__': unittest.main()
