"""Request presentation history survives refreshes without deciding requests."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/completion-pet/scripts'))
from attention_inbox import Inbox
from dog_bridge import DogBridge


class DismissalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inbox = Inbox(self.root)
        self.item = dict(id='chat-a', cwd=str(self.root), questions=[dict(id='q1', question='Which layout?', canReply=True)],
                         approvals=[dict(id='p1', reason='Allow access?', canDecide=False)])
        self.settings = dict(notificationBatchSeconds=0)

    def sync(self, items=None, now=100):
        return self.inbox.sync([self.item] if items is None else items, self.settings, now=now)

    def action(self, operation, **args):
        return self.inbox.action(dict(operation=operation, operationId=operation+'-fixture', **args), set(), now=110)

    def test_reconnect_retains_acknowledgement_and_original_batch(self):
        first = self.sync()
        self.action('noticeShown', entryIds=first['entryIds'])
        self.sync([], now=120)
        self.assertEqual(self.sync(now=130)['entryIds'], [])
        for row in self.inbox.view()['entries']:
            self.assertEqual(row['firstSeen'], 100)
            self.assertEqual(row['notifiedAt'], 110)
            self.assertIsNone(row['resolvedAt'])
            self.assertNotIn('handledAt', row)

    def test_dismiss_before_ack_survives_restart_without_resolving_owner(self):
        ids = self.sync()['entryIds']
        original = copy.deepcopy(self.item)
        self.action('dismiss', entryIds=ids)
        self.sync([], now=120)
        self.inbox = Inbox(self.root)
        self.assertEqual(self.sync(now=130)['entryIds'], [])
        self.assertEqual(self.item, original)
        self.assertEqual(self.inbox.view()['metrics']['decisionsResolved'], 0)
        self.assertTrue(all(row['dismissed'] and not row.get('handledAt') for row in self.inbox.view()['entries']))

    def test_new_question_still_notifies_and_unseen_approval_is_preserved(self):
        self.sync()
        rows = self.inbox.view()['entries']
        question = next(row for row in rows if row['kind'] == 'question')
        approval = next(row for row in rows if row['kind'] == 'approval')
        self.action('dismiss', entryId=question['id'])
        self.assertEqual(self.sync(now=130)['entryIds'], [approval['id']])
        self.item['questions'].append(dict(id='q2', question='Which colour?', canReply=True))
        ready = self.sync(now=140)['entryIds']
        self.assertEqual(len(ready), 2)
        self.assertNotIn(question['id'], ready)

    def test_batch_dismiss_is_atomic_and_idempotent(self):
        ids = self.sync()['entryIds']
        with self.assertRaises(ValueError):
            self.action('dismiss', entryIds=[ids[0], 'unknown'])
        self.assertFalse(any(row['dismissed'] for row in self.inbox.view()['entries']))
        self.action('dismiss', entryIds=ids+ids)
        self.action('dismiss', entryIds=ids)
        self.assertEqual(self.inbox.view()['metrics']['dismissals'], 2)

    def test_entry_action_does_not_wait_for_a_catalog_refresh(self):
        ids = self.sync()['entryIds']
        bridge = object.__new__(DogBridge)
        bridge.inbox = self.inbox
        def unexpected_refresh():
            self.fail('Entry dismissal must not wait on source discovery')
        bridge.snapshot = unexpected_refresh
        result = bridge.handle_action(dict(action='attentionAction', operation='dismiss', entryIds=ids, operationId='bridge-dismiss'))
        self.assertTrue(all(row['dismissed'] for row in result['attentionInbox']['entries']))


if __name__ == '__main__':
    unittest.main()
