"""Ordinary spoken replies preserve routing, wording and caller controls."""
import sys
import math
import unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
import question_reply
from speaker_focus import SpeakerFocus, SpeakerNotMatched, SpeakerPending
from mac_voice import MacVoice


class Bridge:
    def __init__(self):
        self.item={'id':'a','cwd':'/fixture/a','questions':[{'id':'q','question':'Which theme should we use?',
            'options':['Forest','Ocean'],'canReply':True,'source':'mochi'}]}
        self.sent=[];self.asked=[]
    def resolve(self, identity):
        if identity!='a':raise ValueError('Wrong destination')
        return self.item
    def handle_action(self, request):self.sent.append(request);return {'text':'sent'}
    def ask_result(self, request):self.asked.append(request);return {'text':'Ocean uses blue tones. Which do you prefer?'}


class UnifiedQuestionTests(unittest.TestCase):
    def setUp(self):
        self.bridge=Bridge();self.target=question_reply.capture(self.bridge,{'selection':'a','questionId':'q'})
    def reply(self,text):return question_reply.reply(self.bridge,self.target,text,lambda:None,natural=True)
    def test_freeform_conditions_are_delivered_verbatim(self):
        for text in ('I prefer Ocean, but keep the text dark.','我想用海洋蓝，不过文字要深色。'):
            result=self.reply(text)
            self.assertEqual(self.bridge.sent[-1]['text'],text)
            self.assertEqual(result['questionReply']['answer'],text)
            self.assertEqual(self.bridge.sent[-1]['questionId'],'q')
    def test_explanation_keeps_request_open(self):
        result=self.reply('What is the difference between these options?')
        self.assertTrue(result['questionClarification']);self.assertFalse(self.bridge.sent)
        self.assertIn(self.target['question'],self.bridge.asked[-1]['text'])
        self.assertTrue(self.bridge.asked[-1]['_questionExplanation'])
        result=self.reply('它们有什么区别？');self.assertTrue(result['questionClarification'])
    def test_changed_question_during_explanation_is_not_published(self):
        def explain(request):
            self.bridge.item['questions'][0]['options']=['New option']
            return {'text':'Old explanation'}
        self.bridge.ask_result=explain
        with self.assertRaises(ValueError):self.reply('Why Ocean?')
        self.assertFalse(self.bridge.sent)
    def test_unclear_yes_does_not_invent_a_choice(self):
        self.assertIn('questionReplyDraft',self.reply('yes'));self.assertFalse(self.bridge.sent)
        self.assertEqual(self.reply('第二个')['questionReply']['answer'],'Ocean')
    def test_freeform_yes_without_options_is_an_answer(self):
        self.bridge.item['questions'][0]['options']=[]
        self.target=question_reply.capture(self.bridge,{'selection':'a','questionId':'q'})
        self.assertEqual(self.reply('yes')['questionReply']['answer'],'yes')
    def test_real_receipt_keeps_saved_distinct_from_sent(self):
        receipt='Answer saved. Please answer the remaining questions.'
        self.bridge.handle_action=lambda request:{'text':receipt}
        self.assertEqual(self.reply('Ocean')['text'],receipt)
    def test_observer_question_is_voice_draft_only(self):
        self.bridge.item['questions'][0]['canReply']=False
        with self.assertRaises(ValueError):question_reply.capture(self.bridge,{'selection':'a','questionId':'q'})
        self.target=question_reply.capture(self.bridge,{'selection':'a','questionId':'q'},allow_draft=True)
        result=self.reply('Ocean please');self.assertIn('questionReplyDraft',result)
        self.assertNotIn('questionReply',result);self.assertFalse(self.bridge.sent)
    def test_stale_or_cancelled_question_cannot_receive_words(self):
        self.bridge.item['questions'][0]['question']='Changed question'
        with self.assertRaises(ValueError):self.reply('Ocean')
        self.assertFalse(self.bridge.sent)
    def test_cancellation_after_explanation_is_checked(self):
        def cancel():raise ValueError('cancelled')
        with self.assertRaises(ValueError):question_reply.reply(self.bridge,self.target,'Ocean',cancel,natural=True)
        self.assertFalse(self.bridge.sent)


class Model:
    configured=True
    def __init__(self):self.vector=[1.]+[0.]*191;self.seconds=2;self.extra=[]
    def call(self,body,permitted):
        permitted();return {'vectors':[self.vector,*self.extra],'voicedSeconds':self.seconds,'seedSeconds':0}
    def close(self):pass


class CallerToleranceTests(unittest.TestCase):
    def test_relaxed_tolerates_variation_without_reference_drift(self):
        model=Model();focus=SpeakerFocus(None,model);focus.begin(manual=True);focus.check(b'first',tolerance='relaxed')
        reference=focus.reference[:];model.vector=[.38,math.sqrt(1-.38**2)]+[0.]*190
        with self.assertRaises(SpeakerNotMatched):focus.check(b'variation',tolerance='balanced')
        focus.check(b'variation',tolerance='relaxed');self.assertEqual(focus.state,'matched')
        self.assertEqual(focus.reference,reference)
        model.vector=[0.,0.,1.]+[0.]*189
        with self.assertRaises(SpeakerNotMatched):focus.check(b'different',tolerance='relaxed')
        self.assertNotIn('Different voice',focus.snapshot()['message'])
        model.vector=reference;model.extra=[[0.,1.]+[0.]*190]
        with self.assertRaises(SpeakerNotMatched):focus.check(b'mixed speakers',tolerance='relaxed')
    def test_short_uncertain_phrase_is_retained(self):
        model=Model();focus=SpeakerFocus(None,model);focus.begin();focus.check(b'first',tolerance='relaxed')
        model.seconds=.8;model.vector=[.2,math.sqrt(.96)]+[0.]*190
        with self.assertRaises(SpeakerPending):focus.check(b'fragment',tolerance='relaxed')
    def test_visible_question_is_captured_at_activation(self):
        portal=SimpleNamespace(voice=SimpleNamespace(cancel=lambda *_:None),device_permitted=lambda _:True)
        voice=MacVoice(portal);voice.owner='desktop'
        try:
            voice.question_context={'selection':'a','questionId':'q'};voice.activate()
            voice.question_context={'selection':'b','questionId':'other'}
            self.assertEqual(voice.reply_target,{'selection':'a','questionId':'q'})
        finally:voice.close()


if __name__=='__main__':unittest.main()
