import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from agent_state import Store


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.folder=self.root/'project';self.folder.mkdir()
        self.store=Store(self.root/'state')
        self.store.allow_root(self.folder)
        self.project=self.store.register({'project_path':str(self.folder)})['id']
        self.key=dict(project_id=self.project,agent_id='codex',conversation_id='chat-1',run_id='run-1')

    def tearDown(self):
        self.tmp.cleanup()

    def update(self, tasks=None, message='Implemented the dashboard and verified touch input.', **kw):
        return self.store.event('record_update',{**self.key,'event_id':kw.pop('event_id','event-1'),
            'messages':[dict(id='message-1',role=kw.pop('role','assistant'),text=message)],
            'tasks':tasks or [],'coverage':{'scope':'supplied messages only'},**kw})

    def task(self,status='completed',**kw):
        return dict(title='Dashboard',acceptance='Dashboard renders and touch works',status=status,
            evidence={'message_id':'message-1','quote':'Implemented the dashboard and verified touch input.','outcome':'verified'},**kw)

    def plan(self,**kw):
        return self.store.event('publish_plan',{**self.key,'event_id':'plan-1','sequence':0,
            'steps':[dict(id='step-1',title='Build dashboard',status='completed')],**kw})

    def test_unknown_progress_and_folder_isolation(self):
        self.assertIsNone(self.store.project(self.project)['overall']['percent'])
        with self.assertRaises(ValueError):self.store.register({'project_path':str(self.root)})
        self.assertEqual(self.project,self.store.register({'project_path':str(self.folder/'.')})['id'])

    def test_imported_inactive_scope_stays_out_of_progress(self):
        (self.folder/'.progress-pet.json').write_text(json.dumps({'name':'Project','tasks':[
            {'id':'later','title':'Deferred cache','done':False,'lifecycle':'deferred'},
            {'id':'old','title':'Replaced sync','done':True,'lifecycle':'superseded'},
            {'id':'new','title':'Local archive','done':False}]}))
        self.store.import_legacy(self.project)
        view=self.store.project(self.project)
        self.assertEqual(view['overall']['total'],1)
        self.assertEqual(view['overall']['completed'],0)
        self.assertEqual([t['id'] for t in view['remaining']],['new'])
        self.assertEqual(len(view['tasks']),3)

    def test_event_replay_and_conflict(self):
        self.update([self.task()]);result=self.update([self.task()])
        self.assertTrue(result['duplicate']);self.assertEqual(1,self.store.project(self.project)['overall']['total'])
        with self.assertRaises(ValueError):self.update(message='Different content')

    def test_completion_requires_exact_run_assistant_evidence(self):
        with self.assertRaises(ValueError):self.update([self.task()],role='user')
        wrong=self.task();wrong['evidence']['quote']='Finished unrelated work'
        with self.assertRaises(ValueError):self.update([wrong])
        self.update();other={**self.key,'run_id':'other','event_id':'other-event','messages':[],'tasks':[self.task()]}
        with self.assertRaises(ValueError):self.store.event('record_update',other)
        self.assertEqual([],self.store.project(self.project)['tasks'])

    def test_request_plan_does_not_complete_overall(self):
        self.update([self.task('pending')]);self.plan()
        p=self.store.project(self.project)
        self.assertEqual(100,p['progress']['percent']);self.assertEqual(0,p['overall']['percent'])
        self.plan(event_id='plan-2',sequence=1,status='finished')
        self.assertEqual('project',self.store.project(self.project)['progress']['scope'])
        with self.assertRaises(ValueError):self.plan(event_id='plan-3',sequence=2)

    def test_stale_and_concurrent_plans_are_separate(self):
        self.plan();self.plan(run_id='run-2',event_id='plan-2')
        self.assertEqual(2,self.store.project(self.project)['progress']['active_runs'])
        with self.store.connect() as c:c.execute('UPDATE runs SET updated=0')
        self.assertIsNone(self.store.project(self.project)['progress']['percent'])
        with self.assertRaises(ValueError):self.plan(event_id='old',sequence=0)

    def test_manual_correction_and_undo_tombstone(self):
        self.update([self.task()]);p=self.store.project(self.project);tid=p['tasks'][0]['id']
        self.store.manual_task(self.project,tid,'pending',p['revision'])
        self.update([self.task()],event_id='again')
        self.assertEqual('pending',self.store.project(self.project)['tasks'][0]['status'])
        # Undo removal protects a new inferred task against the next automatic review.
        p=self.store.project(self.project)
        with self.assertRaises(ValueError):self.store.undo(self.project,p['revision']-1)
        self.store.undo(self.project,p['revision'])
        self.store.undo(self.project,self.store.project(self.project)['revision'])

    def test_undo_new_task_prevents_reinference(self):
        self.update([self.task()]);self.store.undo(self.project,1)
        self.update([self.task()],event_id='again')
        self.assertEqual([],self.store.project(self.project)['tasks'])

    def test_exact_duplicate_and_remaining_priority(self):
        self.update([self.task('pending'),self.task('pending')]);p=self.store.project(self.project)
        self.assertEqual(1,len(p['remaining']))
        changed=self.task('pending',id=p['tasks'][0]['id'],priority='critical')
        self.update([changed],event_id='priority')
        self.assertEqual('critical',self.store.project(self.project)['remaining'][0]['priority'])

    def test_history_review_generation_and_persistence(self):
        self.update();job=self.store.pending_reviews()[0]
        args={**self.key,'generation':job['generation'],'tasks':[self.task()]}
        with self.assertRaises(ValueError):self.store.apply_review({**args,'generation':0})
        self.store.apply_review(args)
        self.assertFalse(self.store.pending_reviews())
        p=Store(self.root/'state').project(self.project)
        self.assertEqual(1,p['overall']['completed'])
        context=self.store.context(self.project)
        self.assertEqual('chat-1',context['messages'][0]['conversation'])

    def test_draft_confirmation_and_uncertain_delivery(self):
        self.plan();args={**self.key,'operation_id':'addition-1','instruction':'Add tablet support'}
        draft=self.store.propose_work(args)
        self.assertFalse(self.store.pending_work(self.key))
        self.assertEqual(draft['id'],self.store.propose_work({**args,'operation_id':'another'})['id'])
        with self.assertRaises(ValueError):self.store.confirm_work(draft['id'],'Edited','wrong')
        self.store.confirm_work(draft['id'],'Add tablet layout',draft['digest'])
        self.assertEqual(1,self.store.project(self.project)['overall']['total'])
        self.assertEqual('pending',self.store.project(self.project)['tasks'][0]['status'])
        self.assertFalse(self.store.pending_work({**self.key,'run_id':'wrong'}))
        self.assertEqual(1,len(self.store.pending_work(self.key)))
        self.assertFalse(self.store.pending_work(self.key))
        with self.assertRaises(ValueError):self.store.receipt({**self.key,'run_id':'wrong','operation_id':draft['id'],'status':'accepted'})
        receipt={**self.key,'operation_id':draft['id'],'status':'accepted'}
        self.store.receipt(receipt);self.assertTrue(self.store.receipt(receipt)['duplicate'])
        self.assertEqual('pending',self.store.project(self.project)['tasks'][0]['status'])

    def test_legacy_import_is_read_only_and_protects_user(self):
        file=self.folder/'.progress-pet.json';raw=json.dumps({'tasks':[{'id':'legacy','title':'Original','done':True}]})
        file.write_text(raw);self.store.import_legacy(self.project)
        p=self.store.project(self.project);self.store.manual_task(self.project,'legacy','pending',p['revision'])
        self.store.import_legacy(self.project)
        self.assertEqual(raw,file.read_text());self.assertEqual('pending',self.store.project(self.project)['tasks'][0]['status'])

    def test_question_lifecycle(self):
        q=self.store.ask_user({'project_id':self.project,'question':'Which layout?','options':['A','B']})
        self.assertEqual('waitingForReply',self.store.wait_reply(q['question_id'])['status'])
        self.store.reply(q['question_id'],'B')
        self.assertEqual('B',self.store.wait_reply(q['question_id'])['answer'])
        with self.assertRaises(ValueError):self.store.reply(q['question_id'],'A')

    def test_legacy_resync_obeys_changed_source_without_erasing_local_analysis(self):
        file=self.folder/'.progress-pet.json'
        file.write_text(json.dumps({'tasks':[{'id':'legacy','title':'Original','done':False,'manualOverride':True}]}))
        self.store.import_legacy(self.project)
        self.update([self.task()]);revision=self.store.project(self.project)['revision']
        self.store.import_legacy(self.project)
        self.assertEqual(revision,self.store.project(self.project)['revision'])
        file.write_text(json.dumps({'tasks':[{'id':'legacy','title':'Original','done':True,'manualOverride':True}]}))
        self.store.import_legacy(self.project)
        self.assertEqual('completed',next(t for t in self.store.project(self.project)['tasks'] if t['id']=='legacy')['status'])


if __name__=='__main__':unittest.main()
