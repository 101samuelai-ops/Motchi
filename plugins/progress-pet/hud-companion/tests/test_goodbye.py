"""Short local closing commands cannot authorize work or bypass caller filtering."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'skills/completion-pet/scripts'))
from mac_voice import MacVoice, ENDPOINT_PATIENT_FRAMES
from speaker_focus import SpeakerNotMatched


class Portal:
    def __init__(self, text): self.text=text;self.voice=self;self.transcriptions=0
    def device_permitted(self, device): return True
    def cancel(self, *args): pass
    def run_mac_voice(self, *args, **kwargs): raise AssertionError('Rejected speech must not reach discussion')
    def voice_transcribe(self, audio, request):
        request['_permitted']();self.transcriptions+=1
        return self.text


class GoodbyeTests(unittest.TestCase):
    def make_voice(self, text):
        portal=Portal(text);voice=MacVoice(portal,clock=lambda:100.)
        self.addCleanup(voice.close)
        voice.owner='desktop';voice.lease=1000;voice.activate()
        voice.segmenter.quiet=ENDPOINT_PATIENT_FRAMES
        return portal,voice

    def test_local_goodbye_closes_after_voice_rejection(self):
        for text in ("that's all",'就这样吧'):
            portal,voice=self.make_voice(text)
            epoch=voice.epoch
            with patch.object(voice,'transcribe_candidate',side_effect=SpeakerNotMatched('uncertain caller')):
                voice.recognize('desktop',epoch,bytes(32000),True,True,version=voice.segmenter.version)
            self.assertFalse(voice.conversation_open)
            self.assertTrue(voice.events[-1].get('dismissed'))
            self.assertEqual(portal.transcriptions,1)

    def test_other_speech_is_not_published(self):
        portal,voice=self.make_voice('Send this task now')
        before=list(voice.events)
        self.assertFalse(voice.recover_local_goodbye('desktop',voice.epoch,voice.segmenter.version,bytes(32000)))
        self.assertEqual(list(voice.events),before)
        self.assertTrue(voice.conversation_open)

    def test_busy_question_target_and_stale_audio_cannot_close(self):
        for mode in ('busy','target','stale','early','cloud'):
            portal,voice=self.make_voice("that's all")
            version=voice.segmenter.version
            if mode=='busy':voice.busy=True
            if mode=='target':voice.reply_target={'questionId':'q1'}
            if mode=='stale':version-=1
            if mode=='early':voice.segmenter.quiet=10
            if mode=='cloud':portal.root=Path('/fixture')
            with patch('mac_voice.doubao_speech.selected',return_value='doubao'):
                self.assertFalse(voice.recover_local_goodbye('desktop',voice.epoch,version,bytes(32000)),mode)
            self.assertEqual(portal.transcriptions,0,mode)

    def test_early_rejection_keeps_phrase_for_endpoint(self):
        portal,voice=self.make_voice('就这样吧');voice.segmenter.quiet=30
        with patch.object(voice,'transcribe_candidate',side_effect=SpeakerNotMatched('uncertain caller')),patch.object(voice,'reject_speaker') as reject:
            voice.recognize('desktop',voice.epoch,bytes(32000),True,True,version=voice.segmenter.version)
            reject.assert_not_called()
        self.assertEqual(portal.transcriptions,0)


if __name__=='__main__':unittest.main()
