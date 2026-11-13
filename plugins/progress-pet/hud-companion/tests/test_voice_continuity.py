"""Voice intake recovery and announcement timing without a microphone/model."""
import io
from pathlib import Path
import struct
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from mac_voice import MacVoice

class ContinuityTests(unittest.TestCase):
    def voice(self):
        self.now=100.
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True)
        voice=MacVoice(portal,clock=lambda:self.now);voice.owner='desktop';voice.lease=1000
        self.addCleanup(voice.close)
        return voice
    def test_expired_full_buffer_never_replays_and_keeps_question_owner(self):
        voice=self.voice();target={'selection':'a','questionId':'original'}
        voice.activate(question_target=target);old=voice.epoch
        voice.segmenter.speech=bytearray(1920000);voice.segmenter.full=True;voice.segmenter.voiced=3000
        voice.capped_until=voice.active_until=130;voice.question_context={'selection':'other','questionId':'different'}
        self.now=131
        child=SimpleNamespace(stdout=io.BytesIO(struct.pack('<h',300)*320*3),poll=lambda:None)
        voice.process=child
        with patch.object(voice.worker,'submit') as submit:
            voice.capture('desktop',voice.epoch,child)
        self.assertNotEqual(old,voice.epoch);self.assertEqual(voice.reply_target,target)
        self.assertLess(len(voice.segmenter.speech or b''),2000);submit.assert_not_called()
        self.assertTrue(any(e.get('captureExpired') for e in voice.events))
    def test_delayed_announcement_yields_to_speech_and_cannot_cut_it_off(self):
        voice=self.voice();target={'selection':'a','questionId':'q'};voice.activate(question_target=target)
        result={'questionAnnouncement':True,'questionTarget':target,'turnId':voice.turn_id,'operationId':'notice','text':'Codex has a question.'}
        for _ in range(3):voice.segmenter.push(struct.pack('<h',300)*320,voiced=True)
        with self.assertRaises(ValueError):voice.audio_ready('desktop',voice.epoch,result)
        self.assertFalse(voice.playback_ticket);self.assertEqual(voice.segmenter.voiced,3)
    def test_announcement_ends_into_same_question_without_extra_mute(self):
        voice=self.voice();target={'selection':'a','questionId':'q'};voice.activate(question_target=target)
        result={'questionAnnouncement':True,'questionTarget':target,'turnId':voice.turn_id,'operationId':'notice','text':'Codex has a question.'}
        voice.audio_ready('desktop',voice.epoch,result)
        body={'playbackTurnId':voice.turn_id,'playbackOperationId':'notice'}
        voice.playback(dict(body,speaking=True));voice.playback(dict(body,speaking=False))
        self.assertEqual(voice.reply_target,target);self.assertLessEqual(voice.muted_until,self.now)
        self.assertEqual(voice.stage,'listening');self.assertTrue(voice.conversation_open)
    def test_announcement_names_the_agent_without_reading_the_whole_question(self):
        voice=self.voice();voice.activate(question_target={'selection':'a','questionId':'q'})
        done=threading.Event();events=[]
        def speak(*args):events.append(args[2]);done.set()
        voice.portal.synthesize_mac_reply=speak
        voice.announce_question('Codex');self.assertTrue(done.wait(1))
        self.assertEqual(events[0]['text'],'Codex has a question for you.')
        self.assertEqual(events[0]['questionTarget'],voice.reply_target)
    def test_new_turn_invalidates_old_announcement(self):
        voice=self.voice();voice.activate(question_target={'selection':'a','questionId':'q'})
        old=voice.epoch;event={'questionAnnouncement':True,'turnId':voice.turn_id,'questionTarget':voice.reply_target}
        voice.dismiss_conversation()
        with self.assertRaises(ValueError):voice.audio_ready('desktop',old,event)

    def prime_discussion(self, voice, awaiting=True):
        voice.context={'projectId':'alpha','selection':'alpha-chat'}
        voice.portal.run_mac_voice=lambda *a,**k:{'wake':True,'heard':'Which interface?',
            'scope':'project','projectId':'alpha','selection':'alpha-chat',
            'text':'Do you mean Agent HUD or Agent Hunt?' if awaiting else 'The interface is available.',
            'awaitingAnswer':awaiting}
        voice.activate()
        voice.recognize('desktop',voice.epoch,struct.pack('<h',300)*320*90,False,True,'Which interface?')
        self.assertEqual(voice.discussion_followup,'answer' if awaiting else 'followup')
        voice.activate(followup=True)

    def assess(self, voice, text, silence=60, score=.1):
        voice.portal.voice_transcribe=lambda *a:text
        voice.endpoint=SimpleNamespace(predict=lambda *a:score,close=lambda:None)
        for _ in range(90):voice.segmenter.push(struct.pack('<h',300)*320,voiced=True)
        for _ in range(silence):voice.segmenter.push(bytes(640),voiced=False)
        with patch.object(voice.worker,'submit') as submitted:
            voice.assess_endpoint('desktop',voice.epoch,voice.segmenter.version,voice.segmenter.endpoint_audio())
        return voice.busy, submitted

    def test_short_answers_finish_after_question_even_with_uncertain_acoustics(self):
        for text in ('HUD','Agent HUD','H, U, D.','yes','no','好的','第二个'):
            with self.subTest(text=text):
                voice=self.voice();self.prime_discussion(voice)
                busy,submitted=self.assess(voice,text)
                self.assertTrue(busy);self.assertEqual(submitted.call_count,1)
                self.assertEqual(submitted.call_args.args[6],text)

    def test_explicit_followups_work_after_statement_but_bare_names_do_not(self):
        for text,expected in [('Why?',True),('为什么？',True),('Go on.',True),('继续',True),('HUD',False),('yes',False)]:
            with self.subTest(text=text):
                voice=self.voice();self.prime_discussion(voice,awaiting=False)
                self.assertEqual(self.assess(voice,text)[0],expected)

    def test_short_answer_waits_for_complete_pause_and_preserves_unfinished_speech(self):
        for text,quiet in [('HUD',28),('because',150),('I want to',150),('嗯',150)]:
            with self.subTest(text=text,quiet=quiet):
                voice=self.voice();self.prime_discussion(voice)
                self.assertFalse(self.assess(voice,text,quiet)[0])

    def test_talk_keeps_question_context_and_dismiss_or_switch_clears_it(self):
        voice=self.voice();self.prime_discussion(voice)
        voice.activate();self.assertEqual(voice.discussion_followup,'answer')
        voice.dismiss_conversation();self.assertIsNone(voice.discussion_followup)
        voice.activate();self.assertFalse(self.assess(voice,'HUD')[0])
        voice.discussion_followup='answer'
        voice.invalidate();self.assertIsNone(voice.discussion_followup)

    def test_live_agent_target_does_not_inherit_general_question_expectation(self):
        voice=self.voice();self.prime_discussion(voice)
        target={'selection':'agent','questionId':'original'}
        voice.activate(followup=True,question_target=target)
        self.assertIsNone(voice.discussion_followup);self.assertEqual(voice.reply_target,target)

    def test_project_choice_short_answer_does_not_require_high_acoustic_score(self):
        voice=self.voice();voice.activate()
        voice.portal.voice.choice_pending=lambda *_:True
        self.assertTrue(self.assess(voice,'second')[0])

if __name__=='__main__':unittest.main()
