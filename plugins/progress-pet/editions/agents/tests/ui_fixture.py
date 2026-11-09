"""Isolated native UI backend fixture: no real microphone, agent execution or user state."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'skills/completion-pet/scripts'))
from agent_adapter import AgentAdapter
from agent_mcp import Connection
from agent_store import AgentStore
import progress_scope
import project_discussion as discussion

root=Path(sys.argv[1]);root.mkdir(exist_ok=True)
project=root/'project';project.mkdir(exist_ok=True)
store=AgentStore(root/'state')
client=Connection(store,'fixture-agent',[project])
p=client.call('register_project',{'project_path':str(project),'project_name':'Fixture project'})
ctx=dict(project_id=p['id'],conversation_id='fixture-chat',run_id='fixture-run')
client.call('publish_plan',{**ctx,'event_id':'p1','sequence':0,'steps':[{'id':'a','title':'Build export','status':'completed'},{'id':'b','title':'Verify export','status':'in_progress'}]})
client.call('display_message',{**ctx,'operation_id':'answer','text':'Export is built. The browser check is next.'})
client.call('propose_work',{**ctx,'operation_id':'work','instruction':'Add CSV export docs'})
adapter=AgentAdapter(SimpleNamespace(root=root/'hub/project',android_portal=None),root/'state')
rows=adapter.items();item=next(i for i in rows.values() if i.get('agentContext',{}).get('agent_id')=='fixture-agent')
request=json.loads(sys.stdin.read() or '{}')
result={}
if request.get('action')=='fixturePickUp':
    result=client.call('get_pending_work',ctx)
elif request.get('action') not in (None,'snapshot','settings'):
    if request.get('selection')!=item['id']:raise ValueError('Wrong selection')
    result=adapter.handle(request,item)
item=adapter.items()[item['id']]
p=store.project(p['id']);item['overallProgress']=adapter.overall(p);item['checklist']=adapter.view(p)
item['progress']=progress_scope.select(item,item['overallProgress'])
item['progressCard']=discussion.progress_cards([dict(id=p['id'],name=p['name'],progress=item['progress'],items=[item],review=item['checklist'])])[0]
print(json.dumps(dict(result=result,snapshot=dict(type='snapshot',items=[item],selection=item['id'],autoSelection=item['id'])),ensure_ascii=False))
