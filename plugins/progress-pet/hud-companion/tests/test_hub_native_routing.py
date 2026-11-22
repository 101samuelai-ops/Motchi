"""Mac discussion integration with fake original hosts; no live sends/restarts."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_store import AgentStore
from task_routing import start_task


class NativeHubRoutingTests(unittest.TestCase):
    def setUp(self):
        import test_discussion_continuity as fixture
        self.case=fixture.ContinuityTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        self.bridge=self.case.bridge;self.bridge.root=Path(self.case.temp.name)
        self.store=AgentStore(self.bridge.root/'agents')
        self.store.allow_root(self.case.rows[0]['cwd'])
        self.rows=[dict(id='code',client='codex',project=self.case.rows[0]['cwd'],reachable=True,title='Code'),
                   dict(id='review',client='copilot',project=self.case.rows[0]['cwd'],reachable=True,title='Review')]
        self.sent=[]
        def transport(body):
            if body['method']=='list_sessions': return {'sessions':self.rows,'startFolders':{'copilot':{'folders':[self.case.rows[0]['cwd']]}}}
            self.sent.append(body);return {'id':'exact-delivery','state':'queued'}
        self.bridge.hud_conversation=SimpleNamespace(root=self.bridge.root,transport=transport)
    def save(self,roles):
        self.store.setting('hub_routing',dict(coordinator='codex',model='',setupComplete=True,roles=roles,notifyMonitoring=True,notifyTaskDone=True))
    def test_selected_codex_does_not_receive_new_review_task(self):
        self.save({'review':'copilot'})
        result=self.case.ask('Review the Alpha patch.',operationId='review-task-123')
        self.assertEqual(result['deliveryStatus'],'queued')
        self.assertEqual(self.sent[0]['arguments']['to'],'review')
        self.assertFalse(self.case.calls)
    def test_unassigned_role_keeps_instruction_without_inference_or_selected_chat(self):
        self.save({})
        self.case.rows[0]['managedCodex']=True
        self.bridge.handle_action=lambda _:self.fail('Selected Codex was used as fallback')
        result=self.case.ask('Fix the Alpha header.',operationId='new-task-123')
        self.assertIn('Assign an agent',result['text'])
        self.assertFalse(self.sent);self.assertFalse(self.case.calls)
    def test_offline_role_does_not_fall_through_to_answer_provider(self):
        self.save({'coding':'copilot'});self.rows[1]['reachable']=False
        result=self.case.ask('Fix the Alpha header.',operationId='new-task-123')
        self.assertIn('offline',result['text']);self.assertFalse(self.sent);self.assertFalse(self.case.calls)
    def test_claude_desktop_handoff_requires_its_exact_paper_plane_mailbox(self):
        from agent_mailbox import Mailbox
        self.save({'review':'codex'})
        folder = self.case.rows[0]['cwd']
        self.rows.append(dict(id='other-claude',client='claude',project=folder,reachable=True,title='Claude Code'))
        self.case.rows[0]['managedCodex'] = True
        self.bridge.handle_action = lambda _: self.fail('Handoff fell back to the selected Codex chat')
        project = self.store.register({'project_path':folder})['id']
        mailbox = Mailbox(self.store)
        identity = dict(project_id=project,agent_id='claude-desktop',
                        conversation_id='exact-chat',run_id='exact-run')
        target = mailbox.open(identity)['id']
        with self.store.connect() as db:
            db.execute('UPDATE agent_mailboxes SET expires=0 WHERE id=?',(target,))
        text = 'Claude Desktop, review the Alpha patch while the current task continues.'
        result = self.case.ask(text,operationId='desktop-offline-123')
        self.assertIn('Claude Desktop has no active Paper Plane mailbox',result['text'])
        with self.store.connect() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)
        self.assertEqual(mailbox.open(identity)['id'],target)
        result = self.case.ask(text,operationId='desktop-online-123')
        self.assertEqual(result['deliveryStatus'],'queued')
        with self.store.connect() as db:
            plane = db.execute('SELECT recipient,body FROM paper_planes').fetchone()
        self.assertEqual(plane['recipient'],target)
        self.assertIn(text,plane['body'])
        self.assertFalse(self.sent)
        self.assertFalse(self.case.calls)
    def test_literal_override_and_exact_choice_are_revalidated(self):
        self.save({'review':'copilot'})
        self.case.ask('Ask Codex to review the Alpha patch.',operationId='explicit-task-123')
        self.assertEqual(self.sent[0]['arguments']['to'],'code')
        self.sent.clear();self.rows.append(dict(self.rows[1],id='second-review'))
        self.case.ask('Review the Alpha patch.',operationId='choice-task-123')
        self.rows[1]['reachable']=False
        with self.assertRaisesRegex(ValueError,'offline'):
            self.case.ask('the first one')
        self.assertFalse(self.sent)
    def test_chinese_task_routes_to_explicit_agent_and_unknown_stays_unsent(self):
        self.save({'testing':'copilot'})
        result=self.case.ask('莫奇，莫奇，帮我传给Codex一个信息，让它测试 Alpha。',operationId='chinese-task-123')
        self.assertEqual(result['deliveryStatus'],'queued')
        self.assertEqual(self.sent[0]['arguments']['to'],'code')
        self.assertIn('测试 Alpha',self.sent[0]['arguments']['text'])
        self.sent.clear()
        result=self.case.ask('帮我传给OpenCode一个信息，让它测试 Alpha。',operationId='unknown-task-123')
        self.assertFalse(self.sent)
        self.assertNotIn('deliveryStatus',result)
        self.assertFalse(self.case.calls)
    def test_optional_checklist_stat_failure_does_not_block_agent_delivery(self):
        self.save({'testing':'copilot'})
        original=Path.is_file
        def denied(path):
            if path.name=='.progress-pet.json':raise PermissionError('private path')
            return original(path)
        with patch.object(Path,'is_file',denied):
            result=self.case.ask('帮我让Codex测试 Alpha。',operationId='denied-task-123')
        self.assertEqual(result['deliveryStatus'],'queued')
        self.assertEqual(self.sent[0]['arguments']['to'],'code')
    def test_mailbox_route_uses_claimed_queue_and_original_owner(self):
        from agent_mailbox import Mailbox
        self.save({'review':'cooperative-reviewer'})
        self.store.allow_root(self.case.rows[0]['cwd'])
        project=self.store.register({'project_path':self.case.rows[0]['cwd']})['id']
        target=Mailbox(self.store).open(dict(project_id=project,agent_id='cooperative-reviewer',conversation_id='exact-chat',run_id='original-run'))['id']
        result=self.case.ask('Review the Alpha patch.',operationId='mail-task-123')
        self.assertEqual(result['deliveryStatus'],'queued')
        with self.store.connect() as c:
            plane=c.execute('SELECT * FROM paper_planes').fetchone()
            self.assertEqual(plane['recipient'],target)
            self.assertEqual(c.execute('SELECT status FROM workbench_queue').fetchone()[0],'queued')
        self.assertFalse(self.sent);self.assertFalse(self.case.calls)
    def test_new_chat_uses_role_and_explicit_override(self):
        self.save({'review':'copilot'})
        project=self.case.projects[0]
        self.bridge.control=SimpleNamespace(start_task=lambda *a:self.fail('No default Codex'))
        result=start_task(self.bridge,dict(text='Start a new chat to review the patch',operationId='new-chat-123'),{},project,dict(client='',text='Review the patch'),{})
        self.assertEqual(result['deliveryStatus'],'queued')
        self.assertEqual(self.sent[0]['arguments']['client'],'copilot')
    def test_new_chat_without_role_keeps_original_instruction_while_choosing_agent(self):
        self.save({});state={};project=self.case.projects[0]
        request=dict(text='Start a new chat to review the patch',operationId='new-chat-123')
        result=start_task(self.bridge,request,state,project,dict(client='',text='Review the patch'),{})
        self.assertTrue(result['awaitingAnswer']);self.assertFalse(self.sent)
        start_task(self.bridge,dict(text='Copilot',operationId='new-chat-124'),state,project,None,{})
        self.assertEqual(self.sent[0]['arguments']['text'].split('\n\n',1)[0],'Review the patch')

    def test_manual_target_choice_creates_draft_without_sending(self):
        self.save({'review':'copilot'})
        self.bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'autoDispatchTasks':False}))
        self.rows.append(dict(self.rows[1],id='second-review'))
        first=self.case.ask('Review the Alpha patch.',operationId='manual-choice-123')
        self.assertEqual(len(first['taskChoices']),2)
        result=self.case.ask('the first one')
        self.assertFalse(self.sent)
        self.assertEqual(result['workbenchDraft']['status'],'draft')
    def test_manual_mailbox_task_has_real_editable_draft(self):
        from agent_mailbox import Mailbox
        from workbench import Workbench
        self.save({'review':'mail-reviewer'})
        self.bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'autoDispatchTasks':False}))
        project=self.store.register({'project_path':self.case.rows[0]['cwd']})['id']
        Mailbox(self.store).open(dict(project_id=project,agent_id='mail-reviewer',conversation_id='exact',run_id='run'))
        result=self.case.ask('Review the Alpha patch.',operationId='manual-mail-123')
        self.assertEqual(result['workbenchDraft']['target']['kind'],'mailbox')
        draft=Workbench(self.store).snapshot()['queue'][0]
        self.assertEqual((draft['text'],draft['status']),('Review the Alpha patch.','draft'))
        self.assertFalse(self.sent)
        with self.store.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM paper_planes').fetchone()[0],0)
    def test_lifecycle_reaches_real_native_snapshot_with_quiet_mute_and_stable_identity(self):
        from dog_bridge import DogBridge
        from hub_routing import Routing
        import attention_inbox
        import threading
        self.save({'review':'copilot'})
        project=self.store.register({'project_path':self.case.rows[0]['cwd']})['id']
        r=Routing(self.store)
        r.remember('native-observation',project,'Review the Alpha patch','copilot','review',{'kind':'native','id':'review'})
        r.delivery('native-observation',{'id':'accepted','state':'started','turnId':'original-turn'})
        bridge=self.bridge
        bridge.items={row['id']:dict(row,updatedAt=0) for row in self.case.rows}
        bridge.project=self.case.rows[0]['cwd'];bridge.catalog_error=None;bridge.catalog_complete=True
        bridge.snapshot_lock=threading.RLock();bridge.refresh_catalog=lambda:None
        bridge.hook_approvals=SimpleNamespace(heartbeat=lambda:None,records=lambda:[])
        bridge.activity=SimpleNamespace(read=lambda _:{});bridge.control=SimpleNamespace(snapshot=lambda:{})
        bridge.checklists=SimpleNamespace(observe=lambda _:None,view=lambda *a:{'questions':[],'coverage':{}})
        bridge.hud_conversation=SimpleNamespace(notices=[{'id':'original-quota','at':1.0,'message':'Existing notice'}],merge=lambda _:None)
        native={'quiet':False,'mutedProjects':[]}
        bridge.inbox=SimpleNamespace(sync=lambda *a,**kw:dict(native),view=lambda:{})
        bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'notifyMonitoring':True,'notifyTaskDone':True}))
        def snapshot():return DogBridge.snapshot(bridge)['hudNotices']
        notices=snapshot();canonical=[n for n in notices if n['id'].startswith('hub:')]
        self.assertEqual(len(canonical),2)
        self.assertTrue(any(n['id']=='original-quota' for n in notices))
        for notice in canonical:
            self.assertIsInstance(notice['at'],(float,int));self.assertEqual(notice['agentSource'],'copilot')
            self.assertTrue(notice['agentName']);self.assertEqual(notice['title'],'Review the Alpha patch')
            self.assertTrue(notice['islandAlert']);self.assertTrue(notice['evidence'])
        self.assertEqual({n['id'] for n in snapshot()},{n['id'] for n in notices})
        native['quiet']=True
        self.assertTrue(all(n['islandAlert'] is False for n in snapshot() if n['id'].startswith('hub:')))
        native['quiet']=False;native['mutedProjects']=[attention_inbox.project_id(self.case.rows[0]['cwd'])]
        self.assertTrue(all(n['islandAlert'] is False for n in snapshot() if n['id'].startswith('hub:')))
        self.assertFalse(self.sent)

    def test_canonical_manual_send_setting_overrides_older_native_true(self):
        from workbench import Workbench
        self.save({'review':'copilot'})
        saved=self.store.setting('hub_routing');saved['autoDispatchTasks']=False
        self.store.setting('hub_routing',saved)
        self.bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'autoDispatchTasks':True}))
        result=self.case.ask('Review the Alpha patch.',operationId='manual-canonical-123')
        self.assertEqual(result['workbenchDraft']['status'],'draft')
        self.assertFalse(self.sent)
        self.assertFalse(Workbench(self.store).snapshot()['routing']['autoDispatchTasks'])

class NativeStorePathTests(unittest.TestCase):
    def test_installed_native_workbench_routing_and_receipts_share_canonical_store(self):
        from dog_bridge import DogBridge
        from agent_adapter import AgentAdapter
        from agent_store import native_store
        from agent_conversation import save_message
        from hud_conversation import Conversation
        from task_routing import policy, resolve_task
        from workbench import Workbench
        from hub_routing import Routing
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);runtime=root/'runtime/hub';runtime.mkdir(parents=True)
            canonical=root/'support/agents';project=root/'project';project.mkdir()
            with patch('agent_store.default_root',return_value=canonical),patch('dog_bridge.hub_dir',return_value=runtime),patch.dict('os.environ',{'MOTCHI_HISTORY_DIR':str(root/'history')}):
                bridge=DogBridge(project,codex='/fake/not-started/codex')
                self.addCleanup(bridge.checklists.close);self.addCleanup(bridge.checklists.history.close)
                bridge.agents=AgentAdapter(bridge,native_live=False)
                work=Workbench(AgentStore());self.assertEqual(work.store.folder,bridge.agents.store.folder)
                self.assertEqual(work.store.folder,canonical)
                self.assertIs(native_store(bridge),bridge.agents.store)
                rows=[dict(id='exact-review',client='copilot',project=str(project),reachable=True)]
                work.call('configure_routing',dict(coordinator='copilot',roles={'review':'copilot'},autoDispatchTasks=False,sessions=rows))
                conversation=Conversation(root=root/'support/agent-hud',agent_store=native_store(bridge),transport=lambda _:dict(sessions=rows))
                bridge.hud_conversation=conversation
                item=dict(cwd=str(project),name='Shared project')
                routing,identity,_=policy(bridge,item,{})
                self.assertEqual(routing.settings()['roles']['review'],'copilot')
                self.assertFalse(routing.settings()['autoDispatchTasks'])
                route=resolve_task(bridge,item,'Review the patch',{})
                self.assertEqual(route['target']['id'],'exact-review')
                routing.remember('path-test-123',identity,'Review the patch','copilot','review',route['target'],explicit=True)
                save_message(conversation,'path-test-123',dict(task={'title':'Review the patch'},messageId='original-id',state='started',turnId='original-turn'))
                self.assertTrue(any(m['phase']=='monitoring' for m in Routing(work.store).messages()))
                self.assertFalse((runtime/'agents').exists())
                self.assertFalse((conversation.root/'agents').exists())
                blocked=resolve_task(bridge,item,'Review the patch',{'agentRoles':{'copilot':{'enabled':False}}})
                self.assertNotEqual(blocked['status'],'ready')

    def test_explicit_native_and_conversation_fixture_roots_stay_isolated(self):
        from agent_adapter import AgentAdapter
        from agent_store import native_store
        from hud_conversation import Conversation
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);runtime=root/'test-hub';runtime.mkdir()
            canonical=root/'unused-personal-store'
            with patch('agent_store.default_root',return_value=canonical):
                bridge=SimpleNamespace(root=runtime)
                adapter=AgentAdapter(bridge,native_live=False)
                self.assertEqual(adapter.store.folder,runtime/'agents')
                conversation=Conversation(root=root/'test-hud')
                self.assertEqual(native_store(conversation).folder,root/'test-hud/agents')
                self.assertFalse(canonical.exists())

if __name__=='__main__':unittest.main()
