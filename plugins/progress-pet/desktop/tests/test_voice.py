from concurrent.futures import Future
import importlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'service'))
from voice import Voice
from pointer import DoubleClick


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.events=[];self.time=100
        self.voice=Voice(self.tmp.name,self.events.append,clock=lambda:self.time)
        self.voice.stop.set();self.voice.worker.join()
        self.voice.enabled=True;self.voice.recognizer=object()
        self.voice.rules=importlib.import_module('voice_companion')
        self.voice.activate()

    def tearDown(self):
        self.voice.recognizer=None;self.voice.close();self.tmp.cleanup()

    def caption(self,text):
        v=self.voice;v.pcm.extend(b'\0'*32000);v.last_speech_bytes=v.last_caption_bytes=32000
        v.caption=text;v.last_speech=self.time

    def test_complete_pause_and_immediate_followup(self):
        v=self.voice;self.caption('What still needs attention?');self.time+=1.25;v.advance()
        self.assertEqual('question',self.events[-1]['kind']);self.assertTrue(v.open)
        v.call('voice_playback',{'playing':True});v.call('voice_playback',{'playing':False})
        self.assertTrue(v.open);self.assertFalse(v.playback)
        self.caption('我们应该先做什么？');self.time+=1.25;v.advance()
        self.assertEqual('question',self.events[-1]['kind'])

    def test_unfinished_pause_and_manual_finish(self):
        v=self.voice;self.caption('Tell me about Motchi, especially');self.time+=2;v.advance()
        self.assertFalse(any(e['kind']=='question' for e in self.events))
        v.call('voice_finish',{});v.advance()
        self.assertEqual('question',self.events[-1]['kind'])

    def test_name_does_not_reset_and_goodbye_dismisses(self):
        v=self.voice;generation=v.generation;turn=v.turn
        v.activate();self.assertEqual((generation,turn),(v.generation,v.turn))
        self.caption('就这样吧');self.time+=1.25;v.advance()
        self.assertFalse(v.open);self.assertTrue(v.enabled);self.assertEqual('dismissed',self.events[-1]['kind'])
        self.assertGreater(v.suppress_until,self.time)

    def test_late_asr_after_end_cannot_submit(self):
        v=self.voice;future=Future();v.future=future;v.job_generation=v.generation;v.job_turn=v.turn;v.job_bytes=32000
        v.call('voice_end',{});future.set_result('What is finished?');v.advance()
        self.assertFalse(v.open);self.assertEqual('',v.caption)

    def test_pause_clears_audio_and_stays_disabled(self):
        v=self.voice;self.caption('What is finished?');v.call('voice_pause',{})
        self.assertFalse(v.enabled);self.assertFalse(v.pcm);self.assertFalse(v.open)
        with self.assertRaises(ValueError):v.call('voice_activate',{})

    def test_changed_preferences_apply_without_reload(self):
        v=self.voice;v.call('voice_preferences',{'language':'zh','pause_style':'patient','keep_conversation_open':False})
        self.assertEqual('zh',v.language);self.caption('目前进度怎么样');self.time+=1.3;v.advance()
        self.assertFalse(any(e['kind']=='question' for e in self.events))
        self.time+=1;v.advance();self.assertEqual('question',self.events[-1]['kind'])
        v.call('voice_playback',{'playing':False});self.assertFalse(v.open)

    def test_double_right_click_bounds(self):
        events=[];d=DoubleClick(events.append,lambda:self.time)
        d.click(1,1);self.time+=.2;d.click(100,100);self.assertEqual([],events)
        self.time+=.2;d.click(102,100);self.assertEqual(1,len(events))
        self.time+=1;d.click(102,100);self.assertEqual(1,len(events))


if __name__=='__main__':unittest.main()
