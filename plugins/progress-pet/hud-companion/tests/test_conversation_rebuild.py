"""Exact routing, interruption and local speech contracts; no live sends/capture."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from agent_conversation import targets, send, save_message, read_messages
from natural_speech import NaturalSpeech
from companion_settings import Settings
from turn_policy import decide
from hud_context import limits_answer

class Routing(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.addCleanup(self.temp.cleanup)
        self.rows=[{'id':'code','client':'codex','project':str(self.root),'title':'Build','reachable':True},
                   {'id':'review','client':'claude','project':str(self.root),'title':'Review','reachable':True}]
        self.sent=[]
        def transport(body):
            if body['method']=='list_sessions':return {'sessions':self.rows}
            self.sent.append(body);return {'id':'message-1','state':'queued'}
        self.adapter=SimpleNamespace(transport=transport,root=self.root)
    def test_role_selects_same_project_and_disabled_roles_are_omitted(self):
        role={'claude':{'tasks':['review'],'enabled':True}}
        self.assertEqual(targets(self.adapter,self.root,'review the change',role,'code')[0]['id'],'review')
        self.assertEqual(targets(self.adapter,self.root,'fix the bug',{'claude':{'enabled':False},'codex':{'tasks':['coding']}},'code')[0]['id'],'code')
        self.assertEqual(targets(self.adapter,self.root/'other','fix the bug',{},'code'),[])
    def test_plural_tests_select_testing_role_instead_of_writing(self):
        roles={'codex':{'tasks':['testing'],'enabled':True},'claude':{'tasks':['writing'],'enabled':True}}
        for instruction in ['Write regression tests for the parser','Add tests for the queue']:
            self.assertEqual([row['id'] for row in targets(self.adapter,self.root,instruction,roles,'review')],['code'])
    def test_exact_existing_chat_and_duplicate_submission(self):
        result=send(self.adapter,self.root,'operation-123','code','Need more detail?',self.root)
        self.assertEqual(result['deliveryStatus'],'queued')
        self.assertEqual(send(self.adapter,self.root,'operation-123','code','Need more detail?',self.root),result)
        self.assertEqual(len(self.sent),1);self.assertEqual(self.sent[0]['arguments'],{'to':'code','text':'Need more detail?'})
        with self.assertRaises(ValueError):send(self.adapter,self.root,'operation-123','review','different',self.root)
    def test_uncertain_receipt_never_replays_after_restart(self):
        old=self.adapter.transport
        def transport(body):
            if body['method']=='send_message':self.sent.append(body);raise OSError('lost acknowledgment')
            return old(body)
        self.adapter.transport=transport
        with self.assertRaises(OSError):send(self.adapter,self.root,'operation-lost','code','Fix bug',self.root)
        with self.assertRaises(ValueError):send(self.adapter,self.root,'operation-lost','code','Fix bug',self.root)
        self.assertEqual(len(self.sent),1)
    def test_native_receipt_refresh_retains_exact_original_turn_evidence(self):
        from hud_conversation import Conversation
        receipt={'id':'delivery','state':'done','turnId':'exact-turn','to':{'client':'codex','sessionId':'code'},
            'turnEvidence':{'kind':'transcript/turn-ended','messageId':'delivery','turnId':'exact-turn','to':{'client':'codex','sessionId':'code'}}}
        adapter=Conversation(self.root,lambda body:receipt)
        save_message(adapter,'operation-refresh',dict(operation='operation-refresh',messageId='delivery',session='code',source='codex',state='queued',at=1))
        adapter.refresh_messages();row=read_messages(adapter)[0]
        self.assertEqual(row['turnId'],'exact-turn')
        self.assertEqual(row['turnEvidence'],receipt['turnEvidence'])
    def test_two_equal_chats_remain_ambiguous(self):
        self.assertEqual(len(targets(self.adapter,self.root,'fix the bug',{'codex':{'tasks':['coding']},'claude':{'tasks':['coding']}},None)),2)
        self.rows[0]['reachable']=False
        with self.assertRaises(ValueError):send(self.adapter,self.root,'operation-gone','code','Hello',self.root)
        self.assertFalse(self.sent)
    def test_unavailable_named_agent_never_routes_to_another_provider(self):
        for agent in ['Cursor','Copilot','Qwen']:
            with self.subTest(agent=agent):
                self.assertEqual(targets(self.adapter,self.root,'Ask '+agent+' to fix the bug',{},'code'),[])
        self.assertEqual(targets(self.adapter,self.root,'Ask Claude to review',{'claude':{'enabled':False}},'code'),[])
    def test_receipt_polling_is_separate_and_reaches_later_messages(self):
        from hud_conversation import Conversation
        polled=[]
        def transport(body):
            if body['action']=='snapshot':return {'questions':[],'sessions':[]}
            polled.append(body['arguments']['id'])
            return {'state':'queued'}
        adapter=Conversation(self.root,transport)
        for n in range(6):save_message(adapter,'operation-'+str(n),{'operation':'operation-'+str(n),'messageId':str(n),'state':'queued','at':n})
        adapter.refresh();self.assertFalse(polled);self.assertTrue(adapter.connected_at)
        adapter.refresh_messages();adapter.refresh_messages()
        self.assertEqual(set(polled),{str(n) for n in range(6)})
        self.assertTrue(all(r['state']=='queued' for r in read_messages(adapter)))

class Speech(unittest.TestCase):
    def speech(self, broken=False):
        speech=NaturalSpeech(None,SimpleNamespace(read=lambda:{'voiceEngine':'expressive','voiceTone':'warm','voiceExpression':'expressive'}),lambda _:self.fail('No fallback after chunks'))
        def call(body,permitted,on_chunk):
            self.assertTrue(body['stream']);self.assertEqual(body['tone'],'warm')
            on_chunk({'chunk':True,'sequence':0,'sampleRate':24000,'pcm':base64.b64encode(bytes(640)).decode()})
            if broken:raise OSError('worker failed')
            return {'done':True,'sequence':1,'voice':'serena','generationMs':12,'firstAudioMs':4}
        speech.expressive=SimpleNamespace(configured=True,call=call)
        return speech
    def test_stream_finishes_once_without_repeating_full_wav(self):
        speech=self.speech();chunks=[]
        self.assertTrue(speech.stream('Hello',chunks.append))
        self.assertEqual([c['sequence'] for c in chunks],[0,1]);self.assertTrue(chunks[-1]['final'])
        self.assertTrue(all('wav' not in c for c in chunks));self.assertEqual(speech.snapshot()['firstAudioMs'],4)
    def test_partial_failure_does_not_switch_voice_or_repeat_text(self):
        speech=self.speech(True);chunks=[];self.assertTrue(speech.stream('Hello',chunks.append))
        self.assertTrue(chunks[-1]['failed']);self.assertIn('stopped',speech.issue)
    def test_cancelled_stream_never_emits_fallback(self):
        speech=self.speech();chunks=[]
        def permitted():raise ValueError('cancelled')
        with self.assertRaises(ValueError):speech.stream('Hello',chunks.append,permitted)
        self.assertFalse(chunks)
    def test_pause_holds_fillers_but_accepts_short_contextual_answers(self):
        self.assertFalse(decide('because',{'state':'unfinished'},.99,4000,answering=True).finish)
        self.assertFalse(decide('HUD',{'state':'unknown'},.1,560,answering=True).finish)
        self.assertTrue(decide('HUD',{'state':'unknown'},.1,1200,answering=True).finish)
        self.assertFalse(decide('HUD',{'state':'unknown'},.1,1200).finish)
        self.assertFalse(decide('What changed?',{'state':'request'},.95,600,patient=True).finish)
        self.assertTrue(decide('Go on',{'state':'unfinished'},.1,1200,followup=True).finish)
    def test_notification_preferences_are_independent_and_persisted(self):
        with tempfile.TemporaryDirectory() as root:
            settings=Settings(root);settings.update({'notifyTaskDone':False,'notifyMonitoring':True,'autoDispatchTasks':False})
            saved=Settings(root).read();self.assertFalse(saved['notifyTaskDone']);self.assertTrue(saved['notifyMonitoring']);self.assertFalse(saved['autoDispatchTasks'])
    def test_stale_limits_never_become_zero(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/'snapshot.json';p.write_text(json.dumps({'protocol':1,'at':100,'snapshot':{'mode':'live','providers':[{'id':'codex','name':'Codex','detected':True}], 'quotas':[]}}))
            result=limits_answer('How much quota is left?',p,now=100)
            self.assertIn('unavailable',result['text']);self.assertNotIn('0%',result['text'])
            self.assertIn('unavailable',limits_answer('How much quota is left?',p,now=400)['text'])
class Coordinator(unittest.TestCase):
    def setUp(self):
        import test_discussion_continuity as fixture
        self.case=fixture.ContinuityTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        self.bridge=self.case.bridge;self.bridge.root=Path(self.case.temp.name)
        self.bridge.android_portal=SimpleNamespace(settings=SimpleNamespace(read=lambda:{'agentRoles':{'codex':{'tasks':['coding'],'enabled':True}}}))
        self.sent=[]
        self.rows=[{'id':'alpha-chat','client':'codex','project':self.case.rows[0]['cwd'],'title':'Alpha build','reachable':True}]
        def transport(body):
            if body['method']=='list_sessions':return {'sessions':self.rows}
            self.sent.append(body);return {'id':'sent','state':'queued'}
        self.bridge.hud_conversation=SimpleNamespace(transport=transport,root=self.bridge.root)
    def test_explicit_task_dispatches_without_a_model_roundtrip(self):
        result=self.case.ask('Fix the Alpha header.',operationId='user-task-123')
        self.assertEqual(result['deliveryStatus'],'queued');self.assertFalse(self.case.calls)
        instruction,guidance=self.sent[0]['arguments']['text'].split('\n\n',1)
        self.assertEqual(instruction,'Fix the Alpha header.')
        self.assertIn('publish_plan',guidance)
        self.case.ask('Fix the Alpha header.',operationId='user-task-123');self.assertEqual(len(self.sent),1)
    def test_explanations_and_quoted_work_do_not_send(self):
        for text in ('How can I fix the Alpha header?', 'Maybe fix the Alpha header later.', 'Explain "fix the header"'):
            self.case.ask(text,operationId='user-task-123')
        self.case.ask('Fix the Alpha header.',operationId='user-task-123',_questionExplanation=True)
        self.assertFalse(self.sent)
    def test_ambiguous_agent_choice_and_stale_click(self):
        self.rows[0]['id']='other-chat'
        self.rows.append({**self.rows[0],'id':'third-chat','title':'Third chat'})
        first=self.case.ask('Fix the Alpha header.',operationId='user-task-123')
        self.assertEqual(len(first['taskChoices']),2);self.assertFalse(self.sent)
        with self.assertRaises(ValueError):self.case.ask('Third chat',agentTaskChoice='third-chat',agentTaskToken='wrong')
        result=self.case.ask('the second one')
        self.assertEqual(result['deliveryStatus'],'queued');self.assertEqual(self.sent[0]['arguments']['to'],'third-chat')
        with self.assertRaises(ValueError):self.case.ask('Third chat',agentTaskChoice='third-chat',agentTaskToken='user-task-123')
    def test_question_explanation_cannot_resolve_pending_dispatch(self):
        self.rows[0]['id']='other-chat'
        self.rows.append({**self.rows[0],'id':'third-chat','title':'Third chat'})
        self.case.ask('Fix the Alpha header.',operationId='user-task-123')
        self.case.ask('the second one',_questionExplanation=True)
        self.assertFalse(self.sent)
        self.case.ask('the second one')
        self.assertEqual(len(self.sent),1)

if __name__=='__main__':unittest.main()
