"""A provider that is still responding must not lose its completed answer."""
import json
from pathlib import Path
import queue
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from discussion_session import DiscussionSessions


class Connection:
    def __init__(self, command, event, disconnected):
        self.closed = False
        self.calls = []
    def call(self, method, params, **kwargs):
        self.calls.append((method, params))
        return {'thread': {'id': 'enquiry'}, 'turn': {'id': 'own-turn'}}
    def close(self): self.closed = True


class Events:
    def __init__(self, clock, events): self.clock, self.events = clock, iter(events)
    def empty(self): return True
    def get(self, timeout):
        seconds, method, thread = next(self.events)
        self.clock[0] = seconds
        return {'method': method, 'params': {'threadId': thread, 'turnId': 'own-turn',
            'delta': 'Still composing', 'item': {'type': 'agentMessage', 'text': '{"text":"Answer retained"}'},
            'turn': {'id': 'own-turn', 'status': 'completed'}}}


class Deadlines(unittest.TestCase):
    def run_answer(self, events, **kwargs):
        now = [0.]
        sessions = DiscussionSessions(['codex'], '/fixture', Connection)
        sessions.events = Events(now, events)
        with patch('discussion_session.time.monotonic', side_effect=lambda: now[0]):
            try:
                result = sessions.answer('side-chat', 'Explain', {'projects': []}, {}, timeout=30, **kwargs)
                self.assertEqual(sum(m == 'turn/start' for m, _ in sessions.connection.calls), 1)
                return json.loads(result)
            finally: sessions.close()

    def test_active_answer_survives_the_old_thirty_second_deadline(self):
        self.assertEqual(self.run_answer([
            (20, 'item/agentMessage/delta', 'enquiry'),
            (40, 'item/agentMessage/delta', 'enquiry'),
            (58, 'item/completed', 'enquiry'),
            (59, 'turn/completed', 'enquiry')])['text'], 'Answer retained')

    def test_foreign_events_do_not_extend_idle_timeout(self):
        with self.assertRaises(TimeoutError):
            self.run_answer([(20, 'item/agentMessage/delta', 'unrelated'),
                             (31, 'item/agentMessage/delta', 'unrelated')])

    def test_continuous_activity_has_a_hard_ceiling(self):
        with self.assertRaises(TimeoutError):
            self.run_answer([(n, 'item/agentMessage/delta', 'enquiry') for n in (20, 40, 60, 80, 100, 121)], max_seconds=120)


if __name__ == '__main__': unittest.main()
