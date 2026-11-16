"""Current request plans, overall completion and grounded next priorities."""
import copy
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
import progress_scope as scope
from dog_bridge import DogBridge, LocalActivity, checklist
from project_discussion import grouped, progress_cards, identity, presentation
from codex_control import ManagedCodex
checks=0
def check(value, label):
 global checks
 assert value,label
 checks+=1

overall={'name':'Alpha','tasks':[{'id':'a','title':'Build','done':True},
 {'id':'b','title':'Verify','done':False,'priority':'p1'},
 {'id':'c','title':'Ship','done':False,'dependsOn':['b']}], 'completed':1,'total':3,'percent':33,'issue':None}
item={'id':'chat-a','title':'Fix login','cwd':'/fixture/alpha','status':'active',
 'activity':{'state':'active','turnId':'turn-2','planTurnId':'turn-2','plan':[
 {'id':'0','title':'Reproduce','status':'completed','done':False},
 {'id':'1','title':'Fix','status':'in_progress','done':True}]},'overallProgress':overall}
original=copy.deepcopy(item)
p=scope.select(item,overall)
check((p['completed'],p['total'],p['percent'],p['scope'])==(1,2,50,'request'),'Active percentage uses the current plan and its statuses, not whole-project tasks')
check(item==original,'Progress selection never changes task evidence or checkmarks')
for broken in ({'planTurnId':'older'}, {'turnId':None}, {'plan':[]}, {'plan':[{'title':'Broken','status':'unknown'}]}):
 row=copy.deepcopy(item);row['activity'].update(broken);v=scope.select(row,overall)
 check(v['percent'] is None and v['total'] is None and v['scope']=='request','Missing or stale plans stay unknown: '+str(broken))
for state in ('idle','interrupted','error'):
 row=copy.deepcopy(item);row['status']=state;row['activity']['state']=state
 v=scope.select(row,overall)
 check(v['percent']==33 and v['scope']=='project','Ended/failed work returns to project counts without marking remaining work done')
 check(v['nextPriorities'][0]['id']=='b' and v['nextPriorities'][1]['blockedBy']==['b'],'Priorities respect explicit priority and recorded dependencies')
other=copy.deepcopy(item);other.update(id='chat-b',title='Different request');other['activity']['plan'][1]['status']='completed'
check(scope.for_project([item,other],overall,'chat-b')['percent']==100,'Explicit selected chat uses its own plan')
v=scope.for_project([item,other],overall)
check(v['percent']==50 and v['activeRequests']==2,'Multiple active chats are disclosed, never added together')
row=copy.deepcopy(item);row['status']='idle';row['activity']['state']='idle';row['questions']=[{'source':'checklist'}]
check(scope.select(row,overall)['scope']=='project','A checklist question cannot revive an ended request')
check(scope.priorities([{'id':'x','title':'Unknown order','done':False}])[0]['reason'].endswith('no priority is recorded'),'A fallback suggestion does not invent recorded priority')
check(not scope.priorities([{'id':'done','title':'Done','done':True}]),'Completed work is not recommended again')
control=object.__new__(ManagedCodex);control.lock=__import__('threading').RLock();control.items={};control.persist=lambda:None
connection=Mock();connection.call.return_value={'thread':{'id':'new'}};control.ensure_connection=lambda _:connection;control.send_turn=lambda *args,**kwargs:{}
with tempfile.TemporaryDirectory() as temp:
 control.start_task(temp,'Build','Build requested feature')
 instruction=connection.call.call_args.args[1]['developerInstructions']
 check('update_plan before doing the work' in instruction and 'permission grant' in instruction,'Future connected work requests an AI plan and keeps real approval rules')
 root=Path(temp);(root/'.progress-pet.json').write_text(json.dumps(overall))
 live=copy.deepcopy(item);live['cwd']=str(root);live['progress']=scope.select(live,overall)
 bridge=object.__new__(DogBridge);bridge.ask_locks={};bridge.history={};bridge.snapshot=lambda:{'items':[live]};bridge.resolve=lambda _:live;bridge.route_topic=lambda *args:live['id']
 captured=[]
 def answer(*args,**kwargs):
  if kwargs.get('discussion_context'):captured.append(kwargs['discussion_context'])
  return ''
 bridge.ask=answer;bridge.checklists=Mock();bridge.checklists.review_now.return_value={}
 with patch('project_discussion.context_for',return_value={'availableSections':0,'selectedSections':0,'messages':[]}):
  reply=bridge.discuss_result({'selection':'chat-a','text':'What is the progress?'})
 check(reply['progressCards'][0]['total']==2 and '2 current request tasks' in reply['text'],'Fallback text and visual count agree about active request scope')
 with patch('project_discussion.context_for',return_value={'availableSections':0,'selectedSections':0,'messages':[]}):
  bridge.discuss_result({'selection':'chat-a','text':'Explain the progress'})
 context=captured[0]['projects'][0]
 check(context['progress']['scope']=='request' and context['overallChecklist']['total']==3,'AI receives both scopes explicitly distinguished')
 check(reply['progressCards'][0]['steps'][0]['title']=='Fix','Unfinished plan steps are visible first')
 with patch('project_discussion.context_for',return_value={'availableSections':0,'selectedSections':0,'messages':[]}):
  remaining=bridge.discuss_result({'selection':'chat-a','text':'Show the checklist'})
 card=remaining['progressCards'][0]
 check(card['scope']=='request' and card['remainingScope']=='project' and {t['id'] for t in card['remainingTasks']}=={'b','c'},'Explicit checklist requests show overall unfinished work while retaining separate active-request progress')
 check('2 unfinished tasks' in remaining['text'],'Fallback answers the requested overall checklist instead of reciting unknown current-plan progress')
 live['status']='idle';live['activity']['state']='idle'
 with patch('project_discussion.context_for',return_value={'availableSections':0,'selectedSections':0,'messages':[]}):
  reply=bridge.discuss_result({'selection':'chat-a','text':'What is the progress now?'})
 check(reply['progressCards'][0]['total']==3 and reply['progressCards'][0]['nextPriorities'][0]['id']=='b','Finished work shows overall counts and grounded next tasks')
 cards=progress_cards(grouped([live,dict(live,id='another-chat')]))
 check(len(cards)==1 and cards[0]['total']==3,'The overall project checklist is counted once across chats')
ctx={'projects':[{'id':'p','name':'Alpha','progress':{'scope':'project'},'checklist':overall,'history':{'messages':[]}}]}
raw={'text':'Verify before shipping.','priorities':[{'projectId':'p','taskId':'b','reason':'Verification is still open.'}]}
a=presentation(json.dumps(raw),ctx,{'p'})
check(a['priorities'][0]['title']=='Verify','AI priorities use the recorded title of a real unfinished task')
for invalid in ('a','missing'):
 raw['priorities'][0]['taskId']=invalid
 check(presentation(json.dumps(raw),ctx,{'p'}).get('summaryUnavailable'),'Completed or invented task recommendations are rejected')
raw['priorities'][0]['taskId']='b';raw['priorities'][0]['projectId']='different'
check(presentation(json.dumps(raw),ctx,{'p'}).get('summaryUnavailable'),'A recommendation cannot cross the selected project')
ctx['checklistRequest']=True;ctx['projects'][0]['progress']['scope']='request';ctx['projects'][0]['overallChecklist']=overall
raw['priorities'][0]['projectId']='p'
check(presentation(json.dumps(raw),ctx,{'p'})['priorities'][0]['id']=='b','Explicit checklist recommendations validate overall task IDs during active work')
raw['priorities'][0]['taskId']='a'
check(presentation(json.dumps(raw),ctx,{'p'}).get('summaryUnavailable'),'Even explicit checklist recommendations reject completed work')
print(f'{checks} request progress checks passed')
