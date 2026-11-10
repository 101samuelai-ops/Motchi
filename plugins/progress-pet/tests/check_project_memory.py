"""Project memory, task lifecycle and exact-source regressions in isolated folders."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from checklist_sync import Checklists, Store
from dog_bridge import DogBridge, checklist
import project_memory as memory
import progress_scope
import project_discussion as discussion

checks = 0
def check(ok, label):
    global checks
    assert ok, label
    checks += 1
def rejects(fn):
    try: fn()
    except ValueError: return True
    return False

with tempfile.TemporaryDirectory(prefix='motchi-memory-check-') as directory:
    root=Path(directory);project=root/'alpha';project.mkdir();other=root/'beta';other.mkdir()
    store=Store(project);store.change(lambda s:s.update(name='Alpha', tasks=[{'id':'export','title':'CSV export','done':True}]))
    sync=Checklists(history_path=root/'history.sqlite3')
    def infer(kind, text, *, at=10, role='user', **action):
        entry={'id':str(at)+kind, 'chat':'chat-alpha', 'role':role, 'text':text, 'at':at}
        sync.apply_inference(project,[entry],{'actions':[{'kind':kind,'evidenceId':entry['id'],'quote':text,'reason':'Fixture evidence.',**action}]})
    infer('memory','Our audience is small design teams.',title='Small design teams',memoryKey='audience',status='accepted')
    infer('memory','I think the goal should be world domination.',at=11,role='assistant',title='World domination',memoryKey='goal',status='accepted')
    infer('idea','Maybe we could add a dragon character.',at=12,title='Try a dragon character')
    infer('decision','We reject a cloud-only service because offline matters.',at=13,title='Use cloud-only hosting',status='rejected')
    state=store.read();saved=memory.view(state)
    check(saved['profile']['audience']['value']=='Small design teams' and 'goal' not in saved['profile'],'Only user agreement establishes project facts')
    check(len(state['tasks'])==1 and {n['status'] for n in saved['notes']}=={'open','rejected'},'Ideas and rejected decisions do not become checklist commitments')
    check(memory.view(Store(other).read())['profile']=={},'Memory stays in its exact project folder')
    check(memory.context(state)['decisions'][0]['status']=='rejected','Discussion receives the current decision and its exclusion status')
    decision=memory.context(state)['decisions'][0]
    for at,status in enumerate(('accepted','deferred','superseded','rejected'),start=40):
        infer('decision','Our current hosting decision is '+status+' for this milestone.',at=at,title='Use cloud-only hosting',status=status,taskId=decision['id'])
        check(memory.context(store.read())['decisions'][0]['status']==status,'Decision state updates retain the same identity: '+status)
    infer('decision','We accepted cloud-only hosting long ago.',at=14,title='Use cloud-only hosting',status='accepted',taskId=decision['id'])
    check(memory.context(store.read())['decisions'][0]['status']=='rejected','Older decision evidence cannot resurrect an abandoned approach')

    check(saved['profile']['audience']['evidence']['chat']=='chat-alpha','Automatic memory retains its exact source')
    bridge=object.__new__(DogBridge);item={'id':'chat-alpha','cwd':str(project)}
    revision=store.read()['revision']
    bridge.memory_action(item,{'memoryAction':'save','revision':revision,'key':'audience','value':'Independent artists'})
    check(rejects(lambda:bridge.memory_action(item,{'memoryAction':'save','revision':revision,'key':'audience','value':'Stale edit'})),'Concurrent memory edits require a fresh revision')
    infer('memory','Our audience is now enterprise teams.',at=100,title='Enterprise teams',memoryKey='audience',status='accepted')
    check(memory.view(store.read())['profile']['audience']['value']=='Independent artists','Explicit memory correction survives later inference')
    bridge.memory_action(item,{'memoryAction':'forget','revision':store.read()['revision'],'key':'audience'})
    infer('memory','Our audience is small design teams.',at=101,title='Small design teams',memoryKey='audience',status='accepted')
    forgotten=memory.view(store.read())
    check('audience' not in forgotten['profile'] and not any(h['key']=='audience' for h in forgotten['history']),'Forget removes remembered content and prevents historical replay')
    for text, key, operation in [('remember goal: Ship offline export','goal','save'),('更新完成标准：通过真实设备测试','definitionOfDone','save'),('忘记项目目标','goal','forget')]:
        command=memory.command(text);check(command and command['key']==key and command['action']==operation,'Explicit bilingual memory command: '+operation)
    check(memory.command('Could you think about what our goal should be?') is None,'Discussion does not silently edit project memory')
    infer('expand','Expand the export task to include CSV and JSON.',at=20,taskId='export',title='CSV and JSON export')
    task=store.read()['tasks'][0]
    check(task['id']=='export' and not task['done'] and task['title']=='CSV and JSON export','Expanded acceptance preserves identity and reopens work')
    infer('complete','CSV export is implemented and verified.',at=19,role='assistant',taskId='export')
    check(not store.read()['tasks'][0]['done'],'Earlier completion cannot satisfy newly expanded scope')
    infer('complete','CSV and JSON export are implemented and verified.',at=21,role='assistant',taskId='export')
    check(store.read()['tasks'][0]['done'],'Later exact-scope evidence can complete the task')
    infer('reopen','The JSON export now fails its regression test.',at=22,role='assistant',taskId='export')
    check(not store.read()['tasks'][0]['done'],'New contradictory regression evidence reopens finished work')
    infer('defer','Postpone CSV and JSON export until the next release.',at=23,taskId='export')
    progress=checklist(project)
    check(progress['total']==0 and progress['percent'] is None and len(progress['excludedTasks'])==1,'Deferred scope stays recorded outside the progress denominator')
    check(not progress_scope.unfinished(store.read()['tasks']),'Deferred work is excluded from unfinished priorities')
    dependent=progress_scope.priorities([*store.read()['tasks'],{'id':'release','title':'Ship release','done':False,'dependsOn':['export']}])[0]
    check(dependent['blockedBy']==['export'],'Deferring a prerequisite does not falsely unblock its dependent task')
    infer('complete','CSV and JSON export are implemented and verified.',at=24,role='assistant',taskId='export')
    check(not store.read()['tasks'][0]['done'],'Background completion does not reinstate deferred scope')
    infer('resume','Resume CSV and JSON export for this release.',at=25,taskId='export')
    check(checklist(project)['total']==1,'Explicit resumption restores active scope')
    infer('replace','Replace export with an offline backup archive.',at=26,taskId='export',title='Offline backup archive')
    state=store.read();replacement=next(t for t in state['tasks'] if t['id']!='export')
    check(state['tasks'][0]['lifecycle']=='superseded' and replacement['supersedes']=='export' and checklist(project)['total']==1,'Replacement retains both histories but counts only the new outcome')
    infer('replace','Replace export with an offline backup archive.',at=26,taskId='export',title='Offline backup archive')
    check(len(store.read()['tasks'])==2,'Duplicate scope events cannot add a second replacement')
    change=sync.view(project,'chat-alpha')['changes'][0]
    sync.undo(project,change['id'],store.read()['revision'])
    check(len(store.read()['tasks'])==1 and store.read()['tasks'][0]['lifecycle']=='active','Undo atomically restores old scope and removes the untouched replacement')
    infer('defer','Postpone CSV and JSON export again.',at=30,taskId='export')
    check(store.read()['tasks'][0]['lifecycle']=='active','Undo protects the user correction against automatic changes')
    rows=sync.view(project,'chat-alpha')['changes']
    check(all(r['evidence'].get('messageId') and r['reason'] for r in rows),'Every automatic lifecycle change has reviewable source evidence and a reason')
    # Validate the reply's durable-memory citation even if its original message
    # has fallen outside the bounded recent-history window.
    bridge.memory_action(item,{'memoryAction':'save','revision':store.read()['revision'],'key':'goal','value':'Ship offline export'})
    context={'projects':[{'id':'alpha','name':'Alpha','history':{'messages':[]},'projectMemory':memory.context(store.read())}]}
    raw=json.dumps({'text':'The agreed goal is offline export.','evidence':[{'projectId':'alpha','chat':'chat-alpha','messageId':'memory:goal','quote':'Ship offline export'}]})
    answer=discussion.presentation(raw,context,{'alpha'},'What is the goal?')
    check(not answer.get('summaryUnavailable') and answer['evidence'][0]['messageId']=='memory:goal','Discussion validates a durable memory citation against the saved value')
    # A completed legacy review is revisited once; subsequent restarts retain its checkpoint.
    sync.history.ingest(str(other),'chat-beta',[{'id':'past-goal','role':'user','text':'Our goal is reliable local review.','at':1}])
    Store(other).change(lambda s:s.setdefault('mochi',{}).update(historyCursor={'generation':sync.history.generation,'seq':sync.history.latest(str(other))}))
    sync.prepare_history_review(other)
    check(sync.view(other,'chat-beta')['coverage']['pending']==1,'Legacy reviewed history is queued for the new memory classification')
    sync.infer=lambda cwd,history,tasks:{'actions':[{'kind':'memory','title':'Reliable local review','memoryKey':'goal','status':'accepted','evidenceId':history[0]['id'],'quote':history[0]['text']}]}
    sync.reconcile(str(other),[],'migration')
    sync.prepare_history_review(other)
    check(sync.view(other,'chat-beta')['coverage']['pending']==0 and memory.view(Store(other).read())['profile']['goal']['value']=='Reliable local review','Migration reviews saved history once and preserves the new checkpoint')
    sync.close();sync.history.close()
print(f'{checks} project memory and checklist lifecycle checks passed')
