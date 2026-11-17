import tempfile
import unittest
from pathlib import Path
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from workbench import Workbench, enquiry_flags

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.store=AgentStore(Path(self.temp.name)/'state')
        self.w=Workbench(self.store)
    def tearDown(self): self.temp.cleanup()
    def draft(self):
        return self.w.call('draft', {'id':'one','text':'Add a keyboard shortcut','target':{'kind':'native','id':'chat-1','label':'Codex / project'}})
    def test_edit_cancel_and_stale_revision(self):
        first=self.draft()
        changed=self.w.call('edit',{'id':'one','revision':first['revision'],'text':'Add Escape'})
        with self.assertRaises(ValueError): self.w.call('edit',{'id':'one','revision':first['revision'],'text':'Old copy'})
        self.assertEqual(self.w.call('cancel',{'id':'one','revision':changed['revision']})['status'],'cancelled')
        with self.assertRaises(ValueError): self.w.call('claim',{'id':'one','revision':changed['revision']})
    def test_dispatch_claim_is_once_and_survives_restart(self):
        d=self.draft();sent=self.w.call('claim',{'id':'one','revision':d['revision']})
        self.assertEqual(sent['status'],'dispatching')
        w=Workbench(AgentStore(self.store.folder))
        with self.assertRaises(ValueError):w.call('claim',{'id':'one','revision':d['revision']})
        with self.assertRaises(ValueError):w.call('edit',{'id':'one','revision':sent['revision'],'text':'Rewrite in flight'})
        self.assertEqual(w.call('snapshot',{})['queue'][0]['text'],d['text'])
    def test_native_receipt_is_retained_without_replaying(self):
        d=self.draft();self.w.call('claim',{'id':'one','revision':d['revision']})
        row=self.w.call('receipt',{'id':'one','receipt':{'id':'m-1','state':'queued'}})
        self.assertEqual(row['status'],'queued');self.assertEqual(row['receipt']['id'],'m-1')
    def test_enquiry_disables_real_configured_names_without_creating_quoted_aliases(self):
        config=Path(self.temp.name)/'codex-config';config.mkdir()
        (config/'config.toml').write_text('[mcp_servers.node_repl]\ncommand="never-run"\n[plugins."a-plugin@local"]\nenabled=true\n',encoding='utf-8')
        with patch.dict('os.environ',{'CODEX_HOME':str(config)}):
            flags=enquiry_flags(self.store.folder)
        self.assertIn('mcp_servers.node_repl.enabled=false',flags)
        self.assertIn('plugins.a-plugin@local.enabled=false',flags)
        self.assertFalse(any('"node_repl"' in value for value in flags))

    def test_agent_proposal_can_be_edited_and_picked_up_without_starting_another_task(self):
        from agent_mcp import Connection
        client=Connection(self.store,'agent',[Path(self.temp.name)])
        project=client.call('register_project',{'project_path':self.temp.name})['id']
        context={'project_id':project,'conversation_id':'working-chat','run_id':'active-run'}
        client.call('publish_plan',{**context,'event_id':'plan','sequence':0,'steps':[{'id':'s','title':'Existing task','status':'in_progress'}]})
        proposed=client.call('propose_work',{**context,'operation_id':'proposal','instruction':'Original suggestion'})
        self.assertEqual(self.w.call('snapshot',{})['proposals'][0]['body'],'Original suggestion')
        self.w.call('confirm_work',{'id':proposed['id'],'digest':proposed['digest'],'text':'User edited instruction'})
        pickup=client.call('get_pending_work',context)
        self.assertEqual(pickup[0]['body'],'User edited instruction')
        self.assertEqual(client.call('get_pending_work',context),[])
        self.assertEqual(self.store.project(project)['runs'][0]['run'],'active-run')

    def test_role_can_be_unassigned(self):
        self.w.call('roles',{'roles':{'Reviewer':'agent'}})
        self.w.call('roles',{'roles':{'Reviewer':''}})
        self.assertEqual(self.w.call('snapshot',{})['roles'],{})

    def test_lost_mailbox_receipt_reconciles_acknowledgment_and_reply_without_resend(self):
        project=self.w.call('register',{'path':self.temp.name})['id']
        route={'project_id':project,'agent_id':'copilot','conversation_id':'task','run_id':'one'}
        target=self.w.mail.open(route)['id']
        draft=self.w.call('draft',{'id':'plane-one','text':'Check this','target':{'kind':'mailbox','id':target,'label':'Copilot','project':project}})
        claimed=self.w.call('claim',{'id':draft['id'],'revision':1})
        plane=self.w.call('send_mailbox',{'draft':claimed})
        self.w.call('receipt',{'id':draft['id'],'receipt':{'state':'uncertain'}})
        self.w.mail.acknowledge({**route,'message_id':plane['id']})
        self.assertEqual(self.w.call('refresh_receipt',{'id':draft['id']})['status'],'received')
        self.w.mail.send({**route,'operation_id':'return','reply_to':plane['id'],'text':'Checked'})
        row=self.w.snapshot()['queue'][0]
        self.assertEqual(row['status'],'replied')
        self.assertEqual(row['receipt']['answer'],'Checked')
        self.assertTrue(any(m['message']=='Checked' and m['source']=='copilot' for m in self.w.snapshot()['messages']))
        self.assertEqual([p['status'] for p in self.w.snapshot()['planes'] if p['to_agent']=='motchi'],['received'])
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],2)

    def test_mailbox_refresh_never_resends_missing_delivery(self):
        project=self.w.call('register',{'path':self.temp.name})['id']
        d=self.w.call('draft',{'id':'missing','text':'Keep this','target':{'kind':'mailbox','id':'offline','label':'Agent','project':project}})
        self.w.call('claim',{'id':d['id'],'revision':1})
        self.assertEqual(self.w.call('refresh_receipt',{'id':d['id']})['status'],'dispatching')
        with self.store.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)

    def test_display_messages_are_visible_and_stale_enquiries_recover(self):
        project=self.w.call('register',{'path':self.temp.name})['id']
        self.store.append('companion_messages',{'project_id':project,'agent_id':'agent','conversation_id':'c','run_id':'r','operation_id':'notice','text':'Finished review'})
        with self.store.connect() as c:
            c.execute('INSERT INTO workbench_enquiries VALUES(?,?,?,?,?,?)',('dead','t','My question','','thinking',0))
        snap=self.w.snapshot()
        self.assertEqual(snap['messages'][0]['message'],'Finished review')
        self.assertEqual(snap['enquiries'][0]['status'],'failed')
        self.assertEqual(snap['enquiries'][0]['question'],'My question')

    def test_pre_send_reply_rejection_is_distinct_from_uncertainty(self):
        result=self.w.call('reply',{'id':'missing','text':'Saved answer'})
        self.assertEqual(result['delivery'],'not_submitted')
        self.assertFalse(result['accepted'])

    def test_connected_agent_question_keeps_name_choices_and_reply_owner(self):
        from agent_mcp import Connection
        client=Connection(self.store,'copilot',[Path(self.temp.name)])
        project=client.call('register_project',{'project_path':self.temp.name})['id']
        route={'project_id':project,'conversation_id':'active-chat','run_id':'active-run'}
        question=client.call('ask_user',{**route,'operation_id':'ask','question':'Which approach?','options':['Small','Complete']})
        self.w.call('roles',{'roles':{'Reviewer':'copilot'}})
        self.assertEqual(client.call('get_context',{'project_id':project})['roles'],{'Reviewer':'copilot'})
        card=self.w.snapshot()['questions'][0]
        self.assertEqual(card['source'],'copilot')
        self.assertEqual(card['questions'][0]['options'][0]['label'],'Small')
        self.w.call('reply',{'id':card['id'],'text':'Small'})
        result=client.call('wait_for_reply',{**route,'question_id':question['question_id'],'timeout_seconds':0})
        self.assertEqual(result['answer'],'Small')

    def test_missing_provider_retains_enquiry_and_does_not_touch_task(self):
        d=self.draft()
        answer=self.w.call('enquire',{'id':'q-1','thread':'side-1','text':'Why is this task slow?','provider':'none'})
        self.assertEqual(answer['status'],'failed')
        snap=self.w.call('snapshot',{})
        self.assertEqual(snap['enquiries'][0]['question'],'Why is this task slow?')
        self.assertEqual(snap['queue'][0],d)

if __name__=='__main__':unittest.main()
