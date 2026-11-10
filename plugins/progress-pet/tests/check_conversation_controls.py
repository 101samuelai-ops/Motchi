"""Persistent follow-ups, settings, unfinished ordering and durable work confirmation."""
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from companion_settings import Settings, DEFAULTS
from mac_voice import MacVoice
from voice_companion import VoiceCompanion
from work_receipts import once
from progress_scope import unfinished, card_fields
from dog_bridge import DogBridge
from types import SimpleNamespace
checks=0
def check(value,label):
 global checks
 assert value,label
 checks+=1
def rejects(fn):
 try:fn();return False
 except (ValueError,OSError):return True
class Child:
 def __init__(self,pcm=b''):self.stdout=io.BytesIO(pcm)
 def poll(self):return None
 def terminate(self):pass
 def wait(self,timeout=None):pass
class Detector:
 ready=True;issue=None
 def feed(self,data):return None
 def clear(self):pass
 def close(self):pass
class Portal:
 def __init__(self,root,clock):
  self.settings=Settings(root);self.requests=[];self.transcript=''
  self.voice=VoiceCompanion(lambda _:self.transcript,lambda:[],lambda *a:None,lambda _:True,discuss=self.discuss,clock=clock)
 def device_permitted(self,_):return True
 def discuss(self,request):self.requests.append(request);return {'text':'Here is the answer.','scope':'project','projectId':'alpha','selection':'a'}
 def voice_transcribe(self,*args):return self.transcript
 def run_mac_voice(self,device,request,audio,**extra):return self.voice.run(device,request,audio,**extra)
with tempfile.TemporaryDirectory() as directory:
 root=Path(directory);settings=Settings(root)
 check(settings.read()==DEFAULTS,'New installs use agreed natural, continuous conversation defaults')
 settings.update({'pauseStyle':'patient','speechLanguage':'zh'})
 check(Settings(root).read()['speechLanguage']=='zh','Settings survive restart')
 settings.update({'voiceSpeed':1.25})
 check(Settings(root).read()['voiceSpeed']==1.25,'Speaking speed survives restart')
 for speed in (0.75,1,1.15,1.5):
  settings.update({'voiceSpeed':speed})
  check(settings.read()['voiceSpeed']==speed,'Supported speaking speed is saved')
 for speed in (True,'1.25',0.5,2,float('nan'),float('inf')):
  check(rejects(lambda:settings.update({'voiceSpeed':speed})),'Invalid playback speed is rejected')
 for bad in ({'spokenReplies':'true'},{'pauseStyle':'instant'},{'approveEverything':True},[]):check(rejects(lambda:settings.update(bad)),'Unsupported settings rejected')
 previous=settings.read()
 with patch.object(Path,'replace',side_effect=OSError('disk unavailable')):
  check(rejects(lambda:settings.update({'spokenReplies':False})) and settings.read()==previous,'Failed persistence does not apply an unsaved value')
 check(settings.path.stat().st_mode&0o777==0o600,'Preference file is private')
 for first,second in [('What is finished?','What should we do next?'),('项目进度怎么样？','下一步做什么？')]:
  now=[100.];portal=Portal(root/'voice',lambda:now[0]);portal.settings.update(DEFAULTS);voice=MacVoice(portal,root/'helper',clock=lambda:now[0])
  voice.owner='preview';voice.lease=10000;voice.epoch='first';voice.context={'projectId':'alpha','selection':'a'};voice.wake_detector=Detector()
  voice.endpoint=SimpleNamespace(predict=lambda *_:.99,close=lambda:None)
  def feed(pcm):
   child=Child(pcm);voice.process=child
   # This fixture invokes endpoint assessment explicitly after feeding audio.
   # Suppress both queues so a real endpoint thread cannot race that assertion.
   with patch.object(voice.worker,'submit'), patch.object(voice.endpoint_worker,'submit'):
    voice.capture('preview',voice.epoch,child)
   voice.process=Child();voice.last_frame_at=now[0]
  def answer(text,quiet=60):
   portal.transcript=text;feed(struct.pack('<h',300)*320*90+b'\0\0'*320*quiet)
   with patch.object(voice.worker,'submit',side_effect=lambda fn,*a:fn(*a)):
    voice.assess_endpoint('preview',voice.epoch,voice.segmenter.version,voice.segmenter.endpoint_audio())
  voice.activate();answer(first)
  check(len(portal.requests)==1,'A completed pause answers automatically without Finish')
  now[0]+=75;old=voice.turn_id;feed(struct.pack('<h',300)*320*3)
  check(voice.turn_id!=old and voice.events[-1]['followup'],'Follow-up after 75 seconds continues without another wake name')
  answer(second)
  check([r['text'] for r in portal.requests]==[first,second] and all(r['selection']=='a' for r in portal.requests),'Consecutive questions retain exact project context')
  now[0]+=75;voice.activate(keyword='莫奇')
  check(voice.events[-1]['followup'],'Named follow-up stays in the same open conversation')
  old=voice.epoch;voice.recognize('preview',old,b'',False,activated=True,transcript='就这样吧')
  check(not voice.conversation_open and not voice.followup_allowed() and voice.events[-1]['dismissed'],'Goodbye closes follow-up listening locally')
  check(rejects(lambda:voice.audio_ready('preview',old,{'operationId':'stale'})),'Late speech cannot reopen the closed conversation')
  now[0]+=3;voice.activate(keyword='MOTCHI');check(not voice.events[-1]['followup'],'A fresh named wake starts a new conversation')
  voice.control('preview',dict(enabled=True,conversationVersion=2,projectId='beta',selection='b',language='auto'))
  check(voice.conversation_open and voice.context['selection']=='b','Explicit project changes retain open listening and move the scope')
  portal.settings.update({'speechLanguage':'zh'})
  voice.control('preview',dict(enabled=True,conversationVersion=2,projectId='beta',selection='b',language='auto'))
  check(voice.language=='zh','Old client heartbeats cannot override the saved speech language')
  portal.settings.update({'keepConversationOpen':False});voice.followup_until=now[0]+20;now[0]+=21
  check(not voice.followup_allowed(),'Disabling continuous conversation restores bounded follow-ups')
  portal.settings.update({'keepConversationOpen':True,'pauseStyle':'patient'});voice.activate();before=len(portal.requests)
  answer(first)
  check(len(portal.requests)==before and not voice.busy,'Patient mode retains a complete sentence through a shorter thinking pause')
  feed(b'\0\0'*320*50)
  with patch.object(voice.worker,'submit',side_effect=lambda fn,*a:fn(*a)):
   voice.assess_endpoint('preview',voice.epoch,voice.segmenter.version,voice.segmenter.endpoint_audio())
  check(len(portal.requests)==before+1,'Patient mode still answers automatically after its longer pause')
  voice.activate();voice.endpoint=SimpleNamespace(predict=lambda *_:.01,close=lambda:None)
  before=len(portal.requests);answer('就这样吧')
  check(not voice.conversation_open and voice.events[-1]['dismissed'] and len(portal.requests)==before,'Recognized Chinese goodbye dismisses after a stable pause even with low acoustic confidence')
  voice.activate();feed(struct.pack('<h',300)*320*30)
  voice.checked_transcript=(voice.epoch,voice.segmenter.version,"that's all")
  feed(b'\0\0'*320*60)
  check(not voice.conversation_open and voice.events[-1]['dismissed'],'A displayed goodbye dismisses on continued silence without another recognition or endpoint call')
  voice.activate();feed(struct.pack('<h',300)*320*30)
  voice.checked_transcript=(voice.epoch,voice.segmenter.version,"that's all")
  feed(b'\0\0'*320*20+struct.pack('<h',300)*320*20+b'\0\0'*320*80)
  check(voice.conversation_open,'Resumed words invalidate the shorter goodbye transcript before dismissal')
  voice.stop();check(not voice.conversation_open and not voice.owner,'Pause closes the conversation and stops capture');voice.close()
 tasks=[{'id':'done','title':'Done','done':True},{'id':'low','title':'Later','priority':'low','done':False},{'id':'critical','title':'Fix blocker','priority':'critical','done':False},{'id':'blocked','title':'Release','priority':'critical','dependsOn':['critical'],'done':False}]
 check([t['id'] for t in unfinished(tasks)]==['critical','low','blocked'],'Priority and unresolved dependencies determine remaining order')
 check([t['id'] for t in unfinished(tasks,'recorded')]==['low','critical','blocked'],'Recorded order remains available')
 check(len(card_fields({'tasks':[{'title':'No persisted ID','done':False}]})['steps'])==1,'Current-plan steps need no editable checklist ID')
 sent=[]
 def send():sent.append(1);return {'routedSelection':'new-chat','text':'Started'}
 with ThreadPoolExecutor(max_workers=2) as pool:
  results=list(pool.map(lambda _:once(root,'operation-123','a','Add export',send),range(2)))
 check(len(sent)==1 and results[0]==results[1],'Concurrent duplicate confirmations create one chat')
 check(rejects(lambda:once(root,'operation-123','b','Other project',send)),'A receipt cannot be reused for another target')
 def uncertain():sent.append(1);raise OSError('connection closed')
 check(rejects(lambda:once(root,'uncertain-123','a','Maybe sent',uncertain)),'Lost reply leaves an uncertain receipt')
 check(rejects(lambda:once(root,'uncertain-123','a','Maybe sent',send)) and len(sent)==2,'Uncertain receipt never resends after reopening')
 bridge=object.__new__(DogBridge);bridge.root=root;bridge.resolve=lambda _:{'cwd':str(root)}
 bridge.control=SimpleNamespace(text_input=lambda t:None,start_task=lambda *a:{'text':'Started','selection':'new'})
 check(rejects(lambda:bridge.handle_action({'action':'startTask','selection':'a','text':'Work','operationId':'new-work-123'})),'Backend requires explicit new-chat confirmation')
 request={'action':'startTask','selection':'a','text':'Work','operationId':'new-work-123','confirmed':True}
 check(bridge.handle_action(request)==bridge.handle_action(request),'Bridge returns the original exact creation receipt')
print(f'{checks} settings, continuous conversation, priority and work-confirmation checks passed')
