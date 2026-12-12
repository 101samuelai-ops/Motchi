"""Explicitly paired phone actions through Motchi's existing owners and receipts."""
import hashlib,io,json,re,sqlite3,threading,time,wave
from pathlib import Path

class PhoneControl:
    def __init__(self,bridge,root):
        self.bridge=bridge;self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.lock=threading.RLock();self.slots=threading.BoundedSemaphore(4)
        self.voice_slot=threading.BoundedSemaphore(1);self.voice_attempts={};self.voice_active=False
        path=self.root/'phone-control.sqlite3';self.db=sqlite3.connect(path,check_same_thread=False);path.chmod(0o600)
        self.db.execute('CREATE TABLE IF NOT EXISTS operations (id TEXT PRIMARY KEY, device TEXT, fingerprint TEXT, state TEXT, result TEXT, at REAL)')
        self.db.execute("UPDATE operations SET state='uncertain',result=? WHERE state='working'",(json.dumps({'text':'The Mac restarted before delivery was confirmed. This action will not be retried automatically.'}),));self.db.commit()
    def starts(self):
        data=self.bridge.hud_conversation.transport({'action':'messages','method':'list_sessions','arguments':{}})
        rows=[]
        for client,offer in data.get('startFolders',{}).items():
            for folder in offer.get('folders',[])[:30]:
                key=hashlib.sha256((client+'\0'+folder).encode()).hexdigest()
                rows.append({'id':'new:'+key,'client':client,'folder':folder,'title':Path(folder).name})
        return rows[:100]
    def state(self):
        adapter=self.bridge.hud_conversation
        adapter.refresh()
        rows=[]
        for item in self.bridge.snapshot()['items'][:100]:
            if not item.get('hudMessageTarget'):continue
            rows.append({'id':item['id'],'title':item.get('title','Chat'),'agent':item.get('agentName','Agent'),
                'status':item.get('status'),'reply':item.get('agentReply'),
                'questions':[{k:q.get(k) for k in ('id','question','options','canReply','deliveryStatus')}
                             for q in item.get('questions',[]) if q.get('source')=='hud'],
                'needsNativeApproval':bool(item.get('approvals'))})
        from hud_context import limits_answer
        return {'starts':[{k:r[k] for k in ('id','client','title')} for r in self.starts()],'chats':rows,'notices':list(adapter.notices),'limits':limits_answer('show remaining quota')['text'],'at':time.time()}
    def result(self,identity,operation,seal_missing=False):
        if not isinstance(operation,str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,100}',operation):raise ValueError('Invalid operation.')
        with self.lock,self.db:
            if seal_missing and not self.db.execute('SELECT id FROM operations WHERE id=?',(operation,)).fetchone():
                # Close a never-enqueued ID so a delayed POST cannot execute later.
                self.db.execute('INSERT INTO operations VALUES (?,?,?,?,?,?)',(operation,identity,'closed','not-submitted',json.dumps({'text':'This action did not reach the queue. Its operation ID is now closed; you can review and send a new action.'}),time.time()))
            row=self.db.execute('SELECT state,result FROM operations WHERE id=? AND device=?',(operation,identity)).fetchone()
        if not row:raise ValueError('This phone has no matching operation.')
        return {'operation':operation,'state':row[0],'result':json.loads(row[1]) if row[1] else None}
    def submit(self,identity,body,permitted):
        from chat_attachments import agent_dispatch_text, normalize_attachments
        operation=body.get('operation');kind=body.get('kind');text='' if body.get('text') is None else body.get('text')
        if not isinstance(operation,str) or not re.fullmatch(r'[a-zA-Z0-9-]{8,100}',operation):raise ValueError('Invalid operation.')
        if kind not in ('send','answer','discuss','start'):raise ValueError('Choose Send, Reply or Ask Motchi. Permissions stay with their original owner.')
        bundle=normalize_attachments(body.get('attachments'),profile='phone')
        if not isinstance(text,str) or len(text.strip())>3000 or (not bundle['items'] and not text.strip()):raise ValueError('Enter 1–3,000 characters.')
        dispatch_text=agent_dispatch_text(text,bundle,max_chars=3000) if (kind!='discuss' and bundle['items']) else text
        payload={k:body.get(k) for k in ('kind','selection','questionId','text')}
        if bundle['digest']:payload['attachmentsDigest']=bundle['digest']
        fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
        with self.lock,self.db:
            old=self.db.execute('SELECT device,fingerprint FROM operations WHERE id=?',(operation,)).fetchone()
            if old:
                if old!=(identity,fingerprint):raise ValueError('This operation belongs to different content.')
                return self.result(identity,operation)
            if self.db.execute('SELECT count(*) FROM operations WHERE device=? AND at>?',(identity,time.time()-60)).fetchone()[0]>=12:raise ValueError('Please wait before sending more requests.')
            if not self.slots.acquire(blocking=False):raise ValueError('Other phone actions are still finishing.')
            self.db.execute('INSERT INTO operations VALUES (?,?,?,?,?,?)',(operation,identity,fingerprint,'working',None,time.time()))
        def run():
            state='done'
            try:
                permitted()
                adapter=self.bridge.hud_conversation
                if kind=='start':
                    target=next((r for r in self.starts() if r['id']==body.get('selection')),None)
                    if not target:raise ValueError('This new-chat destination is no longer offered.')
                    from agent_conversation import start
                    permitted();result=start(adapter,self.root,operation,target['client'],dispatch_text,target['folder'])
                elif kind=='discuss':
                    # Explicit discussion never dispatches a literal task automatically.
                    kwargs={'permitted':permitted}
                    if bundle['items']:kwargs['attachments']=bundle
                    result={'text':self.bridge.ask(body.get('selection') or None,text,**kwargs)}
                else:
                    item=self.bridge.resolve(body.get('selection'));permitted()
                    if kind=='answer':result={'text':adapter.reply(item['id'],body.get('questionId'),dispatch_text)}
                    else:
                        if item.get('questions') or item.get('approvals'):raise ValueError('Resolve this chat’s pending question or approval before sending a follow-up.')
                        from agent_conversation import send
                        result=send(adapter,self.root,operation,item['id'],dispatch_text,item['cwd'])
            except ValueError as error:state='failed';result={'text':str(error)}
            except Exception:state='uncertain';result={'text':'Delivery was not confirmed. Check this chat; the action will not be retried automatically.'}
            finally:self.slots.release()
            with self.lock,self.db:self.db.execute('UPDATE operations SET state=?,result=? WHERE id=?',(state,json.dumps(result,ensure_ascii=False),operation))
        threading.Thread(target=run,daemon=True,name='motchi-phone-action').start()
        return self.result(identity,operation)

    def transcribe(self,identity,audio,permitted):
        """Explicit uploaded phone audio only; never toggles capture or sends work.

        Use the already-installed offline Qwen engine, independently of any cloud
        provider selection. Audio lives only in memory and Qwen's private temporary
        WAV, removed by its context manager. Revocation is checked during inference.
        """
        permitted()
        if not isinstance(audio,bytes) or not 44<len(audio)<=1920044:raise ValueError('Record up to 60 seconds.')
        try:
            with wave.open(io.BytesIO(audio),'rb') as recording:
                frames=recording.getnframes()
                if (recording.getnchannels(),recording.getsampwidth(),recording.getframerate(),recording.getcomptype())!=(1,2,16000,'NONE') or not 1600<=frames<=960000:
                    raise ValueError('Record mono 16kHz PCM audio, between 0.1 and 60 seconds.')
                if len(recording.readframes(frames))!=frames*2:raise ValueError('Recording was incomplete. Please record again.')
        except (wave.Error,EOFError):raise ValueError('Recording could not be read. Please record again.') from None
        now=time.monotonic()
        with self.lock:
            self.voice_attempts={key:[t for t in times if now-t<60] for key,times in self.voice_attempts.items() if any(now-t<60 for t in times)}
            recent=self.voice_attempts.setdefault(identity,[])
            if len(recent)>=6:raise ValueError('Please wait a minute before recording again.')
            if not self.voice_slot.acquire(blocking=False):raise ValueError('Another recording is being transcribed. Please wait.')
            recent.append(now);self.voice_active=True
        try:
            portal=getattr(self.bridge,'android_portal',None)
            if portal is None or not getattr(portal,'qwen',None):raise ValueError('Local speech is unavailable on the Mac. Typing still works.')
            deadline=time.monotonic()+15
            while not portal.speech_lock.acquire(timeout=.2):
                permitted()
                if time.monotonic()>deadline:raise ValueError('The Mac speech engine is busy. Try again shortly.')
            try:permitted();text=portal.qwen.recognize(audio,permitted=permitted)
            finally:portal.speech_lock.release()
            permitted()
            if not text or not text.strip():raise ValueError('No speech recognized. Record again or type your message.')
            return text.strip()[:3000]
        finally:
            with self.lock:self.voice_active=False;self.voice_slot.release()
