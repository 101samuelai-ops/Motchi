"""Real inbox + HUD projection: transport changes must not invent a new question."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/completion-pet/scripts'))
from attention_inbox import Inbox, project_id
from hud_conversation import Conversation


class QuestionIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inbox = Inbox(self.root)
        self.card = dict(id='owner-request', source='codex', sessionId='chat-a', kind='question', answersQuestion=True,
                         cwd=str(self.root), createdAt='1970-01-01T00:01:40Z', questions=[dict(
                             answerKey=json.dumps(['request_user_input_async', 'call-a', 0]),
                             question='Which layout?', options=[dict(label='Compact'), dict(label='Wide')])])
        self.adapter = Conversation(self.root, transport=self.transport, clock=lambda: 100)

    def transport(self, body):
        self.assertEqual(body['action'], 'snapshot', 'These checks cannot answer or send work')
        return dict(questions=[copy.deepcopy(self.card)], sessions=[], replies=[], completions=[], deliveries=[])

    def hud(self):
        self.adapter.refresh()
        items = {}
        self.adapter.merge(items)
        return list(items.values())

    def local(self, call='call-a', questions=None):
        questions = questions or [dict(index=0, question='Which layout?', options=['Compact', 'Wide'])]
        return [dict(id='chat-a', cwd=str(self.root), questions=[dict(id='local:'+call, callId=call, source='local',
                     asyncQuestion=True, **{'async': True}, canReply=False, entries=questions,
                     question='\n\n'.join(q['question'] for q in questions), options=questions[0]['options'])], approvals=[])]

    def sync(self, items, now=100):
        return self.inbox.sync(items, dict(notificationBatchSeconds=0), now=now)

    def dismiss(self, ids):
        self.inbox.action(dict(operation='dismiss', operationId='dismiss-fixture', entryIds=ids), set(), now=101)

    def test_dismissed_hud_question_stays_closed_when_local_reader_takes_over(self):
        first = self.hud()
        original = copy.deepcopy(first)
        ids = self.sync(first)['entryIds']
        self.dismiss(ids)
        self.sync([], 102)
        self.assertEqual(self.sync(self.local(), 103)['entryIds'], [])
        self.assertEqual(first, original)
        self.assertEqual(self.inbox.view()['metrics']['decisionsResolved'], 0)

    def test_dismissed_local_question_stays_closed_when_hud_reconnects(self):
        self.dismiss(self.sync(self.local())['entryIds'])
        self.inbox = Inbox(self.root)
        self.assertEqual(self.sync(self.hud(), 103)['entryIds'], [])

    def test_owner_rotation_keeps_presentation_identity_but_changes_reply_binding(self):
        first = self.hud()
        self.dismiss(self.sync(first)['entryIds'])
        self.card.update(id='reconnected-owner-request', createdAt='1970-01-01T00:01:45Z')
        second = self.hud()
        self.assertNotEqual(first[0]['questions'][0]['id'], second[0]['questions'][0]['id'])
        self.assertEqual(self.sync(second, 105)['entryIds'], [])

    def test_two_readers_produce_one_notice_and_prefer_reply_capable_binding(self):
        local = self.local()
        imported = self.hud()[0]['questions'][0]
        local[0]['questions'].append(imported)
        self.assertEqual(len(self.sync(local)['entryIds']), 1)
        active = [e for e in self.inbox.view()['entries'] if not e.get('resolvedAt')]
        self.assertEqual(active[0]['sourceId'], imported['id'])

    def test_other_question_in_same_call_and_new_call_still_notify(self):
        self.dismiss(self.sync(self.hud())['entryIds'])
        second = dict(index=1, question='Which colour?', options=['Blue', 'Green'])
        original = dict(index=0, question='Which layout?', options=['Compact', 'Wide'])
        ready = self.sync(self.local(questions=[original, second]), 103)
        self.assertEqual(len(ready['entryIds']), 1)
        self.assertEqual(len(self.sync(self.local(call='call-b'), 104)['entryIds']), 1)

    def test_changed_wording_or_choices_is_a_new_notice(self):
        self.dismiss(self.sync(self.hud())['entryIds'])
        self.card['questions'][0]['question'] = 'Which layout for mobile?'
        self.assertEqual(len(self.sync(self.hud(), 103)['entryIds']), 1)
        self.card['questions'][0]['question'] = 'Which layout?'
        self.card['questions'][0]['options'].append(dict(label='Automatic'))
        self.assertEqual(len(self.sync(self.hud(), 104)['entryIds']), 1)

    def test_dismissal_cannot_cross_chat_or_provider(self):
        self.dismiss(self.sync(self.hud())['entryIds'])
        self.card['sessionId'] = 'chat-b'
        self.assertEqual(len(self.sync(self.hud(), 103)['entryIds']), 1)
        self.card.update(sessionId='chat-a', source='claude')
        self.assertEqual(len(self.sync(self.hud(), 104)['entryIds']), 1)

    def test_existing_legacy_dismissal_is_retained_during_upgrade(self):
        item = self.local()[0]
        old_id = hashlib.sha256(json.dumps([project_id(self.root), 'chat-a', 'question', 'local:call-a']).encode()).hexdigest()[:32]
        self.inbox.data['entries'][old_id] = dict(id=old_id, projectId=project_id(self.root), projectName='Fixture',
            selection='chat-a', kind='question', sourceId='local:call-a', title='Which layout?', action='Review',
            supported=False, taskId=None, firstSeen=90, dismissed=True, resolvedAt=None, notifiedAt=95)
        self.inbox.save()
        self.inbox = Inbox(self.root)
        self.assertEqual(self.sync(self.hud(), 103)['entryIds'], [])
        self.assertEqual(self.inbox.view()['metrics']['decisionsResolved'], 0)

    def test_late_dismiss_of_a_legacy_entry_reaches_the_current_notice(self):
        source = self.hud()[0]['questions'][0]['id']
        old_id = hashlib.sha256(json.dumps([project_id(self.root), 'chat-a', 'question', source]).encode()).hexdigest()[:32]
        self.inbox.data['entries'][old_id] = dict(id=old_id, projectId=project_id(self.root), projectName='Fixture',
            selection='chat-a', kind='question', sourceId=source, title='Which layout?', action='Review',
            supported=True, taskId=None, firstSeen=90, dismissed=False, resolvedAt=None, notifiedAt=None)
        self.sync(self.hud(), 100)
        self.dismiss([old_id])
        self.assertEqual(self.sync(self.local(), 103)['entryIds'], [])
        self.inbox.mark_resolved('chat-a', source, now=104)
        self.assertEqual(self.inbox.view()['metrics']['decisionsResolved'], 1)

    def test_upgrade_preserves_dismissal_for_all_questions_in_a_legacy_group(self):
        questions = [dict(index=0, question='Which layout?', options=['Compact', 'Wide']),
                     dict(index=1, question='Which colour?', options=['Blue', 'Green'])]
        old_id = hashlib.sha256(json.dumps([project_id(self.root), 'chat-a', 'question', 'local:call-a']).encode()).hexdigest()[:32]
        self.inbox.data['entries'][old_id] = dict(id=old_id, projectId=project_id(self.root), projectName='Fixture',
            selection='chat-a', kind='question', sourceId='local:call-a', title='Which layout?\n\nWhich colour?',
            action='Review', supported=False, taskId=None, firstSeen=90, dismissed=True, resolvedAt=None, notifiedAt=None)
        self.assertEqual(self.sync(self.local(questions=questions), 103)['entryIds'], [])


if __name__ == '__main__':
    unittest.main()
