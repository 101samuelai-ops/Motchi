import struct
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from speaker_focus import SpeakerFocus, SpeakerNotMatched
from mac_voice import MacVoice

class Responsiveness(unittest.TestCase):
    def test_partial_cannot_enroll_or_poison_complete_question(self):
        first=[1.]+[0.]*191; whole=[0.,1.]+[0.]*190
        payload={'vectors':[first],'voicedSeconds':1.5,'windowSeconds':[1.5]}
        focus=SpeakerFocus(None,SimpleNamespace(configured=True,call=lambda *args:payload))
        focus.begin()
        focus.check(b'early phonemes',tolerance='relaxed',enroll=False)
        self.assertIsNone(focus.reference)
        payload.update(vectors=[whole],voicedSeconds=4,windowSeconds=[4])
        focus.check(b'complete question',tolerance='relaxed')
        self.assertEqual(focus.reference,whole)
        payload['vectors']=[first]
        with self.assertRaises(SpeakerNotMatched):focus.check(b'another voice',tolerance='relaxed',enroll=False)
        self.assertEqual(focus.reference,whole)

    def test_pause_elapsed_during_asr_can_finish_without_another_pass(self):
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True)
        voice=MacVoice(portal,clock=lambda:100.)
        voice.owner='desktop';voice.activate()
        try:
            for _ in range(100):voice.segmenter.push(struct.pack('<h',400)*320,voiced=True)
            for _ in range(28):voice.segmenter.push(bytes(640),voiced=False)
            voice.endpoint=SimpleNamespace(predict=lambda *args:.48,close=lambda:None)
            def transcribe(*args):
                for _ in range(80):voice.segmenter.push(bytes(640),voiced=False)
                return '这个项目还有什么没完成？'
            portal.voice_transcribe=lambda *args:None
            with patch.object(voice,'transcribe_candidate',side_effect=transcribe), patch.object(voice.worker,'submit'):
                voice.assess_endpoint('desktop',voice.epoch,voice.segmenter.version,voice.segmenter.endpoint_audio())
            self.assertTrue(voice.busy)
            self.assertEqual(voice.timings['decisionSilenceMs'],2160)
        finally:voice.close()

if __name__=='__main__':unittest.main()
