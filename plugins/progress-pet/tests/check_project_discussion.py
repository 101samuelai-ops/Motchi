"""History retrieval, routing, review-before-answer and read-only scope."""
import json
from pathlib import Path
import sys
import tempfile
import threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
import project_discussion as D
from checklist_sync import Checklists
from dog_bridge import DogBridge,checklist
from voice_companion import VoiceCompanion, spoken_wav
from unittest.mock import patch
checks=0
def check(value,label):
 global checks
 assert value,label
 checks+=1

with tempfile.TemporaryDirectory() as temp:
 root=Path(temp);alpha=root/'alpha';beta=root/'beta';alpha.mkdir();beta.mkdir()
 for p,name,title in ((alpha,'Alpha','Export account backups'),(beta,'Beta','Render calendar layout')):
  (p/'.progress-pet.json').write_text(json.dumps({'name':name,'tasks':[{'id':name,'title':title,'done':False}]}))
 rows=[{'id':'a-chat','cwd':str(alpha),'title':'Alpha build','status':'active','progress':checklist(alpha)},
       {'id':'a-review','cwd':str(alpha),'title':'Alpha review','status':'idle','progress':checklist(alpha)},
       {'id':'b-chat','cwd':str(beta),'title':'Beta build','status':'idle','progress':checklist(beta)}]
 projects=D.grouped(rows)
 for text in ('Please add dark mode.', 'Can you fix the layout?', 'Motchi, add tablet support.', '请帮我修复语音延迟', '莫奇，把按钮改成绿色'):
  check(D.work_request(text)==text,'Explicit instruction retains original editable words: '+text)
 for text in ('How do I add dark mode?', 'What if we fix this and add voice?', 'Do not add dark mode.', 'Explain this example: "add logging and fix export"', 'Could this idea work?', '如果添加语音会怎样？', '先不要修改布局'):
  check(D.work_request(text) is None,'Discussion does not create an automatic commitment: '+text)
 check(D.route('What can you help me with?',projects,projects[0]['id'])['scope']=='general','Capabilities questions escape the status-report route')
 check(D.route('Please add dark mode',projects)['scope']=='choice','A work request without an exact project requires a choice')
 check(D.route('Please add dark mode',projects,projects[0]['id'])['projects'][0]['id']==projects[0]['id'],'A work draft retains the selected project')
 check(D.route('Explain our architecture',projects,projects[0]['id'])['projects'][0]['id']==projects[0]['id'],'Explanations can retain current project context')
 shared_topics=[dict(p,topic='working microphone AI service unavailable message') for p in projects]
 check(D.route('Why can a working microphone still produce an AI-service-unavailable message? Explain briefly.',shared_topics,projects[0]['id'])['scope']=='general',
       'General explanations do not become project choices from shared checklist vocabulary')
 check(D.route('Explain why Alpha has a microphone issue',shared_topics)['projects'][0]['id']==projects[0]['id'],
       'A named project explanation retains its exact project')
 check(D.route('Why?',projects,projects[0]['id'])['projects'][0]['id']==projects[0]['id'],'A short why follow-up retains the current discussion')
 proposal=D.work_proposal('Please add dark mode',projects[0],'a-chat')
 check(proposal['selection']=='a-chat' and proposal['requiresSend'] and not proposal['canSend'],'Tracked chat drafts are inert and disclose their capability')
 check(D.work_proposal('Make this easier to read',projects[0],'a-chat','draftWork')['text']=='Make this easier to read',
       'Semantic model intent can prepare natural wording without an imperative keyword')
 check(D.work_proposal('What if we make this easier?',projects[0],'a-chat','draftWork') is None,
       'Even a wrong model draft intent cannot turn a hypothetical into a commitment')
 check(len(projects)==2 and projects[0]['overallProgress']['total']==1 and projects[0]['progress']['percent'] is None,'Duplicate project chats share one checklist count')
 many={'total':200,'completed':199,'tasks':[{'id':str(n),'title':'Old finished layout '+str(n),'done':True} for n in range(199)]+[
     {'id':'pending','title':'Repair voice endpoint handling','done':False,'manualOverride':True,'acceptance':'English and Chinese pauses work.'}]}
 compact=D.checklist_context(many,'What needs attention with voice endpoint handling?',budget=1000)
 check(compact['total']==200 and compact['completed']==199 and compact['omittedTasks']>0,
       'Bounded answer task details preserve exact full-checklist counts and disclose omissions')
 check(compact['tasks'][0]['id']=='pending' and compact['tasks'][0]['manualOverride'] and len(many['tasks'])==200,
       'Relevant unresolved work stays prominent without changing tasks or protected corrections')
 check(D.route('How is Alpha doing?',projects)['projects'][0]['name']=='Alpha','A named project selects directly')
 check(D.route('Can account backups export?',projects)['projects'][0]['name']=='Alpha','Distinctive checklist topics select the relevant project')
 check(D.route('How are all projects doing?',projects)['scope']=='overview','Macro questions request all projects')
 check(D.route('Compare Alpha and Beta',projects)['scope']=='overview','Explicit comparison includes the named projects')
 check(D.route('Hello, how are you?',projects,projects[0]['id'])['scope']=='general','Ordinary conversation is not trapped in an old project')
 check(D.route('Hello Motchi',projects+[dict(projects[0],name='Motchi')],projects[0]['id'])['scope']=='general','Greeting the companion does not select the Motchi software project')
 check(D.route('What remains?',projects,projects[0]['id'])['scope']=='project','A project follow-up preserves context')
 check(D.route('How is the misheard-name project progressing?',projects)['scope']=='overview','A progress question with an unrecognized name retains project context')
 check(D.route('How is it progressing?',projects,projects[0]['id'])['scope']=='project','A spoken progressing follow-up stays on the selected project')
 check(D.route('What progress remains in the calendar layout?',projects,projects[0]['id'])['projects'][0]['id']==projects[0]['id'],
       'Overlapping task topics cannot steal an explicitly selected project progress question')
 check(D.route('What progress remains in Beta?',projects,projects[0]['id'])['projects'][0]['id']==projects[1]['id'],
       'An explicitly named other project can still change the discussion')
 check(D.route('How is Alpha?',projects+[dict(projects[1],name='Alpha',aliases=['Alpha'])])['scope']=='choice','Duplicate names require a choice')
 review=Checklists(history_path=root/'private.sqlite3')
 review.history.ingest(alpha,'a-chat',[{'id':'start','role':'user','text':'Implement account backup export.','at':1},
                                     {'id':'done','role':'assistant','text':'Account export is implemented and tests passed.','at':2}])
 review.history.ingest(beta,'b-chat',[{'id':'secret','role':'assistant','text':'Other project private evidence.','at':3}])
 retrieved=D.context_for(review.history,projects[0],'account backups')
 check(retrieved['availableSections']==2 and len(retrieved['messages'])==2,'Discussion retrieves both requirements and AI work evidence')
 check('Other project' not in json.dumps(retrieved),'History SQL is isolated to the exact project folder')
 for n in range(12):review.history.ingest(alpha,'a-chat',[{'id':str(n),'role':'assistant','text':'A long update '+('x'*4000),'at':n+4}])
 bounded=D.context_for(review.history,projects[0],'account export',budget=4000)
 check(sum(len(m['text']) for m in bounded['messages'])<=4000 and not bounded['complete'],'Retrieval has a visible bounded coverage instead of claiming every message was read')
 def infer(cwd,history,tasks):
  entry=next((e for e in history if e['text']=='Account export is implemented and tests passed.' and not e.get('contextOnly')),None)
  return {'actions':[{'kind':'complete','taskId':'Alpha','evidenceId':entry['id'],'quote':entry['text'],'reason':'Implementation and tests explicitly confirmed.'}]} if entry else {'actions':[]}
 review.infer=infer
 # Completion is in the oldest batch; recent-only review cannot declare it read.
 review.reconcile(str(alpha),rows[:2],'initial')
 check(checklist(alpha)['tasks'][0]['done'],'Verified assistant evidence checks off the existing task')
 bridge=object.__new__(DogBridge);bridge.root=root/'bridge';bridge.root.mkdir();bridge.checklists=review;bridge.ask_locks={};bridge.history={};bridge.snapshot=lambda:{'items':rows};captured=[]
 def ask(target,question,**options):captured.append((target,question,options));return 'Evidence-based answer'
 bridge.ask=ask
 result=bridge.discuss_result({'text':'How is Alpha?'})
 ctx=captured[-1][2]['discussion_context']
 check(result['scope']=='project' and len(ctx['projects'])==1 and ctx['projects'][0]['history']['messages'],'Project answers receive history context before generation')
 check(ctx['projects'][0]['overallChecklist']['completed']==1 and ctx['projects'][0]['progress']['percent'] is None,'Answers use the reconciled checkmark state')
 result=bridge.discuss_result({'text':'Explain what needs attention across all projects'})
 check(result['scope']=='overview' and len(captured[-1][2]['discussion_context']['projects'])==2,'Macro answers analyze distinct projects rather than duplicate chats')
 result=bridge.discuss_result({'text':'Let us discuss a new idea'})
 check(result['scope']=='general' and not result.get('routedSelection'),'General chat does not claim delivery or pin an arbitrary project')
 for request in ({'text':'What remains?','projectId':projects[0]['id'],'selection':'b-chat'},
                 {'text':'What remains?','projectId':'unknown-project'}):
  try:bridge.discuss_result(request);rejected=False
  except ValueError:rejected=True
  check(rejected,'A stale or mismatched explicit identity cannot silently select another project')
 bridge.ask=lambda *a,**k:json.dumps({'scope':'project','projectId':projects[1]['id'],'text':'Calendar details'})
 result=bridge.discuss_result({'text':'Can we talk about a new idea?'})
 check(result['projectId']==projects[1]['id'] and result['selection']=='b-chat','History analysis may resolve an otherwise general question to a supplied project')
 bridge.ask=lambda *a,**k:json.dumps({'scope':'project','projectId':'invented','text':'Invented project claims'})
 result=bridge.discuss_result({'text':'Can we talk about a new idea?'})
 check(result['scope']=='choice' and 'Invented project claims' not in json.dumps(result),'An invalid model project ID produces clarification instead of wrong-project claims')
 bridge.ask=lambda *a,**k:json.dumps({'scope':'project','projectId':projects[1]['id'],'text':'Wrong project answer','details':'Wrong details'})
 result=bridge.discuss_result({'text':'How is Alpha?'})
 check(result.get('summaryUnavailable') and 'Wrong' not in json.dumps(result),'A provider cannot replace an explicitly selected project, including hidden details')
 bridge.ask=lambda *a,**k:json.dumps({'scope':'general','projectId':None,'text':'Hello! What shall we discuss?','details':'','nextStep':'','caveat':'','evidence':[]})
 result=bridge.discuss_result({'text':'Hello'})
 check(not result['sources'] and not result.get('summaryUnavailable'),'General conversation shows no unrelated project coverage')
 bridge.handle_action=lambda *_:(_ for _ in ()).throw(AssertionError('Discussion must never send work'))
 def conversational_answer(target,question,**options):
  captured.append((target,question,options));ctx=options['discussion_context']
  return json.dumps({'scope':ctx['scope'],'projectId':ctx['projects'][0]['id'] if ctx['scope']=='project' else None,
                    'text':'A cache stores reusable data so repeated requests can be faster.','details':'For example, reuse a recent result until it becomes stale.','nextStep':'','caveat':'','evidence':[]})
 bridge.ask=conversational_answer
 result=bridge.discuss_result({'text':'Explain what a cache is'})
 general_key=captured[-1][2]['discussion_context']['historyKey']
 check('reusable data' in result['text'] and not result['sources'] and not captured[-1][2]['discussion_context']['projects'],
       'Ordinary explanations answer the question without unrelated project history or counts')
 bridge.discuss_result({'text':'Can we discuss another idea?'})
 check(captured[-1][2]['discussion_context']['historyKey']==general_key,'General follow-ups keep the same conversation despite changing retrieval needs')
 result=bridge.discuss_result({'text':'Please add dark mode','projectId':projects[0]['id'],'selection':'a-review'})
 check('workProposal' not in result and 'Assign an agent' in result['text'],
       'A task without an assigned role stays unsent instead of falling back to a highlighted chat')
 bridge.discuss_result({'text':'How is Alpha?','projectId':projects[0]['id'],'selection':'a-review'})
 destination=captured[-1][2]['discussion_context']['workDestination']
 check(destination['chatId']=='a-review' and destination['action']=='Start connected chat' and not destination['connected'],
       'The answer model gets the tracked chat’s real action instead of promising direct delivery')
 rows[1]['managedCodex']=True
 bridge.discuss_result({'text':'How is Alpha?','projectId':projects[0]['id'],'selection':'a-review'})
 check(captured[-1][2]['discussion_context']['workDestination']['action']=='Send to Codex',
       'A controlled chat advertises its actual direct-send action')
 rows[1].pop('managedCodex')
 unavailable=D.presentation('unavailable',{'projects':[{'id':projects[0]['id'],'name':'Alpha','checklist':{'total':3,'completed':2}}]}, {projects[0]['id']},'Why use a cache?')
 check('2 of 3' not in unavailable['text'] and unavailable['summaryUnavailable'],'Failed explanations do not substitute an unrelated progress report')
 pid=projects[0]['id'];context={'projects':[{'id':pid,'name':'Alpha','checklist':{'completed':1,'total':2},'history':{'messages':[
     {'id':'older','chat':'a-chat','role':'assistant','text':'Export is implemented and tested.','at':1},
     {'id':'newer','chat':'a-chat','role':'user','text':'The export still fails on my device.','at':2}]}}]}
 answer={'scope':'project','projectId':pid,'text':'Export is built, but it still fails on your device. It needs a fix before you can rely on it.',
         'details':'The later device report contradicts the earlier test claim.','nextStep':'Reproduce and fix the device failure.',
         'caveat':'A working device export has not been confirmed.','evidence':[{'projectId':pid,'chat':'a-chat','messageId':'newer','quote':'The export still fails on my device.'}]}
 display=D.presentation(json.dumps(answer),context,{pid})
 check(display['text']==answer['text'] and display['evidence'][0]['role']=='user','A concise assessment retains an exact later user report separately from its summary')
 check('messageId' not in display['text'] and display['nextStep']==answer['nextStep'],'The main answer separates the suggested action from reference metadata')
 voiced=D.presentation(json.dumps(answer),dict(context,voiceTurn=True),{pid})
 speech=D.spoken_text(voiced)
 check(not voiced.get('summaryUnavailable') and all(voiced[k] in speech for k in ('text','nextStep','caveat')),
       'A concise spoken assessment includes the action and acceptance uncertainty')
 check(answer['details'] not in speech and 'messageId' not in speech and answer['evidence'][0]['quote'] not in speech,
       'Speech leaves supporting explanation and reference metadata on screen')
 chinese_answer=dict(answer,text='导出功能已实现，但在你的设备上仍失败。',nextStep='先复现设备故障，以便定位修复。',
                     caveat='尚未确认设备上可正常导出。')
 voiced=D.presentation(json.dumps(chinese_answer),dict(context,voiceTurn=True),{pid},'导出进度如何？')
 check(not voiced.get('summaryUnavailable') and chinese_answer['caveat'] in D.spoken_text(voiced),
       'Chinese speech retains the useful next step and an unverified outcome')
 long_answer=dict(answer,text=' '.join(['Status']*46)+'.',nextStep='',caveat='Readiness is not confirmed.')
 voiced=D.presentation(json.dumps(long_answer),dict(context,voiceTurn=True),{pid},'What is the project status?')
 check(voiced.get('summaryUnavailable') and 'live summary is unavailable' in D.spoken_text(voiced) and
       'do not confirm readiness' in D.spoken_text(voiced) and voiced['nextStep'],
       'An overlong spoken answer becomes an honest fallback instead of losing its caveat to clipping')
 check(not D.presentation(json.dumps(long_answer),context,{pid}).get('summaryUnavailable'),
       'The spoken length allowance does not restrict typed answers')
 long_chinese=dict(chinese_answer,text='测'*101,nextStep='',caveat='')
 check(D.presentation(json.dumps(long_chinese),dict(context,voiceTurn=True),{pid}).get('summaryUnavailable'),
       'A Chinese spoken answer also respects the shared length allowance')
 mixed=dict(answer,text='测'*50+' '+' '.join(['word']*23),nextStep='',caveat='')
 check(D.presentation(json.dumps(mixed),dict(context,voiceTurn=True),{pid}).get('summaryUnavailable'),
       'Mixed English and Chinese share one speech allowance')
 qualified={'text':'The test passed.','nextStep':'Confirm it on your device','caveat':'Your device result is unknown.',
            'freshnessNotice':'Some updates are still being reviewed.','details':'Private supporting explanation.'}
 check(D.spoken_text(qualified)=='The test passed. Confirm it on your device. Your device result is unknown. Some updates are still being reviewed.',
       'Speech joins full sentences and includes pending-review uncertainty without reading details')
 check(D.spoken_text({'text':'The device test remains unconfirmed.','caveat':'Unconfirmed'})=='The device test remains unconfirmed. Unconfirmed.',
       'Overlapping words never cause the speech formatter to suppress a qualification')
 check(D.spoken_text({'text':'Not confirmed.','caveat':'Not confirmed.'})=='Not confirmed.',
       'An exactly repeated qualification is spoken once')
 with patch('voice_companion.subprocess.run') as synthesize:
  check(spoken_wav('x'*650+' Critical uncertainty.') is None and not synthesize.called,
        'The local speaker never reads a truncated answer that could omit uncertainty')
 for field,value in (('projectId','wrong-project'),('chat','b-chat'),('messageId','invented'),('quote','The export works perfectly.')):
  invalid=json.loads(json.dumps(answer));invalid['evidence'][0][field]=value
  display=D.presentation(json.dumps(invalid),context,{pid})
  check(display.get('summaryUnavailable') and not display['evidence'] and 'works perfectly' not in display['text'],
        'A fabricated or wrong-project '+field+' rejects the generated assessment')
 invalid=dict(answer,text='a'*901)
 check(D.presentation(json.dumps(invalid),context,{pid}).get('summaryUnavailable'),'An oversized summary is rejected without cutting off a qualifying sentence')
 check(D.presentation('provider unavailable',context,{pid},'项目进度如何？')['caveat'].startswith('实时总结'),'Provider failure returns a labelled Chinese count fallback')
 check('evidence' in D.answer_schema()['required'] and 'details' in D.answer_schema()['required'],'The provider contract includes summary and separate supporting references')
 text=['Hey Motchi, how are all projects doing?'];answers=[]
 voice=VoiceCompanion(lambda _:text[0],lambda:projects,lambda *a:None,lambda _:True,discuss=lambda r:answers.append(r) or {'scope':'overview','text':'Overview'})
 request={'generation':'generation-1234'}
 result=voice.run('device',request,b'audio')
 check(result['scope']=='overview' and answers,'Voice and typing share the same macro discussion path')
 text[0]='Something in the room'
 check(voice.run('device',{**request,'session':result['session']},b'audio')=={'wake':False} and len(answers)==1,'After a reply, ambient speech cannot trigger another answer')
 before=json.dumps(bridge.history,sort_keys=True);valid=[True]
 def permitted():
  if not valid[0]:raise ValueError('Question replaced')
 def cancelled_answer(*args,**options):
  valid[0]=False;return 'Obsolete answer'
 bridge.ask=cancelled_answer
 try:bridge.discuss_result({'text':'How is Alpha?','_permitted':permitted});cancelled=False
 except ValueError:cancelled=True
 check(cancelled and json.dumps(bridge.history,sort_keys=True)==before,
       'A cancelled provider answer cannot enter project discussion history')
 review.close();review.history.close()
print(f'{checks} project routing, history evidence, checklist and wake-only checks passed')
