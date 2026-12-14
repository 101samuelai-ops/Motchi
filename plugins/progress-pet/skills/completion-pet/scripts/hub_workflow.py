"""Persisted developer/reviewer/fix/verifier handoffs through existing paper planes.

A stage advances only on a recipient-bound report and an unchanged checkpoint.
The original developer owns writes. Delivery/idle notifications never advance it.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid
from agent_store import state
from agent_mailbox import Mailbox, MailboxUnavailable
from hub_routing import Routing

ROLES={'planning':'planning','development':'coding','fix':'coding','review':'review','verification':'testing'}

class Workflows:
    def __init__(self,store):
        self.store=store;self.routing=Routing(store);self.mail=Mailbox(store)
        with store.connect() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS hub_workflows(id TEXT PRIMARY KEY,project TEXT,request TEXT,data TEXT,updated REAL);
            CREATE TABLE IF NOT EXISTS hub_stage_reports(token TEXT PRIMARY KEY,workflow TEXT,digest TEXT,result TEXT);
            CREATE TABLE IF NOT EXISTS hub_stage_checkpoints(token TEXT PRIMARY KEY,workflow TEXT,revision TEXT,paths TEXT);
            CREATE TABLE IF NOT EXISTS hub_review_files(workflow TEXT, revision TEXT, path TEXT, content BLOB,
                PRIMARY KEY(workflow,revision,path));''')
    def get(self,identity):
        with self.store.connect() as c:row=c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()
        if not row:raise ValueError('Workflow is unavailable.')
        return json.loads(row[0])
    def list(self,project=None):
        with self.store.connect() as c:
            rows=c.execute('SELECT data FROM hub_workflows WHERE (? IS NULL OR project=?) ORDER BY updated DESC LIMIT 60',(project,project))
            return [json.loads(r[0]) for r in rows]
    def save(self,c,row):
        c.execute('UPDATE hub_workflows SET data=?,updated=? WHERE id=?',(json.dumps(row,ensure_ascii=False),time.time(),row['id']))
    def fingerprint(self,project,paths,review_files=None):
        root=Path(self.store.project(project)['path']).resolve(strict=True)
        if not isinstance(paths,list) or len(paths)>200 or any(not isinstance(p,str) or not p or len(p)>1000 for p in paths):
            raise ValueError('Provide up to 200 project-relative changed/reviewed file paths.')
        digest=hashlib.sha256()
        for name in sorted(set(paths)):
            relative=Path(name)
            p=(root/relative).resolve()
            if relative.is_absolute() or '..' in relative.parts or '.git' in relative.parts or root not in p.parents or '.git' in p.relative_to(root).parts:
                raise ValueError('Checkpoint paths must stay within this project.')
            content = None
            if p.exists():
                if not p.is_file() or p.stat().st_size>20_000_000:
                    raise ValueError('Choose source files up to 20 MB each.')
                with p.open('rb') as source:
                    content = source.read(20_000_001)
            if content is not None and len(content)>20_000_000:
                raise ValueError('Choose source files up to 20 MB each.')
            digest.update(name.encode());digest.update(b'\0');digest.update(content if content is not None else b'<deleted>')
            if review_files is not None:
                review_files[name] = content
                if sum(len(data) for data in review_files.values() if data is not None)>32_000_000:
                    raise ValueError('Review snapshots are limited to 32 MB. Supply the files needed for this review.')
        # Include all tracked edits, index and HEAD; two different worktrees are never conflated.
        for args in (['rev-parse','HEAD'],['diff','--no-ext-diff','--no-textconv','HEAD','--','.']):
            try:
                result=subprocess.run(['git','-C',str(root),*args],capture_output=True,timeout=8)
                if result.returncode==0:digest.update(result.stdout)
            except (OSError,subprocess.TimeoutExpired):raise ValueError('Could not verify the current project version.') from None
        digest.update(str(root).encode())
        return digest.hexdigest()
    def start(self,args):
        identity=state.text(args.get('id'),'workflow id',200);project=args['project'];text=state.text(args.get('text'),'task',6000)
        paths=args.get('paths',[]);revision=self.fingerprint(project,paths)
        team=args.get('orchestra')
        request_data={k:args.get(k) for k in ('project','text','acceptance','paths','target','agent','newClient')}
        if team: request_data['orchestra']=team['id']
        request=state.digest(request_data)
        with self.store.connect() as c:old=c.execute('SELECT * FROM hub_workflows WHERE id=?',(identity,)).fetchone()
        if old:
            if old['request']!=request:raise ValueError('Workflow identity conflict.')
            return self.tick(identity,args)
        participants={}
        for role in (('planning','coding','review','testing') if team else ('coding','review','testing')):
            if role=='coding' and args.get('newClient'):
                client=args['newClient'];folder=self.store.project(project)['path']
                target=dict(kind='native',id='new:'+client+':'+folder,agent=client,project=project,label='New '+client+' chat',newSession=True,folder=folder)
                if not self.routing.new_target_available(target,args):
                    return dict(status='unavailable',role=role,reason=client+' has no Paper Plane new-chat connection for this exact folder. Nothing was sent.')
                participants[role]=target;continue
            assigned=team['roles'][role] if team else args.get('agent') if role=='coding' else None
            route=self.routing.resolve(project,text,role=role,agent=assigned,
                target=args.get('target') if role=='coding' else None,sessions=args.get('sessions',()),
                legacy=(args.get('legacySettings') or {}).get('agentRoles'), use_named=role=='coding' and not team)
            if route['status']=='ready': participants[role]=route['target']
            elif team: participants[role]={'kind':'unresolved','agent':assigned,'project':project}
            else: return {**route,'role':role,'reason':role+': '+route['reason']}
        if participants['review']['agent']==participants['coding']['agent']:
            return {'status':'needs_choice','reason':'Assign a dedicated reviewer different from the developer. Nothing was sent.'}
        profiles=self.routing.settings()['roleProfiles']
        role_instructions={role:profiles[role] for role in participants if profiles[role]['promptEnabled']}
        phase='planning' if team else 'development'
        row=dict(id=identity,project=project,text=text,acceptance=state.text(args.get('acceptance') or text,'acceptance criteria',6000),paths=paths,participants=participants,phase=phase,
            roleInstructions=role_instructions,wakeAuthorized=bool(args.get('wakeAuthorized')),
            round=0,step=0,token=uuid.uuid4().hex,status='pending',target=participants[ROLES[phase]],revision=revision,history=[],issue='')
        if team: row['orchestra']={key:team[key] for key in ('id','name','purpose')}
        with self.store.connect() as c:
            if c.execute('SELECT 1 FROM hub_workflows WHERE project=? AND json_extract(data,\'$.status\') NOT IN (\'completed\',\'cancelled\',\'blocked\')',(project,)).fetchone():
                return {'status':'unavailable','reason':'This project already has a workflow. Add instructions to its developer or finish it first.'}
            c.execute('INSERT INTO hub_workflows VALUES(?,?,?,?,?)',(identity,project,request,json.dumps(row),time.time()))
        return self.tick(identity,args)
    @staticmethod
    def sender(row):return dict(project_id=row['project'],agent_id='motchi',conversation_id='workflow:'+row['id'],run_id='coordinator')
    def handoff(self,row):
        root=self.store.project(row['project'])['path'];phase=row['phase']
        rules=('Plan the task without changing project files. Report a concrete implementation plan, acceptance checks, and any blocker.' if phase=='planning' else
               'Implement the task; preserve unrelated edits. You are the sole writer for this workflow. Stop writing before reporting ready.' if phase=='development' else
               'Fix the review/verification findings. Preserve unrelated edits. You remain the original developer and sole writer. Stop writing before reporting ready.' if phase=='fix' else
               'Read and review only; do not edit project files. Report changes_requested with concrete findings, or passed.' if phase=='review' else
               'Verify the acceptance criteria and run relevant checks without editing source. Report passed only with actual test evidence; otherwise failed.')
        paths=[]
        for path in row['paths']:
            if sum(len(p) for p in paths)+len(path)>1200:break
            paths.append(path)
        payload={k:row[k] for k in ('id','project','phase','token','revision')}
        if row.get('orchestra'): payload['team']=row['orchestra']
        payload.update(acceptance=row['acceptance'][:1500],paths=paths,omittedPaths=len(row['paths'])-len(paths),text=row['text'][:2500],taskTruncated=len(row['text'])>2500,
            project_path=root,previous_reports=[{**h,'summary':h['summary'][:600],'evidence':[e[:200] for e in h['evidence'][:2]]} for h in row['history'][-2:]])
        header=('Motchi Paper Plane · '+phase+'\n'+rules+'\n'
            'Use the exact folder/checkpoint below. Read only relevant files/diffs; return concise findings with file:line references and actual test evidence. '
            'No full transcript/repository dump. Preserve native permissions and check pending user additions at safe boundaries. '
            'Full task/paths: get_workflows. Different worktrees do not share uncommitted changes.\n'
            'If publish_plan is available, report your stage checklist at the start and update it as steps change. Use the exact stage context and actual delivery receipt if known.\n'
            'At a stable boundary: workflow_checkpoint(paths), then report_workflow_stage(checkpoint, outcome, summary, evidence), using workflow_id/stage_token below and your mailbox identity. '
            'Motchi sends the next Paper Plane automatically; do not duplicate it. For native MCP reports, conversation_id is the destination session and run_id is stage_token.\n'
            'Without those tools, end the native final answer with MOTCHI_STAGE_REPORT on its own line, followed by JSON '
            '{"stage_token":"token below","outcome":"ready|passed|changes_requested|failed|blocked","paths":["file"],'
            '"revision":"supplied checkpoint for review/verification","summary":"findings","evidence":["file:line or test/result"]}.\n')
        if row.get('reviewSnapshot') and phase in ('review','verification'):
            header += ('Use read_review_snapshot with the exact stage context to list files or read UTF-8 text from '
                       'the pinned revision. If this client lacks the tool, use the granted project folder and verify the checkpoint.\n')
        header=self.routing.with_role_prompt(ROLES[phase],header,row.get('roleInstructions',{}))
        def packet():
            return header+json.dumps(payload,ensure_ascii=False)
        if len(packet())>8000:
            # Preserve the full task in the workflow record and exact stage metadata
            # in the plane. Trim only the bounded excerpts in this envelope.
            payload.update(previous_reports=[],paths=[],omittedPaths=len(row['paths']),
                           acceptance=row['acceptance'][:450],text=row['text'][:450],
                           taskTruncated=len(row['text'])>450)
        if len(packet())>8000:
            payload.update(acceptance='',text='',taskTruncated=True)
        return packet()

    def tick(self,identity,args=None):
        row=self.get(identity);args=args or {}
        if row['status'] in ('pending','waiting','queued_native','awaiting_report'):
            try:
                self.store.project(row['project'])
            except ValueError:
                return row
            sender=self.sender(row)
            if not self.mail.renew(sender): self.mail.open(sender)
        if row['status']=='queued_native':
            with self.store.connect() as c:
                receipt=c.execute('SELECT receipt FROM workbench_queue WHERE id=?',(row.get('operation'),)).fetchone()
            if receipt:self.native_receipt(row['operation'],json.loads(receipt[0]))
            return self.get(identity)
        if row['status']=='awaiting_report' and row['target']['kind']=='mailbox':
            return self.record_mail_delivery(row)
        if row['status'] not in ('pending','waiting'):return row
        target=row['target']
        operation='workflow:'+row['token']
        if target['kind']=='mailbox':
            sender_id=self.mail.identity(self.sender(row))[0]
            with self.store.connect() as c:
                committed=c.execute('SELECT * FROM paper_planes WHERE project=? AND sender=? AND recipient=? AND operation=?',
                                    (row['project'],sender_id,target['id'],operation)).fetchone()
                if committed:
                    current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()[0])
                    if current['token']==row['token'] and current['status'] in ('pending','waiting'):
                        current.update(status='awaiting_report',receipt=dict(committed),operation=operation,issue='')
                        self.save(c,current)
                    return current
        unresolved=target['kind']=='unresolved'
        route=(dict(status='ready') if self.routing.new_target_available(target,args) else
               dict(status='unavailable',reason='The original new-chat connection is unavailable. Nothing was sent.')) if target.get('newSession') else self.routing.resolve(
               row['project'],row['text'],role=ROLES[row['phase']],target=None if unresolved else target,
               agent=target['agent'],use_named=False,
               sessions=args.get('sessions',()),legacy=(args.get('legacySettings') or {}).get('agentRoles'))
        if route['status']!='ready':
            with self.store.connect() as c:
                current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()[0])
                if current['token']!=row['token'] or current['status'] not in ('pending','waiting'):return current
                row.update(status='waiting',issue=route['reason']);self.save(c,row)
            return row
        if unresolved:
            with self.store.connect() as c:
                current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()[0])
                if current['token']!=row['token'] or current['status'] not in ('pending','waiting') or current['target']!=target:
                    return current
                target=route['target']
                row['target']=target
                row['participants'][ROLES[row['phase']]]=target
                self.save(c,row)
        body=self.handoff(row)
        if len(body)>8000:
            with self.store.connect() as c:
                current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()[0])
                if current['token']!=row['token'] or current['status'] not in ('pending','waiting'):return current
                row.update(status='blocked',issue='The role prompt and required workflow details exceed the Paper Plane limit.')
                self.save(c,row)
            return row
        if target['kind']=='native':
            # Persist a normal outbox draft; the existing native owner claims it once.
            from workbench import Workbench
            self.routing.remember(operation,row['project'],body,target['agent'],ROLES[row['phase']],target,explicit=True)
            Workbench(self.store).call('draft',dict(id=operation,text=body,target=target))
            status='queued_native';receipt={}
        else:
            sender=self.sender(row);self.mail.open(sender)
            try:
                receipt=self.mail.send({**sender,'operation_id':operation,'to':target['id'],'text':body})
                if row.get('wakeAuthorized') and receipt.get('status')=='queued':
                    from agent_wake import AgentWake
                    AgentWake(self.store).enroll(receipt['id'],'authorized_workflow',authorized_by=identity)
            except MailboxUnavailable as error:
                with self.store.connect() as c:
                    current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()[0])
                    if current['token']==row['token'] and current['status'] in ('pending','waiting'):
                        current.update(status='waiting',issue=str(error));self.save(c,current)
                return current
            status='awaiting_report'
        with self.store.connect() as c:
            current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()[0])
            if current['token']!=row['token'] or current['status'] not in ('pending','waiting'):return current
            row.update(status=status,receipt=receipt,operation=operation,issue='');self.save(c,row)
        self.routing.announce(operation,'sent',row['text'][:120],target['agent'],ROLES[row['phase']],{'workflow':identity,'phase':row['phase'],'receipt':receipt or {'state':'pending'}})
        self.routing.announce(identity,'monitoring',row['text'][:120],target['agent'],'workflow',{'workflow':identity})
        return row

    def record_mail_delivery(self, row):
        sender = self.mail.identity(self.sender(row))[0]
        with self.store.connect() as c:
            receipt = c.execute('SELECT id,status FROM paper_planes WHERE project=? AND sender=? AND recipient=? AND operation=?',
                                (row['project'],sender,row['target']['id'],row['operation'])).fetchone()
            if receipt and receipt['status'] != row.get('receipt', {}).get('status'):
                current = json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(row['id'],)).fetchone()[0])
                if current.get('operation') == row['operation'] and current['status'] == 'awaiting_report':
                    current['receipt'] = {**current['receipt'], **dict(receipt)}
                    self.save(c,current)
                return current
        return row
    def bind_started(self,operation,receipt):
        """Bind a one-time native start receipt; subsequent fixes reuse that chat."""
        if receipt.get('state')!='started' or not receipt.get('id') or not receipt.get('sessionId'):return
        with self.store.connect() as c:
            saved=c.execute("SELECT data FROM hub_workflows WHERE json_extract(data,'$.operation')=?",(operation,)).fetchone()
            if not saved:return
            row=json.loads(saved[0]);target=row['target']
            if not target.get('newSession'):return
            queued=c.execute('SELECT status,receipt FROM workbench_queue WHERE id=?',(operation,)).fetchone()
            if not queued or queued['status']!='dispatching':raise ValueError('New chat was not claimed by its original owner.')
            target={k:v for k,v in target.items() if k not in ('newSession','folder')}
            target.update(id=state.text(receipt['sessionId'],'session id',200),label=row['target']['agent']+' · workflow developer')
            row['target']=target;row['participants']['coding']=target
            c.execute('UPDATE workbench_queue SET target=? WHERE id=?',(json.dumps(target),operation))
            c.execute('UPDATE hub_tasks SET target=? WHERE operation=?',(json.dumps(dict(target,explicit=True)),operation))
            self.save(c,row)
    def authorize(self,row,args):
        target=row['target']
        if row['project']!=args.get('project_id') or row['token']!=args.get('stage_token') or target['agent']!=args.get('agent_id'):
            raise ValueError('This stage belongs to another project, agent or generation.')
        if target['kind']=='mailbox':
            if self.mail.identity(args)[0]!=target['id']:raise ValueError('This stage belongs to another conversation/run.')
        elif args.get('conversation_id')!=target['id'] or args.get('run_id')!=row['token']:
            raise ValueError('Native stage identity does not match the exact destination.')
        if row['status'] not in ('awaiting_report','queued_native'):raise ValueError('This stage is not accepting reports.')
    def checkpoint(self,args):
        row=self.get(args['workflow_id']);self.authorize(row,args)
        paths=sorted(set(row['paths']+args.get('paths',[])));revision=self.fingerprint(row['project'],paths)
        if row['phase'] in ('review','verification') and (paths!=row['paths'] or revision!=row['revision']):
            self.stale_review(row)
            raise ValueError('Files changed during review/verification. Return to the developer; do not approve stale code.')
        with self.store.connect() as c:
            c.execute('INSERT OR REPLACE INTO hub_stage_checkpoints VALUES(?,?,?,?)',(row['token'],row['id'],revision,json.dumps(paths)))
        return {'revision':revision,'paths':paths,'project_path':self.store.project(row['project'])['path']}

    def read_review_snapshot(self, args):
        with self.store.connect() as c:
            saved = c.execute('SELECT data FROM hub_workflows WHERE id=?', (args['workflow_id'],)).fetchone()
            if not saved:
                raise ValueError('Workflow is unavailable.')
            row = json.loads(saved[0])
            self.authorize(row, args)
            if row['phase'] not in ('review', 'verification') or not row.get('reviewSnapshot'):
                raise ValueError('This stage has no pinned review snapshot.')
            key = (row['id'], row['reviewSnapshot'])
            result = {'revision': row['reviewSnapshot']}
            if 'path' not in args:
                result['files'] = [dict(file) for file in c.execute(
                    'SELECT path,length(content) AS bytes FROM hub_review_files WHERE workflow=? AND revision=? ORDER BY path', key)]
                return result
            path = state.text(args['path'], 'review file path', 1000)
            file = c.execute('SELECT content FROM hub_review_files WHERE workflow=? AND revision=? AND path=?',
                             (*key, path)).fetchone()
            if file is None:
                raise ValueError('That file is outside this review snapshot.')
            result.update(path=path, deleted=file['content'] is None)
            if file['content'] is None:
                return result
            start = args.get('offset', 0)
            if type(start) is not int or start < 0:
                raise ValueError('Use a nonnegative text offset.')
            try:
                text = file['content'].decode('utf-8')
            except UnicodeDecodeError:
                raise ValueError('This file requires a client with direct folder access.') from None
            if '\0' in text:
                raise ValueError('This file requires a client with direct folder access.')
            end = min(start + 12_000, len(text))
            result.update(text=text[start:end], offset=start, next_offset=end if end<len(text) else None)
            return result
    def stale_review(self,row):
        """An actual reviewer boundary found a stale version; only its writer restarts."""
        with self.store.connect() as c:
            current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(row['id'],)).fetchone()[0])
            if current['token']!=row['token'] or current['status'] not in ('awaiting_report','queued_native'):return
            current['history'].append(dict(phase=current['phase'],agent=current['target']['agent'],outcome='changes_requested',
                summary='The shared files changed during review. Reconcile pending additions and create a fresh checkpoint before review.',
                evidence=['Checkpoint mismatch; no stale approval accepted.'],revision=current['revision']))
            current.update(phase='fix',target=current['participants']['coding'],round=current['round']+1,
                step=current['step']+1,token=uuid.uuid4().hex,status='pending',issue='Shared files changed; original developer must reconcile them.')
            if current['round']>3:current.update(status='blocked',issue='Three repair rounds reached. User review is required.')
            self.save(c,current)
    def report(self,args):
        token=state.text(args.get('stage_token'),'stage token',200);digest=state.digest(args)
        with self.store.connect() as c:old=c.execute('SELECT * FROM hub_stage_reports WHERE token=?',(token,)).fetchone()
        if old:
            if old['digest']!=digest:raise ValueError('Stage report identity conflict.')
            return self.get(old['workflow'])
        row=self.get(args['workflow_id']);self.authorize(row,args)
        outcome=args.get('outcome');allowed={'planning':('ready','blocked'),'development':('ready','blocked'),'fix':('ready','blocked'),
            'review':('passed','changes_requested','blocked'),'verification':('passed','failed','blocked')}[row['phase']]
        if outcome not in allowed:raise ValueError('Choose a valid result for this stage.')
        summary=state.text(args.get('summary'),'stage summary',1500);evidence=args.get('evidence')
        if not isinstance(evidence,list) or not 1<=len(evidence)<=8 or any(not isinstance(e,str) or not e or len(e)>500 for e in evidence):
            raise ValueError('Provide 1–8 concrete file/test evidence entries, each under 500 characters.')
        with self.store.connect() as c:check=c.execute('SELECT * FROM hub_stage_checkpoints WHERE token=?',(token,)).fetchone()
        review_files = {} if row.get('orchestra') and row['phase'] in ('development','fix') and outcome=='ready' else None
        if not check or args.get('checkpoint')!=check['revision']:
            raise ValueError('The checkpoint is missing or files changed. Recheck the actual files before reporting.')
        paths=json.loads(check['paths'])
        fingerprint=self.fingerprint(row['project'],paths) if review_files is None else self.fingerprint(row['project'],paths,review_files)
        if fingerprint!=check['revision']:
            raise ValueError('The checkpoint is missing or files changed. Recheck the actual files before reporting.')
        if review_files is not None:
            row['reviewSnapshot'] = check['revision']
        history={'phase':row['phase'],'agent':row['target']['agent'],'outcome':outcome,'summary':summary,'evidence':evidence,'revision':check['revision']}
        row['history'].append(history);row['paths']=json.loads(check['paths']);row['revision']=check['revision']
        if outcome=='blocked':row.update(status='blocked',issue=summary)
        elif row['phase']=='verification' and outcome=='passed':row.update(status='completed',issue='')
        else:
            phase='development' if row['phase']=='planning' else 'fix' if outcome in ('changes_requested','failed') else 'review' if row['phase'] in ('development','fix') else 'verification'
            if phase=='fix':row['round']+=1
            if row['round']>3:row.update(status='blocked',issue='Three repair rounds reached. User review is required before further work.')
            else:row.update(phase=phase,target=row['participants'][ROLES[phase]],step=row['step']+1,token=uuid.uuid4().hex,status='pending',issue='')
        with self.store.connect() as c:
            current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(row['id'],)).fetchone()[0])
            if current['token']!=token:raise ValueError('Another report already advanced this stage.')
            if current['status'] not in ('awaiting_report','queued_native'):raise ValueError('Workflow cancelled or no longer active.')
            if review_files is not None:
                c.executemany('INSERT OR IGNORE INTO hub_review_files VALUES(?,?,?,?)',
                              ((row['id'],check['revision'],path,content) for path,content in review_files.items()))
            c.execute('INSERT INTO hub_stage_reports VALUES(?,?,?,?)',(token,row['id'],digest,json.dumps(history)));self.save(c,row)
        if row['status']=='completed':self.routing.announce(row['id'],'finished',row['text'][:120],row['target']['agent'],'workflow',{'workflow':row['id'],'verification':history})
        return self.tick(row['id'])
    def native_receipt(self,operation,receipt):
        row=next((r for r in self.list() if r.get('operation')==operation and r['status']=='queued_native'),None)
        if not row:return
        target=row['target'];observed=receipt.get('turnEvidence') or {}
        valid=(receipt.get('state')=='done' and observed.get('kind')=='transcript/turn-ended' and bool(receipt.get('id')) and bool(receipt.get('turnId')) and
            observed.get('messageId')==receipt['id'] and observed.get('turnId')==receipt['turnId'] and
            all(observed.get('to',{}).get(k)==receipt.get('to',{}).get(k)==v for k,v in [('client',target['agent']),('sessionId',target['id'])]))
        if not valid:return
        with self.store.connect() as c:binding=c.execute('SELECT * FROM hub_delivery_bindings WHERE operation=?',(operation,)).fetchone()
        if not binding or binding['receipt_id']!=receipt['id'] or binding['turn_id']!=receipt['turnId']:return
        answer=receipt.get('answer') or ''
        try:
            if not isinstance(answer,str) or answer.count('MOTCHI_STAGE_REPORT')!=1:raise ValueError('The agent turn ended without a structured stage report. The workflow is waiting; no stage was inferred from idle.')
            encoded=answer.split('MOTCHI_STAGE_REPORT',1)[1].strip()
            if encoded.startswith('```'):encoded=encoded.split('\n',1)[1].rsplit('```',1)[0].strip()
            report=json.loads(encoded)
            if report.get('stage_token')!=row['token']:raise ValueError('The returned stage token does not match.')
            if row['phase'] in ('review','verification') and report.get('revision')!=row['revision']:raise ValueError('The report does not name the reviewed version.')
            context=dict(project_id=row['project'],agent_id=target['agent'],conversation_id=target['id'],run_id=row['token'],workflow_id=row['id'],stage_token=row['token'])
            checkpoint=self.checkpoint({**context,'paths':report.get('paths',[])})
            return self.report({**context,'checkpoint':checkpoint['revision'],'outcome':report.get('outcome'),
                'summary':report.get('summary'),'evidence':report.get('evidence')})
        except (ValueError,TypeError,KeyError) as error:
            with self.store.connect() as c:
                current=json.loads(c.execute('SELECT data FROM hub_workflows WHERE id=?',(row['id'],)).fetchone()[0])
                if current['token']==row['token']:
                    current['issue']=str(error)[:500];self.save(c,current)

    def cancel(self,identity):
        with self.store.connect() as c:
            fetched = c.execute('SELECT data FROM hub_workflows WHERE id=?',(identity,)).fetchone()
            if not fetched:
                raise ValueError('Unknown workflow.')
            row=json.loads(fetched[0])
            if row['status']=='completed':return row
            row.update(status='cancelled',issue='Further handoffs stopped. Already delivered agent work retains its original owner.');self.save(c,row)
            c.execute("UPDATE workbench_queue SET status='cancelled' WHERE id=? AND status='draft'",('workflow:'+row['token'],)) if c.execute("SELECT 1 FROM sqlite_master WHERE name='workbench_queue'").fetchone() else None
        return row
