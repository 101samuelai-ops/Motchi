"""A routed task uses its own accepted plan and a labeled remaining-time range."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_mcp import Connection
from agent_store import AgentStore
from workbench import Workbench


class TaskProgressTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.path = root / 'Project'
        self.path.mkdir()
        self.store = AgentStore(root / 'state')
        self.hub = Workbench(self.store)
        self.project = self.hub.call('register', {'path': str(self.path)})['id']
        self.worker = Connection(self.store, 'codex', [self.path])
        self.foreign = Connection(self.store, 'copilot', [self.path])
        self.context = dict(project_id=self.project, conversation_id='receiver-chat', run_id='receiver-run')
        self.mailbox = self.worker.call('open_mailbox', self.context)['id']
        self.steps = [
            dict(id='code', title='Make the fix', status='completed'),
            dict(id='check', title='Run the focused test', status='in_progress'),
        ]
        self.estimate = dict(min_seconds=60, max_seconds=180, basis='One focused test remains.')

    def send(self, task='test-task', instruction='Fix the sample'):
        args = dict(id=task, project=self.project, role='coding', text=instruction,
                    target=dict(kind='mailbox', id=self.mailbox))
        routed = self.hub.call('route_task', args)
        draft = self.hub.call('claim', dict(id=routed['draft']['id'], revision=routed['draft']['revision']))
        plane = self.hub.call('send_mailbox', {'draft': draft})
        self.hub.call('receipt', {'id': draft['id'], 'receipt': plane})
        return plane['id']

    def publish(self, **extra):
        args = dict(self.context, event_id='plan-start', sequence=1, title='Sample task', steps=self.steps)
        return self.worker.call('publish_plan', {**args, **extra})

    def test_delivery_and_plan_use_the_same_task_card(self):
        delivery = self.send()
        row, = self.hub.call('snapshot', {})['taskProgress']
        self.assertEqual((row['status'], row['percent'], row['estimate']), ('queued', None, None))
        self.assertEqual(row['etaStatus'], 'not-started')
        self.worker.call('acknowledge_paper_plane', {**self.context,'message_id':delivery})
        self.publish(delivery_id=delivery, estimate=self.estimate)
        row, = self.hub.call('snapshot', {})['taskProgress']
        self.assertEqual((row['id'], row['title'], row['receiptId']), ('test-task', 'Fix the sample', delivery))
        self.assertEqual((row['completed'], row['total'], row['percent']), (1, 2, 50))
        self.assertEqual([s['title'] for s in row['steps'] if s['status']!='completed'], ['Run the focused test'])
        self.assertEqual((row['estimate']['minSeconds'], row['estimate']['maxSeconds']), (60, 180))
        self.assertEqual(row['estimate']['source'], 'agent')
        self.assertEqual(row['estimate']['reportedAt'],row['updatedAt'])
        self.assertEqual(row['projectPath'],str(self.path.resolve()))
        self.assertEqual(self.store.task_progress_for_path(self.path, 'different-chat'), [])
        self.assertEqual(self.store.task_progress_for_path(self.path, 'receiver-chat'), [row])

    def test_only_exact_acknowledged_recipient_can_attach_plan(self):
        delivery = self.send()
        with self.assertRaisesRegex(ValueError, 'receipt'):
            self.publish(delivery_id=delivery)
        self.worker.call('acknowledge_paper_plane', {**self.context,'message_id':delivery})
        with self.assertRaisesRegex(ValueError, 'receipt'):
            self.publish(delivery_id=delivery, run_id='another-run')
        with self.assertRaisesRegex(ValueError, 'receipt'):
            self.foreign.call('publish_plan', dict(self.context, delivery_id=delivery,
                event_id='plan-start', sequence=1, steps=self.steps))
        self.publish(delivery_id=delivery)
        self.assertEqual(self.store.task_progress(self.project)[0]['receiptId'], delivery)

    def test_two_handoffs_to_one_mailbox_keep_independent_plans(self):
        first = self.send()
        second = self.send('second-task', 'Verify the sample')
        for delivery in (first, second):
            self.worker.call('acknowledge_paper_plane', {**self.context,'message_id':delivery})
            self.publish(run_id=delivery, delivery_id=delivery)
        self.publish(run_id=first, event_id='done', sequence=2, status='finished',
                     steps=[dict(s,status='completed') for s in self.steps])
        cards = {card['id']:card for card in self.store.task_progress(self.project)}
        self.assertEqual(set(cards), {'test-task','second-task'})
        self.assertEqual((cards['test-task']['receiptId'],cards['test-task']['percent']), (first,100))
        self.assertEqual((cards['second-task']['receiptId'],cards['second-task']['percent']), (second,50))
        self.assertIn('Fix the sample is finished', [n['message'] for n in self.hub.routing.messages()])

    def test_stale_report_falls_back_and_blocked_work_has_wait_state(self):
        self.publish(estimate=self.estimate)
        row, = self.store.task_progress(self.project)
        with patch('agent_store.time.time', return_value=row['updatedAt']+301):
            stale, = self.store.task_progress(self.project)
        self.assertEqual(stale['estimate']['source'], 'baseline')
        self.assertEqual((stale['estimate']['minSeconds'], stale['estimate']['maxSeconds']), (60,480))
        self.assertIsNone(stale['percent'])
        self.assertTrue(stale['stale'])
        blocked = [*self.steps, dict(id='access', title='Wait for access', status='blocked')]
        self.publish(event_id='blocked', sequence=2, steps=blocked, estimate=self.estimate)
        row, = self.store.task_progress(self.project)
        self.assertIsNone(row['estimate'])
        self.assertEqual(row['etaStatus'], 'blocked')
        self.assertEqual(row['total'], 3)
        self.publish(event_id='done', sequence=3, status='finished', steps=[dict(s,status='completed') for s in self.steps])
        row, = self.worker.call('get_progress', {'project_id':self.project})['taskProgress']
        self.assertEqual((row['status'],row['percent'],row['estimate']), ('finished',100,None))
        self.assertEqual(row['etaStatus'], 'complete')
        self.assertEqual(self.store.project(self.project)['overall']['completed'], 0)

    def test_overdue_report_falls_back_even_before_plan_becomes_stale(self):
        self.publish(estimate=self.estimate)
        row, = self.store.task_progress(self.project)
        with patch('agent_store.time.time', return_value=row['updatedAt']+180):
            overdue, = self.store.task_progress(self.project)
        self.assertFalse(overdue['stale'])
        self.assertEqual(overdue['estimate']['source'], 'baseline')

    def test_waiting_for_input_suppresses_only_exact_task_eta(self):
        self.publish(estimate=self.estimate)
        self.publish(run_id='other-run', estimate=self.estimate)
        self.worker.call('ask_user', dict(self.context, operation_id='project-confirmation', question='Which output?'))
        cards = self.store.task_progress(self.project)
        self.assertCountEqual([card['etaStatus'] for card in cards], ['estimated', 'waiting-input'])
        self.assertIsNone(next(card for card in cards if card['etaStatus']=='waiting-input')['estimate'])

    def test_completed_matching_steps_feed_the_history_range(self):
        check = self.steps[1]
        for index, seconds in enumerate((60, 120, 180)):
            run = f'history-{index}'
            start = 1000 * (index+1)
            with patch('agent_store.time.time', return_value=start):
                self.publish(run_id=run, steps=[check])
            with patch('agent_store.time.time', return_value=start+seconds):
                self.publish(run_id=run, event_id='finished', sequence=2, status='finished',
                             steps=[dict(check, status='completed')])
        with patch('agent_store.time.time', return_value=4000):
            self.publish()
            self.publish(run_id='unmatched', steps=[dict(check,title='A different test')])
            cards = [card for card in self.store.task_progress(self.project) if card['status']=='active']
        by_source = {card['estimate']['source']:card['estimate'] for card in cards}
        self.assertEqual((by_source['history']['minSeconds'],by_source['history']['maxSeconds']),(60,180))
        self.assertEqual((by_source['baseline']['minSeconds'],by_source['baseline']['maxSeconds']),(60,480))

    def test_active_empty_plan_has_starting_range_then_waits(self):
        self.publish(steps=[])
        row, = self.store.task_progress(self.project)
        self.assertEqual((row['estimate']['minSeconds'],row['estimate']['maxSeconds']),(300,1800))
        self.assertEqual(row['estimate']['source'], 'baseline')
        with patch('agent_store.time.time', return_value=row['updatedAt']+1800):
            overdue, = self.store.task_progress(self.project)
        self.assertEqual(overdue['etaStatus'], 'awaiting-update')
        self.assertIsNone(overdue['estimate'])

    def test_invalid_estimates_do_not_write_a_run(self):
        for estimate in [dict(self.estimate,min_seconds=240),dict(self.estimate,basis=''),dict(self.estimate,max_seconds=True)]:
            with self.assertRaises(ValueError):
                self.publish(estimate=estimate)
        self.assertEqual(self.store.task_progress(self.project), [])

    def test_large_plan_keeps_unfinished_steps_and_stays_below_full_progress(self):
        finished = [dict(id=str(i),title=f'Step {i}',status='completed') for i in range(199)]
        last = dict(id='unfinished',title='Run the final verification',status='pending')
        self.publish(steps=[*finished,last])
        row, = self.store.task_progress(self.project)
        self.assertEqual((row['completed'],row['total'],row['percent']), (199,200,99))
        self.assertEqual(row['steps'],[last])


if __name__ == '__main__':
    unittest.main()
