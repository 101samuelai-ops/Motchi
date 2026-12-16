"""Explicitly paired phone actions through Motchi's existing owners and receipts."""
import hashlib,io,json,os,re,sqlite3,ssl,threading,time,traceback,urllib.request,wave
from pathlib import Path


CONTEXT_WINDOW_TOKENS = 128000
_SKILLS_CACHE = (0.0, [])
_SLASH_CATALOG = [
    {'cmd': '/btw', 'desc': 'Quick side question without derailing the main thread'},
    {'cmd': '/compact', 'desc': 'Compress older turns into a concise memory memo'},
    {'cmd': '/plan', 'desc': 'Build a clear step-by-step plan before execution'},
    {'cmd': '/grill-me', 'desc': 'Align on requirements through focused questions'},
    {'cmd': '/goal', 'desc': 'Set a thorough end-to-end goal until verified'},
    {'cmd': '/teamwork', 'desc': 'Coordinate work across multiple connected agents'},
    {'cmd': '/learn', 'desc': 'Save a proven workflow or fix as a reusable skill'},
    {'cmd': '/boost', 'desc': 'Deep thinking, strategic planning & rigorous verification'},
]


def _thread_context_pct(conn, thread_key):
    try:
        from chat_tokens import count as tok_count
    except Exception:
        tok_count = lambda s: max(0, len((s or '').split()) * 4 // 3)
    try:
        memo_row = conn.execute('SELECT memo FROM chat_memory WHERE thread=?', (thread_key,)).fetchone()
        memo = memo_row[0] if memo_row and memo_row[0] else ''
        rows = conn.execute('SELECT question, answer FROM chat_turns WHERE thread=? AND superseded=0 ORDER BY seq DESC LIMIT 20', (thread_key,)).fetchall()
        total_toks = tok_count(memo) if memo else 0
        for q, a in rows:
            total_toks += tok_count(q or '') + tok_count(a or '')
        if total_toks <= 0:
            return 0
        return max(1, min(100, int(round((total_toks / CONTEXT_WINDOW_TOKENS) * 100.0))))
    except Exception:
        return 0


def _local_skills():
    now = time.monotonic()
    if _SKILLS_CACHE[0] > now:
        return list(_SKILLS_CACHE[1])
    found = {}
    for root in (Path.home()/'.agents/skills', Path.home()/'.gemini/config/skills', Path.home()/'.codex/skills'):
        if not root.is_dir(): continue
        try:
            for d in sorted(root.iterdir()):
                sm = d / 'SKILL.md'
                if not d.is_dir() or not sm.is_file(): continue
                if d.name in found: continue
                desc = ''
                try:
                    head = sm.read_text(encoding='utf-8', errors='ignore')[:800]
                    m = re.search(r'(?m)^description:\s*(.+)$', head)
                    if m: desc = m.group(1).strip().strip('"\'')[:120]
                except OSError: pass
                found[d.name] = {'name': d.name, 'description': desc}
        except OSError: pass
    items = sorted(found.values(), key=lambda x: x['name'].lower())[:40]
    globals()['_SKILLS_CACHE'] = (now + 60.0, items)
    return list(items)


def _is_live_unavailable(text):
    t = (text or '').lower()
    return (not t.strip()
            or 'live answer connection is taking too long' in t
            or 'live answer connection is unavailable' in t
            or 'standalone enquiries currently support codex only' in t)


def _gemini_fallback(question, context_note=''):
    """Fast proxy-aware Gemini fallback when local Codex discussion is unavailable/slow."""
    import provider_access
    env = provider_access.environment()
    key = env.get('GEMINI_API_KEY') or ''
    if not key:
        return None
    proxy = env.get('https_proxy') or env.get('HTTPS_PROXY') or env.get('http_proxy')
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({'https': proxy, 'http': proxy}))
    ctx = ssl.create_default_context(cafile='/etc/ssl/cert.pem') if os.path.isfile('/etc/ssl/cert.pem') else ssl.create_default_context()
    handlers.append(urllib.request.HTTPSHandler(context=ctx))
    opener = urllib.request.build_opener(*handlers)
    prompt = ('You are Motchi, the calm assistant inside Motchi Hub. Answer concisely and honestly in the user\'s language. '
              'Never invent local file edits, tool receipts, or terminal outputs.\n')
    if context_note:
        prompt += f'Active projects summary: {context_note[:800]}\n'
    prompt += f'User: {question}'
    body = json.dumps({'contents': [{'parts': [{'text': prompt}]}]}).encode('utf-8')
    url = f'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}'
    req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json'})
    with opener.open(req, timeout=14) as resp:
        data = json.loads(resp.read().decode('utf-8'))
    parts = (((data.get('candidates') or [{}])[0].get('content') or {}).get('parts') or [])
    reply = ''.join(p.get('text', '') for p in parts).strip()
    return reply[:12000] if reply else None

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
        snap=self.bridge.snapshot()
        rows=[]
        for item in snap['items'][:100]:
            if not item.get('hudMessageTarget'):continue
            rows.append({'id':item['id'],'title':item.get('title','Chat'),'agent':item.get('agentName','Agent'),
                'status':item.get('status'),'reply':item.get('agentReply'),
                'questions':[{k:q.get(k) for k in ('id','question','options','canReply','deliveryStatus')}
                             for q in item.get('questions',[]) if q.get('source')=='hud'],
                'needsNativeApproval':bool(item.get('approvals'))})
        from hud_context import limits_answer, agent_connections
        agents=[]
        try:
            ac=agent_connections()
            for aid,info in ac.items():
                if not isinstance(info,dict):continue
                agents.append({'id':aid,'name':info.get('name',aid),'ready':bool(info.get('ready')),'method':info.get('method','unconnected'),'notice':info.get('notice','')})
            agents.sort(key=lambda a:(0 if a['ready'] else 1, a['name']))
        except Exception:pass
        credit={}
        try:
            from credit_status import credit_status
            credit=credit_status() or {}
        except Exception:pass
        projects_summary=[]
        seen_proj=set()
        for item in snap.get('items',[])[:60]:
            pid=item.get('projectId') or item.get('id')
            if pid in seen_proj:continue
            seen_proj.add(pid)
            prog=item.get('progress') or {}
            projects_summary.append({'id':item['id'],'title':item.get('title','Project'),'agent':item.get('agentName','Agent'),
                'status':item.get('status','idle'),'completed':prog.get('completed',0),'total':prog.get('total',0),'percent':prog.get('percent',0)})
        general_turns=[]
        general_ctx_pct=0
        recent_chats=[]
        meta_by_thread={}
        try:
            chat=getattr(self.bridge,'chat',None)
            if chat and chat.store:
                tkey=chat.store.thread_key('general')
                with chat.store.connect() as conn:
                    general_ctx_pct=_thread_context_pct(conn, tkey)
                    trows=conn.execute('SELECT id,request,question,answer,status,created FROM chat_turns WHERE thread=? AND superseded=0 ORDER BY seq DESC LIMIT 25',(tkey,)).fetchall()
                    for tr in reversed(trows):
                        general_turns.append({'id':tr['id'],'operationId':tr['request'] or '','question':tr['question'] or '','answer':tr['answer'] or '','status':tr['status'] or 'done','created':tr['created']})
                    mrows=conn.execute('SELECT thread,title,pinned,unread,archived,project_id,updated FROM chat_meta WHERE archived=0 ORDER BY pinned DESC, updated DESC LIMIT 40').fetchall()
                    for mr in mrows:
                        tid=mr['thread']
                        meta_by_thread[tid]=dict(mr)
                        if tid in (tkey, 'general') or tid.startswith('project-group:'):
                            continue
                        recent_chats.append({
                            'id': tid,
                            'title': mr['title'] or ('Chat ' + tid[:8]),
                            'projectId': mr['project_id'] or '',
                            'pinned': bool(mr['pinned']),
                            'unread': bool(mr['unread']),
                            'contextPct': _thread_context_pct(conn, tid),
                            'updated': mr['updated'] or 0,
                        })
        except Exception:pass
        project_folders=[]
        seen_pf=set()
        for item in snap.get('items',[])[:60]:
            pid=item.get('projectId') or item.get('id')
            if not pid or pid in seen_pf: continue
            seen_pf.add(pid)
            gthread='project-group:' + pid
            m=meta_by_thread.get(gthread, {})
            if m.get('archived'): continue
            prog=item.get('progress') or {}
            ctx_pct=0
            try:
                chat=getattr(self.bridge,'chat',None)
                if chat and chat.store:
                    with chat.store.connect() as conn:
                        ctx_pct=_thread_context_pct(conn, gthread)
            except Exception: pass
            project_folders.append({
                'id': pid,
                'name': m.get('title') or item.get('title','Project'),
                'path': item.get('cwd',''),
                'groupThreadId': gthread,
                'pinned': bool(m.get('pinned')),
                'unread': bool(m.get('unread')),
                'contextPct': ctx_pct,
                'status': item.get('status','idle'),
                'completed': prog.get('completed',0),
                'total': prog.get('total',0),
                'percent': prog.get('percent',0),
            })
        project_folders.sort(key=lambda x: (0 if x['pinned'] else 1, x['name'].lower()))
        orchestra={'teams':[],'planes':[]}
        try:
            import agent_store
            pdb=agent_store.default_root()/'projects.sqlite3'
            if pdb.is_file():
                pc=sqlite3.connect(f'file:{pdb}?mode=ro',uri=True)
                pc.row_factory=sqlite3.Row
                mailboxes={}
                for mb in pc.execute('SELECT id,agent FROM agent_mailboxes'):
                    mailboxes[mb['id']]=mb['agent']
                for tr in pc.execute('SELECT project,id,data FROM orchestra_teams LIMIT 20'):
                    try:data=json.loads(tr['data'])
                    except Exception:data={}
                    orchestra['teams'].append({'id':tr['id'],'project':tr['project'],'name':data.get('name',tr['id']),'purpose':data.get('purpose',''),'roles':data.get('roles',{}),'agents':data.get('agents',[])})
                for pr in pc.execute('SELECT id,sender,recipient,body,reply_to,depth,status,created FROM paper_planes ORDER BY created DESC LIMIT 16'):
                    snd=mailboxes.get(pr['sender'],pr['sender'] or '')
                    rcp=mailboxes.get(pr['recipient'],pr['recipient'] or '')
                    snd_lbl=snd.split(':',1)[-1][:10] if snd.startswith('mailbox:') else snd
                    rcp_lbl=rcp.split(':',1)[-1][:10] if rcp.startswith('mailbox:') else rcp
                    direction='up' if (pr['reply_to'] or (pr['depth'] or 0)>0) else 'down'
                    orchestra['planes'].append({'id':pr['id'],'from':snd_lbl or 'Agent','to':rcp_lbl or 'Agent','summary':(pr['body'] or '').strip().replace('\n',' ')[:140],'status':pr['status'] or 'sent','direction':direction,'created':pr['created']})
                pc.close()
        except Exception:pass
        return {'starts':[{k:r[k] for k in ('id','client','title')} for r in self.starts()],'chats':rows,'projectsSummary':projects_summary[:20],'projectFolders':project_folders[:24],'recentChats':recent_chats[:30],'generalTurns':general_turns,'generalContextPct':general_ctx_pct,'agents':agents[:24],'credit':credit,'orchestra':orchestra,'slashActions':_SLASH_CATALOG,'skills':_local_skills(),'notices':list(adapter.notices),'limits':limits_answer('show remaining quota')['text'],'at':time.time()}

    def history(self, thread='', limit=30):
        chat=getattr(self.bridge,'chat',None)
        if not chat or not chat.store:
            return {'thread':thread,'contextPct':0,'turns':[]}
        tkey=chat.store.thread_key(thread or 'general')
        limit=max(1,min(60,int(limit or 30)))
        with chat.store.connect() as conn:
            ctx_pct=_thread_context_pct(conn, tkey)
            rows=conn.execute('SELECT id,request,question,answer,status,created FROM chat_turns WHERE thread=? AND superseded=0 ORDER BY seq DESC LIMIT ?',(tkey,limit)).fetchall()
        turns=[{'id':r['id'],'operationId':r['request'] or '','question':r['question'] or '','answer':r['answer'] or '','status':r['status'] or 'done','created':r['created']} for r in reversed(rows)]
        return {'thread':tkey,'contextPct':ctx_pct,'turns':turns}

    def chat_action(self, body, permitted):
        permitted()
        chat=getattr(self.bridge,'chat',None)
        if not chat or not chat.store:
            raise ValueError('Chat store unavailable on Mac.')
        action=str(body.get('action') or '').strip().lower()
        thread=str(body.get('thread') or '').strip()
        title=body.get('title')
        project_id=body.get('projectId')
        import uuid as _uuid
        if action=='new_chat':
            new_id='chat-' + _uuid.uuid4().hex[:12]
            lbl=(str(title).strip()[:80] if title else 'New Chat')
            meta=chat.store.set_meta(new_id, title=lbl, project_id=str(project_id or ''))
            return {'ok':True,'action':action,'thread':new_id,'meta':meta}
        if not thread:
            raise ValueError('Select a chat or project folder first.')
        tkey=chat.store.thread_key(thread)
        if action=='rename':
            new_title=str(title or '').strip()[:120]
            if not new_title: raise ValueError('Enter a name.')
            meta=chat.store.set_meta(tkey, title=new_title)
            return {'ok':True,'action':action,'thread':tkey,'meta':meta}
        if action=='pin':
            cur=chat.store.meta(tkey)
            val=body.get('value') if 'value' in body else (not bool(cur.get('pinned')))
            meta=chat.store.set_meta(tkey, pinned=bool(val))
            return {'ok':True,'action':action,'thread':tkey,'meta':meta}
        if action=='unread':
            cur=chat.store.meta(tkey)
            val=body.get('value') if 'value' in body else (not bool(cur.get('unread')))
            meta=chat.store.set_meta(tkey, unread=bool(val))
            return {'ok':True,'action':action,'thread':tkey,'meta':meta}
        if action=='archive':
            meta=chat.store.set_meta(tkey, archived=True)
            return {'ok':True,'action':action,'thread':tkey,'meta':meta}
        if action=='delete':
            chat.store.clear(tkey)
            with chat.store.connect() as conn:
                conn.execute('DELETE FROM chat_meta WHERE thread=?',(tkey,))
            return {'ok':True,'action':action,'thread':tkey}
        if action=='fork':
            cur=chat.store.meta(tkey)
            new_id='fork-' + _uuid.uuid4().hex[:12]
            ftitle=(str(title).strip()[:100] if title else (cur.get('title') or 'Chat') + ' (Fork)')
            pid=str(project_id) if project_id is not None else str(cur.get('projectId') or '')
            chat.store.branch(tkey, new_id, title=ftitle, project_id=pid)
            return {'ok':True,'action':action,'thread':new_id,'title':ftitle,'projectId':pid}
        if action=='split':
            cur=chat.store.meta(tkey)
            new_id='split-' + _uuid.uuid4().hex[:12]
            stitle=(str(title).strip()[:100] if title else (cur.get('title') or 'Chat') + ' (Split)')
            pid=str(project_id) if project_id is not None else str(cur.get('projectId') or '')
            meta=chat.store.set_meta(new_id, title=stitle, project_id=pid)
            return {'ok':True,'action':action,'thread':new_id,'title':stitle,'projectId':pid,'meta':meta}
        raise ValueError(f'Unsupported chat action: {action}')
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
        try:
            from chat_attachments import strip_internal_fields
            body = strip_internal_fields(body)
        except ImportError:
            body = {k: v for k, v in (body or {}).items() if not str(k).startswith('_')}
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
                    sel = body.get('selection') or None
                    thread_id = str(body.get('thread') or '').strip()
                    project_id = str(body.get('projectId') or '').strip()
                    answer_text = ''
                    answer_source = 'motchi'
                    if not sel and not thread_id and not bundle['items'] and not text.lstrip().startswith('/'):
                        try:
                            local = self.bridge.local_answer({'title':'General chat','cwd':str(self.bridge.project),'progress':{}}, text)
                            if local is not None:
                                answer_text = local
                        except Exception:
                            pass
                    if not answer_text:
                        if getattr(self.bridge, 'discuss_result', None) and (not sel or thread_id):
                            req = {'text': text, 'operationId': operation, '_permitted': permitted}
                            if thread_id:
                                req['thread'] = thread_id
                                if project_id: req['projectId'] = project_id
                            else:
                                req['conversationScope'] = 'open'
                            if body.get('attachments'): req['attachments'] = body.get('attachments')
                            dr = self.bridge.discuss_result(req)
                            answer_text = (dr or {}).get('text', '')
                        else:
                            kwargs = {'permitted': permitted}
                            if bundle['items']: kwargs['attachments'] = bundle
                            answer_text = self.bridge.ask(sel, text, **kwargs)
                    if _is_live_unavailable(answer_text) and not bundle['items']:
                        try:
                            ctx_titles = ', '.join(i.get('title','') for i in self.bridge.snapshot().get('items',[])[:6] if i.get('title'))
                            fb = _gemini_fallback(text, ctx_titles)
                            if fb:
                                answer_text = fb
                                answer_source = 'gemini-fallback'
                        except Exception as fb_err:
                            with open(self.root / 'phone-control-errors.log', 'a', encoding='utf-8') as lf:
                                lf.write(f'{time.time():.0f} gemini fallback err: {fb_err}\n')
                    result = {'text': answer_text, 'operation': operation, 'source': answer_source, 'thread': thread_id}
                else:
                    item=self.bridge.resolve(body.get('selection'));permitted()
                    if kind=='answer':result={'text':adapter.reply(item['id'],body.get('questionId'),dispatch_text)}
                    else:
                        if item.get('questions') or item.get('approvals'):raise ValueError('Resolve this chat’s pending question or approval before sending a follow-up.')
                        from agent_conversation import send
                        result=send(adapter,self.root,operation,item['id'],dispatch_text,item['cwd'])
            except ValueError as error:state='failed';result={'text':str(error),'operation':operation}
            except Exception:
                with open(self.root / 'phone-control-errors.log', 'a', encoding='utf-8') as lf:
                    lf.write(f'{time.time():.0f} op={operation}:\n{traceback.format_exc()}\n')
                state='uncertain';result={'text':'Delivery was not confirmed. Check this chat; the action will not be retried automatically.','operation':operation}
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
