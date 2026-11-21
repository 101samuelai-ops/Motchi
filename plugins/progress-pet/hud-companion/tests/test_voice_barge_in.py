import io,json
from pathlib import Path
import sys,tempfile,unittest
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from mac_voice import MacVoice
from voice_companion import addressed

class BargeInTests(unittest.TestCase):
    def voice(self):
        self.cancelled=[]
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True,
            bridge=SimpleNamespace(chat=SimpleNamespace(interrupt=lambda thread:self.cancelled.append(thread))))
        voice=MacVoice(portal,clock=lambda:100.);voice.owner='desktop';voice.lease=1000
        self.addCleanup(voice.close);return voice
    def test_approximate_name_during_echo_cancelled_playback_stops_answer_and_opens_listening(self):
        voice=self.voice();voice.activate();voice.playback_active=True;voice.muted_until=110;voice.echo_ready=True;voice.playback_echo=True
        voice.process=SimpleNamespace(stdin=io.BytesIO(),poll=lambda:None,terminate=lambda:None,wait=lambda **_:None)
        old=voice.turn_id
        self.assertTrue(voice.activate(keyword='MOTCHI'))
        self.assertNotEqual(voice.turn_id,old);self.assertEqual(voice.stage,'listening')
        self.assertIn('general',self.cancelled);self.assertIn(b'"stop"',voice.process.stdin.getvalue())
        self.assertTrue(voice.events[-1]['interrupted'])
    def test_uncancelled_speaker_echo_cannot_wake_or_become_a_question(self):
        voice=self.voice();voice.activate();voice.playback_active=True;voice.muted_until=110
        self.assertFalse(voice.activate(keyword='MOTCHI'))
        self.assertEqual(self.cancelled,[])
    def test_stop_answer_keeps_mic_owner_and_does_not_resume_followup(self):
        voice=self.voice();voice.activate();voice.busy=True
        self.assertTrue(hasattr(voice,'stop_answer'),'Stop is not connected to speech')
        voice.stop_answer()
        self.assertEqual(voice.owner,'desktop');self.assertFalse(voice.busy);self.assertFalse(voice.conversation_open)
        self.assertTrue(voice.events[-1]['stopPlayback'])
    def test_close_name_variants_are_accepted(self):
        for text in ('Mochie, explain that','Moki, stop','摩奇，等一下','莫琦，继续'):
            self.assertIsNotNone(addressed(text),text)
        self.assertIsNone(addressed('Keep working on the project'))
    def test_system_wav_uses_same_echo_reference_instead_of_a_second_player(self):
        import wave
        voice=self.voice();voice.owner='motchi-local-desktop';voice.activate();voice.echo_ready=True
        out=io.BytesIO()
        with wave.open(out,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(22050);w.writeframes(bytes(44100))
        voice.portal.voice_audio={(voice.owner,'reply'):(0,out.getvalue())}
        voice.process=SimpleNamespace(stdin=io.BytesIO(),poll=lambda:None,terminate=lambda:None,wait=lambda **_:None)
        voice.audio_ready(voice.owner,voice.epoch,{'turnId':voice.turn_id,'operationId':'reply','text':'Hello'})
        self.assertTrue(voice.playback_echo)
        commands=[json.loads(x) for x in voice.process.stdin.getvalue().splitlines()]
        self.assertTrue(any(c.get('chunk',{}).get('sampleRate')==24000 for c in commands))
        self.assertTrue(voice.events[-1]['helperPlayback'])
    def test_text_generation_can_return_to_name_only_listening_in_exact_chat(self):
        voice=self.voice();voice.activate();voice.typing=True
        voice.process=SimpleNamespace(stdin=io.BytesIO(),poll=lambda:None,terminate=lambda:None,wait=lambda **_:None)
        voice.control('desktop',{'enabled':True,'typing':False,'wakeOnly':True,'wakeChatThread':'general'})
        self.assertFalse(voice.followup_allowed());self.assertFalse(voice.conversation_open)
        self.assertTrue(voice.activate(keyword='MOTCHI'));self.assertIn('general',self.cancelled)
