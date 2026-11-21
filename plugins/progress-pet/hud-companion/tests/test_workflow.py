"""Real local handoffs, identity guards and review/fix/verify transitions."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from agent_mailbox import Mailbox
from hub_routing import Routing

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(importlib.util.find_spec('hub_workflow'),'Automatic review workflow missing')
        from hub_workflow import Workflows
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.code=self.root/'project';self.code.mkdir();(self.code/'price.py').write_text('price = 1\n')
        self.store=AgentStore(self.root/'state');self.store.allow_root(self.code)
        self.project=self.store.register({'project_path':str(self.code),'project_name':'Test'})['id']
        self.mail=Mailbox(self.store);self.routes={}
        for agent in ('codex','copilot','tester'):
            route=dict(project_id=self.project,agent_id=agent,conversation_id=agent+'-chat',run_id='run')
            self.mail.open(route);self.routes[agent]=route
        self.store.setting('hub_routing',dict(coordinator='codex',model='',setupComplete=True,roles={'coding':'codex','review':'copilot','testing':'tester'},notifyMonitoring=True,notifyTaskDone=True))
        self.flow=Workflows(self.store)
    def start(self):return self.flow.start(dict(id='task1',project=self.project,text='Fix price and verify multiplication',paths=['price.py']))
    def report(self,row,outcome,summary='Checked price.py',**extra):
        target=row['target'];route=self.routes[target['agent']]
        checkpoint=self.flow.checkpoint({**route,'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})
        return self.flow.report({**route,'workflow_id':row['id'],'stage_token':row['token'],'checkpoint':checkpoint['revision'],
            'outcome':outcome,'summary':summary,'evidence':['Read price.py; python price.py exited 0'],**extra})
    def test_complete_cycle_returns_fixes_to_original_developer_and_only_finishes_after_verification(self):
        row=self.start();self.assertEqual(row['phase'],'development');self.assertEqual(row['target']['agent'],'codex')
        row=self.report(row,'ready');self.assertEqual(row['phase'],'review');self.assertEqual(row['target']['agent'],'copilot')
        row=self.report(row,'changes_requested','Use multiplication');self.assertEqual(row['phase'],'fix');self.assertEqual(row['target']['agent'],'codex')
        (self.code/'price.py').write_text('price = 3 * 7\n')
        row=self.report(row,'ready');self.assertEqual(row['phase'],'review')
        row=self.report(row,'passed');self.assertEqual(row['phase'],'verification');self.assertEqual(row['status'],'awaiting_report')
        row=self.report(row,'passed');self.assertEqual(row['status'],'completed')
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],5)
        self.assertTrue(any('is finished' in x['message'] for x in Routing(self.store).messages()))
    def test_restart_and_duplicate_reports_do_not_resend(self):
        row=self.start();checkpoint=self.flow.checkpoint({**self.routes['codex'],'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})
        args={**self.routes['codex'],'workflow_id':row['id'],'stage_token':row['token'],'checkpoint':checkpoint['revision'],'outcome':'ready','summary':'Implemented','evidence':['file read']}
        first=self.flow.report(args);second=self.flow.report(args);self.assertEqual(first['token'],second['token'])
        from hub_workflow import Workflows
        self.assertEqual(Workflows(self.store).start(dict(id='task1',project=self.project,text='Fix price and verify multiplication',paths=['price.py']))['token'],first['token'])
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],2)
        with self.assertRaises(ValueError):self.flow.report({**args,'summary':'Different result'})
    def test_other_agent_or_stale_revision_cannot_advance(self):
        row=self.start()
        with self.assertRaises(ValueError):self.flow.checkpoint({**self.routes['copilot'],'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})
        row=self.report(row,'ready');checkpoint=self.flow.checkpoint({**self.routes['copilot'],'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})
        (self.code/'price.py').write_text('changed during review')
        with self.assertRaises(ValueError):self.flow.report({**self.routes['copilot'],'workflow_id':row['id'],'stage_token':row['token'],'checkpoint':checkpoint['revision'],'outcome':'passed','summary':'Looks good','evidence':['read']})
        self.assertNotEqual(self.flow.get(row['id'])['status'],'completed')
    def test_missing_role_sends_nothing_and_offline_target_waits_without_fallback(self):
        settings=self.store.setting('hub_routing');settings['roles']['testing']='';self.store.setting('hub_routing',settings)
        self.assertEqual(self.start()['status'],'needs_choice')
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)
        settings['roles']['testing']='tester';self.store.setting('hub_routing',settings);row=self.start()
        with self.store.connect() as c:c.execute("UPDATE agent_mailboxes SET expires=0 WHERE agent='copilot'")
        row=self.report(row,'ready');self.assertEqual(row['status'],'waiting');self.assertEqual(row['target']['agent'],'copilot')
        self.mail.open(self.routes['copilot']);row=self.flow.tick(row['id']);self.assertEqual(row['status'],'awaiting_report')
    def test_checkpoint_refuses_path_escape_and_reviewer_modification(self):
        row=self.start()
        with self.assertRaises(ValueError):self.flow.checkpoint({**self.routes['codex'],'workflow_id':row['id'],'stage_token':row['token'],'paths':['../private']})
        row=self.report(row,'ready');(self.code/'price.py').write_text('reviewer modified code')
        with self.assertRaises(ValueError):self.flow.checkpoint({**self.routes['copilot'],'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})

if __name__=='__main__':unittest.main()

class WorkflowBoundaryTests(WorkflowTests):
    def test_cancelled_native_draft_cannot_be_claimed_or_manually_changed(self):
        from workbench import Workbench
        w=Workbench(self.store)
        # Native participants are pinned to exact chats in the same folder.
        sessions=[dict(id=a+'-native',client=a,project=str(self.code),reachable=True,title=a) for a in self.routes]
        with self.store.connect() as c:c.execute('UPDATE agent_mailboxes SET expires=0')
        row=self.flow.start(dict(id='native-flow',project=self.project,text='Fix price',paths=['price.py'],sessions=sessions))
        self.assertEqual(row['status'],'queued_native')
        draft=next(r for r in w.snapshot({'sessions':sessions})['queue'] if r['id']==row['operation'])
        with self.assertRaises(ValueError):w.call('edit',{'id':draft['id'],'revision':draft['revision'],'text':'Change workflow owner'})
        self.flow.cancel(row['id'])
        with self.assertRaises(ValueError):w.call('claim',{'id':draft['id'],'revision':draft['revision'],'sessions':sessions})
    def test_long_findings_keep_a_bounded_handoff_with_full_local_report(self):
        row=self.start();row=self.report(row,'ready')
        row=self.report(row,'changes_requested','x'*1500,evidence=['e'*500]*8)
        self.assertEqual(row['phase'],'fix');self.assertEqual(len(row['history'][-1]['summary']),1500)
        self.assertLessEqual(len(self.flow.handoff(row)),8000)
    def test_native_exact_turn_report_advances_without_requiring_new_mcp_tools(self):
        from workbench import Workbench
        w=Workbench(self.store)
        with self.store.connect() as c:c.execute('UPDATE agent_mailboxes SET expires=0')
        sessions=[dict(id=a+'-native',client=a,project=str(self.code),reachable=True,title=a) for a in self.routes]
        row=self.flow.start(dict(id='native-report',project=self.project,text='Fix price',paths=['price.py'],sessions=sessions))
        draft=next(r for r in w.snapshot({'sessions':sessions})['queue'] if r['id']==row['operation'])
        w.call('claim',dict(id=draft['id'],revision=draft['revision'],sessions=sessions))
        w.call('receipt',dict(id=draft['id'],receipt={'id':'receipt1','state':'queued'}))
        report={'stage_token':row['token'],'outcome':'ready','paths':['price.py'],'summary':'Implemented','evidence':['Read price.py']}
        receipt={'id':'receipt1','state':'done','turnId':'turn1','to':{'client':'codex','sessionId':'codex-native'},
            'turnEvidence':{'kind':'transcript/turn-ended','messageId':'receipt1','turnId':'turn1','to':{'client':'codex','sessionId':'codex-native'}},
            'answer':'MOTCHI_STAGE_REPORT\n'+json.dumps(report)}
        w.call('receipt',dict(id=draft['id'],receipt=receipt))
        self.assertEqual(self.flow.get(row['id'])['phase'],'review')
        self.assertEqual(self.flow.get(row['id'])['target']['agent'],'copilot')
        w.call('receipt',dict(id=draft['id'],receipt=receipt))
        self.assertEqual(len(self.flow.get(row['id'])['history']),1)

class WorkflowRaceTests(WorkflowTests):
    def test_cancel_between_route_check_and_mailbox_send_leaves_no_new_plane(self):
        row=self.start()
        with self.store.connect() as c:c.execute("UPDATE agent_mailboxes SET expires=0 WHERE agent='copilot'")
        row=self.report(row,'ready');self.mail.open(self.routes['copilot']);self.flow.cancel(row['id'])
        # A worker already read the pre-cancellation stage; the real send boundary
        # must reject it even if its route resolution was previously successful.
        with self.assertRaisesRegex(ValueError,'cancel|active'):
            self.mail.send({**self.flow.sender(row),'operation_id':'workflow:'+row['token'],
                            'to':row['target']['id'],'text':self.flow.handoff(row)})
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],1)

    def test_cancellation_during_report_verification_cannot_resurrect_workflow(self):
        row=self.start();route=self.routes['codex']
        check=self.flow.checkpoint({**route,'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})
        fingerprint=self.flow.fingerprint
        def cancel_then_fingerprint(*args):
            self.flow.cancel(row['id']);return fingerprint(*args)
        self.flow.fingerprint=cancel_then_fingerprint
        with self.assertRaisesRegex(ValueError,'cancel|active'):
            self.flow.report({**route,'workflow_id':row['id'],'stage_token':row['token'],'checkpoint':check['revision'],
                'outcome':'ready','summary':'Done','evidence':['Read price.py']})
        self.assertEqual(self.flow.get(row['id'])['status'],'cancelled')
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],1)

    def test_stale_review_returns_to_original_developer_for_a_fresh_checkpoint(self):
        row=self.report(self.start(),'ready');(self.code/'price.py').write_text('new requirement implementation')
        with self.assertRaisesRegex(ValueError,'changed'):
            self.flow.checkpoint({**self.routes['copilot'],'workflow_id':row['id'],'stage_token':row['token'],'paths':['price.py']})
        actual=self.flow.get(row['id'])
        self.assertEqual(actual['phase'],'fix');self.assertEqual(actual['target']['agent'],'codex')
        self.assertNotEqual(actual['token'],row['token'])

class WorkflowNewChatTests(WorkflowTests):
    def test_new_chat_start_binds_receipt_to_original_developer_before_review(self):
        from workbench import Workbench
        work=Workbench(self.store)
        args=dict(id='new-flow',project=self.project,text='Fix price',paths=['price.py'],newClient='codex',
                  startFolders={'codex':{'folders':[str(self.code)]}})
        row=self.flow.start(args)
        self.assertTrue(row['target'].get('newSession'))
        draft=next(r for r in work.snapshot(args)['queue'] if r['id']==row['operation'])
        work.call('claim',dict(args,id=draft['id'],revision=draft['revision']))
        work.call('receipt',dict(id=draft['id'],receipt={'id':'new-receipt','state':'started','sessionId':'exact-new-chat'}))
        bound=self.flow.get(row['id'])
        self.assertEqual(bound['participants']['coding']['id'],'exact-new-chat')
        self.assertFalse(bound['target'].get('newSession'))
        report={'stage_token':row['token'],'outcome':'ready','paths':['price.py'],'summary':'Implemented','evidence':['price.py:1']}
        receipt={'id':'new-receipt','state':'done','turnId':'first-turn','to':{'client':'codex','sessionId':'exact-new-chat'},
          'turnEvidence':{'kind':'transcript/turn-ended','messageId':'new-receipt','turnId':'first-turn','to':{'client':'codex','sessionId':'exact-new-chat'}},
          'answer':'MOTCHI_STAGE_REPORT\n'+json.dumps(report)}
        work.call('receipt',dict(id=draft['id'],receipt=receipt))
        self.assertEqual(self.flow.get(row['id'])['phase'],'review')
        fix=self.report(self.flow.get(row['id']),'changes_requested')
        self.assertEqual(fix['target']['id'],'exact-new-chat')
        self.assertFalse(fix['target'].get('newSession'))

    def test_new_chat_requires_exact_offered_folder_before_any_task_is_sent(self):
        result=self.flow.start(dict(id='new-no-offer',project=self.project,text='Fix price',newClient='codex'))
        self.assertEqual(result['status'],'unavailable')
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)

class ExplicitWorkflowRecipientTests(WorkflowTests):
    def test_explicit_developer_overrides_saved_role_without_reassigning_reviewer(self):
        row=self.flow.start(dict(id='explicit-owner',project=self.project,text='Ask tester to fix price',paths=['price.py']))
        self.assertEqual(row['participants']['coding']['agent'],'tester')
        self.assertEqual(row['participants']['review']['agent'],'copilot')
