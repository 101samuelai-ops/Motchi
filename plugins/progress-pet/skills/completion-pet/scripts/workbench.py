"""Private stdio workbench for the native HUD. No listener or microphone.

The HUD owns native question/message delivery. This service owns editable drafts,
cooperative MCP messages and separate read-only enquiries in the shared store.
"""
import json
from datetime import datetime, timezone
import os
import re
from pathlib import Path
import shutil
import sys
import time
import tomllib
from agent_store import AgentStore, state
from agent_mailbox import Mailbox
from agent_wake import AgentWake, capabilities as wake_capabilities
from hub_routing import Routing, explicit_agents
from orchestra import Orchestra


def enquiry_flags(directory):
    """Disable inherited tools before starting the private discussion process."""
    roots=[Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'config.toml']
    roots += [p/'.codex/config.toml' for p in [Path(directory),*Path(directory).parents]]
    flags=['-c','features.shell_tool=false','-c','features.apps=false','-c','features.plugins=false',
           '-c','features.multi_agent=false','-c','web_search="disabled"']
    for path in dict.fromkeys(roots):
        if not path.exists(): continue
        config=tomllib.loads(path.read_text(encoding='utf-8'))
        for section in [config,*config.get('profiles',{}).values()]:
            for kind in ('mcp_servers','plugins'):
                for name in section.get(kind,{}):
                    if not re.fullmatch(r'[A-Za-z0-9_@:/-]+',name):
                        raise ValueError('A configured tool name cannot be isolated by this Codex client.')
                    flags += ['-c',kind+'.'+name+'.enabled=false']
    return flags


class Workbench:
    def __init__(self, store):
        self.store = store
        self.mail = Mailbox(store)
        self.wake = AgentWake(store)
        self.routing = Routing(store)
        self.orchestra = Orchestra(store)
        with store.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS workbench_queue(id TEXT PRIMARY KEY, target TEXT,
                body TEXT, revision INTEGER, status TEXT, receipt TEXT, created REAL);
            CREATE TABLE IF NOT EXISTS workbench_enquiries(id TEXT PRIMARY KEY, thread TEXT,
                question TEXT, answer TEXT, status TEXT, created REAL);
            ''')

    def row(self, row, connection):
        if row is None: raise ValueError('This draft is unavailable.')
        result = dict(id=row['id'], target=json.loads(row['target']), text=row['body'],
                    revision=row['revision'],status=row['status'],receipt=json.loads(row['receipt']),created=row['created'])
        task=connection.execute('SELECT * FROM hub_tasks WHERE operation=?',(row['id'],)).fetchone()
        if task: result['task']={k:task[k] for k in ('title','agent','purpose','project')}
        return result

    def snapshot(self, args=None):
        args=args or {}
        self.routing.accept_legacy(args.get('legacySettings'))
        if isinstance(args.get('legacySettings'),dict):self.routing.notifications(args['legacySettings'])
        with self.store.connect() as c:
            c.execute("UPDATE workbench_enquiries SET status='failed',answer=? WHERE status='thinking' AND created<?",('The enquiry connection ended. Your question is saved; send a new enquiry when ready.',time.time()-300))
            queue = [self.row(r,c) for r in c.execute('SELECT * FROM workbench_queue ORDER BY created DESC LIMIT 80')]
            enquiries = [dict(r) for r in c.execute('SELECT * FROM workbench_enquiries ORDER BY created DESC LIMIT 60')]
            planes = [dict(r) for r in c.execute('SELECT p.*,s.agent AS from_agent,t.agent AS to_agent FROM paper_planes p JOIN agent_mailboxes s ON s.id=p.sender JOIN agent_mailboxes t ON t.id=p.recipient ORDER BY p.created DESC LIMIT 60')]
        queue=[self.refresh_receipt(r['id']) if r['target']['kind']=='mailbox' and r['status'] not in ('draft','cancelled') else r for r in queue]
        if sys.platform == 'win32':
            self.store.setting('native_status',{'at':time.time(),'platform':'Windows','host':'Motchi HUD','microphoneAvailable':False})
        from hub_workflow import Workflows
        workflows=Workflows(self.store)
        flows=[workflows.tick(row['id'],args) for row in workflows.list()]
        projects = self.store.list_projects()
        # The workbench is a user destination, never an observed agent identity.
        for p in projects: self.mail.open(self.user_route(p['id']), force_renew=False)
        mailboxes = [m for p in projects for m in self.mail.list(p['id'])]
        wake_sync = self.wake.reconcile(args)
        wake_caps = wake_capabilities(args, mailboxes=mailboxes)
        with self.store.connect() as c:
            planes = [dict(r) for r in c.execute('SELECT p.*,s.agent AS from_agent,t.agent AS to_agent FROM paper_planes p JOIN agent_mailboxes s ON s.id=p.sender JOIN agent_mailboxes t ON t.id=p.recipient ORDER BY p.created DESC LIMIT 60')]
        messages=sorted([{'id':m['id'],'source':m['agent'],'message':m['body'],'project':p['id'],'at':datetime.fromtimestamp(m['created'],timezone.utc).isoformat()} for p in projects for m in self.store.messages('companion_messages',p['id'])],key=lambda m:m['at'],reverse=True)[:60]
        # Replies addressed to the user share Motchi's passive notification feed.
        incoming=[p for p in planes if p['to_agent']=='motchi' and
                  p['recipient']==self.mail.identity(self.user_route(p['project']))[0]]
        for plane in incoming:
            if plane['status']=='queued':
                self.mail.acknowledge({**self.user_route(plane['project']),'message_id':plane['id']})
                plane['status']='received'  # Received by Motchi, not proof the user read it.
        messages += [{'id':'paper-plane:'+p['id'],'source':p['from_agent'],'message':p['body'],'project':p['project'],
                      'at':datetime.fromtimestamp(p['created'],timezone.utc).isoformat()}
                     for p in incoming]
        messages=sorted(messages+self.routing.messages(),key=lambda m:m['at'],reverse=True)[:60]
        messages=self.routing.passive_messages(messages,args.get('legacySettings') or {},args.get('notificationPolicy') or {})
        questions=[]
        for q in self.store.questions():
            try: source=self.store.question_route(q['id'])['agent']
            except ValueError: source='Connected agent'
            options=json.loads(q['options']) if isinstance(q['options'],str) else q['options']
            questions.append({**q,'source':source,'title':q.get('project_name'),
                'questions':[{'answerKey':'answer','question':q['question'],'options':[{'label':o} for o in options]}]})
        from chat_workbench import views,row_for_workbench
        from chat_coordination import inspect_agent_route
        chat_views=views(self)
        enquiries=[e for e in enquiries if e['thread'] not in chat_views]+[row_for_workbench(r) for view in chat_views.values() for r in view['turns']]
        routing_snap=self.routing.snapshot(args.get('sessions',()),(args.get('legacySettings') or {}).get('agentRoles'),args.get('startFolders'),args.get('legacySettings'))
        sessions=args.get('sessions',())
        legacy_prefs=args.get('legacySettings')
        tracked_agents=sorted(set(routing_snap.get('connectedAgents',()))|{'codex','claude','claude-desktop','cursor','copilot','antigravity','hermes','opencode'})
        agent_routes={a:inspect_agent_route(self.store,self.routing,a,sessions=sessions,preferences=legacy_prefs) for a in tracked_agents}
        return dict(chatViews=chat_views,workflows=flows,orchestraTeams=self.orchestra.list(),taskProgress=self.store.task_progress(),messages=messages, uiRequest=self.store.setting('ui_request'), queue=queue, proposals=self.store.drafts(), enquiries=enquiries, projects=projects, questions=questions,
                    mailboxes=mailboxes, planes=planes,
                    wakes=wake_sync['wakes'], wakeActions=wake_sync['wakeActions'], wakeCapabilities=wake_caps,
                    wakeSessions=self.wake.enrolled_sessions(),
                    agentRoutes=agent_routes,
                    roles=self.store.setting('workbench_roles') or {},
                    routing=routing_snap,
                    provider={'codex':bool(shutil.which('codex')), 'voice':False})

    def refresh_receipt(self, identity):
        # Resolve only the immutable claimed operation; a missing receipt never sends.
        with self.store.connect() as c:
            row=self.row(c.execute('SELECT * FROM workbench_queue WHERE id=?',(identity,)).fetchone(),c)
            if row['target']['kind']!='mailbox' or row['status'] in ('draft','cancelled'): return row
            target=row['target']; sender,_=self.mail.identity(self.user_route(target['project']))
            plane=c.execute('SELECT * FROM paper_planes WHERE operation=? AND sender=? AND recipient=? AND project=? AND body=?',
                (identity,sender,target['id'],target['project'],row['text'])).fetchone()
            if not plane: return row
            receipt=dict(plane)
            replies=c.execute('SELECT body FROM paper_planes WHERE reply_to=? AND sender=? AND recipient=? AND project=? ORDER BY created',
                (plane['id'],target['id'],sender,target['project'])).fetchall()
            if replies: receipt['answer']='\n\n'.join(r['body'] for r in replies)
            has_wake=c.execute("SELECT 1 FROM sqlite_master WHERE name='paper_plane_wakes'").fetchone()
            wake_row=c.execute('SELECT status,failure_kind,reason,recommended_action,wake_message_id,target_session,adapter,reply_plane_id FROM paper_plane_wakes WHERE plane_id=?',(plane['id'],)).fetchone() if has_wake else None
            if wake_row:
                receipt['wake']=dict(wake_row)
            c.execute('UPDATE workbench_queue SET status=?,receipt=? WHERE id=?',(plane['status'],json.dumps(receipt),identity))
        self.routing.delivery(identity,receipt)
        return {**row,'status':plane['status'],'receipt':receipt}

    @staticmethod
    def user_route(project):
        return dict(project_id=project, agent_id='motchi', conversation_id='workbench-user', run_id='user')

    def call(self, method, args):
        if method == 'snapshot': return self.snapshot(args)
        if method == 'search_github_skills':
            from github_skills import search
            return search(args.get('query'))
        if method in ('download_github_skill', 'list_downloaded_skills', 'preview_downloaded_skill'):
            import github_skills
            library = self.store.folder / 'downloaded-skills'
            if method == 'download_github_skill':
                return github_skills.download(library, args.get('url'))
            if method == 'preview_downloaded_skill':
                return github_skills.preview(library, args.get('url'))
            return github_skills.downloaded(library)
        if method in ('start_workflow','cancel_workflow'):
            from hub_workflow import Workflows
            flow=Workflows(self.store)
            return flow.start({**args,'wakeAuthorized':True}) if method=='start_workflow' else flow.cancel(args['id'])
        if method == 'configure_routing': return self.routing.configure(args)
        if method == 'save_orchestra_team': return self.orchestra.save(args)
        if method == 'generate_role_prompt':
            from role_profiles import generate_profile
            return {'prompt':generate_profile(args.get('name'),args.get('purpose'),args.get('duties'))}
        if method == 'coordinate_task':
            team, text = self.orchestra.select(
                args['project'], args.get('text', ''), explicit=bool(args.get('agent') or args.get('target') or args.get('role')))
            if team:
                flow_args = {key:value for key,value in args.items() if key not in ('role','agent','target','newClient')}
                result=self.call('start_workflow',{**flow_args,'text':text,'orchestra':team})
                return dict(status='started',workflow=result) if result.get('id') else result
            if args.get('draftOnly'): return self.call('route_task',args)
            settings=self.routing.settings()
            role=self.routing.role_for(args.get('text',''),args.get('role'),settings)
            if role=='coding' and all(settings['roles'].get(r) for r in ('review','testing')):
                result=self.call('start_workflow',args)
                return dict(status='started',workflow=result) if result.get('id') else result
            return self.call('route_task',args)
        if method == 'route_task':
            from chat_attachments import agent_dispatch_text, normalize_attachments
            identity=state.text(args.get('id'),'id',200)
            bundle=normalize_attachments(args.get('attachments'),profile='desktop')
            raw_text='' if args.get('text') is None else str(args.get('text'))
            if bundle['items']:
                text=agent_dispatch_text(raw_text,bundle,max_chars=7500)
            else:
                text=state.text(raw_text,'instruction',8000)
            self.store.project(args.get('project'))
            preferences=args.get('legacySettings') or {}
            legacy=preferences.get('agentRoles')
            settings=self.routing.settings(legacy)
            role=self.routing.role_for(text,args.get('role'),settings)
            named=explicit_agents(text,set(settings['roles'].values()))
            local_requested=args.get('agent')=='hermes' or (not args.get('agent') and
                (named=={'hermes'} or (not named and settings['roles'].get(role)=='hermes')))
            local_target=None
            if local_requested and not args.get('target'):
                from local_hermes import available
                if available(preferences) and (legacy or {}).get('hermes',{}).get('enabled') is not False:
                    local_target=dict(kind='local_hermes',id='hermes-local',project=args['project'],
                                      agent='hermes',label='Hermes · Existing desktop setup')
            if local_target:
                route=dict(status='ready',target=local_target,agent='hermes',purpose=role)
            else:
                route=self.routing.resolve(args['project'],text,role=role,agent=args.get('agent'),target=args.get('target'),
                    sessions=args.get('sessions',()),legacy=legacy)
            if route['status']!='ready':return route
            self.routing.remember(identity,args['project'],text,route['agent'],route['purpose'],route['target'],
                explicit=bool(args.get('agent') or args.get('target') or explicit_agents(text,{route['agent']})))
            draft=self.call('draft',{'id':identity,'text':text,'target':route['target']})
            return dict(status='ready',draft=draft,agent=route['agent'],purpose=route['purpose'])
        if method == 'register':
            path=state.canonical(args.get('path'))
            self.store.allow_root(path)
            project=self.store.register({'project_path':path,'project_name':Path(path).name})
            self.store.import_legacy(project['id'])
            return self.store.project(project['id'])
        if method == 'refresh_receipt': return self.refresh_receipt(args['id'])
        if method == 'wake_capabilities': return wake_capabilities(args, mailboxes=[m for p in self.store.list_projects() for m in self.mail.list(p['id'])])
        if method == 'enroll_wake': return self.wake.enroll(args.get('plane_id'), 'explicit_enrollment', authorized_by='user')
        if method in ('enroll_wake_session', 'revoke_wake_session'):
            target = (
                args.get('mailbox_id')
                or args.get('route')
                or (args if all(k in args for k in ('project_id', 'agent_id', 'conversation_id', 'run_id')) else None)
            )
            if method == 'enroll_wake_session':
                return self.wake.enroll_session(target, provenance='explicit_session', enrolled_by='user')
            return self.wake.revoke_session(target)
        if method == 'claim_wake': return self.wake.claim(args.get('plane_id'), args.get('session_id'), args.get('adapter'), args)
        if method == 'wake_receipt': return self.wake.record_receipt(args.get('plane_id'), args.get('receipt', {}), session_id=args.get('session_id'), adapter=args.get('adapter'), args=args)
        if method == 'reply':
            try:
                self.store.question_route(args['id'])
                return {**self.store.reply(args['id'],args.get('text')),'accepted':True}
            except ValueError as error:
                return {'accepted':False,'delivery':'not_submitted','error':str(error)}
        if method == 'confirm_work':
            return self.store.confirm_work(args['id'],args.get('text'),args.get('digest'))
        if method == 'discard_work':
            return self.store.discard_work(args['id'],args['project'])
        if method == 'roles':
            roles=args.get('roles')
            if not isinstance(roles,dict) or len(roles)>32: raise ValueError('Invalid roles.')
            for role, agent in roles.items():
                state.text(role,'role',120)
                if agent != '': state.text(agent,'agent',80)
            roles={key:value for key,value in roles.items() if value}
            self.store.setting('workbench_roles',roles)
            return roles
        if method == 'draft':
            from chat_attachments import agent_dispatch_text, normalize_attachments
            identity=state.text(args.get('id'),'id',200)
            bundle=normalize_attachments(args.get('attachments'),profile='desktop')
            raw_text='' if args.get('text') is None else str(args.get('text'))
            if bundle['items']:
                body=agent_dispatch_text(raw_text,bundle,max_chars=7500)
            else:
                body=state.text(raw_text,'instruction',8000)
            target=args.get('target',{})
            if target.get('kind') not in ('native','mailbox','local_hermes'): raise ValueError('Choose a connected destination.')
            state.text(target.get('id'),'destination',200)
            state.text(target.get('label'),'label',500)
            if target['kind'] in ('mailbox','local_hermes'): self.store.project(target.get('project'))
            with self.store.connect() as c:
                old=c.execute('SELECT * FROM workbench_queue WHERE id=?',(identity,)).fetchone()
                if old:
                    if old['body']!=body or json.loads(old['target'])!=target: raise ValueError('Draft identity conflict.')
                    return self.row(old,c)
                c.execute('INSERT INTO workbench_queue VALUES(?,?,?,?,?,?,?)',(identity,json.dumps(target),body,1,'draft','{}',time.time()))
                return self.row(c.execute('SELECT * FROM workbench_queue WHERE id=?',(identity,)).fetchone(),c)
        if method in ('edit','cancel','claim'):
            task=None
            profiles={}
            if str(args.get('id','')).startswith('workflow:'):
                from hub_workflow import Workflows
                stage=next((r for r in Workflows(self.store).list() if r.get('operation')==args['id']),None)
                if stage:
                    if method=='cancel':return Workflows(self.store).cancel(stage['id'])
                    if method=='edit' or stage['status']!='queued_native':
                        raise ValueError('This workflow stage cannot be edited/replayed. Send additions to its exact developer or stop its next handoffs.')
            if method=='claim':
                task=self.routing.task(args.get('id'))
                if task and not str(args['id']).startswith('workflow:'):
                    profiles=self.routing.settings()['roleProfiles']
                if task:
                    with self.store.connect() as c:
                        pending=c.execute('SELECT body FROM workbench_queue WHERE id=?',(args.get('id'),)).fetchone()
                    if pending:self.routing.validate_claim(task,pending['body'],args)
            with self.store.connect() as c:
                if method=='claim' and str(args.get('id','')).startswith('workflow:'):
                    stage=c.execute("SELECT data FROM hub_workflows WHERE json_extract(data,'$.token')=?",(args['id'][9:],)).fetchone()
                    if not stage or json.loads(stage[0])['status']!='queued_native':
                        raise ValueError('This workflow stage is cancelled or no longer active.')
                row=c.execute('SELECT * FROM workbench_queue WHERE id=?',(args.get('id'),)).fetchone()
                if not row or row['status']!='draft' or row['revision']!=args.get('revision'):
                    raise ValueError('Draft changed or was already sent. Refresh before continuing.')
                if method=='claim' and json.loads(row['target'])['kind']=='local_hermes' and not task:
                    raise ValueError('Create this task with the Personal Assistant or Hermes recipient.')
                body=state.text(args.get('text'),'instruction',8000) if method=='edit' else row['body']
                if method=='claim' and task and not str(args['id']).startswith('workflow:'):
                    body=self.routing.with_role_prompt(task['purpose'],body,profiles)
                    body=state.text(self.routing.with_plan_request(body),'task handoff',8000)
                status={'edit':'draft','cancel':'cancelled','claim':'dispatching'}[method]
                c.execute('UPDATE workbench_queue SET body=?,revision=revision+1,status=? WHERE id=?',(body,status,row['id']))
                return self.row(c.execute('SELECT * FROM workbench_queue WHERE id=?',(row['id'],)).fetchone(),c)
        if method == 'receipt':
            receipt=args.get('receipt',{})
            if not isinstance(receipt,dict) or len(json.dumps(receipt))>40000: raise ValueError('Invalid receipt.')
            status=receipt.get('state',receipt.get('status','uncertain'))
            if status not in ('queued','taken','started','done','replied','received','refused','expired','uncertain','launched'): status='uncertain'
            with self.store.connect() as c:
                pending=c.execute('SELECT status FROM workbench_queue WHERE id=?',(args.get('id'),)).fetchone()
            if not pending or pending['status'] in ('draft','cancelled'):raise ValueError('No submitted message for this receipt.')
            from hub_workflow import Workflows
            Workflows(self.store).bind_started(args['id'],receipt)
            if not self.routing.delivery(args['id'],receipt):raise ValueError('Delivery receipt or turn identity changed. The original receipt is preserved.')
            with self.store.connect() as c:
                row=c.execute('SELECT * FROM workbench_queue WHERE id=?',(args.get('id'),)).fetchone()
                if not row or row['status'] in ('draft','cancelled'): raise ValueError('No submitted message for this receipt.')
                c.execute('UPDATE workbench_queue SET status=?,receipt=? WHERE id=?',(status,json.dumps(receipt),row['id']))
                result=self.row(c.execute('SELECT * FROM workbench_queue WHERE id=?',(row['id'],)).fetchone(),c)
            from hub_workflow import Workflows
            Workflows(self.store).native_receipt(args['id'],receipt)
            return result
        if method in ('send_mailbox','send_local_hermes'):
            row=args['draft'];target=row['target']
            # Dispatch is only called by the native host after its durable claim.
            with self.store.connect() as c:
                saved=self.row(c.execute('SELECT * FROM workbench_queue WHERE id=?',(row['id'],)).fetchone(),c)
            # The native JSON bridge can round display-only float timestamps by
            # one ULP. Delivery authority is the exact persisted claim below.
            fields=('id','target','text','revision','status','receipt','task')
            if saved['status']!='dispatching' or any(saved.get(key)!=row.get(key) for key in fields):
                raise ValueError('Draft claim changed.')
            row=saved;target=saved['target']
            if method=='send_local_hermes':
                from local_hermes import start
                if target['kind']!='local_hermes' or not row.get('task'):
                    raise ValueError('Choose the saved local Hermes task.')
                project=self.store.project(target['project'])
                result=start(self.store.folder.parent,row['id'],project['path'],row['text'],task=row['text'])
                return {'state':result['deliveryStatus'],'reason':result['text']}
            if target['kind']!='mailbox':raise ValueError('Choose the saved mailbox task.')
            route=self.user_route(target['project']);self.mail.open(route)
            result=self.mail.send({**route,'operation_id':row['id'],'to':target['id'],'text':row['text']})
            if result.get('status')=='queued':
                self.wake.enroll(result['id'],'native_workbench',authorized_by=row['id'])
            return result
        if method == 'cancel_enquiry':
            from chat_workbench import cancel
            return cancel(self,args)
        if method in ('chat_archive','chat_clear','chat_compact'):
            from chat_workbench import compact, conversation_store
            chat=conversation_store(self)
            if method=='chat_compact':
                return compact(self,args)
            if method=='chat_clear':
                return chat.clear(args['thread'],self.store.db)
            return chat.archive(args['thread'],args.get('before'))
        if method == 'route_status':
            from chat_coordination import inspect_agent_route
            agent=state.text(args.get('agent'),'agent',80)
            return inspect_agent_route(self.store,self.routing,agent,project=args.get('project'),sessions=args.get('sessions',()),preferences=args.get('legacySettings'))
        if method == 'confirm_project_folder':
            from chat_workbench import conversation_store
            from chat_coordination import confirm_or_cancel_folder
            chat=conversation_store(self)
            thread=chat.thread_key(state.text(args.get('thread'),'thread',200))
            return confirm_or_cancel_folder(self.store,chat,thread,token=args.get('token'),action=args.get('action','confirm'))
        if method == 'enquire': return self.enquire(args)
        raise ValueError('Unknown workbench action.')

    def enquire(self,args,emit=None):
        from chat_workbench import enquiry
        return enquiry(self,args,emit)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if '--mcp' in sys.argv:
        # One frozen distribution supplies the same tools to any local MCP host.
        import agent_mcp
        sys.argv.remove('--mcp');agent_mcp.main();return
    request=sys.stdin.buffer.readline(10_000_001)
    try:
        if len(request)>10_000_000: raise ValueError('Request too large.')
        body=json.loads(request)
        root=os.environ.get('MOTCHI_WORKBENCH_TEST_ROOT') if '--test' in sys.argv else None
        work=Workbench(AgentStore(root))
        method=body['method']
        args=body.get('params',{})
        if method=='enquire' and '--stream-enquiry' in sys.argv:
            def emit(event):
                sys.stdout.write(json.dumps({'chatEvent':event},ensure_ascii=False)+'\n')
                sys.stdout.flush()
            result=work.enquire(args,emit)
        else:
            result=work.call(method,args)
        response={'result':result}
    except (ValueError, KeyError, TypeError) as error:
        response={'error':str(error)[:500]}
    except Exception:
        response={'error':'Motchi could not access its local state. Your existing work is preserved.'}
    sys.stdout.write(json.dumps(response,ensure_ascii=False)+'\n')


if __name__=='__main__': main()
