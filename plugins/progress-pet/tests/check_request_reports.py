"""Run-scoped evidence recovery and fast reports, without live project mutations."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from dog_bridge import DogBridge, LocalActivity
import project_discussion as discussion
import progress_scope
from request_plan import Reviews, validate

checks = 0
def check(value, label):
    global checks
    assert value, label
    checks += 1

messages = [{'id':'p', 'role':'assistant', 'at':1, 'text':'I will repair the seam, then check the textured model.'},
            {'id':'o', 'role':'assistant', 'at':2, 'text':'The seam is repaired. The textured model still needs checking.'}]
plan = {'steps':[{'title':'Repair the seam', 'status':'completed',
                 'commitment':{'messageId':'p','quote':messages[0]['text']},
                 'outcome':{'messageId':'o','quote':'The seam is repaired.'}},
                {'title':'Check the textured model', 'status':'pending',
                 'commitment':{'messageId':'p','quote':messages[0]['text']}, 'outcome':None}]}
steps = validate(plan, messages)
check(len(steps)==2 and steps[0]['status']=='completed', 'Current assistant commitments and exact outcome quotes validate')
for changed in ('foreign-message', 'user-evidence', 'missing-outcome', 'invented-quote', 'outcome-before-plan'):
    sample=copy.deepcopy(plan); sources=copy.deepcopy(messages)
    if changed=='foreign-message': sample['steps'][0]['outcome']['messageId']='old-run'
    if changed=='user-evidence': sources[1]['role']='user'
    if changed=='missing-outcome': sample['steps'][0]['outcome']=None
    if changed=='invented-quote': sample['steps'][0]['outcome']['quote']='Everything is fully finished'
    if changed=='outcome-before-plan': sources[1]['at']=0
    try: validate(sample,sources); rejected=False
    except ValueError: rejected=True
    check(rejected, changed+' cannot mark a step complete')
check(len(validate({'steps':[]},messages,steps))==2, 'A later partial review cannot silently remove the denominator')
renamed=copy.deepcopy(plan['steps'][0]);renamed.update(stepId=steps[0]['id'],title='Fix the neck seam')
check(len(validate({'steps':[renamed]},messages,steps))==2 and validate({'steps':[renamed]},messages,steps)[0]['title']==steps[0]['title'], 'A reworded update keeps the existing step identity and denominator')

state={'state':'recent','notes':[]}
def event(kind, **kw): return {'type':'event_msg','timestamp':'2026-11-10T01:00:00Z','payload':{'type':kind,**kw}}
def visible(text,channel='commentary'): return {'type':'response_item','timestamp':'2026-11-10T01:00:01Z','payload':{'type':'message','role':'assistant','channel':channel,'content':[{'type':'output_text','text':text}]}}
LocalActivity.consume(state,visible('An old completed plan.'))
LocalActivity.consume(state,event('task_started',turn_id='new'))
LocalActivity.consume(state,visible('Private reasoning',channel='analysis'))
LocalActivity.consume(state,visible(messages[0]['text']))
check(len(state['requestMessages'])==1 and 'Private' not in json.dumps(state['requestMessages']), 'Recovery includes only public messages after this run started')
LocalActivity.consume(state,event('task_started',turn_id='next'))
check(not state['requestMessages'], 'New runs reset the recovered source boundary')

with tempfile.TemporaryDirectory() as folder:
    root=Path(folder); released=threading.Event(); started=threading.Event()
    def reviewer(*_): started.set(); released.wait(2); return plan
    reviews=Reviews(root/'reviews',reviewer)
    item={'id':'chat-a','cwd':str(root),'status':'active','activity':{'state':'active','turnId':'run-a','requestMessages':messages}}
    t=time.monotonic();reviews.apply(item)
    check(time.monotonic()-t<.1 and started.wait(1) and item['activity']['planReviewPending'], 'Recovery schedules in the background without delaying a snapshot')
    ended=copy.deepcopy(item);ended['activity']['state']='idle';ended['status']='idle';reviews.apply(ended)
    other=copy.deepcopy(item);other['activity'].update(turnId='run-b',requestMessages=[]);reviews.apply(other)
    released.set();reviews.pool.shutdown(wait=True)
    item['activity'].pop('planReviewPending',None);reviews.apply(item)
    check(progress_scope.select(item,{})['percent']==50, 'Reviewed exact-run plan produces recorded request progress')
    check('plan' not in other['activity'] and 'plan' not in ended['activity'], 'Late completion cannot attach to another or ended run')
    overall={'total':3,'completed':1,'percent':33,'tasks':[]}
    check(progress_scope.select(ended,overall)['scope']=='project', 'Ended request returns to the overall checklist')
    structured=copy.deepcopy(item);structured['activity'].update(plan=[{'title':'Official plan','status':'pending'}],planTurnId='run-a',planSource='structured')
    reviews.apply(structured)
    check(structured['activity']['plan'][0]['title']=='Official plan', 'Structured published plan always wins')
    item['activity']['requestHistoryLimited']=True
    check(progress_scope.select(item,{})['issue'], 'Partial recovered history cannot claim a complete denominator')
    # Persistence is revalidated against the original public quotes on reload.
    restored=Reviews(root/'reviews',lambda *_: {'steps':[]})
    fresh={'id':'chat-a','cwd':str(root),'status':'active','activity':{'state':'active','turnId':'run-a','requestMessages':messages}}
    restored.apply(fresh)
    check(len(fresh['activity']['plan'])==2 and fresh['activity']['planSource']=='conversation', 'Recovery survives restart with provenance and validated evidence')
    restored.close()

    tasks=[{'id':'a','title':'Build export','done':True},{'id':'b','title':'Test on device','done':False,'priority':'high'},{'id':'c','title':'Publish','done':False,'dependsOn':['b']}]
    (root/'.progress-pet.json').write_text(json.dumps({'name':'Alpha','tasks':tasks}))
    row={'id':'a','title':'Alpha chat','cwd':str(root),'status':'active','activity':{'state':'active','turnId':'r','planTurnId':'r','plan':[{'title':'Reproduce','status':'completed'},{'title':'Repair','status':'in_progress'}]},'overallProgress':overall}
    second={**row,'id':'b','title':'Beta','cwd':str(root/'beta'),'overallProgress':{**overall,'name':'Beta'}}
    groups=discussion.grouped([row,second]);pid=groups[0]['id']
    for question in ('What is the overall progress?', '整体进度怎么样？', 'How is Alpha chat doing?'):
        route=discussion.route(question,groups,pid)
        check(route['scope']=='project' and route['projects'][0]['id']==pid, 'Selected project remains selected: '+question)
    check(discussion.route('How are all projects doing?',groups,pid)['scope']=='overview','Explicit macro request still includes all projects')
    check(not discussion.recorded_status_requested('Why is progress slow and what should we change?'), 'Analytical progress questions still use the reasoning provider')
    for question in ('整体进度怎么样？', '现在进度如何？'):
        check(discussion.recorded_status_requested(question), 'Ordinary Chinese how-is-it-going asks for recorded status: '+question)
    for question in ('如何提高项目进度？', '怎么解决进度缓慢的问题？'):
        check(not discussion.recorded_status_requested(question), 'Chinese improvement questions keep AI analysis: '+question)
    bridge=object.__new__(DogBridge);bridge.ask_locks={};bridge.history={};bridge.project=str(root)
    bridge.snapshot=lambda:{'items':[row]}
    waits=[]
    bridge.checklists=SimpleNamespace(history=None,review_now=lambda *a,**kw:waits.append(kw['timeout']) or {'syncing':True})
    bridge.ask=lambda *_a,**_k: (_ for _ in ()).throw(AssertionError('Factual report waited for provider'))
    history={'messages':[],'availableSections':2,'selectedSections':0}
    with patch('project_discussion.context_for',return_value=history):
        t=time.monotonic();result=bridge.discuss_result({'selection':'a','text':'What is the overall progress?'})
        check(time.monotonic()-t<.1 and waits[-1]==0 and result['answerSource']=='recorded-progress','Factual reports do not wait for checklist inference or AI generation')
        check(result['progressCards'][0]['scope']=='request' and result['progressCards'][0]['total']==2 and '1 of 2' in result['text'],'Text and visual report agree on the exact active plan')
        check(result.get('caveat') and result.get('freshnessNotice'),'Pending history review is stated in the reply')
        row['activity']['state']='idle';row['status']='idle'
        result=bridge.discuss_result({'selection':'a','text':'现在还有什么没完成？'})
        check(result['progressCards'][0]['scope']=='project' and result['progressCards'][0]['total']==3,'Chinese completed-run request uses overall recorded checklist')
        check('Test on device' in result['nextStep'] and result['nextStep'].index('Test on device')<result['nextStep'].index('Publish'),'Recorded dependency and priority order is used')
        result=bridge.discuss_result({'selection':'a','text':'Show the checklist'})
        check({t['id'] for t in result['progressCards'][0]['remainingTasks']}=={'b','c'},'Requested checklist contains only unfinished tasks')
print(f'{checks} request-plan evidence, identity, recovery and fast report checks passed')
