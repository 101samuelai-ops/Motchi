"""Explicit new-chat tasks; user text alone can authorize a launch."""
import re
import time
from pathlib import Path
import project_discussion as discussion


def named_chat(text, projects):
    rows=[i for p in projects for i in p['items']]
    matches=[i for i in rows if len(str(i.get('title',''))) >= 4 and
             re.search(r'(?<!\w)'+re.escape(i['title'])+r'(?!\w)',text,re.I)]
    return matches[0]['id'] if len(matches)==1 else None


def start_task(bridge, request, state, project, command, preferences):
    saved=state.get('lastWork',{})
    if time.monotonic()-saved.get('at',0)>600:saved={}
    awaiting=state.get('newChat',{})
    client=(command or {}).get('client') or awaiting.get('client') or 'codex'
    instruction=(command or {}).get('text') or awaiting.get('text') or ''
    if not command and awaiting:instruction=request['text']
    if not instruction and saved.get('cwd')==project['cwd']:instruction=saved.get('text','')
    # The native draft remains untouched; it is a source only after the user
    # explicitly asks for a new chat and its exact destination still matches.
    draft=request.get('newChatDraft') or {}
    if not instruction and isinstance(draft,dict) and any(i['id']==draft.get('selection') for i in project['items']):
        instruction=draft.get('text','')
    if not isinstance(instruction,str) or not instruction.strip():
        state['newChat']={'projectId':project['id'],'client':client,'at':time.monotonic()}
        return {'scope':'project','projectId':project['id'],'awaitingAnswer':True,
                'text':f'What should the new {client} chat work on in {project["name"]}?'}
    if not request.get('operationId'):raise ValueError('Please submit the new-chat request again; its receipt is missing.')
    if preferences.get('agentRoles',{}).get(client,{}).get('enabled') is False:
        raise ValueError(f'The {client} task role is disabled in Settings.')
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
            result=start(adapter,bridge.root,request['operationId'],client,instruction,project['cwd'])
        elif client=='codex':
            from work_receipts import once
            def launch():
                out=bridge.control.start_task(project['cwd'],'Codex · '+instruction[:70],instruction)
                return {'scope':'project','routedSelection':out['selection'],
                        'deliveryStatus':'accepted','text':out['text']}
            result=once(bridge.root,request['operationId'],'new:codex:'+project['cwd'],instruction,launch)
        else:raise ValueError(f'{client} has no new-chat connection for this project. Your instruction has not been sent.')
    state.pop('newChat',None);state.pop('pending',None);state.pop('agentTask',None)
    state['lastWork']={'text':instruction,'cwd':project['cwd'],'selection':result.get('routedSelection'),'at':time.monotonic()}
    return result
