"""Repeated wake names, explicit goodbyes and recorded progress; no live audio."""
from pathlib import Path
import json
import sys
import tempfile
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from voice_companion import VoiceCompanion, addressed, ends_conversation, turn_text
from mac_voice import MacVoice
from project_discussion import progress_cards
from dog_bridge import DogBridge, checklist

checks = 0
def check(value, message):
    global checks
    assert value, message
    checks += 1

for text in ("that's all", "That's all for now, thank you.", "Goodbye Motchi", "we're done",
             '莫奇，就这样吧。', '先这样吧', '那就这样吧', '好了，就这样吧', '好的，那就这样吧', '再见', '好的，没事了，谢谢'):
    check(ends_conversation(text), 'Direct goodbye: '+text)
    check(turn_text(text)['state']=='request', 'A goodbye can finish automatically: '+text)
for text in ("That's all we need to build", "Don't end the conversation", "What does 'that's all' mean?",
             'The task is done', 'Thanks, what is next?', '不要结束对话', '完成后再见面', '项目完成了', '谢谢'):
    check(not ends_conversation(text), 'Do not dismiss a question, quote, negation or task update: '+text)
for text in ('moki', 'moji', '默契', '麻薯', 'Mochington', 'Please check the project'):
    check(addressed(text) is None, 'Unaddressed or similar words cannot wake: '+text)
for text in ('Motchi', 'Mochi', '莫奇', '你好莫奇', '莫琪'):
    check(addressed(text) is not None, 'The configured name still activates: '+text)

now=[100.]
class Portal:
    def __init__(self):
        self.requests=[]
        self.voice=VoiceCompanion(lambda _: '',lambda:[],lambda *a:None,lambda _:True,
            discuss=self.discuss,clock=lambda:now[0])
    def device_permitted(self, device):return True
    def discuss(self, request):self.requests.append(request);return {'text':'Answer'}
    def run_mac_voice(self, device, request, audio, **kwargs):
        return self.voice.run(device, request, audio, **kwargs)
portal=Portal();voice=MacVoice(portal,clock=lambda:now[0]);voice.owner='desktop';voice.lease=1000
voice.process=Mock();voice.process.poll.return_value=None
voice.wake_detector=Mock();voice.wake_detector.clear.return_value=None
try:
    voice.activate(keyword='MOTCHI');original=(voice.epoch,voice.turn_id)
    check(len(voice.events)==1,'First wake opens one conversation')
    check(not voice.activate(keyword='MOTCHI') and (voice.epoch,voice.turn_id)==original,
          'Repeating the name preserves the active question and generation')
    voice.busy=True;voice.active_until=0
    check(voice.activate(keyword='莫奇') and (voice.epoch,voice.turn_id)!=original and voice.events[-1]['followup'],
          'A deliberate name while thinking interrupts without another entrance')
    voice.active_until=0
    voice.busy=False;voice.followup_until=now[0]+20
    voice.activate(keyword='MOTCHI')
    check(voice.events[-1]['followup'],'A named follow-up continues without another entrance')
    old_epoch=voice.epoch;voice.recognize('desktop',old_epoch,b'',False,activated=True,transcript="that's all")
    check(not portal.requests,'A goodbye is handled locally without an AI request')
    check(voice.events[-1].get('dismissed') and voice.epoch!=old_epoch and not voice.followup_until and not voice.active_until,
          'Goodbye ends the turn, invalidates old results and closes follow-up permission')
    check(voice.owner=='desktop' and voice.process.poll() is None,'Goodbye leaves the wake microphone running')
    try:voice.audio_ready('desktop',old_epoch,{'operationId':'late'});rejected=False
    except ValueError:rejected=True
    check(rejected,'Late speech synthesis cannot reopen a dismissed conversation')
    check(not voice.activate(keyword='MOTCHI'),'Queued keywords are drained immediately after goodbye')
    now[0]+=2
    check(voice.activate(keyword='莫奇') and not voice.events[-1]['followup'],'A fresh explicit call can open the next conversation')
finally:voice.close()

rows=[{'id':'a','name':'Alpha','checklist':{'total':4,'completed':2,'percent':99},'activity':[{'state':'active'}]},
      {'id':'a','name':'Duplicate chat','checklist':{'total':4,'completed':2}},
      {'id':'b','name':'Beta','checklist':{'total':0,'completed':0}},
      {'id':'c','name':'Gamma','checklist':{'total':2,'completed':2,'source':'plan'}},
      {'id':'d','name':'Delta','checklist':{'total':2,'completed':1},'activity':[{'state':'waitingOnApproval'}],
       'review':{'syncing':True}}]
cards=progress_cards(rows)
check(len(cards)==4 and cards[0]['percent']==50,'Counts are not duplicated across chats or taken from an unverified percentage')
check(cards[1]['percent'] is None and cards[1]['total'] is None,'Missing checklists stay unknown')
check(cards[2]['source']=='plan' and cards[2]['status']=='complete','A finished plan keeps its limited scope')
check(cards[3]['status']=='input' and cards[3]['reviewPending'],'Pending input and reconciliation are visible')
check(progress_cards([{'id':'bad','name':'Broken','progress':{'total':2,'completed':3}}])[0]['percent'] is None,
      'Invalid counts never generate a misleading bar')

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory);(root/'.progress-pet.json').write_text(json.dumps({'name':'Alpha','tasks':[
        {'id':'build','title':'Build','done':True},{'id':'verify','title':'Verify','done':False}]}))
    row={'id':'chat-a','cwd':str(root),'title':'Alpha','status':'idle','progress':checklist(root)}
    bridge=object.__new__(DogBridge);bridge.ask_locks={};bridge.history={}
    bridge.snapshot=lambda:{'items':[row]};bridge.resolve=lambda _:row
    bridge.route_topic=lambda *args:'chat-a';bridge.ask=lambda *args,**kwargs:'Recorded answer'
    bridge.checklists=Mock();bridge.checklists.review_now.return_value={}
    with patch('project_discussion.context_for',return_value={'availableSections':0,'selectedSections':0,'messages':[]}):
        native=bridge.ask_result({'selection':'chat-a','text':'progress'})
    check(native['progressCards'][0]['percent']==50 and native['routedSelection']=='chat-a',
          'Native typed replies attach the exact project counts')
    context={'availableSections':0,'selectedSections':0,'messages':[]}
    with patch('project_discussion.context_for',return_value=context):
        spoken=bridge.discuss_result({'selection':'chat-a','text':'项目进度怎么样？','_voice':True})
    check(spoken['progressCards'][0]['completed']==1 and spoken['progressCards'][0]['name']=='Alpha',
          'Spoken discussion returns recorded visual counts even when the AI summary is unavailable')
    ordinary=bridge.ask_result({'selection':'chat-a','text':'Explain a rainbow'})
    check('progressCards' not in ordinary,'Ordinary conversation does not add unrelated progress bars')
print(f'{checks} conversation lifecycle and visual progress checks passed')
