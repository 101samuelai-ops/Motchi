"""One user-facing route into Agent HUD's existing message owner.

The discussion model may explain work, but cannot fabricate a send. Only the
user's literal explicit instruction or composer action enters this module.
"""
from pathlib import Path
import json
import re
import time
from work_receipts import once


def save_message(adapter, operation, row):
    if not isinstance(operation,str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,100}',operation):raise ValueError('Invalid message receipt.')
    directory=Path(adapter.root)/'motchi-outbox'
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    path=directory/(operation+'.json');temporary=path.with_suffix('.tmp')
    temporary.write_text(json.dumps(row,ensure_ascii=False));temporary.chmod(0o600);temporary.replace(path)


def read_messages(adapter):
    rows=[]
    for path in sorted((Path(adapter.root)/'motchi-outbox').glob('*.json')):
        try:
            row=json.loads(path.read_text())
            if row.get('state')=='sending':row['state']='uncertain'
            rows.append(row)
        except (OSError,ValueError):continue
    return sorted(rows,key=lambda r:r.get('at',0))


def category(text):
    for name, pattern in (
        ('review', r'\breview\b|审查|评审'), ('testing', r'\btests?\b|\btesting\b|测试'),
        ('research', r'\bresearch\b|\binvestigate\b|调研|调查'),
        ('writing', r'\bwrite\b|\bdocument\b|撰写|文案'),
        ('planning', r'\bplan\b|\bprioriti[sz]e\b|规划|计划')):
        if re.search(pattern, text, re.I): return name
    return 'coding'


def requested_clients(text, roles=(), clients=()):
    providers = {'codex','claude','cursor','antigravity','hermes','deepseek','copilot','qwen'} | set(roles) | set(clients)
    return {p for p in providers if re.search(r'\b'+re.escape(p)+r'\b', text, re.I)}


def targets(adapter, directory, text, roles, selection=None):
    data = adapter.transport({'action':'messages', 'method':'list_sessions', 'arguments':{}})
    if data.get('state') == 'refused': raise ValueError(data.get('reason') or 'Enable agent messaging in HUD settings.')
    candidates = []
    for row in data.get('sessions', []):
        if row.get('reachable') is False or not row.get('project'): continue
        if Path(row['project']).resolve() != Path(directory).resolve(): continue
        role = roles.get(row.get('client'), {})
        if role.get('enabled') is False: continue
        candidates.append(row)
    # An explicit client name or a unique matching role wins. Otherwise retain
    # the exact selected chat; never guess between equal chats or projects.
    requested = requested_clients(text, roles, (r['client'] for r in candidates))
    named = [r for r in candidates if r['client'] in requested]
    if requested and not named: return []
    assigned = [r for r in candidates if category(text) in roles.get(r['client'], {}).get('tasks', [])]
    candidates = named or assigned or candidates
    selected = [r for r in candidates if selection in (r['id'], 'hud:'+r['client']+':'+r['id'])]
    return selected or candidates


def offered_folder(data, client, directory):
    wanted=Path(directory).expanduser().resolve()
    return next((folder for folder in data.get('startFolders',{}).get(client,{}).get('folders',[])
                 if isinstance(folder,str) and Path(folder).expanduser().resolve()==wanted),None)


def start(adapter, root, operation, client, text, directory):
    """Use the same new-session offers and durable receipts as the paper plane."""
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 3000:
        raise ValueError('Describe the task for the new chat first.')
    data = adapter.transport({'action':'messages','method':'list_sessions','arguments':{}})
    folder = offered_folder(data,client,directory)
    if folder is None:
        raise ValueError(f'{client} cannot start a chat in this folder through its current connection. Your task is still saved here.')
    destination = 'new:'+client+':'+folder
    def deliver():
        receipt={'operation':operation,'selection':destination,'source':client,'cwd':folder,
                 'text':text.strip(),'at':time.time(),'state':'sending'}
        save_message(adapter,operation,receipt)
        try:
            result=adapter.transport({'action':'messages','method':'start_session',
                'arguments':{'client':client,'folder':folder,'text':text.strip()}})
        except (OSError,ValueError):
            save_message(adapter,operation,dict(receipt,state='uncertain'))
            raise
        state=result.get('state','uncertain')
        save_message(adapter,operation,dict(receipt,state=state,messageId=result.get('id')))
        return {'scope':'project','deliveryStatus':state,'agentMessageId':result.get('id'),
                'text':f'Started a new {client} chat. I’ll bring its updates here.' if state=='started'
                    else result.get('reason') or 'The new chat has not been confirmed. Your task is saved; it will not be retried automatically.'}
    return once(root,operation,destination,text.strip(),deliver)


def send(adapter, root, operation, selection, text, directory):
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 3000:
        raise ValueError('Enter a message of 1–3,000 characters.')
    rows = targets(adapter, directory, '', {}, selection)
    row = next((r for r in rows if selection in (r['id'], 'hud:'+r['client']+':'+r['id'])), None)
    if not row: raise ValueError('That exact agent chat is unavailable. Your message has not been sent.')
    def deliver():
        receipt={'operation':operation,'selection':selection,'session':row['id'],'source':row['client'],
                 'cwd':str(directory),'text':text.strip(),'at':time.time(),'state':'sending'}
        save_message(adapter,operation,receipt)
        try:
            result = adapter.transport({'action':'messages', 'method':'send_message',
                                        'arguments':{'to':row['id'], 'text':text.strip()}})
        except (OSError,ValueError):
            save_message(adapter,operation,dict(receipt,state='uncertain'))
            raise
        status = result.get('state', 'uncertain')
        save_message(adapter,operation,dict(receipt,state=status,messageId=result.get('id'),reason=result.get('reason')))
        accepted = status in ('queued', 'taken', 'started')
        return {'scope':'project', 'routedSelection':selection, 'selection':selection,
                'deliveryStatus':status, 'agentMessageId':result.get('id'),
                'text': (f"Sent to {row['client']} · {row.get('title') or 'this chat'}. "
                         'It will take this message when its current turn is free; I’ll bring its reply here.'
                         if accepted else result.get('reason') or 'Delivery is uncertain. Check the original chat before trying again.')}
    # A lost socket reply is never repeated, even after restart.
    return once(root, operation, selection, text.strip(), deliver)
