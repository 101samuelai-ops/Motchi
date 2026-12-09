"""Durable local conversations. Model context is data; action receipts stay elsewhere."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid


class GenerationStopped(RuntimeError):
    pass

class AnswerUnavailable(ValueError):
    def __init__(self,message):
        super().__init__(message);self.user_message=message


from chat_tokens import count as token_count, METHOD as TOKEN_METHOD

class TextDelta:
    """Extract only the top-level JSON text field, including split Unicode escapes."""
    def __init__(self):
        self.depth=0;self.quoted=False;self.escape=False;self.kind='';self.key=''
        self.expect_key=False;self.raw='';self.body='';self.sent='';self.found=False

    def feed(self, chunk):
        for ch in chunk:
            if self.quoted:
                if not self.escape and ch=='"':
                    self.quoted=False
                    if self.kind=='key':
                        try:self.key=json.loads('"'+self.raw+'"')
                        except ValueError:self.key=''
                    elif self.kind=='body':self.body=self.raw;self.found=True
                    self.kind='';continue
                self.raw+=ch
                if self.kind=='body':self.body=self.raw
                if self.escape:self.escape=False
                elif ch=='\\':self.escape=True
            elif ch=='"':
                self.quoted=True;self.raw='';self.escape=False
                self.kind='key' if self.depth==1 and self.expect_key else 'body' if self.depth==1 and self.key=='text' and not self.found else 'skip'
                if self.kind!='key':self.key=''
            elif ch in '{[':
                self.depth+=1
                if self.depth==1:self.expect_key=True
            elif ch in '}]':self.depth-=1
            elif self.depth==1 and ch==':':self.expect_key=False
            elif self.depth==1 and ch==',':self.expect_key=True;self.key=''
        try:decoded=json.loads('"'+self.body+'"')
        except ValueError:return ''
        if decoded and 0xD800<=ord(decoded[-1])<=0xDBFF:decoded=decoded[:-1]
        if not decoded.startswith(self.sent):return ''
        delta=decoded[len(self.sent):];self.sent=decoded;return delta


GENERAL_CHAT = 'motchi-general-chat'


def compact_command(text):
    """Return True only for an exact local /compact command."""
    return isinstance(text, str) and text.strip().casefold() == '/compact'


class ChatStore:
    def __init__(self,path,*,shared_general=False,paper_planes=None):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.shared_general = shared_general
        self.paper_planes = paper_planes
        with self.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS chat_memory(thread TEXT PRIMARY KEY,memo TEXT NOT NULL DEFAULT '',
                through_seq INTEGER NOT NULL DEFAULT 0,revision INTEGER NOT NULL DEFAULT 0,issue TEXT NOT NULL DEFAULT '');
            CREATE TABLE IF NOT EXISTS chat_turns(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE,
                thread TEXT,request TEXT,question TEXT,answer TEXT NOT NULL DEFAULT '',status TEXT,
                result TEXT NOT NULL DEFAULT '{}',replay TEXT,created REAL,heartbeat REAL,
                superseded INTEGER NOT NULL DEFAULT 0,UNIQUE(thread,request));
            CREATE INDEX IF NOT EXISTS chat_turn_thread ON chat_turns(thread,seq);
            CREATE TABLE IF NOT EXISTS chat_clears(thread TEXT PRIMARY KEY, version INTEGER NOT NULL);
            ''')
            if shared_general and c.execute("SELECT 1 FROM chat_memory WHERE thread='general'").fetchone():
                c.execute('BEGIN IMMEDIATE')
                self.recover(c)
                # The previous builds used separate General Chat IDs in the same database.
                if c.execute("SELECT 1 FROM chat_memory WHERE thread='general'").fetchone() and not c.execute(
                    "SELECT 1 FROM chat_turns WHERE thread IN ('general',?) AND status IN ('generating','stopping')",
                    (GENERAL_CHAT,)).fetchone():
                    c.execute("""UPDATE chat_turns SET request='merged:'||id WHERE thread='general'
                              AND request IN (SELECT request FROM chat_turns WHERE thread=?)""",(GENERAL_CHAT,))
                    c.execute("UPDATE chat_turns SET thread=? WHERE thread='general'",(GENERAL_CHAT,))
                    c.execute("INSERT OR IGNORE INTO chat_memory(thread) VALUES(?)",(GENERAL_CHAT,))
                    c.execute("UPDATE chat_memory SET memo='', through_seq=0, revision=revision+1, issue='' WHERE thread=?",(GENERAL_CHAT,))
                    c.execute("DELETE FROM chat_memory WHERE thread='general'")
        if os.name!='nt':self.path.chmod(0o600)

    def thread_key(self,thread):
        return GENERAL_CHAT if self.shared_general and thread=='general' else thread

    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row
        try:
            with c:yield c
        finally:c.close()

    @staticmethod
    def row(row):
        value=dict(row)
        value['result']=json.loads(value['result']);value['replay']=json.loads(value['replay']) if value['replay'] else None
        return value

    def recover(self,c):
        c.execute("UPDATE chat_turns SET status='interrupted' WHERE status IN ('generating','stopping') AND heartbeat<?",(time.time()-240,))

    def begin(self,thread,request,question,regenerate=None,*,attachments_meta=None,attachments_digest=''):
        from chat_attachments import display_question
        has_attachments=bool(attachments_meta)
        if (not isinstance(thread,str) or not thread.strip() or not isinstance(request,str) or not request.strip() or
                not isinstance(question,str) or (not has_attachments and not question.strip()) or
                len(thread)>300 or len(request)>200 or len(question)>8000):
            raise ValueError('Invalid conversation request.')
        stored_question=display_question(question,attachments_meta) if has_attachments else question
        thread=self.thread_key(thread)
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE');self.recover(c)
            old=c.execute('SELECT * FROM chat_turns WHERE thread=? AND request=?',(thread,request)).fetchone()
            if old:
                old_result=json.loads(old['result'] or '{}')
                if old['question']!=stored_question or old_result.get('_attachmentsDigest','')!=attachments_digest:
                    raise ValueError('Conversation request identity conflict.')
                return {**self.row(old),'existing':True}
            latest=c.execute('SELECT * FROM chat_turns WHERE thread=? AND superseded=0 ORDER BY seq DESC LIMIT 1',(thread,)).fetchone()
            if latest and latest['status'] in ('generating','stopping'):raise ValueError('Wait for the current Motchi answer to stop.')
            if self.shared_general and thread==GENERAL_CHAT and c.execute(
                "SELECT 1 FROM chat_turns WHERE thread='general' AND status IN ('generating','stopping')"
            ).fetchone():
                raise ValueError('Wait for the current Motchi answer to stop.')
            replay=None
            if regenerate:
                if not latest or latest['id']!=regenerate or not latest['replay'] or latest['question']!=stored_question:
                    raise ValueError('Only the latest independent answer can be regenerated. Actions are never replayed.')
                replay=latest['replay'];c.execute('UPDATE chat_turns SET superseded=1 WHERE id=?',(regenerate,))
            identity=uuid.uuid4().hex;now=time.time()
            initial_result={}
            if attachments_meta:initial_result['userAttachments']=attachments_meta
            if attachments_digest:initial_result['_attachmentsDigest']=attachments_digest
            c.execute('INSERT OR IGNORE INTO chat_memory(thread) VALUES(?)',(thread,))
            c.execute('INSERT INTO chat_turns(id,thread,request,question,status,result,replay,created,heartbeat) VALUES(?,?,?,?,?,?,?,?,?)',
                      (identity,thread,request,stored_question,'generating',json.dumps(initial_result,ensure_ascii=False),replay,now,now))
            return {**self.row(c.execute('SELECT * FROM chat_turns WHERE id=?',(identity,)).fetchone()),
                    'historyVersion':self.history_version(c,thread)}

    def check(self,identity):
        with self.connect() as c:
            row=c.execute('SELECT status FROM chat_turns WHERE id=?',(identity,)).fetchone()
            if not row or row[0]!='generating':raise GenerationStopped('Motchi answer stopped.')
            c.execute('UPDATE chat_turns SET heartbeat=? WHERE id=?',(time.time(),identity))

    def delta(self,identity,text):
        with self.connect() as c:
            updated=c.execute("UPDATE chat_turns SET answer=answer||?,heartbeat=? WHERE id=? AND status='generating'",
                              (text,time.time(),identity)).rowcount
            if not updated:raise GenerationStopped('Motchi answer stopped.')

    def stop(self,thread,identity):
        with self.connect() as c:
            row=c.execute('SELECT * FROM chat_turns WHERE id=? AND thread=?',(identity,thread)).fetchone()
            if not row:raise ValueError('This answer belongs to another conversation.')
            if row['status']=='generating':c.execute("UPDATE chat_turns SET status='stopping',heartbeat=? WHERE id=?",(time.time(),identity))
            return self.row(c.execute('SELECT * FROM chat_turns WHERE id=?',(identity,)).fetchone())

    def finish(self,identity,result,*,replay=None,status='done'):
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE');row=c.execute('SELECT * FROM chat_turns WHERE id=?',(identity,)).fetchone()
            if not row:raise ValueError('Answer no longer exists.')
            if row['status'] not in ('generating','stopping'):return self.row(row)
            if (row['status']=='stopping' or status=='stopped') and not result.get('deliveryStatus'):
                status='stopped';result={'text':row['answer'],'stopped':True}
            existing=json.loads(row['result'] or '{}')
            merged=dict(result)
            if existing.get('userAttachments') and 'userAttachments' not in merged:
                merged['userAttachments']=existing['userAttachments']
            if existing.get('_attachmentsDigest') and '_attachmentsDigest' not in merged:
                merged['_attachmentsDigest']=existing['_attachmentsDigest']
            if merged.get('deliveryStatus'):replay=None
            answer='\n\n'.join(str(merged[k]) for k in ('text','nextStep','caveat') if merged.get(k))
            c.execute('UPDATE chat_turns SET answer=?,status=?,result=?,replay=?,heartbeat=? WHERE id=?',
                      (answer,status,json.dumps(merged,ensure_ascii=False),json.dumps(replay,ensure_ascii=False) if replay else None,time.time(),identity))
            return self.row(c.execute('SELECT * FROM chat_turns WHERE id=?',(identity,)).fetchone())

    def mark_handoff(self, identity, result):
        # Persist the return address first so a crash cannot orphan a committed plane.
        with self.connect() as c:
            if not c.execute("UPDATE chat_turns SET result=? WHERE id=? AND status='generating'",
                             (json.dumps(result, ensure_ascii=False), identity)).rowcount:
                raise GenerationStopped('Motchi answer stopped.')

    def archive(self,thread,before=None,limit=100):
        thread=self.thread_key(thread)
        self.refresh_handoffs(thread)
        with self.connect() as c:
            self.recover(c)
            rows=c.execute('SELECT * FROM chat_turns WHERE thread=? AND seq<? ORDER BY seq DESC LIMIT ?',
                           (thread,before or 2**63-1,min(100,max(1,limit)))).fetchall()
            return [self.row(r) for r in reversed(rows)]

    def view(self,thread,*,agent_replies=None):
        thread=self.thread_key(thread)
        self.refresh_handoffs(thread,agent_replies=agent_replies)
        with self.connect() as c:
            self.recover(c)
            memory=c.execute('SELECT * FROM chat_memory WHERE thread=?',(thread,)).fetchone()
            rows=c.execute('SELECT * FROM chat_turns WHERE thread=? AND superseded=0 ORDER BY seq DESC LIMIT 4',(thread,)).fetchall()
            turns=[]
            for r in reversed(rows):
                row=self.row(r);row['regenerable']=bool(row.pop('replay'));row.pop('request',None)
                turns.append(row)
            return {'thread':thread,'memo':memory['memo'] if memory else '', 'revision':memory['revision'] if memory else 0,
                    'compressionIssue':memory['issue'] if memory else '', 'turns':turns,
                    'historyVersion':self.history_version(c,thread),
                    'tokenCountMethod':TOKEN_METHOD}

    def refresh_handoffs(self, thread, *, agent_replies=None):
        if self.paper_planes:
            from chat_handoff import refresh
            refresh(self, thread, agent_replies=agent_replies)

    @staticmethod
    def history_version(c,thread):
        row=c.execute('SELECT version FROM chat_clears WHERE thread=?',(thread,)).fetchone()
        return row[0] if row else 0

    def clear(self,thread,legacy_db=None):
        if not isinstance(thread,str) or not thread.strip() or len(thread)>300:
            raise ValueError('Choose a conversation to clear.')
        thread=self.thread_key(thread)
        keys=(thread,'general') if self.shared_general and thread==GENERAL_CHAT else (thread,thread)
        with self.connect() as c:
            if legacy_db and legacy_db.is_file():
                c.execute('ATTACH DATABASE ? AS legacy',(str(legacy_db),))
                has_legacy=c.execute("SELECT 1 FROM legacy.sqlite_master WHERE type='table' AND name='workbench_enquiries'").fetchone()
            else:
                has_legacy=False
            c.execute('PRAGMA secure_delete=ON')
            c.execute('BEGIN IMMEDIATE')
            self.recover(c)
            if c.execute("SELECT 1 FROM chat_turns WHERE thread IN (?,?) AND status IN ('generating','stopping')",keys).fetchone():
                raise ValueError('Wait for the current answer to finish or stop it before clearing history.')
            if has_legacy:
                c.execute('DELETE FROM legacy.workbench_enquiries WHERE thread IN (?,?)',keys)
            c.execute('DELETE FROM chat_turns WHERE thread IN (?,?)',keys)
            c.execute('DELETE FROM chat_memory WHERE thread IN (?,?)',keys)
            c.execute('INSERT INTO chat_clears VALUES(?,1) ON CONFLICT(thread) DO UPDATE SET version=version+1',(thread,))
        return self.view(thread)

    def import_legacy(self,thread,legacy_db):
        with self.connect() as c:
            c.execute('ATTACH DATABASE ? AS legacy',(str(legacy_db),))
            c.execute('BEGIN IMMEDIATE')
            if self.history_version(c,thread) or c.execute('SELECT 1 FROM chat_turns WHERE thread=?',(thread,)).fetchone():
                return
            c.execute("""INSERT OR IGNORE INTO chat_turns(id,thread,request,question,answer,status,result,created,heartbeat)
                      SELECT lower(hex(randomblob(16))),thread,'legacy:'||id,question,coalesce(answer,''),
                      CASE WHEN status='answered' THEN 'done' ELSE 'failed' END,
                      json_object('text',coalesce(answer,'')),created,created
                      FROM legacy.workbench_enquiries WHERE thread=? AND status!='thinking' ORDER BY created""",(thread,))
            if c.execute('SELECT 1 FROM chat_turns WHERE thread=?',(thread,)).fetchone():
                c.execute('INSERT OR IGNORE INTO chat_memory(thread) VALUES(?)',(thread,))

    def context(self,thread):
        self.refresh_handoffs(thread)
        with self.connect() as c:
            memory=c.execute('SELECT * FROM chat_memory WHERE thread=?',(thread,)).fetchone()
            rows=c.execute('SELECT * FROM chat_turns WHERE thread=? AND superseded=0 AND seq>? ORDER BY seq',
                           (thread,memory['through_seq'] if memory else 0)).fetchall()
            messages=[]
            # On failed compression retain originals on disk, but bound model input.
            for row in rows[-12:]:
                if row['status'] in ('generating','stopping') or json.loads(row['result']).get('deliveryStatus') == 'waiting':continue
                messages.append({'role':'user','text':row['question']})
                messages.append({'role':'assistant','text':row['answer'],'status':row['status']})
            return {'memo':memory['memo'] if memory else '', 'messages':messages,
                    'compressionIssue':memory['issue'] if memory else '', 'omittedUncompressedRounds':max(0,len(rows)-12)}

    def compact(self,thread,summarize,*,force=False):
        thread=self.thread_key(thread)
        self.refresh_handoffs(thread)
        with self.connect() as c:
            self.recover(c)
            memory=c.execute('SELECT * FROM chat_memory WHERE thread=?',(thread,)).fetchone()
            if not memory:
                return {'status':'nothing_eligible','compacted':False,'compactedTurns':0,
                        'reason':'Nothing to compact yet — start a conversation first.'}
            rows=[self.row(r) for r in c.execute('SELECT * FROM chat_turns WHERE thread=? AND superseded=0 AND seq>? ORDER BY seq',
                                               (thread,memory['through_seq']))]
        if force and any(r['status'] in ('generating','stopping') for r in rows):
            return {'status':'nothing_eligible','compacted':False,'compactedTurns':0,
                    'reason':'Wait for the current Motchi answer to finish or stop before compacting.'}
        text=memory['memo']+'\n'.join(r['question']+r['answer'] for r in rows)
        older=[r for r in rows[:-4] if r['status'] not in ('generating','stopping')]
        if not older:
            return {'status':'nothing_eligible','compacted':False,'compactedTurns':0,
                    'reason':'Nothing older to compact — recent turns are preserved.'}
        if not force and token_count(text)<=2000:
            return {'status':'nothing_eligible','compacted':False,'compactedTurns':0,
                    'reason':'Below the automatic compaction threshold.'}
        # One bounded summary call per user turn; remaining originals stay archived.
        batch=[];size=0
        for r in older:
            res=r['result'] if isinstance(r['result'],dict) else {}
            if (res.get('deliveryStatus') in ('waiting','awaiting_confirmation','needs_choice') or
                    res.get('awaitingAnswer') or isinstance(res.get('pendingFolder'),dict) or
                    isinstance(res.get('pendingRoute'),dict)):
                break
            if batch and size+len(r['question'])+len(r['answer'])>24000:break
            batch.append({k:r[k] for k in ('seq','question','answer','status')});size+=len(r['question'])+len(r['answer'])
        if not batch:
            return {'status':'nothing_eligible','compacted':False,'compactedTurns':0,
                    'reason':'Older turns contain pending handoffs or unresolved confirmations and were preserved.'}
        try:
            memo=summarize(memory['memo'],batch)
            if not isinstance(memo,str) or not memo.strip() or len(memo)>6000:raise ValueError('Invalid memo')
            cleaned=memo.strip()
            with self.connect() as c:
                updated=c.execute("UPDATE chat_memory SET memo=?,through_seq=?,revision=revision+1,issue='' WHERE thread=? AND revision=?",
                          (cleaned,batch[-1]['seq'],thread,memory['revision'])).rowcount
            if not updated:
                return {'status':'conflict','compacted':False,'compactedTurns':0,
                        'reason':'Conversation memory changed concurrently; run /compact again.'}
            return {'status':'compacted','compacted':True,'compactedTurns':len(batch),
                    'throughSeq':batch[-1]['seq'],'memo':cleaned,'revision':memory['revision']+1}
        except GenerationStopped:raise
        except Exception:
            issue='Memory compression is unavailable. Originals remain in local history; only bounded recent context was sent.'
            with self.connect() as c:c.execute('UPDATE chat_memory SET issue=? WHERE thread=?',(issue,thread))
            return {'status':'failed','compacted':False,'compactedTurns':0,'error':issue}
