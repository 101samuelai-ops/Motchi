"""Explicit new-chat tasks; user text alone can authorize a launch."""
import re
import time
from pathlib import Path
import project_discussion as discussion


def registered_items(bridge):
    """Project discovery metadata only; these rows never establish a live agent."""
    from agent_store import native_store
    with native_store(bridge).connect() as db:
        rows = db.execute('SELECT id,path,name,updated FROM projects ORDER BY updated DESC').fetchall()
    return [dict(id='project:'+r['id'], cwd=r['path'], title=r['name'], status='idle',
                 updatedAt=r['updated'], progress={'name':r['name'],'tasks':[]}) for r in rows]


def create_project(bridge, name=None):
    """Create only inside Hub's own Projects folder; no shell, trust or agent send."""
    from agent_store import native_store
    store = native_store(bridge)
    name = 'General tasks' if name is None else str(name).strip()
    if (not 1 <= len(name) <= 100 or name in ('.','..') or name.endswith(('.', ' ')) or
            re.search(r'[/\\<>:"|?*$`\x00-\x1f]', name) or
            re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', name, re.I)):
        raise ValueError('Use a short project name without paths or special filename characters.')
    parent = store.folder.parent/'Projects'
    folder = parent/name
    if parent.is_symlink() or folder.is_symlink():
        raise ValueError('The Hub project folder is a link. Choose a different project name.')
    with store.connect() as db:
        known = db.execute('SELECT id FROM projects WHERE path=?', (str(folder.resolve()),)).fetchone()
    if folder.exists() and not known:
        raise ValueError('A folder with that name already exists outside Hub’s project list. Choose another name.')
    folder.mkdir(parents=True, exist_ok=True)
    store.allow_root(folder)
    saved = store.register({'project_path':str(folder),'project_name':name})
    row = dict(id='project:'+saved['id'], cwd=saved['path'], title=saved['name'], status='idle',
               progress={'name':saved['name'],'tasks':[]})
    return discussion.grouped([row])[0]


def policy(bridge, project, preferences):
    from agent_store import native_store
    from hub_routing import Routing
    store=native_store(bridge)
    store.allow_root(project['cwd'])
    identity=store.register({'project_path':project['cwd'],'project_name':project['name']})['id']
    routing=Routing(store);routing.accept_legacy(preferences)
    return routing,identity,preferences.get('agentRoles')


def resolve_task(bridge, project, text, preferences, target=None, *, role=None):
    routing,identity,legacy=policy(bridge,project,preferences)
    adapter=getattr(bridge,'hud_conversation',None)
    data=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
    result=routing.resolve(identity,text,sessions=data.get('sessions',[]) if data.get('state')!='refused' else [],
                           legacy=legacy,target=target,role=role)
    def row(route):
        return dict(route,client=route['agent'],title=route['label'])
    if result['status']=='ready': result['target']=row(result['target'])
    if 'choices' in result:result['choices']=[row(r) for r in result['choices']]
    return result


def role_work_request(routing, text):
    """Recognize explicit role commands and direct personal-data requests."""
    from hub_routing import command_text

    value = command_text(text).strip()
    addressed = re.fullmatch(r'(?:for|role)\b\s*[:：]?\s*([^:：\n]+)[:：]\s*(\S.*)', value, re.I | re.S)
    if addressed:
        try:
            role = routing.role_for(value, addressed[1].strip())
        except ValueError:
            return None
        if not discussion.discussion_only(addressed[2]):
            return {'text': text, 'role': role}
    from hub_routing import purpose
    if purpose(value) != 'personal_assistant' or discussion.discussion_only(value):
        return None
    english = (r"(?:(?:please|can you|could you)\s+)*"
               r"(?:what(?:['’]s| is| do I have) (?:on |in )?|do I have\b|"
               r"(?:show|check|read|list|summari[sz]e|look up|schedule|reschedule|move|book|cancel|add|update)\b)")
    chinese = r'(?:(?:请|帮我)\s*)*(?:(?:我的)?(?:日程|日历|待办).{0,16}(?:有什么|有哪些|是什么)|查看|看看|查一下|总结|列出|安排|改期|取消|添加|更新)'
    if re.match(english, value, re.I) or re.match(chinese, value):
        return {'text': text, 'role': 'personal_assistant'}
    return None


def deliver_task(bridge, project, operation, text, preferences, target, *, role=None):
    """Recheck the chosen exact recipient, using existing claimed send owners."""
    route=resolve_task(bridge,project,text,preferences,target,role=role)
    if route['status']!='ready':raise ValueError(route['reason'])
    routing,identity,legacy=policy(bridge,project,preferences)
    target=route['target']
    roles=routing.settings(legacy)['roles']
    if route['purpose']=='coding' and roles.get('review') and roles.get('testing'):
        from hub_workflow import Workflows
        adapter=getattr(bridge,'hud_conversation',None)
        offers=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
        flow=Workflows(routing.store).start(dict(id=operation,project=identity,text=text,target=target,
            sessions=offers.get('sessions',[]),legacySettings=preferences))
        if not flow.get('id'):
            return dict(scope='project',awaitingAnswer=True,text=flow['reason'])
        return dict(scope='project',workflowId=flow['id'],deliveryStatus=flow['status'],
            text=f'Motchi is monitoring {text[:120]}. Development → review → original developer fixes → verification. '+
                 (flow.get('issue') or f'{flow["phase"]} sent to {flow["target"]["agent"]}.'))
    if target['kind']=='mailbox':
        from workbench import Workbench
        work=Workbench(routing.store)
        draft=work.call('route_task',dict(id=operation,project=identity,text=text,role=route['purpose'],target=target,legacySettings=preferences))['draft']
        claimed=work.call('claim',dict(id=operation,revision=draft['revision'],legacySettings=preferences))
        receipt=work.call('send_mailbox',{'draft':claimed})
        work.call('receipt',{'id':operation,'receipt':receipt})
        return dict(scope='project',deliveryStatus=receipt['status'],agentMessageId=receipt['id'],
                    text=f'{text[:120]} sent to {route["agent"]} for {route["purpose"]}. Queued delivery is not execution.')
    from agent_conversation import send
    # Actual answer/receipt IDs and original native owners are unchanged.
    selected=target['id'] if target['agent']=='codex' else 'hud:'+target['agent']+':'+target['id']
    metadata=routing.remember(operation,identity,text,route['agent'],route['purpose'],target,explicit=True)
    handoff = routing.with_plan_request(routing.with_role_prompt(route['purpose'], text))
    result=send(bridge.hud_conversation,bridge.root,operation,selected,handoff,project['cwd'],task=metadata)
    routing.delivery(operation,{'state':result.get('deliveryStatus'),'id':result.get('agentMessageId')})
    return result


def prepare_task(bridge, project, operation, text, preferences, target=None, *, role=None):
    """Manual mode always creates a real editable queue draft and never sends."""
    import uuid
    from workbench import Workbench
    routing,identity,legacy=policy(bridge,project,preferences)
    adapter=getattr(bridge,'hud_conversation',None)
    data=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
    args=dict(id=operation or 'draft-'+uuid.uuid4().hex,project=identity,text=text,role=role,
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
             str(i.get('title','')).casefold() not in ('help','general','task','tasks','test','project','chat') and
             re.search(r'(?<!\w)'+re.escape(i['title'])+r'(?!\w)',text,re.I)]
    return matches[0]['id'] if len(matches)==1 else None


def start_task(bridge, request, state, project, command, preferences):
    saved=state.get('lastWork',{})
    if time.monotonic()-saved.get('at',0)>600:saved={}
    awaiting=state.get('newChat',{})
    client=(command or {}).get('client') or awaiting.get('client') or ''
    instruction=(command or {}).get('text') or awaiting.get('text') or ''
    if not command and awaiting:instruction=awaiting.get('text','') if awaiting.get('awaitingAgent') or awaiting.get('awaitingConfirmation') else request['text']
    if not instruction and request.get('conversationScope')!='open' and saved.get('cwd')==project['cwd']:instruction=saved.get('text','')
    # The native draft remains untouched; it is a source only after the user
    # explicitly asks for a new chat and its exact destination still matches.
    draft=request.get('newChatDraft') or {}
    if not instruction and request.get('conversationScope')!='open' and isinstance(draft,dict) and any(i['id']==draft.get('selection') for i in project['items']):
        instruction=draft.get('text','')
    if not isinstance(instruction,str) or not instruction.strip():
        state['newChat']={'projectId':project['id'],'client':client,'at':time.monotonic()}
        return {'scope':'project','projectId':project['id'],'awaitingAnswer':True,
                'text':f'What should the new {client+" " if client else ""}chat work on in {project["name"]}?'}
    if not request.get('operationId'):raise ValueError('Please submit the new-chat request again; its receipt is missing.')
    routing,identity,legacy=policy(bridge,project,preferences)
    from hub_routing import explicit_agents
    role_settings = routing.settings(legacy)
    role = routing.role_for(instruction, (command or {}).get('role') or awaiting.get('role'), role_settings)
    named=explicit_agents(request['text'] if awaiting.get('awaitingAgent') else instruction,
                          set(role_settings['roles'].values()))
    if awaiting.get('awaitingAgent'):
        bare=str(request.get('text','')).strip().rstrip('.!。！').lower()
        if routing.store.agent_allowed(bare):named={bare}
    if not client and len(named)==1:client=next(iter(named))
    if not client and not named:client=role_settings['roles'].get(role,'')
    if not client:
        state['newChat']={'projectId':project['id'],'text':instruction,'role':role,'awaitingAgent':True,'at':time.monotonic()}
        return dict(scope='project',projectId=project['id'],awaitingAnswer=True,
            text='Choose the agent for this new task, or assign its role in Agents settings. Your instruction is kept here.')
    if preferences.get('agentRoles',{}).get(client,{}).get('enabled') is False:
        raise ValueError(f'The {client} task role is disabled in Settings.')
    if not preferences.get('autoDispatchTasks',True) and not request.get('_confirmedNewChat'):
        state['newChat']={'projectId':project['id'],'client':client,'text':instruction,'role':role,
                          'awaitingConfirmation':True,'at':time.monotonic()}
        return dict(scope='general',awaitingAnswer=True,
                    text=f'Ready to send “{instruction[:180]}” to {client}. Say “send task” to start, or “cancel”.')
    if role=='coding' and client!='hermes' and all(role_settings['roles'].get(r) for r in ('review','testing')):
        from hub_workflow import Workflows
        adapter=getattr(bridge,'hud_conversation',None)
        offers=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
        flow=Workflows(routing.store).start(dict(id=request['operationId'],project=identity,text=instruction,newClient=client,
            sessions=offers.get('sessions',[]),startFolders=offers.get('startFolders',{}),legacySettings=preferences))
        if not flow.get('id'):return dict(scope='project',awaitingAnswer=True,text=flow['reason'])
        state.pop('newChat',None);state.pop('pending',None);state.pop('agentTask',None)
        return dict(scope='project',workflowId=flow['id'],deliveryStatus=flow['status'],text=
            f'Motchi is monitoring {instruction[:120]}. New {client} chat → dedicated review → original developer fixes → verification. '+flow.get('issue',''))
    metadata=routing.remember(request['operationId'],identity,instruction,client,role,
        {'kind':'new','id':client+':'+project['cwd']},explicit=bool((command or {}).get('client') or named))
    handoff = routing.with_plan_request(routing.with_role_prompt(role, instruction))
    if client=='hermes':
        if preferences.get('hermesConnection','desktop')!='desktop':
            raise ValueError('Choose Existing desktop setup in Hermes settings to launch local tasks. Nous Portal login remains available for credits.')
        from local_hermes import start
        result=start(bridge.root,request['operationId'],project['cwd'],handoff,task=instruction)
    else:
        adapter=getattr(bridge,'hud_conversation',None)
        offers=adapter.transport({'action':'messages','method':'list_sessions','arguments':{}}) if adapter else {}
        from agent_conversation import start, offered_folder
        if offered_folder(offers,client,project['cwd']) is not None:
            result=start(adapter,bridge.root,request['operationId'],client,handoff,project['cwd'],task=metadata)
        elif client=='codex':
            from work_receipts import once
            def launch():
                out=bridge.control.start_task(project['cwd'],'Codex · '+instruction[:70],handoff)
                return {'scope':'project','routedSelection':out['selection'],
                        'deliveryStatus':'accepted','text':out['text']}
            result=once(bridge.root,request['operationId'],'new:codex:'+project['cwd'],handoff,launch)
        else:raise ValueError(f'{client} has no new-chat connection for this project. Your instruction has not been sent.')
    routing.delivery(request['operationId'],{'state':result.get('deliveryStatus'),'id':result.get('agentMessageId')})
    state.pop('newChat',None);state.pop('pending',None);state.pop('agentTask',None)
    state['lastWork']={'text':instruction,'cwd':project['cwd'],'selection':result.get('routedSelection'),'at':time.monotonic()}
    return result
