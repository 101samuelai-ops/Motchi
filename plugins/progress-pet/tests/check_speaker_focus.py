"""Speaker lifecycle, whole-question gating and voice cancellation contracts."""
import base64
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import struct
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from speaker_focus import SpeakerFocus, SpeakerNotMatched, SpeakerPending
from natural_speech import NaturalSpeech
from companion_settings import Settings
from mac_voice import MacVoice
from local_voice_worker import spoken_numbers

count=0
def check(value, message):
    global count
    assert value, message
    count+=1
def rejected(fn):
    try: fn(); return False
    except ValueError: return True
A=[1.]+[0.]*191
B=[0.,1.]+[0.]*190
class Model:
    configured=True
    def __init__(self):self.vector=A;self.seed=A;self.fail=False;self.calls=0;self.seconds=2
    def call(self, body, permitted):
        permitted();self.calls+=1
        if self.fail:raise ValueError('offline')
        return {'vectors':[self.vector], 'seed':self.seed, 'voicedSeconds':self.seconds, 'seedSeconds':1.4}
    def close(self):pass

model=Model();focus=SpeakerFocus(None, model)
focus.begin(b'wake'*100)
focus.check(b'caller first question')
check(focus.reference==A and focus.snapshot()['state']=='matched','Wake voice establishes only this session reference')
model.vector=B
check(rejected(lambda:focus.check(b'someone else')),'A different speaker is rejected')
check(focus.reference==A,'Rejected speaker cannot contaminate the caller reference')
model.vector=A;focus.check(b'caller followup')
check(focus.snapshot()['state']=='matched','Caller follow-up is accepted without another wake')
model.call=lambda body, permitted: {'vectors':[A,B], 'voicedSeconds':4}
check(rejected(lambda:focus.check(b'caller then background speaker')),'A matching beginning does not admit another voice at the end')
focus.reset()
check(focus.reference is None and focus.seed==b'' and focus.checked is None,'Goodbye/Pause discard reference, seed and cached decisions')
model=Model();model.seed=None;model.seconds=.6;focus=SpeakerFocus(None,model);focus.begin(b'short')
check(rejected(lambda:focus.check(b'question')) and focus.reference is None,'A fragment with insufficient speech is not enrolled')
model.seconds=2;focus.check(b'first complete addressed sentence')
check(focus.reference==A,'A short wake can learn the caller from the first clear addressed sentence')
focus.begin(manual=True);focus.check(b'manually addressed question')
check(focus.reference==A,'Explicit Talk can establish a reference from clear addressed speech')
model.fail=True
check(rejected(lambda:focus.check(b'worker failed')),'Configured model failure cannot accept every speaker')
model.configured=False
check(focus.snapshot()['state']=='unavailable','Missing model is disclosed instead of claiming isolation')
check(focus.snapshot(False)['state']=='off','User can see when matching is off')

# A short wake in another phonetic register cannot reject a clear first question.
model=Model();model.seed=B
model.call=lambda body, permitted:{'vectors':[A], 'seed':B,'seedSeconds':.6,'voicedSeconds':2}
focus=SpeakerFocus(None,model);focus.begin(b'short wake')
focus.check(b'clear first question')
check(focus.reference==A and focus.reference_source=='question','A sub-second wake cannot become a blocking caller reference')
model.call=lambda body, permitted:{'vectors':[B],'seedSeconds':0,'voicedSeconds':2}
check(rejected(lambda:focus.check(b'other person')),'Short-wake enrollment still filters later speakers')

# A clearly matched sentence is more representative than a short wake phrase.
model=Model();model.vector=[.6,.8]+[0.]*190
focus=SpeakerFocus(None,model);focus.begin(b'wake')
focus.check(b'first addressed question')
check(focus.reference==model.vector and focus.snapshot()['referenceSource']=='question',
      'A verified first sentence replaces the short wake reference')
reference=focus.reference[:]
model.vector=[.2,.98]+[0.]*190
focus.check(b'same caller with different phonemes')
check(focus.reference==reference,'A follow-up matches the stronger reference without ongoing drift')
model.vector=[0.,0.,1.]+[0.]*189
check(rejected(lambda:focus.check(b'different person')),'Strengthening still rejects a different person')
model.seconds=.8
try:focus.check(b'short uncertain fragment');pending=False
except SpeakerPending:pending=True
check(pending and focus.reference==reference,'Uncertain short fragments await more audio without replacing caller')
check('Keep speaking' in focus.snapshot()['message'],'Short-fragment feedback asks for more speech instead of restarting')
model.seconds=2
check(rejected(lambda:focus.check(b'long wrong caller')),'A full mismatching phrase is still rejected')
check(not any(k in focus.snapshot() for k in ('reference','seed','vectors')), 'Diagnostics expose no audio or voice vector')

model=Model();focus=SpeakerFocus(None,model);focus.begin(manual=True)
entered,release=threading.Event(),threading.Event()
def blocked(body,permitted):
    entered.set();release.wait(2);permitted()
    return {'vectors':[A],'seed':A,'voicedSeconds':2, 'seedSeconds':1.4}
model.call=blocked
with ThreadPoolExecutor(max_workers=1) as pool:
    future=pool.submit(focus.check,b'old question')
    check(entered.wait(1),'Speaker comparison runs independently of capture')
    focus.reset();release.set()
    check(rejected(lambda:future.result(2)) and focus.reference is None,'Late model result cannot restore a cleared voice reference')

class Portal:
    def __init__(self):self.voice=self;self.calls=[];self.asr=[]
    def cancel(self,*args):self.calls.append(args)
    def device_permitted(self,_):return True
    def voice_transcribe(self,*args):self.asr.append(args);return 'must not be published'
    def run_mac_voice(self,*args,**kwargs):return {'wake':True,'heard':'background','text':'must not answer'}
portal=Portal();voice=MacVoice(portal,clock=lambda:100.)
voice.owner='desktop';voice.activate();voice.speaker_focus=SpeakerFocus(None,Model())
voice.speaker_focus.begin(b'caller');voice.speaker_focus.reference=A;voice.speaker_focus.model.vector=B
voice.recognize('desktop',voice.epoch,b'background',False,True)
check(not portal.asr and not any(e.get('heard')=='background' for e in voice.events),'Wrong speaker cannot reach final ASR, history or answer publication')
voice.speaker_focus.begin(manual=True)
voice.speaker_focus.model.seed=None;voice.speaker_focus.model.seconds=.6
for _ in range(90):voice.segmenter.push(struct.pack('<h',300)*320)
before=bytes(voice.segmenter.speech)
voice.recognize('desktop',voice.epoch,before,True,True,version=voice.segmenter.version)
check(bytes(voice.segmenter.speech)==before and not portal.asr,'Learning a short wake retains the unfinished question instead of dropping its first words')
voice.speaker_focus.model.seed=A;voice.speaker_focus.model.seconds=2
voice.speaker_focus.model.vector=A;voice.speaker_focus.reference=A
voice.activate(followup=True)
check(voice.speaker_focus.reference==A,'Ordinary follow-up keeps caller reference')
voice.busy=True;voice.active_until=0;old=voice.epoch
voice.activate((b'new caller',),keyword='莫奇')
check(voice.epoch!=old and voice.speaker_focus.reference is None and voice.events[-1]['followup'],'Wake during thinking transfers speaker without replaying the entrance')
voice.dismiss_conversation()
check(voice.speaker_focus.reference is None and not voice.speaker_focus.seed,'Goodbye clears caller memory')
voice.activate();voice.wake_after=0;voice.speaker_focus.reference=A;voice.speaker_focus.rejections=2
check(voice.activate((b'wake',),keyword='莫奇') and voice.speaker_focus.reference is None,
      'A deliberate new wake recovers repeated caller rejections during an active conversation')
check(voice.events[-1]['followup'],'Relearning the caller does not repeat the entrance')
voice.activate(question_target={'selection':'alpha','questionId':'q1'})
check(voice.events[-1]['questionTarget']=={'selection':'alpha','questionId':'q1'},
      'Agent reply capture carries an exact destination on its first voice event')
check(voice.snapshot()['questionTarget']=={'selection':'alpha','questionId':'q1'},
      'Listening state distinguishes agent replies from Motchi chat')
voice.activate()
check(voice.snapshot()['questionTarget'] is None,'The main Talk action clears agent reply routing')
voice.close()

# A slow rejection of an old partial must not erase words that arrived while
# the model was running, either in the preview or the endpoint worker.
for route in ('preview','endpoint'):
    portal=Portal();voice=MacVoice(portal,clock=lambda:100.)
    voice.owner='desktop';voice.activate()
    for _ in range(90):voice.segmenter.push(struct.pack('<h',300)*320)
    for _ in range(60):voice.segmenter.push(bytes(640))
    version=voice.segmenter.version
    previous=bytes(voice.segmenter.speech)
    def delayed_rejection(*args, **kwargs):
        voice.segmenter.push(struct.pack('<h',400)*320,voiced=True)
        raise SpeakerNotMatched('Old fragment was too short.')
    if route=='preview':
        with patch.object(voice,'speaker_permitted',side_effect=delayed_rejection):
            voice.recognize('desktop',voice.epoch,previous,True,True,version=version)
    else:
        class Endpoint:
            def predict(self,*args):return .9
            def close(self):pass
        voice.endpoint=Endpoint()
        with patch.object(voice,'transcribe_candidate',side_effect=delayed_rejection):
            voice.assess_endpoint('desktop',voice.epoch,version,previous)
    check(bytes(voice.segmenter.speech).startswith(previous) and len(voice.segmenter.speech)>len(previous),
          'Late '+route+' rejection preserves resumed words')
    check(not portal.asr,'Late '+route+' rejection cannot publish unchecked speech')
    voice.close()

with tempfile.TemporaryDirectory() as directory:
    settings=Settings(directory)
    check(settings.read()['voiceTone']=='warm' and settings.read()['speakerFocus'],'Warm voice and caller focus default on')
    for tone in ('warm','calm','bright'):
        settings.update({'voiceTone':tone})
        check(Settings(directory).read()['voiceTone']==tone,'Voice choice persists: '+tone)
    check(rejected(lambda:settings.update({'voiceTone':'clone'})),'Unsupported voice is rejected')
    settings.update({'voiceEngine':'neural'})
    fallback=[];speech=NaturalSpeech(directory,settings,lambda text:fallback.append(text) or b'RIFFsystem')
    class TTS:
        configured=True
        def call(self,body,permitted):
            permitted();self.body=body
            return {'wav':base64.b64encode(b'RIFFneural').decode()}
        def close(self):pass
    speech.model=TTS()
    check(speech.speak('你好，项目进度很清楚。')==b'RIFFneural' and not fallback,'Chinese uses configured neural speech')
    check(speech.model.body['tone']=='bright','Persisted tone reaches actual synthesis')
    speech.model.call=lambda *_: (_ for _ in ()).throw(ValueError('failed'))
    check(speech.speak('Hello')==b'RIFFsystem' and speech.snapshot()['issue'],'Model failure discloses system fallback')
    fallback.clear()
    check(rejected(lambda:speech.speak('obsolete',lambda:(_ for _ in ()).throw(ValueError('cancelled')))) and not fallback,'Cancelled speech never becomes a system fallback')
for text,language,expected in [
    ('0 of 3 tasks, 33.3%', 'en', 'zero of three tasks, thirty three point three percent'),
    ('11 of 13 tasks', 'en', 'eleven of thirteen tasks'),
    ('1,234 tasks', 'en', 'one thousand two hundred thirty four tasks'),
    ('完成11项，共13项，84.6%', 'zh', '完成十一项，共十三项，百分之八十四点六'),
    ('1001', 'zh', '一千零一'), ('1010', 'zh', '一千零一十'),
    ('10001', 'zh', '一万零一'), ('10', 'zh', '十'), ('010', 'zh', '零一零')]:
    check(spoken_numbers(text,language)==expected, 'Synthesis preserves counts: '+text)
print(count,'speaker-focus, voice-tone and cancellation checks passed')
