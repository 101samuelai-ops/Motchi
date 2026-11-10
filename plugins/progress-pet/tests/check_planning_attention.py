"""Behavioral P1–P4 fixtures; isolated projects and no external execution."""
import copy
from datetime import datetime
import json
from pathlib import Path
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
import project_planning as planning
import attention_inbox as attention
import project_discussion as discussion
from companion_settings import Settings, correction_command
from checklist_sync import Store, Checklists
from dog_bridge import DogBridge
from codex_control import ManagedCodex
import threading

checks=0
def check(value,label):
    global checks
    assert value,label
    checks+=1
def rejects(fn):
    try:fn()
    except (ValueError, OSError):return True
    return False
def task(identity,**extra):
    return dict(id=identity,title='Outcome '+identity,done=False,**extra)
def apply(state,operation,**extra):
    return planning.apply(state,dict(operation=operation,**extra),['chat-a','chat-a2'],now=extra.pop('_now',100))

with tempfile.TemporaryDirectory(prefix='motchi-p1p4-') as d:
    root=Path(d);a=root/'alpha';b=root/'beta';a.mkdir();b.mkdir()
    store=Store(a);store.change(lambda s:s.update(name='Alpha',tasks=[task('parent'),task('one'),task('two'),task('three',dependsOn=['two'])]))
    state=store.read()
    check(planning.summary(state)['percent']==0,'Zero is known when an agreed nonempty checklist exists')
    check(planning.summary({'tasks':[]})['percent'] is None,'An empty scope is unknown, not 0 or 100 percent')
    apply(state,'milestone',name='Release 1',taskIds=['parent','one','two'],chatIds=['chat-a','chat-a2'])
    mid=planning.metadata(state)['activeMilestone']
    check(planning.summary(state)['agreedTotal']==3,'Named milestone counts only reviewed task membership')
    check(rejects(lambda:apply(state,'milestone',name='Bad',taskIds=['one'],chatIds=['chat-b'])),'Unrelated project chat cannot join a milestone')
    state['tasks'].append(task('later'));planning.observe(state,101)
    check(planning.summary(state)['agreedTotal']==3,'Additional project work cannot silently expand an agreed release')
    apply(state,'weights',enabled=True,weights={'one':3,'two':1},parents={'one':'parent','two':'parent'})
    check(planning.summary(state)['total']==2,'Grouped parents do not double-count their selected subtasks')
    check(rejects(lambda:apply(state,'weights',enabled=True,weights={},parents={'one':'two','two':'one'})),'Parent cycles are rejected')
    check(rejects(lambda:apply(state,'weights',enabled=True,weights={'one':float('nan')},parents={})),'Nonfinite weights are rejected')
    state['tasks'][1]['done']=True
    summary=planning.summary(state)
    check(summary['percent']==50 and summary['weighted']['percent']==75,'Equal counts remain distinct from reviewed effort weights')
    apply(state,'criteria',requiredStage='accepted',criteria='Regression check and user acceptance')
    check(not state['tasks'][1]['done'] and planning.stage(state['tasks'][1])=='implemented','Legacy checkmarks cannot imply verification or acceptance')
    proof={'quote':'Full outcome regression test passed.','at':110,'role':'assistant','kind':'Test result','chat':'chat-a'}
    planning.completion(state,state['tasks'][1],'verified',proof)
    check(not state['tasks'][1]['done'],'Verification does not meet an accepted-only criterion')
    check(rejects(lambda:planning.completion(state,state['tasks'][1],'accepted',proof)),'Assistant claims cannot accept work on behalf of a user')
    planning.completion(state,state['tasks'][1],'accepted',{**proof,'role':'user','quote':'I accept the full outcome.','at':111})
    check(state['tasks'][1]['done'],'Explicit user evidence meets the agreed acceptance stage')
    state['tasks'][1].update(done=False,reopenedAt=120,completionEvidence={})
    check(not planning.completion(state,state['tasks'][1],'verified',proof),'Old test evidence cannot re-complete a regression')
    check(planning.stage(state['tasks'][1])=='pending','Reopened task loses current completion stages')
    planning.observe(state,121)
    apply(state,'visit',throughSequence=planning.metadata(state)['sequence'])
    state['tasks'][2]['lifecycle']='deferred';planning.observe(state,122)
    check(planning.summary(state)['total']==1,'Deferred milestone work leaves the active denominator')
    check('count changed' in planning.summary(state)['scopeHistory'][0]['reason'],'Denominator changes have a reviewable explanation')
    back=planning.return_summary(state)
    check([t['id'] for t in back['postponed']]==['two'] and not back['firstVisit'],'Return summary records postponed scope since the last explicit visit')
    check(planning.return_summary(Store(b).read())['firstVisit'],'Visit markers are isolated by project')
    check(rejects(lambda:apply(state,'visit',throughSequence=9999)),'Future visit markers cannot hide unseen changes')
    apply(state,'milestone',name='Release 2',taskIds=['three'],chatIds=['chat-a2'])
    check(len(planning.view(state)['milestones'])==2 and planning.summary(state)['total']==1,'A second release preserves the earlier milestone and source chats')
    apply(state,'selectMilestone',milestoneId=mid)
    check(planning.summary(state)['name']=='Release 1','Switching scope does not merge separate releases')
    apply(state,'milestone',milestoneId=mid,name='Release 1',taskIds=['one'],chatIds=['chat-a2'])
    check(planning.view(state)['milestones'][0]['chats']==['chat-a2'],'User can correct release chat membership without changing source IDs')
    check(planning.forecast(state)['enabled'] is False,'Forecasts default off')
    apply(state,'forecast',enabled=True)
    check(not planning.forecast(state,now=1000)['available'],'Insufficient history cannot produce a forecast date')
    # Six real completion events across at least seven days; do not use synthetic import dates as throughput.
    now=1_800_000_000
    forecast_state={'tasks':[task(str(i)) for i in range(8)]}
    planning.metadata(forecast_state)['forecastEnabled']=True
    planning.observe(forecast_state,now-20*86400)
    for i in range(6):
        at=now-(18-i*2)*86400
        forecast_state['tasks'][i].update(done=True,evidence={'at':at,'quote':'Outcome test passed.'})
        planning.observe(forecast_state,at)
    prediction=planning.forecast(forecast_state,now)
    check(prediction['available'] and prediction['earliest']<prediction['latest'] and prediction['assumptions'],'Evidence-gated forecast exposes a range and assumptions')
    planning.journal(forecast_state,'scope','Added release scope',now=now-86400)
    check(not planning.forecast(forecast_state,now)['available'],'Recent scope change invalidates a forecast')
    imported={'tasks':[dict(task(str(i)),done=True) for i in range(7)]+[task('left')]}
    planning.metadata(imported)['forecastEnabled']=True;planning.observe(imported,now)
    check(not planning.forecast(imported,now)['available'],'Imported old checkmarks cannot fabricate completion history')
    store.change(lambda s:s.update(copy.deepcopy(state)))
    check(rejects(lambda:store.change(lambda s:None,0)),'Planning edits use the canonical compare-and-swap revision')
    impact=planning.impact(state,'Add outcome two keyboard support')
    check(impact['milestone']=='Release 1' and impact['unknown'] and impact['relatedTasks'],'Proposed work names real scope/dependencies and withholds invented estimates')
    # Completion inference retains role and source requirements.
    sync=Checklists()
    def infer(kind,role,text,stamp):
        entry={'id':str(stamp),'chat':'chat-a','role':role,'text':text,'at':stamp}
        sync.apply_inference(a,[entry],{'actions':[{'kind':kind,'taskId':'one','evidenceId':entry['id'],'quote':text}]})
    infer('verify','assistant','The full outcome test failed.',199)
    check(planning.stage(store.read()['tasks'][1])=='pending','Failed verification cannot advance a task even if inference emits verify')
    infer('verify','assistant','The full outcome test passed.',200)
    check(planning.stage(store.read()['tasks'][1])=='verified' and not store.read()['tasks'][1]['done'],'Automatic test evidence advances verification without implying acceptance')
    infer('accept','assistant','The user accepts the outcome.',201)
    check(not store.read()['tasks'][1]['done'],'Assistant acceptance paraphrase is rejected')
    infer('accept','user','I accept the full tested outcome.',202)
    check(store.read()['tasks'][1]['done'],'Direct user outcome acceptance is applied to the exact task')
    sync.close()

    settings=Settings(root/'preferences')
    settings.update({'answerLanguage':'zh','answerStyle':'detailed','notificationMode':'action','initiative':'asked','quietHours':True,'quietStart':'22:00','quietEnd':'08:00','characterName':'Momo','temperament':'calm','animationIntensity':'subtle'})
    check(Settings(root/'preferences').read()==settings.read(),'Language/style/initiative/quiet-hours/character preferences persist')
    check(rejects(lambda:settings.update({'quietStart':'25:30'})),'Invalid quiet-hour time is rejected')
    check(rejects(lambda:settings.update({'characterName':'\nName'})),'Control characters cannot enter the companion name')
    for event in ['one','one','two']:
        settings.correction('answerStyle','concise',event,'project-a')
    check(not settings.suggestions(),'Duplicate corrections do not inflate a learned suggestion')
    settings.correction('answerStyle','concise','three','project-a')
    suggestion=settings.suggestions()[0]
    check(suggestion['explicit'] and settings.read()['answerStyle']=='detailed','Repeated corrections suggest but cannot override explicit settings')
    settings.decide(suggestion['id'],'reject');settings.correction('answerStyle','concise','four','project-a')
    check(settings.suggestions()[0]['status']=='rejected','Rejected suggestions are not repeatedly prompted')
    settings.decide(None,'reset')
    check(not settings.suggestions() and settings.read()['answerStyle']=='detailed','Reset learning preserves explicit settings')
    check(correction_command('详细一点。')==('answerStyle','detailed'),'Bilingual explicit style correction is recognized')
    check(correction_command('Maybe someday make it shorter') is None,'Speculative preference language is not a correction')
    for text,intent in [('What is left in this project?','status'),('Maybe add another character','brainstorm'),('Add a keyboard shortcut','commitmentDraft'),('Prioritize the keyboard shortcut','priority'),('Defer the keyboard shortcut','defer'),('Do that','clarify')]:
        check(discussion.conversation_intent(text)==intent,'Intent: '+intent)
    check(discussion.work_proposal('Do that',model_intent='draftWork') is None,'Ambiguous execution intent cannot silently become a work draft')
    check(discussion.work_proposal('Maybe add another character',model_intent='draftWork') is None,'Brainstorming stays uncommitted')

    item={'id':'chat-a','cwd':str(a),'title':'Alpha','status':'idle','overallProgress':{'name':'Alpha','tasks':[]},
          'questions':[{'id':'q1','question':'Which layout?','canReply':True}], 'approvals':[]}
    inbox=attention.Inbox(root/'inbox')
    pref={'notificationMode':'action','notificationBatchSeconds':30}
    check(not inbox.sync([item],pref,now=100)['entryIds'],'Notifications wait for the configured batch')
    ready=inbox.sync([item],pref,now=131)
    check(len(ready['entryIds'])==1,'An actionable request surfaces after the batch')
    check(inbox.sync([item],pref,now=132)['entryIds']==ready['entryIds'],'Reading snapshots cannot consume an undisplayed notice')
    pid=attention.project_id(a)
    def act(op,**extra):return inbox.action({'operation':op,'operationId':op+'-event-'+str(extra.get('n',0)),**extra},{pid},now=140)
    act('noticeShown',entryIds=ready['entryIds'])
    check(not inbox.sync([item],pref,now=150)['entryIds'],'Acknowledged notice is not repeated')
    act('dismiss',entryId=ready['entryIds'][0]);act('dismiss',entryId=ready['entryIds'][0])
    check(inbox.view()['metrics']['dismissals']==1 and inbox.view()['entries'][0]['dismissed'],'Dismiss is idempotent and keeps the source request')
    act('restore',entryId=ready['entryIds'][0])
    check(not inbox.view()['entries'][0]['dismissed'],'Dismissed notice is recoverable')
    act('mute',projectId=pid)
    other=copy.deepcopy(item);other['questions'][0]['id']='q2'
    check(not inbox.sync([other],pref,now=200)['entryIds'],'Muted project records requests without interrupting')
    check(len(inbox.view()['entries'])==2,'Muted and resolved requests remain in attention history')
    act('unmute',projectId=pid)
    check(inbox.sync([other],pref,now=240)['entryIds'],'Unmuting can surface a still-pending request')
    inbox.sync([],pref,complete=False,now=250)
    check(not next(e for e in inbox.view()['entries'] if e['sourceId']=='q2')['resolvedAt'],'Disconnect or partial catalog cannot falsely resolve a request')
    inbox.sync([],pref,complete=True,now=260)
    check(inbox.view()['metrics']['decisionsResolved']==0,'Absent or expired requests do not fabricate answered decisions')
    inbox.mark_resolved('chat-a','q1',261);inbox.mark_resolved('chat-a','q2',262);inbox.mark_resolved('chat-a','q1',263)
    check(inbox.view()['metrics']['decisionsResolved']==2,'Confirmed replies are measured once, separately from dismissal')
    check(attention.Inbox(root/'inbox').view()['entries']==inbox.view()['entries'],'Attention history survives restart')
    check(attention.quiet({'quietHours':True,'quietStart':'22:00','quietEnd':'08:00'},datetime(2026,11,10,23).timestamp()),'Quiet hours span midnight')
    check(not attention.quiet({'quietHours':True,'quietStart':'22:00','quietEnd':'08:00'},datetime(2026,11,10,12).timestamp()),'Daytime exits overnight quiet hours')
    act('opened',projectId=pid)
    inbox.action({'operation':'understood','operationId':'understood-event','projectId':pid,'visitId':'opened-event-0'},{pid},now=152)
    check(inbox.view()['metrics']['averageUnderstandingSeconds']==12,'Understanding time measures the user-marked interval')
    check(attention.activity({**item,'questions':[]})['state']=='idle','Inactivity alone is never a blocker')
    check(attention.activity(item)['state']=='waiting_user','Real pending questions establish waiting-for-user state')
    check(attention.activity({**item,'questions':[],'status':'active'})['state']=='running','Running state needs actual active evidence')
    check(attention.activity({**item,'questions':[],'status':'error'})['state']=='blocked','An explicit error establishes a blocker')
    check(attention.activity({**item,'questions':[],'planning':{'taskStages':{'x':{'stage':'verified'}}}})['state']=='ready_review','Verified work awaiting acceptance is ready for review')
    # Real control implementation, synthetic RPC: stale active turns never receive instructions.
    control=object.__new__(ManagedCodex);control.lock=threading.RLock();control.items={'a':{'status':'active','turnId':'turn-new'}}
    check(rejects(lambda:control.add_work('a','Add tests',expected={'status':'active','turnId':'turn-old'})),'A newer active turn rejects an old reviewed draft')
    check(rejects(lambda:control.add_work('b','Add tests')),'Wrong-project or unknown chat cannot receive an instruction')
print(f'{checks} planning, preference, attention and routing checks passed')
