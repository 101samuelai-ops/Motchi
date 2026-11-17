"""Motchi's presentation of HUD questions and agent-message receipts.

The HUD retains delivery ownership. No permission decisions or automatic retries.
"""
import copy
import hashlib
import json
from pathlib import Path
import socket
import threading
import time


def stamp(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Conversation:
    def __init__(self, root=None, transport=None, clock=time.time, agent_store=None):
        self.root = Path(root or Path.home()/'Library/Application Support/Mochi/agent-hud')
        from agent_store import default_root
        self.agent_store = agent_store
        self.agent_store_root = Path(root)/'agents' if root is not None else default_root()
        self.transport = transport or self.request
        self.clock = clock
        self.lock = threading.RLock()
        self.cards, self.sessions, self.replies = [], [], []
        self.answers, self.receipts, self.receipt_targets, self.receipt_reasons = {}, {}, {}, {}
        self.connected_at = 0
        self.started_at = self.clock()
        self.presented, self.completed = [], []
        self.notices = []
        try:
            saved_notices=json.loads((self.root/'motchi-notices.json').read_text())
            self.notices=[n for n in saved_notices if isinstance(n,dict) and isinstance(n.get('id'),str)][-100:]
        except (OSError,ValueError,TypeError):pass
        try:
            saved=json.loads((self.root/'motchi-question-receipts.json').read_text())
            self.answers=saved.get('answers',{})
            self.receipts={k:('uncertain' if status=='sending' else status) for k,status in saved.get('receipts',{}).items()}
            self.receipt_targets=saved.get('targets',{})
            self.receipt_reasons=saved.get('reasons',{})
        except (OSError,ValueError,TypeError,AttributeError):pass
        self.outbox=[]
        self.stopped = threading.Event()
        self.thread = None
        self.messages_thread = None
        self.message_cursor = 0

    def request(self, body):
        with socket.socket(socket.AF_UNIX) as stream:
            stream.settimeout(25 if body.get('action')=='messages' else 2)
            stream.connect(str(self.root/'motchi-conversation.sock'))
            stream.sendall(json.dumps(body, ensure_ascii=False).encode()+b'\n')
            raw = stream.makefile('rb').readline(2_000_001)
        if len(raw)>2_000_000 or not raw.endswith(b'\n'):
            raise OSError('Incomplete HUD reply; check delivery before trying again.')
        try:result=json.loads(raw)
        except ValueError:raise OSError('HUD delivery receipt was incomplete.') from None
        if not isinstance(result,dict):raise OSError('HUD delivery receipt was incomplete.')
        if result.get('uncertain'):raise OSError('The original client did not confirm answer delivery.')
        if result.get('error'):raise ValueError(result['error'])
        return result

    def start(self):
        def run():
            while not self.stopped.is_set():
                try:self.refresh()
                except (OSError, ValueError, TypeError, KeyError, AttributeError):pass
                self.stopped.wait(.8)
        self.thread=threading.Thread(target=run,daemon=True,name='motchi-hud-conversation')
        self.thread.start()
        def messages():
            while not self.stopped.is_set():
                try:self.refresh_messages()
                except (OSError, ValueError, TypeError, KeyError, AttributeError):pass
                self.stopped.wait(5)
        self.messages_thread=threading.Thread(target=messages,daemon=True,name='motchi-hud-message-receipts')
        self.messages_thread.start()
        return self

    def refresh_messages(self):
        # A slow original sender must not stall question import/ownership leases.
        from agent_conversation import read_messages, save_message
        pending=[r for r in read_messages(self) if r.get('messageId') and r.get('state') in ('queued','taken','started','uncertain')]
        if not pending:return
        start=self.message_cursor%len(pending)
        batch=(pending[start:]+pending[:start])[:4]
        self.message_cursor=(start+len(batch))%len(pending)
        for row in batch:
            if self.stopped.is_set():return
            try:
                receipt=self.transport({'action':'messages','method':'get_message','arguments':{'id':row['messageId']}})
                if receipt.get('id') not in (None,row['messageId']):continue
                if receipt.get('state'):
                    row.update(state=receipt['state'],reason=receipt.get('reason'))
                    row.update({key:receipt[key] for key in ('turnId','turnEvidence','completionEvidence','to','endedAt') if key in receipt})
                    save_message(self,row['operation'],row)
            except (OSError,ValueError):pass

    def refresh(self):
        data=self.transport({'action':'snapshot'})
        from agent_conversation import read_messages
        outbox=read_messages(self)
        with self.lock:
            self.outbox=outbox
            self.cards=[c for c in data.get('questions',[])[:100] if self.valid_card(c)]
            self.sessions=[s for s in data.get('sessions',[])[:100] if isinstance(s,dict)]
            self.replies=[r for r in data.get('replies',[])[:64] if isinstance(r,dict)]
            notices={n['id']:n for n in self.notices}
            for event in data.get('notices',[])[:100]:
                if not isinstance(event,dict) or not isinstance(event.get('id'),str):continue
                kind=event.get('kind')
                labels={'quota-exhaustion':'Allowance running low','quota-reset':'Allowance reset',
                        'reset-credits':'Credits updated','sign-in-needed':'Account needs attention','hooks-review-needed':'Connection needs review'}
                if kind not in labels:continue
                details=[]
                used=event.get('usedPercent')
                if type(used) in (int,float) and 0<=used<=100:details.append(f'{100-used:g}% remaining')
                if isinstance(event.get('resetAt'),str):details.append('Reset '+event['resetAt'][:80])
                message=str(event.get('message') or labels[kind])
                if details:message+=' · '+' · '.join(details)
                notices[event['id']]={'id':event['id'],'kind':kind,'agentSource':str(event.get('source',''))[:80],
                    'islandAlert':event.get('islandAlert') is not False,
                    'agentName':str(event.get('source','Agent')).capitalize()[:80],
                    'title':str(event.get('title') or labels[kind])[:200],
                    'message':message[:2000],
                    'at':self._time(event.get('at')),'session':event.get('sessionId')}
            updated=sorted(notices.values(),key=lambda n:n.get('at',0))[-100:]
            if updated!=self.notices:
                self.root.mkdir(parents=True,exist_ok=True)
                path=self.root/'motchi-notices.json';temp=path.with_suffix('.tmp')
                temp.write_text(json.dumps(updated,ensure_ascii=False));temp.chmod(0o600);temp.replace(path)
                self.notices=updated
            for event in data.get('completions',[]):
                key=event.get('source','')+':'+event.get('sessionId','')+':'+event.get('turnId','')
                if event.get('turnId') and self._time(event.get('at'))>=self.started_at and not any(
                        r.get('key')==key or (r.get('text') and
                        (r.get('source'),r.get('session'),r.get('turn'))==
                        (event.get('source'),event.get('sessionId'),event.get('turnId'))) for r in self.replies):
                    self.replies.append({'key':key,'session':event['sessionId'],'source':event['source'],'turn':event['turnId'],'text':event.get('message') or 'This agent finished its turn. Open the chat for its full result.','at':self._time(event.get('at'))})
            self.connected_at=self.clock()
            changed=False
            for delivery in (data.get('deliveries') or []):
                for key,target in self.receipt_targets.items():
                    if (delivery.get('id')==target.get('id') and delivery.get('source')==target.get('source') and
                            delivery.get('sessionId')==target.get('sessionId')):
                        status={'confirmed':'sent','failed':'delivery-failed','uncertain':'uncertain'}.get(delivery.get('state'))
                        if status and status!=self.receipts.get(key):self.receipts[key]=status;changed=True
                        reason=delivery.get('reason')
                        if isinstance(reason,str) and reason!=self.receipt_reasons.get(key):self.receipt_reasons[key]=reason[:500];changed=True
            live={stamp(c) for c in self.cards}
            # Preserve the user's wording through a missing card, a restart or
            # an uncertain handoff. Only confirmed delivery releases that copy.
            retained={k:v for k,v in self.answers.items() if self.receipts.get(k)!='sent' and
                      (k in live or self.receipts.get(k) in ('sending','queued','uncertain','failed','delivery-failed'))}
            if retained!=self.answers:self.answers=retained;changed=True
            if changed:self.save()

    @staticmethod
    def valid_card(card):
        return (isinstance(card,dict) and card.get('kind')=='question' and
                all(isinstance(card.get(k),str) and card[k] for k in ('id','source','sessionId')) and
                isinstance(card.get('questions'),list) and 0<len(card['questions'])<=20 and
                all(isinstance(q,dict) and isinstance(q.get('question'),str) and q['question'] and
                    isinstance(q.get('answerKey'),str) and q['answerKey'] and
                    isinstance(q.get('options',[]),list) and
                    all(isinstance(o,dict) and isinstance(o.get('label'),str) for o in q.get('options',[]))
                    for q in card['questions']) and
                len({q['answerKey'] for q in card['questions']})==len(card['questions']))

    def ready(self, requests=(), completed=(), notices=()):
        with self.lock:
            if not self.connected_at or self.clock()-self.connected_at>3:return
            if not all(isinstance(v,(list,tuple)) for v in (requests,completed,notices)):return
            self.root.mkdir(parents=True,exist_ok=True)
            path=self.root/'motchi-conversation-owner.json'
            temporary=path.with_suffix('.tmp')
            temporary.write_text(json.dumps({'expires':self.clock()+3,'owner':'motchi',
                'requests':[r for r in self.presented if r in requests],
                'completed':[r for r in self.completed if r in completed],
                'notices':[n['id'] for n in self.notices if n['id'] in notices]}))
            temporary.chmod(0o600);temporary.replace(path)

    def merge(self, items):
        with self.lock:
            if not self.connected_at or self.clock()-self.connected_at>3:return
            self.presented, self.completed = [], []
            sessions={(s.get('source'),s['id']):s for s in self.sessions if isinstance(s.get('id'),str)}
            def target(source, session, cwd=None):
                row=sessions.get((source,session),{})
                cwd=cwd or row.get('cwd')
                if not isinstance(cwd,str) or not Path(cwd).is_dir():return None
                identity=session if source=='codex' else 'hud:'+source+':'+session
                item=items.setdefault(identity,{'id':identity,'threadId':session if source=='codex' else None,
                    'cwd':cwd,'title':row.get('title') or Path(cwd).name,'status':'idle','updatedAt':0,'questions':[],'approvals':[]})
                if Path(item['cwd']).resolve()!=Path(cwd).resolve():return None
                item['agentName']=row.get('vendorName') or {'codex':'Codex','claude':'Claude Code','antigravity':'Antigravity'}.get(source,source)
                item['agentSource']=source
                return item
            for row in self.sessions:
                item=target(row.get('source',''),row.get('id',''))
                if item is not None:
                    item['hudMessageTarget']=True
                    if not item.get('managedCodex') and not item.get('activity'):
                        item['status']='active' if row.get('state') in ('running','active') else item.get('status','idle')
            for card in self.cards:
                if card.get('kind')!='question':continue
                item=target(card.get('source',''),card.get('sessionId',''),card.get('cwd'))
                if item is None:continue
                fingerprint=stamp(card)
                # Keep the original HUD action available for unsupported requests.
                if card.get('answersQuestion') is True:self.presented.append(card['id'])
                for index,q in enumerate(card.get('questions',[])):
                    if not isinstance(q.get('question'),str) or not isinstance(q.get('answerKey'),str):continue
                    # Replace only identical observer questions, never unrelated/live owners.
                    item['questions']=[old for old in item.get('questions',[]) if not (
                        old.get('source')=='local' and old.get('canReply') is False and
                        (old.get('question')==q['question'] or any(e.get('question')==q['question'] for e in old.get('entries',[]))))]
                    if q['answerKey'] in self.answers.get(fingerprint,{}) and self.receipts.get(fingerprint) in (None,'sent'):continue
                    item.setdefault('questions',[]).append({'id':'hud-question:'+fingerprint+':'+str(index),
                        'hudRequestId':card['id'],'hudAnswerKey':q['answerKey'],
                        'question':q['question'],'options':[o['label'] for o in q.get('options',[]) if isinstance(o.get('label'),str)],
                        'canReply':card.get('answersQuestion') is True and self.receipts.get(fingerprint) not in ('sending','queued','uncertain','sent','delivery-failed'),
                        'source':'hud','agentName':item['agentName'],'createdAt':self._time(card.get('createdAt')),
                        'deliveryStatus':self.receipts.get(fingerprint),'multiSelect':q.get('multiSelect',False)})
                item['status']='waitingOnInput'
            latest={}
            for reply in self.replies:
                key=(reply.get('source'),reply.get('session'))
                if key not in latest or reply.get('at',0)>latest[key].get('at',0):latest[key]=reply
            for reply in latest.values():
                item=target(reply.get('source',''),reply.get('session',''))
                if item is not None and reply.get('text'):
                    item['agentReply']=dict(reply,agentName=item['agentName'])
                    self.completed.append(reply['key'])
                    if reply.get('at',0)>=self.started_at:item['managedReplyKey']='hud-reply:'+str(reply['key'])
            for message in self.outbox:
                item=target(message.get('source',''),message.get('session',''),message.get('cwd'))
                if item is None:continue
                state=message.get('state','uncertain')
                label={'queued':'Message queued for this agent.','taken':'The agent has taken your message.',
                    'started':'The agent is working on your message.','done':'The agent finished this message.',
                    'replied':'The agent replied.','refused':'The agent could not accept this message.',
                    'expired':'This queued message expired.','uncertain':'Delivery is uncertain. Check the original chat before resending.'}.get(state,state)
                item.setdefault('agentReceipts',[]).append({'key':'message:'+message['operation'],'status':state,
                    'text':label+(' '+str(message['reason']) if message.get('reason') else '')+'\n\n'+message['text']})
            messages={'queued':'Answer submitted. Waiting for the original agent to confirm delivery.',
                'sent':'The original agent confirmed receiving your answer.',
                'failed':'The answer was not submitted. Your answer is saved; review the question before trying again.',
                'uncertain':'Delivery was not confirmed. The agent may already have received your answer. Your saved answer stays here; you can review a new follow-up in Motchi.',
                'delivery-failed':'The original agent reported that delivery failed. Your answer stays here; you can review a new follow-up in Motchi.'}
            for key,receipt in self.receipt_targets.items():
                status=self.receipts.get(key)
                if status not in messages:continue
                item=target(receipt['source'],receipt['sessionId'],receipt.get('cwd'))
                if item is not None:
                    drafts=[]
                    for index,q in enumerate(receipt.get('questions',[])):
                        answer=self.answers.get(key,{}).get(q.get('answerKey'),{})
                        wording=', '.join(answer.get('selected',[])+([answer['custom']] if answer.get('custom') else []))
                        if wording:drafts.append({'questionId':'hud-question:'+key+':'+str(index),'question':q.get('question',''),'text':wording})
                    reason=self.receipt_reasons.get(key) if status in ('failed','delivery-failed','uncertain') else None
                    item.setdefault('agentReceipts',[]).append({'key':key,'kind':'question','status':status,
                        'text':messages[status]+(' '+reason if reason else ''),'drafts':drafts})

    @staticmethod
    def _time(value):
        try:
            from datetime import datetime
            return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()
        except (ValueError,AttributeError):return 0

    def save(self):
        self.root.mkdir(parents=True,exist_ok=True)
        path=self.root/'motchi-question-receipts.json';temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps({'answers':dict(list(self.answers.items())[-100:]),'receipts':dict(list(self.receipts.items())[-200:]),'targets':dict(list(self.receipt_targets.items())[-200:]),'reasons':dict(list(self.receipt_reasons.items())[-200:])},ensure_ascii=False))
        temp.chmod(0o600);temp.replace(path)

    def reply(self, selection, question_id, text):
        if not isinstance(text,str) or not 1<=len(text.strip())<=3000:raise ValueError('Enter an answer of 1–3,000 characters.')
        self.refresh()
        with self.lock:
            try:_,fingerprint,index=question_id.split(':');index=int(index)
            except (ValueError,AttributeError):raise ValueError('Refresh this question.') from None
            card=next((c for c in self.cards if stamp(c)==fingerprint),None)
            if not card or card.get('kind')!='question' or card.get('answersQuestion') is not True:
                raise ValueError('This question changed or its original connection is no longer available.')
            owner=card['sessionId'] if card['source']=='codex' else 'hud:'+card['source']+':'+card['sessionId']
            if selection!=owner:raise ValueError('This answer belongs to a different agent chat.')
            if self.receipts.get(fingerprint) in ('sending','queued','uncertain','sent','delivery-failed'):
                raise ValueError('This answer was already sent or delivery is uncertain. It stays saved here; use a new follow-up instead of resubmitting this request.')
            questions=card['questions']
            if not 0<=index<len(questions):raise ValueError('Refresh this question.')
            q=questions[index];labels=[o['label'] for o in q.get('options',[])]
            answers=self.answers.setdefault(fingerprint,{})
            answers[q['answerKey']]={'selected':[text.strip()]} if text.strip() in labels else {'custom':text.strip()}
            self.save()
            if any(q['answerKey'] not in answers for q in questions):
                return 'Answer kept for this request. Please answer the remaining question before it is sent.'
            self.receipts[fingerprint]='sending'
            self.receipt_targets[fingerprint]={k:copy.deepcopy(card.get(k)) for k in ('id','source','sessionId','cwd','questions')}
            self.save()
            body={'action':'answer','expected':copy.deepcopy(card),'answers':copy.deepcopy(answers)}
            try:
                result=self.transport(body)
                if not isinstance(result,dict) or result.get('accepted') is not True:
                    raise OSError('The original agent did not confirm delivery.')
            except ValueError as error:
                self.receipts[fingerprint]='failed';self.receipt_reasons[fingerprint]=str(error)[:500];self.save();raise
            except OSError:
                self.receipts[fingerprint]='uncertain';self.save();raise OSError('Delivery was not confirmed. Your answer stays saved in Motchi and will not be resent automatically.') from None
            self.receipts[fingerprint]='queued'
            self.save()
            self.cards=[c for c in self.cards if stamp(c)!=fingerprint]
            return 'Answer submitted to the original question connection. Waiting for the agent to confirm delivery.'

    def close(self):
        self.stopped.set()
        if self.thread:self.thread.join(timeout=2.5)
        (self.root/'motchi-conversation-owner.json').unlink(missing_ok=True)
