"""Exercise the shared native/MCP boundary using isolated projects and state."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

PLUGIN = Path(__file__).resolve().parents[3]
RUNTIME = PLUGIN / 'skills/completion-pet/scripts'
sys.path.insert(0, str(RUNTIME))
from agent_store import AgentStore, selection
from agent_mcp import Connection, TOOLS
from agent_adapter import AgentAdapter
import dog_bridge
import progress_scope


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.a = self.root/'a'; self.a.mkdir()
        self.b = self.root/'b'; self.b.mkdir()
        self.store = AgentStore(self.root/'state')
        self.client = Connection(self.store, 'other-agent', [self.a])
        self.second = Connection(self.store, 'second-agent', [self.b])
        self.project = self.client.call('register_project', {'project_path':str(self.a)})['id']
        self.other = self.second.call('register_project', {'project_path':str(self.b)})['id']
        self.context = dict(project_id=self.project, conversation_id='chat', run_id='run')
        self.plan()

    def call(self, name, **args):
        return self.client.call(name, {**self.context, **args})

    def plan(self, sequence=0, status='active', steps=None):
        return self.call('publish_plan', event_id='plan-'+str(sequence), sequence=sequence,
                         status=status, steps=steps or [{'id':'s1','title':'Implement export','status':'in_progress'}])

    def task(self, event='e1', status='pending', **extra):
        message = {'id':event, 'role':'assistant' if status=='completed' else 'user',
                   'text':'Export implemented and unit tests passed.' if status=='completed' else 'Please add an export.'}
        task = dict(title='Export', acceptance='Export works', status=status,
                    evidence={'message_id':event,'quote':message['text'],'outcome':'verified'}, **extra)
        self.call('record_update', event_id=event, messages=[message], tasks=[task],
                  coverage={'reviewed':True,'scope':'visible turn'})
        return self.store.project(self.project)['tasks'][0]

    def adapter(self):
        bridge = SimpleNamespace(root=self.root/'hub/project', android_portal=None)
        bridge.root.parent.mkdir(exist_ok=True)
        adapter = AgentAdapter(bridge, self.root/'state')
        adapter.items()
        return adapter

    def test_fixed_agent_and_per_connection_roots(self):
        self.assertEqual([self.project], [p['id'] for p in self.client.call('list_projects', {})])
        for name in ('get_progress','get_checklist','get_context','display_message','set_checklist_status'):
            with self.assertRaisesRegex(ValueError, 'outside'):
                self.client.call(name, {'project_id':self.other})
        with self.assertRaisesRegex(ValueError, 'identity is fixed'):
            self.call('record_update', agent_id='second-agent')
        with self.assertRaises(ValueError):
            self.client.call('register_project', {'project_path':str(self.root)})
        (self.a/'outside').symlink_to(self.b, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.client.call('register_project', {'project_path':str(self.a/'outside')})

    def test_unknown_counts_exact_runs_stale_plans_and_finish(self):
        p = self.store.project(self.project)
        self.assertIsNone(p['overall']['percent'])
        self.assertEqual(p['progress']['run_id'],'run')
        with self.store.connect() as c:
            c.execute('UPDATE runs SET updated=?', (time.time()-400,))
        self.assertIsNone(self.store.project(self.project)['progress']['percent'])
        self.plan(1, 'finished')
        self.assertEqual(self.store.project(self.project)['progress']['scope'],'project')
        with self.assertRaisesRegex(ValueError,'ended'):
            self.plan(2)

    def test_evidence_duplicate_and_protected_correction_undo(self):
        task = self.task()
        self.task()  # identical event is idempotent
        self.assertEqual(len(self.store.project(self.project)['tasks']),1)
        with self.assertRaises(ValueError):
            self.task(event='e1',status='completed')
        with self.assertRaises(ValueError):
            self.call('record_update',event_id='bad',messages=[],tasks=[dict(title='Bad',acceptance='Bad',status='completed',evidence={'message_id':'missing','quote':'Passed','outcome':'verified'})])
        self.task(event='done', status='completed', id=task['id'])
        revision=self.store.project(self.project)['revision']
        self.client.call('set_checklist_status',dict(project_id=self.project,task_id=task['id'],status='pending',revision=revision))
        self.task(event='later',status='completed',id=task['id'])
        p=self.store.project(self.project)
        self.assertEqual(p['tasks'][0]['status'],'pending')
        self.client.call('undo_checklist_change',{'project_id':self.project,'revision':p['revision']})
        self.assertEqual(self.store.project(self.project)['tasks'][0]['status'],'completed')

    def test_unchanged_legacy_task_not_reset_on_unrelated_source_edit(self):
        file=self.a/'.progress-pet.json'
        tasks=[{'id':'legacy','title':'Old task','done':False}]
        file.write_text(json.dumps({'tasks':tasks}))
        self.client.call('get_progress',{'project_id':self.project})
        self.task(event='verified',status='completed',id='legacy')
        tasks.append({'id':'later','title':'New task','done':False})
        file.write_text(json.dumps({'tasks':tasks}))
        p=self.client.call('get_progress',{'project_id':self.project})
        self.assertEqual(next(t for t in p['tasks'] if t['id']=='legacy')['status'],'completed')
        self.assertFalse(json.loads(file.read_text())['tasks'][0]['done'])

    def test_reviewed_no_change_history_is_not_forever_pending(self):
        self.call('record_update',event_id='m',messages=[{'id':'m','role':'assistant','text':'Discussing options.'}])
        self.assertEqual(self.store.context(self.project)['sources'][0]['status'],'pending')
        self.call('record_update',event_id='review',messages=[],tasks=[],coverage={'reviewed':True,'scope':'one supplied message'})
        self.assertEqual(self.store.context(self.project)['sources'][0]['status'],'agent_reviewed')
        self.assertEqual(self.adapter().view(self.store.project(self.project))['coverage']['pending'],0)

    def test_comments_and_display_are_persistent_isolated_idempotent(self):
        for tool, table in [('save_comment','comments'),('display_message','companion_messages')]:
            result=self.call(tool,operation_id=tool,text='Keep this layout.')
            self.assertIn(result['status'],('saved','queued-for-display'))
            self.assertTrue(self.call(tool,operation_id=tool,text='Keep this layout.')['duplicate'])
            self.assertEqual(len(AgentStore(self.root/'state').messages(table,self.project)),1)
            self.assertEqual(self.store.messages(table,self.other),[])
            with self.assertRaises(ValueError):
                self.call(tool,operation_id=tool,text='Changed text')
        self.assertEqual(self.store.drafts(),[])

    def test_question_reply_exact_route_expiry_and_duplicate(self):
        q=self.call('ask_user',operation_id='q',question='Which colour?',options=['Green','Blue'])
        self.assertEqual(q['question_id'],self.call('ask_user',operation_id='q',question='Which colour?',options=['Green','Blue'])['question_id'])
        adapter=self.adapter(); item=next(i for i in adapter.items().values() if i['id']==selection(self.project,'other-agent','chat','run'))
        with self.assertRaises(ValueError):
            adapter.handle(dict(action='replyQuestion',questionId='agent-question:'+q['question_id'],text='Blue'),{**item,'id':'wrong'})
        adapter.handle(dict(action='replyQuestion',questionId='agent-question:'+q['question_id'],text='Blue'),item)
        self.assertEqual(self.call('wait_for_reply',question_id=q['question_id'])['answer'],'Blue')
        with self.assertRaises(ValueError):
            self.call('wait_for_reply',question_id=q['question_id'],run_id='other')
        q2=self.call('ask_user',operation_id='expired',question='Continue?')
        with self.store.connect() as c:c.execute('UPDATE questions SET expires=0 WHERE id=?',(q2['question_id'],))
        self.assertEqual(self.call('wait_for_reply',question_id=q2['question_id'])['status'],'expired')

    def test_draft_confirmation_one_time_pickup_receipt_and_stale_run(self):
        draft=self.call('propose_work',operation_id='work',instruction='Add CSV export')
        self.assertEqual(self.call('get_pending_work'),[])
        adapter=self.adapter();item=adapter.items()[selection(self.project,'other-agent','chat','run')]
        req=dict(action='agentConfirmWork',operationId='work',text='Add CSV export with tests',expectedDigest=draft['digest'])
        with self.assertRaisesRegex(ValueError,'confirm'):
            adapter.handle(req,item)
        self.assertEqual(adapter.handle({**req,'confirmed':True},item)['deliveryStatus'],'queued')
        with ThreadPoolExecutor(2) as pool:
            offered=list(pool.map(lambda _:self.call('get_pending_work'),range(2)))
        self.assertEqual(sum(len(rows) for rows in offered),1)
        self.assertEqual(self.store.drafts()[0]['status'],'uncertain')
        self.assertEqual(self.call('get_pending_work'),[])
        self.assertEqual(self.call('acknowledge_work',operation_id='work',status='accepted')['status'],'accepted')
        self.assertTrue(self.call('acknowledge_work',operation_id='work',status='accepted')['duplicate'])
        later=self.call('propose_work',operation_id='later',instruction='Add PDF export')
        self.store.confirm_work('later',later['body'],later['digest'])
        self.plan(1,'finished')
        self.assertEqual(self.call('get_pending_work'),[])

    def test_discard_does_not_block_later_explicit_draft(self):
        self.call('propose_work',operation_id='draft1',instruction='Add export')
        self.store.discard_work('draft1',self.project)
        self.assertEqual(self.call('propose_work',operation_id='draft2',instruction='Add export')['id'],'draft2')

    def test_native_adapter_controls_and_progress(self):
        self.task()
        self.call('display_message',operation_id='answer',text='The export needs verification.')
        adapter=self.adapter();item=adapter.items()[selection(self.project,'other-agent','chat','run')]
        self.assertIsNone(item['threadId'])
        self.assertEqual(item['agentMessages'][0]['body'],'The export needs verification.')
        current=progress_scope.select(item,adapter.overall(self.store.project(self.project)))
        self.assertEqual(current['scope'],'request')
        self.client.call('open_settings',{'project_id':self.project})
        adapter.items()
        self.assertEqual(adapter.ui_notice['action'],'settings')
        self.assertTrue((adapter.bridge.root.parent/'hub.lock.report').is_file())
        adapter.handle(dict(action='addChecklist',operationId='ui-1',text='Add docs'),item)
        self.assertEqual(len(self.store.project(self.project)['tasks']),2)
        self.assertEqual(self.store.drafts(),[])
        adapter.close()
        with self.assertRaisesRegex(ValueError,'Open'):
            self.client.call('show_companion',{})

    def test_snapshot_only_does_not_claim_or_close_native_ui(self):
        bridge = SimpleNamespace(root=self.root/'hub/project', android_portal=None)
        adapter = AgentAdapter(bridge,self.root/'state',native_live=False)
        adapter.items()
        self.assertFalse(self.store.native_status()['available'])
        self.store.setting('native_status',{'at':time.time(),'platform':'macOS'})
        self.client.call('open_settings',{'project_id':self.project})
        adapter.items();adapter.close()
        self.assertIsNone(adapter.ui_notice)
        self.assertTrue(self.store.native_status()['available'])

    def test_native_bridge_snapshot_and_action_routing_without_codex(self):
        bridge=dog_bridge.DogBridge(self.a,root=self.root/'bridge',codex='/nonexistent-codex')
        bridge.agents=AgentAdapter(bridge,self.root/'state')
        self.addCleanup(bridge.close)
        with patch.object(bridge,'refresh_catalog'),patch.object(bridge.activity,'read',return_value={}),patch.object(bridge.control,'snapshot',return_value={}),patch.object(bridge.hook_approvals,'records',return_value=[]):
            snapshot=bridge.snapshot()
            item=next(i for i in snapshot['items'] if i.get('agentConnected') and i['agentContext']['agent_id']=='other-agent')
            self.assertEqual(item['progress']['scope'],'request')
            self.assertEqual(item['overallProgress']['total'],0)
            result=bridge.handle_action(dict(action='agentProposeWork',selection=item['id'],operationId='native-work',text='Add export'))
            self.assertIn('Review',result['text'])
            before = self.store.drafts()
            with patch.object(bridge.control, 'start_task') as start:
                with self.assertRaises(ValueError):
                    bridge.handle_action(dict(action='startTask',selection=item['id'],text='Add export',confirmed=True))
                start.assert_not_called()
            self.assertEqual(self.store.drafts(), before)


class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_official_sdk_protocol_and_validation(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); project=root/'project';project.mkdir()
            params=StdioServerParameters(command=sys.executable,args=[str(RUNTIME/'agent_mcp.py'),'--agent','custom-host','--project',str(project),'--state',str(root/'state')])
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    listed=await client.list_tools()
                    self.assertEqual({t.name for t in listed.tools},{t['name'] for t in TOOLS})
                    result=await client.call_tool('register_project',{'project_path':str(project)})
                    p=json.loads(result.content[0].text)
                    self.assertIsNone(p['overall']['percent'])
                    denied=await client.call_tool('get_progress',{'project_id':p['id'],'agent_id':'spoof'})
                    self.assertTrue(denied.isError)
                    ctx=dict(project_id=p['id'],conversation_id='chat',run_id='run')
                    q=await client.call_tool('ask_user',{**ctx,'operation_id':'q','question':'Use blue?'})
                    qid=json.loads(q.content[0].text)['question_id']
                    AgentStore(root/'state').reply(qid,'Yes')
                    reply=await client.call_tool('wait_for_reply',{**ctx,'question_id':qid})
                    self.assertEqual(json.loads(reply.content[0].text)['answer'],'Yes')


if __name__=='__main__':unittest.main()
