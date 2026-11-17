"""Explicit new-chat tasks; user text alone can authorize a launch."""
import re
import time
from pathlib import Path
import project_discussion as discussion


def policy(bridge, project, preferences):
    from agent_store import AgentStore
    from hub_routing import Routing
    store=AgentStore(Path(bridge.root)/'agents')
    store.allow_root(project['cwd'])
    identity=store.register({'project_path':project['cwd'],'project_name':project['name']})['id']
    routing=Routing(store);routing.accept_legacy(preferences)
    return routing,identity,preferences.get('agentRoles')


def resolve_task(bridge, project, text, preferences, target=None):
    routing,identity,legacy=policy(bridge,project,preferences)
    adapter=getattr(bridge,'hud_conversation',None)
    data=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
    result=routing.resolve(identity,text,sessions=data.get('sessions',[]) if data.get('state')!='refused' else [],
                           legacy=legacy,target=target)
    def row(route):
        return dict(route,client=route['agent'],title=route['label'])
    if result['status']=='ready': result['target']=row(result['target'])
    if 'choices' in result:result['choices']=[row(r) for r in result['choices']]
    return result


def deliver_task(bridge, project, operation, text, preferences, target):
    """Recheck the chosen exact recipient, using existing claimed send owners."""
    route=resolve_task(bridge,project,text,preferences,target)
    if route['status']!='ready':raise ValueError(route['reason'])
    routing,identity,legacy=policy(bridge,project,preferences)
    target=route['target']
    if target['kind']=='mailbox':
        from workbench import Workbench
        work=Workbench(routing.store)
        draft=work.call('route_task',dict(id=operation,project=identity,text=text,target=target,legacySettings={'agentRoles':legacy}))['draft']
        claimed=work.call('claim',dict(id=operation,revision=draft['revision'],legacySettings={'agentRoles':legacy}))
        receipt=work.call('send_mailbox',{'draft':claimed})
        work.call('receipt',{'id':operation,'receipt':receipt})
        return dict(scope='project',deliveryStatus=receipt['status'],agentMessageId=receipt['id'],
                    text=f'{text[:120]} sent to {route["agent"]} for {route["purpose"]}. Queued delivery is not execution.')
    from agent_conversation import send
    # Actual answer/receipt IDs and original native owners are unchanged.
    selected=target['id'] if target['agent']=='codex' else 'hud:'+target['agent']+':'+target['id']
    metadata=routing.remember(operation,identity,text,route['agent'],route['purpose'],target,explicit=True)
    result=send(bridge.hud_conversation,bridge.root,operation,selected,text,project['cwd'],task=metadata)
    routing.delivery(operation,{'state':result.get('deliveryStatus'),'id':result.get('agentMessageId')})
    return result


def prepare_task(bridge, project, operation, text, preferences, target=None):
    """Manual mode always creates a real editable queue draft and never sends."""
    import uuid
    from workbench import Workbench
    routing,identity,legacy=policy(bridge,project,preferences)
    adapter=getattr(bridge,'hud_conversation',None)
    data=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
    args=dict(id=operation or 'draft-'+uuid.uuid4().hex,project=identity,text=text,
              sessions=data.get('sessions',[]) if data.get('state')!='refused' else [],legacySettings=preferences)
    if target:args['target']=target
    result=Workbench(routing.store).call('route_task',args)
    if result['status']!='ready':return dict(scope='project',projectId=project['id'],text=result['reason'],awaitingAnswer=True)
    draft=result['draft']
    return dict(scope='project',projectId=project['id'],workbenchDraft=draft,awaitingAnswer=False,
                text='Your editable task draft for '+result['agent']+' is saved in Motchi Hub. Review it and choose Send task when ready.')


def named_chat(text, projects):
    rows=[i for p in projects for i in p['items']]
    matches=[i for i in rows if len(str(i.get('title',''))) >= 4 and
             re.search(r'(?<!\w)'+re.escape(i['title'])+r'(?!\w)',text,re.I)]
    return matches[0]['id'] if len(matches)==1 else None


def start_task(bridge, request, state, project, command, preferences):
    saved=state.get('lastWork',{})
    if time.monotonic()-saved.get('at',0)>600:saved={}
    awaiting=state.get('newChat',{})
    client=(command or {}).get('client') or awaiting.get('client') or ''
    instruction=(command or {}).get('text') or awaiting.get('text') or ''
    if not command and awaiting:instruction=awaiting.get('text','') if awaiting.get('awaitingAgent') else request['text']
    if not instruction and saved.get('cwd')==project['cwd']:instruction=saved.get('text','')
    # The native draft remains untouched; it is a source only after the user
    # explicitly asks for a new chat and its exact destination still matches.
    draft=request.get('newChatDraft') or {}
    if not instruction and isinstance(draft,dict) and any(i['id']==draft.get('selection') for i in project['items']):
        instruction=draft.get('text','')
    if not isinstance(instruction,str) or not instruction.strip():
        state['newChat']={'projectId':project['id'],'client':client,'at':time.monotonic()}
        return {'scope':'project','projectId':project['id'],'awaitingAnswer':True,
                'text':f'What should the new {client+" " if client else ""}chat work on in {project["name"]}?'}
    if not request.get('operationId'):raise ValueError('Please submit the new-chat request again; its receipt is missing.')
    routing,identity,legacy=policy(bridge,project,preferences)
    from hub_routing import explicit_agents, purpose
    named=explicit_agents(request['text'] if awaiting.get('awaitingAgent') else instruction,
                          set(routing.settings(legacy)['roles'].values()))
    if awaiting.get('awaitingAgent'):
        bare=str(request.get('text','')).strip().rstrip('.!。！').lower()
        if routing.store.agent_allowed(bare):named={bare}
    if not client and len(named)==1:client=next(iter(named))
    if not client and not named:client=routing.settings(legacy)['roles'].get(purpose(instruction),'')
    if not client:
        state['newChat']={'projectId':project['id'],'text':instruction,'awaitingAgent':True,'at':time.monotonic()}
        return dict(scope='project',projectId=project['id'],awaitingAnswer=True,
            text='Choose the agent for this new task, or assign its role in Agents settings. Your instruction is kept here.')
    if preferences.get('agentRoles',{}).get(client,{}).get('enabled') is False:
        raise ValueError(f'The {client} task role is disabled in Settings.')
    metadata=routing.remember(request['operationId'],identity,instruction,client,purpose(instruction),
        {'kind':'new','id':client+':'+project['cwd']},explicit=bool((command or {}).get('client') or named))
    if client=='hermes':
        if preferences.get('hermesConnection','desktop')!='desktop':
            raise ValueError('Choose Existing desktop setup in Hermes settings to launch local tasks. Nous Portal login remains available for credits.')
        from local_hermes import start
        result=start(bridge.root,request['operationId'],project['cwd'],instruction)
    else:
        adapter=getattr(bridge,'hud_conversation',None)
        offers=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
        from agent_conversation import start, offered_folder
        if offered_folder(offers,client,project['cwd']) is not None:
            result=start(adapter,bridge.root,request['operationId'],client,instruction,project['cwd'],task=metadata)
        elif client=='codex':
            from work_receipts import once
            def launch():
                out=bridge.control.start_task(project['cwd'],'Codex · '+instruction[:70],instruction)
                return {'scope':'project','routedSelection':out['selection'],
                        'deliveryStatus':'accepted','text':out['text']}
            result=once(bridge.root,request['operationId'],'new:codex:'+project['cwd'],instruction,launch)
        else:raise ValueError(f'{client} has no new-chat connection for this project. Your instruction has not been sent.')
    routing.delivery(request['operationId'],{'state':result.get('deliveryStatus'),'id':result.get('agentMessageId')})
    state.pop('newChat',None);state.pop('pending',None);state.pop('agentTask',None)
    state['lastWork']={'text':instruction,'cwd':project['cwd'],'selection':result.get('routedSelection'),'at':time.monotonic()}
    return result
