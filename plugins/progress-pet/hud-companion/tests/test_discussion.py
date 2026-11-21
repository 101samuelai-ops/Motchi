import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from discussion_session import DiscussionSessions, DiscussionFailure, read_tool, prompt_context
from project_discussion import presentation, recorded_status_requested, route
from voice_companion import ends_conversation

CONTEXT = {'projects': [{'id': 'alpha', 'name': 'Alpha', 'history': {'messages': [
    {'id': 'm1', 'chat': 'a', 'text': 'Verified the microphone.', 'role': 'assistant', 'at': 1}]},
    'checklist': {'tasks': []}, 'review': {'partial': True}}]}


class FakeConnection:
    def __init__(self, command, event, disconnected):
        self.event, self.closed, self.calls, self.written = event, False, [], []
        self.thread_number, self.turn_number = 0, 0

    def call(self, method, params, **kwargs):
        self.calls.append((method, params))
        if method == 'thread/start':
            self.thread_number += 1
            return {'thread': {'id': 'thread-' + str(self.thread_number)}}
        if method == 'turn/start':
            self.turn_number += 1
            turn = 'turn-' + str(self.turn_number)
            self.event({'id': 'read', 'method': 'item/tool/call', 'params': {
                'threadId': params['threadId'], 'turnId': turn, 'tool': 'motchi_project_context',
                'arguments': {'projectId': 'alpha'}}})
            self.event({'method': 'item/completed', 'params': {'threadId': 'unrelated', 'turnId': turn,
                        'item': {'type': 'agentMessage', 'text': 'WRONG PROJECT'}}})
            self.event({'method': 'item/completed', 'params': {'threadId': params['threadId'], 'turnId': turn,
                        'item': {'type': 'agentMessage', 'text': '{"text":"Scoped answer"}'}}})
            self.event({'method': 'turn/completed', 'params': {'threadId': params['threadId'],
                        'turn': {'id': turn, 'status': 'completed'}}})
            return {'turn': {'id': turn}}
        return {}

    def write(self, value): self.written.append(value)
    def close(self): self.closed = True


class DiscussionTests(unittest.TestCase):
    def test_eta_questions_open_recorded_progress(self):
        projects = [{'id': 'alpha', 'name': 'Alpha'}, {'id': 'beta', 'name': 'Beta'}]
        for question in ('How long is left?', 'When will the task finish?', '还要多久？'):
            with self.subTest(question=question):
                self.assertTrue(recorded_status_requested(question))
                self.assertEqual(route(question, projects, selected='alpha')['projects'], projects[:1])
                self.assertEqual(route(question, projects, open_scope=True)['scope'], 'overview')
        self.assertEqual(route('What is an ETA?', projects, open_scope=True)['scope'], 'general')

    def test_voice_answer_past_old_cutoff_is_retained_once(self):
        from dog_bridge import VOICE_ANSWER_SECONDS
        now = [0.]
        class DelayedEvents:
            index = 0
            def put(self, message): pass
            def empty(self): return True
            def get(self, timeout):
                self.index += 1
                now[0] = 14
                if self.index == 1:
                    return {'method':'item/completed', 'params': {'threadId':'thread-1', 'turnId':'turn-1',
                        'item': {'type':'agentMessage', 'text':'{"text":"Delayed answer"}'}}}
                return {'method':'turn/completed', 'params': {'threadId':'thread-1',
                    'turn':{'id':'turn-1','status':'completed'}}}
        sessions = DiscussionSessions(['codex'], '/fixture', FakeConnection)
        sessions.events = DelayedEvents()
        try:
            with patch('discussion_session.time.monotonic', side_effect=lambda:now[0]):
                result = sessions.answer('alpha', 'Question', CONTEXT, {}, timeout=VOICE_ANSWER_SECONDS)
            self.assertEqual(json.loads(result)['text'], 'Delayed answer')
            self.assertEqual(len([m for m,p in sessions.connection.calls if m == 'turn/start']), 1)
        finally: sessions.close()

    def test_terminal_provider_error_is_prompt_safe_and_not_replayed(self):
        connections = []
        class FailedConnection(FakeConnection):
            def __init__(self, *args):
                super().__init__(*args)
                connections.append(self)
            def call(self, method, params, **kwargs):
                if method == 'turn/start':
                    self.calls.append((method, params))
                    self.event({'method': 'error', 'params': {
                        'threadId': params['threadId'], 'turnId': 'failed-turn', 'willRetry': False,
                        'error': {'message': '429 quota exceeded; private provider diagnostic'}}})
                    return {'turn': {'id': 'failed-turn'}}
                return super().call(method, params, **kwargs)
        sessions = DiscussionSessions(['codex'], '/fixture', FailedConnection)
        try:
            with self.assertRaises(DiscussionFailure) as caught:
                sessions.answer('alpha', 'Question', CONTEXT, {}, timeout=1)
            self.assertEqual(caught.exception.provider_code, 'rate_limit')
            self.assertNotIn('private', str(caught.exception))
            self.assertNotIn('alpha', sessions.sessions)
            self.assertEqual(len([m for m,p in connections[0].calls if m == 'turn/start']), 1)
            self.assertTrue(connections[0].closed)
            self.assertIsNone(sessions.connection)
        finally: sessions.close()

    def test_failed_connection_is_replaced_and_old_disconnect_is_ignored(self):
        connections = []
        class Connection(FakeConnection):
            def __init__(self, command, event, disconnected):
                super().__init__(command, event, disconnected)
                self.disconnected = disconnected
                connections.append(self)
            def call(self, method, params, **kwargs):
                if method == 'turn/start' and self is connections[0]:
                    raise TimeoutError('No response')
                if method == 'turn/start':
                    connections[0].disconnected()
                return super().call(method, params, **kwargs)
        sessions = DiscussionSessions(['codex'], '/fixture', Connection)
        try:
            with self.assertRaises(TimeoutError): sessions.answer('alpha', 'First question', CONTEXT, {})
            self.assertTrue(connections[0].closed)
            self.assertEqual(json.loads(sessions.answer('alpha', 'Next user question', CONTEXT, {}))['text'], 'Scoped answer')
            self.assertEqual(len(connections), 2)
        finally: sessions.close()

    def test_retry_notice_and_other_turn_errors_do_not_drop_answer(self):
        class RetryConnection(FakeConnection):
            def call(self, method, params, **kwargs):
                if method == 'turn/start':
                    for thread, retry in [('other-thread', False), (params['threadId'], True)]:
                        self.event({'method': 'error', 'params': {
                            'threadId': thread, 'turnId': 'turn-1', 'willRetry': retry,
                            'error': {'message': 'connection temporarily unavailable'}}})
                return super().call(method, params, **kwargs)
        sessions = DiscussionSessions(['codex'], '/fixture', RetryConnection)
        try:
            self.assertEqual(json.loads(sessions.answer('alpha', 'Question', CONTEXT, {}))['text'], 'Scoped answer')
        finally: sessions.close()

    def test_prompt_is_small_but_tools_keep_exact_history(self):
        import copy
        context = copy.deepcopy(CONTEXT)
        context['projects'][0]['history']['messages'][0]['text'] = 'Verified microphone. ' * 800
        context['projects'][0]['checklist']['tasks'] = [{'id': str(n), 'title': 'Task '+str(n)} for n in range(300)]
        compact = prompt_context(context)
        self.assertLess(len(json.dumps(compact)), len(json.dumps(context)) / 8)
        self.assertEqual(read_tool('motchi_project_context', {'projectId':'alpha'}, context), context['projects'][0])
        self.assertNotIn('history', compact['projects'][0])
        excerpt = compact['projects'][0]['initialEvidence']['messages'][0]
        self.assertEqual(excerpt['id'], 'm1')
        self.assertIn(excerpt['text'], context['projects'][0]['history']['messages'][0]['text'])
        self.assertTrue(excerpt['truncated'])
        self.assertFalse(compact['projects'][0]['initialEvidence']['complete'])

    def test_tools_cannot_read_another_project(self):
        with self.assertRaises(ValueError): read_tool('motchi_project_context', {'projectId': 'beta'}, CONTEXT)
        with self.assertRaises(ValueError): read_tool('send_work', {'projectId': 'alpha'}, CONTEXT)
        result = read_tool('motchi_find_evidence', {'projectId': 'alpha', 'query': 'microphone'}, CONTEXT)
        self.assertEqual(result['messages'][0]['id'], 'm1')
        self.assertTrue(result['limitedToRetrievedHistory'])

    def test_reuse_and_project_isolation(self):
        sessions = DiscussionSessions(['codex'], '/fixture', FakeConnection)
        try:
            for key in ('alpha', 'alpha', 'beta'):
                result = sessions.answer(key, 'Question', CONTEXT, {})
                self.assertEqual(json.loads(result)['text'], 'Scoped answer')
            starts = [p for m,p in sessions.connection.calls if m == 'thread/start']
            self.assertEqual(len(starts), 2)
            self.assertEqual(starts[0]['sandbox'], 'read-only')
            self.assertFalse(starts[0]['config']['features.shell_tool'])
            self.assertTrue(sessions.connection.written[0]['result']['success'])
        finally: sessions.close()

    def test_cancelled_turn_is_not_reused(self):
        sessions = DiscussionSessions(['codex'], '/fixture', FakeConnection)
        count = 0
        def cancelled():
            nonlocal count
            count += 1
            if count >= 3: raise ValueError('cancelled')
        with self.assertRaises(ValueError): sessions.answer('alpha', 'Question', CONTEXT, {}, cancelled)
        self.assertNotIn('alpha', sessions.sessions)
        sessions.close()

    def test_context_cache_is_bounded(self):
        sessions = DiscussionSessions(['codex'], '/fixture', FakeConnection)
        for n in range(9): sessions.answer(str(n), 'Question', CONTEXT, {})
        self.assertEqual(len(sessions.sessions), 6)
        self.assertEqual(len([m for m,p in sessions.connection.calls if m == 'thread/unsubscribe']), 3)
        sessions.close()

    def test_rotated_and_reconnected_sessions_receive_recent_exchange(self):
        sessions = DiscussionSessions(['codex'], '/fixture', FakeConnection)
        context = {**CONTEXT, 'conversation':[{'role':'assistant','text':'Choose Agent HUD or Agent Hunt.'}] +
            [{'role':'user','text':'Follow-up '+str(n)} for n in range(10)]}
        prompt = json.dumps(prompt_context(context))
        try:
            for _ in range(13): sessions.answer('alpha', prompt, context, {})
            starts = [p for m,p in sessions.connection.calls if m=='thread/start']
            self.assertEqual(len(starts), 2)
            sent = [p for m,p in sessions.connection.calls if m=='turn/start'][-1]
            self.assertIn('Choose Agent HUD or Agent Hunt.', sent['input'][0]['text'])
            sessions.last_used -= 121
            sessions.answer('alpha', prompt, context, {})
            sent = [p for m,p in sessions.connection.calls if m=='turn/start'][-1]
            self.assertIn('Choose Agent HUD or Agent Hunt.', sent['input'][0]['text'])
        finally: sessions.close()

    def test_semantic_dismissal_has_no_task_effect(self):
        answer = json.dumps({'text': 'See you later.', 'details': '', 'nextStep': '', 'caveat': '',
                             'intent': 'dismiss', 'evidence': [], 'priorities': []})
        for question in ("Let's pick this up another day", '我们下次再聊', 'Could we stop for now?'):
            self.assertTrue(presentation(answer, {'projects': []}, set(), question)['dismissed'])
        for question in ('Finish the project', 'What does goodbye mean?', '翻译“再见”', 'The task is done', "Don't go", '不要结束对话', 'If I say goodbye'):
            self.assertNotIn('dismissed', presentation(answer, {'projects': []}, set(), question))

    def test_common_endings_are_immediate(self):
        for phrase in ("that's all", "let's stop here", 'talk to you later', '先聊到这里吧', '回头再聊', '就这样吧'):
            self.assertTrue(ends_conversation(phrase), phrase)
        for phrase in ('The task is done', 'Explain goodbye', 'Stop the project', '完成任务'):
            self.assertFalse(ends_conversation(phrase), phrase)


if __name__ == '__main__': unittest.main()
