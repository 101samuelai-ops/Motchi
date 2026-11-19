"""Speech text must not depend on project discovery or the optional pause model."""
from pathlib import Path
import struct
import threading
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from voice_companion import VoiceCompanion
from mac_voice import MacVoice
from desktop_voice import DesktopVoice, DEVICE

class Captions(unittest.TestCase):
    def companion(self, **options):
        projects=Mock(side_effect=TimeoutError('project snapshot blocked'))
        voice=VoiceCompanion(lambda _: '请帮我看看项目进度',projects,Mock(),lambda _:True,**options)
        return voice, projects

    def test_partial_words_do_not_wait_for_project_snapshot(self):
        voice,projects=self.companion()
        result=voice.run('desktop',{'generation':'test-generation','activated':True,'preview':True},b'audio')
        self.assertEqual(result['heard'],'请帮我看看项目进度');self.assertTrue(result['partial']);projects.assert_not_called()

    def test_general_discussion_uses_its_own_context_route(self):
        discuss=Mock(return_value={'scope':'general','text':'Hello'})
        voice,projects=self.companion(discuss=discuss)
        result=voice.run('motchi-local-desktop',{'generation':'test-generation','activated':True},b'audio')
        self.assertEqual(result['text'],'Hello');projects.assert_not_called()
        self.assertEqual(discuss.call_args.args[0]['conversationScope'],'open')

    def test_exact_agent_reply_never_fetches_an_unrelated_project(self):
        reply=Mock(return_value={'text':'Delivered'})
        voice,projects=self.companion(reply_question=reply)
        target={'selection':'original','questionId':'exact-question'}
        voice.run('desktop',{'generation':'test-generation','activated':True},b'audio',question_target=target)
        self.assertEqual(reply.call_args.args[:2],(target,'请帮我看看项目进度'));projects.assert_not_called()

    def test_caption_precedes_pause_analysis_and_model_failure_recovers(self):
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True,voice_transcribe=lambda *_:'请帮我看看项目进度')
        v=MacVoice(portal,clock=lambda:100.);v.owner='desktop';v.activate();v.events.clear()
        self.addCleanup(v.close)
        for _ in range(100):v.segmenter.push(struct.pack('<h',400)*320,voiced=True)
        for _ in range(150):v.segmenter.push(bytes(640),voiced=False)
        def predict(*_):
            self.assertTrue(any(e.get('transcript')=='请帮我看看项目进度' for e in v.events))
            raise ValueError('pause worker stopped')
        v.endpoint=SimpleNamespace(predict=predict,close=lambda:None)
        with patch.object(v.worker,'submit') as submit:
            v.assess_endpoint('desktop',v.epoch,v.segmenter.version,v.segmenter.endpoint_audio())
        self.assertTrue(v.busy);self.assertEqual(submit.call_count,1)
        self.assertEqual(submit.call_args.args[6],'请帮我看看项目进度')
        self.assertIn('local text',v.endpoint_issue)

class OpenListening(unittest.TestCase):
    def test_open_only_activates_enabled_idle_desktop_owner(self):
        for enabled,owner,open_,busy,typing,playing,expected in [
            (True,DEVICE,False,False,False,False,True),
            (False,DEVICE,False,False,False,False,False),
            (True,'phone',False,False,False,False,False),
            (True,DEVICE,True,False,False,False,False),
            (True,DEVICE,False,True,False,False,False),
            (True,DEVICE,False,False,True,False,False),
            (True,DEVICE,False,False,False,True,False)]:
            with self.subTest(enabled=enabled,owner=owner,open=open_,busy=busy,typing=typing):
                v=SimpleNamespace(lock=threading.RLock(),owner=owner,conversation_open=open_,busy=busy,typing=typing,playback_active=playing,control=Mock())
                desktop=object.__new__(DesktopVoice);desktop.enabled=enabled;desktop.context={};desktop.language='auto';desktop.portal=SimpleNamespace(mac_voice=v)
                desktop.set_enabled=Mock()
                desktop._control({'conversationOpened':True})
                self.assertEqual(v.control.call_count,int(expected));desktop.set_enabled.assert_not_called()
                if expected:self.assertTrue(v.control.call_args.args[1]['activate'])

if __name__=='__main__':unittest.main()
