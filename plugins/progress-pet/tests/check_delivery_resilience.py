"""Measured instruction-delivery scenarios without sending work to a real agent."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile
import threading
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/completion-pet/scripts'))
from checklist_sync import Checklists, Store

with tempfile.TemporaryDirectory(prefix='motchi-delivery-check-') as d:
    root=Path(d);alpha=root/'alpha';beta=root/'beta';alpha.mkdir();beta.mkdir()
    sync=Checklists();sent=[];count=0;wrong=0;lost=0
    def sender(chat,text):
        sent.append((chat,text));return {'text':'Accepted','chatId':chat,'turnId':'turn-'+chat}
    for project,chat in [(alpha,'alpha'),(beta,'beta')]:
        for n in range(5):
            text=f'Implement isolated outcome {n} in {chat}'
            pid=sync.propose(project,chat,text,f'op-{n}',text=text)['proposalId']
            result=sync.delivery(project,chat,pid,sender)
            wrong += result['chatId']!=chat
            duplicate=sync.delivery(project,chat,pid,sender)
            lost += duplicate!=result
            count+=1
    assert len(sent)==10
    # Simultaneous confirmations share the durable reservation and return either
    # the original receipt or an explicit still-pending response, never a retry.
    pid=sync.propose(alpha,'alpha','Concurrent instruction','concurrent',text='Concurrent instruction')['proposalId']
    def deliver():
        try:return sync.delivery(alpha,'alpha',pid,sender)
        except ValueError:return 'pending'
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:deliver(),range(4)))
    assert sum(text=='Concurrent instruction' for _,text in sent)==1
    count+=1
    # A connection can fail after the remote side accepted. Preserve that
    # uncertainty even for an OSError rather than assuming the prompt was lost.
    pid=sync.propose(alpha,'alpha','Uncertain instruction','uncertain',text='Uncertain instruction')['proposalId']
    def lost_receipt(chat,text):
        sent.append((chat,text));raise OSError('Connection dropped after writing')
    try:sync.delivery(alpha,'alpha',pid,lost_receipt)
    except OSError:pass
    saved=Store(alpha).read()['mochi']['proposals'][pid]
    assert saved['status']=='uncertain' and saved['text']=='Uncertain instruction'
    try:sync.retry_delivery(alpha,'alpha',pid,sender);raise AssertionError('Uncertain delivery replayed')
    except ValueError:pass
    assert sum(text=='Uncertain instruction' for _,text in sent)==1
    count+=1
    pid=sync.propose(beta,'beta','Known rejected instruction','rejected',text='Known rejected instruction')['proposalId']
    def rejected(*args):raise ValueError('The reviewed turn changed; nothing sent')
    try:sync.delivery(beta,'beta',pid,rejected)
    except ValueError:pass
    assert Store(beta).read()['mochi']['proposals'][pid]['status']=='notSent'
    result=sync.retry_delivery(beta,'beta',pid,sender)
    assert result['chatId']=='beta'
    count+=1
    # Restart keeps accepted receipts and unsent/uncertain instructions.
    sync.close();sync=Checklists()
    for folder,chat in [(alpha,'alpha'),(beta,'beta')]:
        for record in Store(folder).read()['mochi']['proposals'].values():
            if record['status']=='sent':
                lost += not bool(record.get('deliveryResult'))
                wrong += record['deliveryResult']['chatId']!=chat
            else:lost += not bool(record.get('text'))
    assert wrong==0 and lost==0
    report={'scenarios':count,'wrongProjectIncidents':wrong,'lostInstructionIncidents':lost,
            'scope':'Synthetic real-store delivery fixtures, including concurrency, accepted receipts, dropped responses, rejection and restart. Not a production reliability rate.'}
    sync.close();print(json.dumps(report))
