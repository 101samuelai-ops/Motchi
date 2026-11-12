import copy
import json
import math
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from companion_settings import Settings
from hud_settings import SettingsServer
from project_discussion import question_kind, recorded_status_requested, presentation, route
from discussion_session import prompt_context, read_tool
from speaker_focus import SpeakerFocus, SpeakerNotMatched
from credit_status import credit_status
from mac_voice import MacVoice

class Changes(unittest.TestCase):
    def test_recommendations_use_unfinished_overall_ids_during_active_work(self):
        p={'id':'p','name':'Demo','history':{'messages':[]},'progress':{'scope':'request','total':2,'completed':1},
           'checklist':{'tasks':[{'id':'step','title':'Current implementation','done':False}]},
           'overallChecklist':{'tasks':[{'id':'ship','title':'Verify on device','done':False},{'id':'done','title':'Installed','done':True}]}}
        context={'projects':[p],'recommendationRequest':True}
        for question in ('我们还有，能做什么？','What else can we do?','What should we do next?'):
            self.assertEqual(question_kind(question),'recommendation');self.assertFalse(recorded_status_requested(question))
        raw={'text':'Next, verify on the device.','priorities':[{'projectId':'p','taskId':'ship','reason':'Acceptance remains open.'}]}
        answer=presentation(json.dumps(raw),context,{'p'},'What else can we do?')
        self.assertFalse(answer.get('summaryUnavailable'));self.assertEqual(answer['priorities'][0]['id'],'ship')
        self.assertEqual(prompt_context(context)['projects'][0]['priorityCandidates'][0]['taskId'],'ship')
        raw['priorities'][0]['taskId']='done'
        self.assertEqual(presentation(json.dumps(raw),context,{'p'},'What next?')['validationIssue'],'priorities')
        raw['priorities']=[];raw['evidence']=[{'projectId':'p','chat':'a','messageId':'fake','quote':'fake evidence'}]
        self.assertTrue(presentation(json.dumps(raw),context,{'p'},'What next?')['summaryUnavailable'])

    def test_large_context_keeps_memory_and_discloses_bounded_details(self):
        p={'id':'p','name':'Demo','history':{'messages':[{'id':str(n),'chat':'c','text':'verified '*1800,'role':'assistant','at':n} for n in range(8)]},
           'projectMemory':{'profile':{'goal':{'value':'Preserve the agreed scope'}}},
           'checklist':{'total':24,'completed':0,'tasks':[{'id':str(n),'title':'Task '+str(n),'done':False,'evidence':'large '*1000} for n in range(24)]}}
        page=read_tool('motchi_project_context',{'projectId':'p'},{'projects':[p]})
        self.assertLess(len(json.dumps(page)),30000)
        self.assertEqual(page['projectMemory'],p['projectMemory']);self.assertEqual(page['checklist']['total'],24)
        self.assertTrue(page['toolCoverage']['limited']);self.assertEqual(len(p['checklist']['tasks']),24)
        self.assertIn(page['history']['messages'][0]['text'],p['history']['messages'][2]['text'])

    def test_first_question_and_short_window_do_not_false_reject(self):
        a=[1.]+[0.]*191;b=[0.,1.]+[0.]*190
        payload={'vectors':[a], 'seed':b, 'seedSeconds':1.5,'voicedSeconds':2,'windowSeconds':[2]}
        model=SimpleNamespace(configured=True,call=lambda *args:payload)
        focus=SpeakerFocus(None,model);focus.begin(b'wake');focus.check(b'question',tolerance='relaxed')
        self.assertEqual(focus.reference,a)
        payload.update(vectors=[a,b],windowSeconds=[2,.8])
        focus.check(b'fragment-window',tolerance='relaxed')
        payload['windowSeconds']=[3,1.6]
        with self.assertRaises(SpeakerNotMatched):focus.check(b'other-speaker',tolerance='relaxed')
        self.assertEqual(focus.reference,a)

    def test_typing_discards_voice_turn_then_restores_followups(self):
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True)
        voice=MacVoice(portal);voice.owner='desktop';voice.process=SimpleNamespace(poll=lambda:None,terminate=lambda:None,wait=lambda **kw:None)
        try:
            voice.activate();previous=voice.epoch
            voice.control('desktop',{'enabled':True,'typing':True,'conversationVersion':2})
            self.assertEqual(voice.stage,'typing');self.assertNotEqual(voice.epoch,previous)
            self.assertFalse(voice.activate(keyword='MOTCHI'))
            voice.control('desktop',{'enabled':True,'typing':False,'conversationVersion':2})
            self.assertEqual(voice.stage,'follow-up');self.assertTrue(voice.conversation_open)
            voice.control('desktop',{'enabled':True,'typing':True,'conversationVersion':2})
            voice.dismiss_conversation();self.assertFalse(voice.typing)
            voice.control('desktop',{'enabled':True,'typing':False,'conversationVersion':2})
            self.assertFalse(voice.conversation_open)
        finally:voice.close()

    def test_settings_socket_updates_authoritative_store_and_denies_work(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'codex';root.mkdir();settings=Settings(root);events=[]
            bridge=SimpleNamespace(handle_action=lambda body:{'settings':settings.update(body.get('patch',{}))},snapshot=lambda:{'items':[]})
            desktop=SimpleNamespace(portal=SimpleNamespace(root=root))
            server=SettingsServer(bridge,desktop,events.append).start()
            try:
                def request(body):
                    with socket.socket(socket.AF_UNIX) as client:
                        client.connect(str(server.path));client.sendall(json.dumps(body).encode()+b'\n')
                        return json.loads(client.makefile('rb').readline())
                self.assertEqual(server.path.stat().st_mode&0o777,0o600)
                result=request({'action':'settings','patch':{'voiceSpeed':1.25,'appearance':{'character':'cat'}}})
                self.assertEqual(result['settings']['voiceSpeed'],1.25)
                self.assertEqual(Settings(root).read()['appearance']['character'],'cat')
                self.assertTrue(events)
                for action in ('sendTurn','decideApproval','replyQuestion','ask'):
                    self.assertIn('error',request({'action':action}))
                self.assertIn('error',request({'action':'desktopVoice','activate':True}))
            finally:server.close()
            self.assertFalse(server.path.exists())

    def test_credit_never_uses_cost_or_unbound_account(self):
        with tempfile.TemporaryDirectory() as d:
            config=Path(d)/'config.toml';snap=Path(d)/'snapshot.json'
            config.write_text('model_provider="custom"\n[model_providers.custom]\nenv_key="EXAMPLE_API_KEY"\n')
            row={'vendor':'custom','amount':12,'currency':'USD','cost':88}
            record={'protocol':1,'at':100,'snapshot':{'mode':'live','billing':[row]}}
            def read():snap.write_text(json.dumps(record));return credit_status(config,snap,100)
            self.assertFalse(read()['available'])
            row.update(providerId='custom',selectedCredential=True)
            self.assertEqual(read()['amount'],12);self.assertIsNone(read()['percent'])
            row['creditLimit']=20;self.assertEqual(read()['percent'],60)
            row['notice']='expired';self.assertFalse(read()['available'])
            config.write_text('model_provider="openai"');self.assertFalse(read()['visible'])

if __name__=='__main__':unittest.main()
