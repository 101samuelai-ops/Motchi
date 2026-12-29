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


def enquiry_flags(directory, execution_mode=None):
    """Disable inherited tools before starting the private discussion process."""
    roots=[Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'config.toml']
    roots += [p/'.codex/config.toml' for p in [Path(directory),*Path(directory).parents]]
    shell_flag = 'true' if execution_mode in ('full_access', 'smart_safety') else 'false'
    flags=['-c',f'features.shell_tool={shell_flag}','-c','features.apps=false','-c','features.plugins=false',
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
        import local_hermes
        chat_views=views(self, agent_replies=args.get('agentReplies'))
        enquiries=[e for e in enquiries if e['thread'] not in chat_views]+[row_for_workbench(r) for view in chat_views.values() for r in view['turns']]
        routing_snap=self.routing.snapshot(args.get('sessions',()),(args.get('legacySettings') or {}).get('agentRoles'),args.get('startFolders'),args.get('legacySettings'))
        sessions=args.get('sessions',())
        legacy_prefs=args.get('legacySettings')
        tracked_agents=sorted(set(routing_snap.get('connectedAgents',()))|{'codex','claude','claude-desktop','cursor','copilot','antigravity','hermes','opencode','deepseek'})
        agent_routes={a:inspect_agent_route(self.store,self.routing,a,sessions=sessions,preferences=legacy_prefs) for a in tracked_agents}
        general_path=self.store.folder.parent/'Projects'/'General tasks'
        hermes_gw=local_hermes.gateway_status(str(general_path) if general_path.exists() else None)
        hermes_pickups=self._eligible_hermes_pickups(legacy_prefs)
        project_threads=self._project_threads()
        return dict(chatViews=chat_views,projectThreads=project_threads,workflows=flows,orchestraTeams=self.orchestra.list(),taskProgress=self.store.task_progress(),messages=messages, uiRequest=self.store.setting('ui_request'), queue=queue, proposals=self.store.drafts(), enquiries=enquiries, projects=projects, questions=questions,
                    mailboxes=mailboxes, planes=planes,
                    wakes=wake_sync['wakes'], wakeActions=wake_sync['wakeActions'], wakeCapabilities=wake_caps,
                    wakeSessions=self.wake.enrolled_sessions(),
                    hermesGateway=hermes_gw, hermesPickups=hermes_pickups,
                    agentRoutes=agent_routes,
                    roles=self.store.setting('workbench_roles') or {},
                    routing=routing_snap,
                    hubAccount=self._hub_account({'op': 'get'}),
                    projectGroups=self._project_groups({'op': 'list'}),
                    provider={'codex':bool(shutil.which('codex')), 'voice':False})

    def _project_threads(self):
        from chat_workbench import conversation_store
        chat=conversation_store(self)
        with chat.connect() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='chat_project_threads'").fetchone():
                return {}
            return {r['project_id']:r['thread_id'] for r in c.execute('SELECT project_id,thread_id FROM chat_project_threads')}

    def _hermes_pickup_enabled(self, preferences=None):
        prefs = preferences if isinstance(preferences, dict) else {}
        if ((prefs.get('agentRoles') or {}).get('hermes') or {}).get('enabled') is False:
            return False
        saved_roles = self.store.setting('agent_roles')
        if isinstance(saved_roles, dict) and (saved_roles.get('hermes') or {}).get('enabled') is False:
            return False
        return True

    def _eligible_hermes_pickups(self, preferences=None):
        import local_hermes
        if not self._hermes_pickup_enabled(preferences):
            return []
        ts = time.time()
        # Keep the single most recent Hermes gateway mailbox per project alive across app/gateway restarts
        try:
            with self.store.connect() as c:
                gw_rows = c.execute('''
                    SELECT m.id, m.project, m.conversation, pr.path AS project_path
                    FROM agent_mailboxes m
                    JOIN projects pr ON pr.id=m.project
                    WHERE m.agent='hermes' AND m.run IN ('gateway', 'gateway-auto')
                    ORDER BY m.expires DESC
                ''').fetchall()
                gw_live_cache = {}
                renewed_projects = set()
                for drow in gw_rows:
                    proj_id = drow['project']
                    if proj_id in renewed_projects:
                        continue
                    pp = drow['project_path']
                    if pp not in gw_live_cache:
                        gw_live_cache[pp] = local_hermes.gateway_status(pp)
                    if gw_live_cache[pp]['readyForPickup'] and local_hermes._find_matching_session(drow['conversation'], pp):
                        c.execute(
                            'UPDATE agent_mailboxes SET expires=MAX(expires, ?) WHERE id=? AND project=? AND agent=?',
                            (ts + 300, drow['id'], proj_id, 'hermes'),
                        )
                        renewed_projects.add(proj_id)
        except Exception:
            pass
        with self.store.connect() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='paper_plane_wake_grants'").fetchone():
                return []
            rows=c.execute('''
                SELECT p.id AS plane_id, p.project, m.conversation, m.run, pr.path AS project_path,
                       w.attempts AS wake_attempts, w.status AS wake_status, w.failure_kind AS wake_failure
                FROM paper_planes p
                JOIN agent_mailboxes m ON m.id=p.recipient AND m.project=p.project
                JOIN projects pr ON pr.id=p.project
                JOIN paper_plane_wake_grants g ON g.plane_id=p.id
                LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id=p.recipient
                LEFT JOIN paper_plane_wakes w ON w.plane_id=p.id
                WHERE m.agent='hermes' AND p.status='queued'
                  AND (m.expires>? OR (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                       AND s.project=p.project AND s.agent=m.agent AND s.conversation=m.conversation AND s.run=m.run))
                  AND COALESCE(w.attempts, 0) = 0
                  AND (w.status IS NULL OR w.status IN ('queued','waiting_idle') OR (w.status='failure' AND w.failure_kind='unsupported_provider'))
                ORDER BY p.created ASC LIMIT 8
            ''', (ts,)).fetchall()
        eligible=[]
        gw_cache={}
        for row in rows:
            proj_path=row['project_path']
            if proj_path not in gw_cache:
                gw_cache[proj_path]=local_hermes.gateway_status(proj_path)
            gw=gw_cache[proj_path]
            if not gw['readyForPickup']:
                continue
            if not local_hermes._find_matching_session(row['conversation'], proj_path):
                continue
            eligible.append({
                'plane_id': row['plane_id'],
                'project': row['project'],
                'conversation': row['conversation'],
                'run': row['run'],
            })
        return eligible

    def pickup_hermes_plane(self, args):
        from agent_wake import _CLAIM_LOCK
        import local_hermes
        plane_id=state.text(args.get('plane_id'),'plane_id',200)
        if not self._hermes_pickup_enabled(args.get('legacySettings')):
            raise ValueError('Hermes is disabled in Motchi Hub settings.')
        ts=time.time()
        hermes_home=args.get('hermesHome')
        with _CLAIM_LOCK, self.store.connect() as c:
            row=c.execute('''
                SELECT p.id, p.project, p.status, p.recipient, p.sender, p.operation, p.created,
                       m.agent, m.conversation, m.run, m.expires AS mailbox_expires, pr.path AS project_path,
                       g.provenance AS wake_provenance,
                       (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                        AND s.project=p.project AND s.agent=m.agent
                        AND s.conversation=m.conversation AND s.run=m.run) AS durable_session,
                       w.attempts AS wake_attempts, w.status AS wake_status, w.failure_kind AS wake_failure,
                       w.recipient AS w_recipient, w.project AS w_project, w.agent AS w_agent,
                       w.conversation AS w_conversation, w.run AS w_run
                FROM paper_planes p
                JOIN agent_mailboxes m ON m.id=p.recipient AND m.project=p.project
                JOIN projects pr ON pr.id=p.project
                LEFT JOIN paper_plane_wake_grants g ON g.plane_id=p.id
                LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id=p.recipient
                LEFT JOIN paper_plane_wakes w ON w.plane_id=p.id
                WHERE p.id=?
            ''', (plane_id,)).fetchone()
            if not row:
                raise ValueError('Unknown Paper Plane for Hermes pickup.')
            if row['agent']!='hermes':
                raise ValueError('Only Hermes Paper Planes can use the Hermes gateway pickup route.')
            if row['status']!='queued':
                return {'status':'already_handled','planeId':plane_id,'planeStatus':row['status']}
            if not row['wake_provenance']:
                raise ValueError('Paper plane lacks user-authorized wake provenance.')
            lease_valid = float(row['mailbox_expires'] or 0) > ts
            if not lease_valid and not bool(row['durable_session']):
                raise ValueError('Target Hermes mailbox is expired without durable wake enrollment; pickup aborted.')
            if row['wake_attempts'] and row['wake_attempts']>0:
                return {'status':'already_attempted','planeId':plane_id,'wakeStatus':row['wake_status']}
            if row['wake_status'] is not None:
                eligible_status = (
                    row['wake_status'] in ('queued', 'waiting_idle')
                    or (row['wake_status'] == 'failure' and row['wake_failure'] == 'unsupported_provider')
                )
                if not eligible_status:
                    raise ValueError('Wake already claimed, requested, acknowledged, or blocked.')
                if (row['w_recipient'], row['w_project'], row['w_agent'], row['w_conversation'], row['w_run']) != (
                    row['recipient'], row['project'], row['agent'], row['conversation'], row['run']
                ):
                    raise ValueError('Paper plane routing identity changed; stale wake claim rejected.')
            gw = local_hermes.gateway_status(row['project_path'], home=hermes_home)
            if not gw['readyForPickup']:
                return {
                    'status': 'unavailable',
                    'verified': False,
                    'planeId': plane_id,
                    'reason': gw['reason'],
                    'recommendedAction': gw['recommendedAction'],
                }
            resolved_sid = local_hermes._find_matching_session(row['conversation'], row['project_path'], home=hermes_home)
            if not resolved_sid:
                return {
                    'status': 'unavailable',
                    'verified': False,
                    'planeId': plane_id,
                    'reason': f'Authoritative Hermes session ID "{row["conversation"]}" was not found for {row["project_path"]}.',
                    'recommendedAction': f'Check in Hermes with an authoritative session ID for {row["project_path"]} first.',
                }
            if row['wake_status'] is None:
                c.execute('''INSERT INTO paper_plane_wakes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                          (plane_id, row['project'], 'hermes', row['conversation'], row['run'], row['recipient'], row['sender'],
                           row['operation'], resolved_sid, 'hermes_gateway_resume', 'claiming', None, '{}', None,
                           'Claimed for local Hermes gateway pickup.', '', None, None, 1, 'hermes-gateway', ts+150, row['created'], ts))
            else:
                updated=c.execute('''
                    UPDATE paper_plane_wakes
                    SET status='claiming', target_session=?, adapter='hermes_gateway_resume',
                        attempts=attempts+1, failure_kind=NULL, reason='Claimed for local Hermes gateway pickup.',
                        recommended_action='', claim_owner='hermes-gateway', claim_expires=?, updated=?
                    WHERE plane_id=? AND attempts=0
                      AND (status IN ('queued','waiting_idle') OR (status='failure' AND failure_kind='unsupported_provider'))
                      AND recipient=? AND project=? AND agent='hermes' AND conversation=? AND run=?
                      AND EXISTS (
                          SELECT 1 FROM paper_planes pp
                          JOIN agent_mailboxes m ON m.id=pp.recipient AND m.project=pp.project
                          JOIN paper_plane_wake_grants g ON g.plane_id=pp.id
                          LEFT JOIN paper_plane_wake_sessions s ON s.mailbox_id=pp.recipient
                          WHERE pp.id=? AND pp.status='queued' AND pp.recipient=? AND pp.project=?
                            AND (m.expires>? OR (s.mailbox_id IS NOT NULL AND s.revoked_at IS NULL
                                 AND s.project=pp.project AND s.agent=m.agent AND s.conversation=m.conversation AND s.run=m.run))
                      )
                ''', (resolved_sid, ts+150, ts, plane_id,
                      row['recipient'], row['project'], row['conversation'], row['run'],
                      plane_id, row['recipient'], row['project'], ts)).rowcount
                if updated!=1:
                    raise ValueError('Concurrent or stale Hermes wake claim rejected.')
        import subprocess
        try:
            result=local_hermes.pickup_plane(
                self.store.folder.parent,
                plane_id,
                row['project'],
                row['project_path'],
                row['conversation'],
                row['run'],
                home=args.get('hermesHome'),
            )
        except subprocess.TimeoutExpired as exc:
            now=time.time()
            reason='Hermes gateway resume timed out before confirming pickup.'
            rec_action=f'Check Hermes session {row["conversation"]} and verify Paper Plane {plane_id}.'
            with self.store.connect() as c:
                c.execute('''UPDATE paper_plane_wakes
                             SET status='failure', wake_receipt=?, failure_kind='timeout',
                                 reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                             WHERE plane_id=? AND status='claiming' ''',
                          (json.dumps({'status':'timeout','error':str(exc)})[:4000], reason, rec_action, now, plane_id))
            return {'status':'timeout','verified':False,'planeId':plane_id,'reason':reason,'recommendedAction':rec_action}
        except Exception as exc:
            now=time.time()
            reason=f'Hermes gateway pickup failed: {str(exc)[:300]}'
            rec_action='Check Hermes gateway and read the mailbox manually.'
            with self.store.connect() as c:
                c.execute('''UPDATE paper_plane_wakes
                             SET status='failure', wake_receipt=?, failure_kind='offline',
                                 reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                             WHERE plane_id=? AND status='claiming' ''',
                          (json.dumps({'status':'error','error':str(exc)})[:4000], reason, rec_action, now, plane_id))
            return {'status':'error','verified':False,'planeId':plane_id,'reason':reason,'recommendedAction':rec_action}
        now=time.time()
        with self.store.connect() as c:
            latest_plane=c.execute('SELECT status FROM paper_planes WHERE id=?',(plane_id,)).fetchone()
            reply=c.execute(
                'SELECT id, body, status FROM paper_planes WHERE reply_to=? AND sender=? AND recipient=? AND project=? ORDER BY created DESC LIMIT 1',
                (plane_id, row['recipient'], row['sender'], row['project']),
            ).fetchone()
            plane_status=latest_plane['status'] if latest_plane else 'queued'
            if reply:
                c.execute('''UPDATE paper_plane_wakes
                             SET status='result', target_session=?, wake_receipt=?, failure_kind=NULL,
                                 reason='Hermes returned a verified linked Paper Plane reply.', recommended_action='',
                                 reply_plane_id=?, claim_owner=NULL, claim_expires=NULL, updated=?
                             WHERE plane_id=?''',
                          (result.get('sessionId') or row['conversation'], json.dumps(result, ensure_ascii=False)[:4000],
                           reply['id'], now, plane_id))
                return {**result,'status':'replied','verified':True,'planeStatus':plane_status,'replyPlaneId':reply['id']}
            if plane_status=='received':
                c.execute('''UPDATE paper_plane_wakes
                             SET status='agent_acknowledged', target_session=?, wake_receipt=?, failure_kind=NULL,
                                 reason='Hermes acknowledged the Paper Plane; awaiting linked reply.', recommended_action='',
                                 claim_owner=NULL, claim_expires=NULL, updated=?
                             WHERE plane_id=?''',
                          (result.get('sessionId') or row['conversation'], json.dumps(result, ensure_ascii=False)[:4000],
                           now, plane_id))
                return {**result,'status':'acknowledged','verified':True,'planeStatus':'received'}
            if result.get('status')=='dispatched':
                unconfirmed_reason='Hermes CLI exited without acknowledging or replying to the Paper Plane.'
                rec_action=f'Check Hermes session {result.get("sessionId") or row["conversation"]} and verify Paper Plane {plane_id}.'
                c.execute('''UPDATE paper_plane_wakes
                             SET status='failure', target_session=?, wake_receipt=?, failure_kind='unconfirmed',
                                 reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                             WHERE plane_id=? AND status='claiming' ''',
                          (result.get('sessionId') or row['conversation'], json.dumps(result, ensure_ascii=False)[:4000],
                           unconfirmed_reason, rec_action, now, plane_id))
                return {**result,'status':'unconfirmed','verified':False,'planeStatus':plane_status,'reason':unconfirmed_reason,'recommendedAction':rec_action}
            c.execute('''UPDATE paper_plane_wakes
                         SET status='failure', wake_receipt=?, failure_kind='offline',
                             reason=?, recommended_action=?, claim_owner=NULL, claim_expires=NULL, updated=?
                         WHERE plane_id=? AND status='claiming' ''',
                      (json.dumps(result, ensure_ascii=False)[:4000],
                       result.get('reason') or 'Hermes gateway pickup failed.',
                       result.get('recommendedAction') or 'Check Hermes gateway and read the mailbox manually.',
                       now, plane_id))
        return {**result,'verified':False,'planeStatus':plane_status}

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
        if method == 'check_updates':
            from github_updates import check
            return check(args['version'])
        if method == 'search_github_skills':
            from github_skills import search
            return search(args.get('query'))
        if method == 'search_github_repos':
            from github_skills import search_repositories
            return search_repositories(args.get('query'))
        if method in ('download_github_skill', 'download_github_repo', 'list_downloaded_skills', 'preview_downloaded_skill'):
            import github_skills
            library = self.store.folder / 'downloaded-skills'
            if method == 'download_github_skill':
                return github_skills.download(library, args.get('url'))
            if method == 'download_github_repo':
                return github_skills.download_repository(library, args.get('repository'))
            if method == 'preview_downloaded_skill':
                return github_skills.preview(library, args.get('url'))
            return github_skills.downloaded(library)
        if method in ('start_workflow','cancel_workflow'):
            from hub_workflow import Workflows
            flow=Workflows(self.store)
            return flow.start({**args,'wakeAuthorized':True}) if method=='start_workflow' else flow.cancel(args['id'])
        if method == 'configure_routing': return self.routing.configure(args)
        if method == 'save_orchestra_team':
            team = self.orchestra.save(args)
            # 2-way sync: mirror Orchestra team into Project Group Chat tabs
            saved = self.store.setting('project_groups')
            groups = dict(saved) if isinstance(saved, dict) else {}
            pid = team['project']
            default_teams = [
                {'id': 'general', 'name': 'General', 'agents': []},
                {'id': 'coding', 'name': 'Coding', 'agents': []},
                {'id': 'design', 'name': 'Design', 'agents': []},
            ]
            current = list(groups.get(pid) or default_teams)
            role_agents = list(dict.fromkeys(a for a in (team.get('roles') or {}).values() if a))
            updated = False
            for item in current:
                if item.get('id') == team['id']:
                    item['name'] = team['name']
                    item['agents'] = role_agents
                    updated = True
                    break
            if not updated:
                current.append({'id': team['id'], 'name': team['name'], 'agents': role_agents})
            groups[pid] = current[:16]
            self.store.setting('project_groups', groups)
            return team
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
            proj_info = self.store.project(args.get('project'))
            if isinstance(args.get('skills'), list) and args['skills']:
                import github_skills
                resolved_skills = github_skills.resolve_skills(
                    args['skills'],
                    self.store.folder / 'downloaded-skills',
                    project_path=proj_info.get('path') if isinstance(proj_info, dict) else None,
                    max_per_skill=1600,
                    max_total=3500,
                )
                skills_block = github_skills.format_skills_prompt(resolved_skills)
                if skills_block:
                    text = (text + '\n\n' + skills_block)[:8000]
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
            raw_path = args.get('path')
            display_name = str(args.get('name') or '').strip()[:80]
            if not raw_path and display_name:
                safe = ''.join(c for c in display_name if c.isalnum() or c in ' -_').strip(' .') or 'Project'
                reserved = {'CON','PRN','AUX','NUL',*{f'COM{i}' for i in range(1,10)},*{f'LPT{i}' for i in range(1,10)}}
                if safe.upper() in reserved:
                    safe = f'Project-{safe}'
                base_dir = (Path.home() / 'Documents' / 'Motchi Hub').resolve()
                managed_dir = (base_dir / safe).resolve()
                if base_dir not in managed_dir.parents:
                    raise ValueError('Invalid project folder name.')
                managed_dir.mkdir(parents=True, exist_ok=True)
                path = state.canonical(str(managed_dir))
                proj_name = display_name
            else:
                path = state.canonical(raw_path)
                proj_name = display_name or Path(path).name
            self.store.allow_root(path)
            try:
                import local_hermes
                local_hermes.ensure_mcp_project(path)
            except Exception:
                pass
            project=self.store.register({'project_path':path,'project_name':proj_name})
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
        if method in ('code_graph_snapshot', 'code_graph_query'):
            from motchi_orchestration.code_graph import CodeGraphStore
            pid = args.get('projectId') or args.get('project')
            proj = self.store.project(pid) if pid else None
            root_path = Path(proj['path']) if proj else (self.store.folder.parent / 'Projects' / 'General tasks')
            db_path = self.store.folder / f"code_graph_{pid or 'general'}.db"
            cg = CodeGraphStore(db_path)
            stats = cg.index_project(root_path) if root_path.is_dir() else {'indexed': 0, 'skipped': 0, 'removed': 0, 'nodes': 0, 'edges': 0}
            if method == 'code_graph_query':
                res = cg.subgraph(str(args.get('query') or ''), hops=int(args.get('hops') or 2), max_nodes=int(args.get('maxNodes') or 24))
                res['stats'] = stats
                return res
            snap = cg.snapshot(limit=int(args.get('limit') or 60))
            snap['stats'] = stats
            return snap
        if method in ('chat_archive','chat_clear','chat_compact','chat_meta','chat_branch','chat_export'):
            from chat_workbench import branch_chat, compact, conversation_store, export_chat, update_meta
            chat=conversation_store(self)
            if method=='chat_meta':
                return update_meta(self,args)
            if method=='chat_branch':
                return branch_chat(self,args)
            if method=='chat_export':
                return export_chat(self,args)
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
        if method == 'undo_checklist_change':
            project_id=state.text(args.get('project_id') or args.get('project'),'project_id',200)
            revision=int(args.get('revision'))
            return self.store.undo(project_id,revision)
        if method == 'hermes_gateway_status':
            import local_hermes
            project_id=args.get('project')
            project_path=self.store.project(project_id)['path'] if project_id else str(self.store.folder.parent/'Projects'/'General tasks')
            return local_hermes.gateway_status(project_path, home=args.get('hermesHome'))
        if method == 'bootstrap_hermes_session':
            import local_hermes
            project_id=args.get('project')
            if project_id:
                proj=self.store.project(project_id)
            else:
                gpath=self.store.folder.parent/'Projects'/'General tasks'
                with self.store.connect() as c:
                    reg=c.execute('SELECT id FROM projects WHERE path=?',(str(gpath.resolve()),)).fetchone() if gpath.exists() else None
                if not reg:
                    raise ValueError('General tasks project is not registered yet.')
                proj=self.store.project(reg['id'])
            op_id=state.text(args.get('id') or f'hermes-boot-{int(time.time())}','id',120)
            run_id=state.text(args.get('runId') or 'gateway','run_id',120)
            result=local_hermes.bootstrap_session(
                self.store.folder.parent,
                op_id,
                proj['path'],
                project_id=proj['id'],
                session_id=args.get('sessionId') or None,
                session_name=args.get('sessionName') or None,
                run_id=run_id,
                home=args.get('hermesHome'),
            )
            mailboxes=[m for m in self.mail.list(proj['id']) if m['agent']=='hermes']
            auth_ids={s['id'] for s in local_hermes.resumable_sessions(None, home=args.get('hermesHome'), limit=500)}
            actual_sid=result.get('sessionId')
            # Require authoritative session ID + exact run_id match; never bind an unidentified attempt to a preexisting mailbox.
            matched_box=(
                next((m for m in mailboxes if m['conversation']==actual_sid and m['run']==run_id), None)
                if (actual_sid and actual_sid in auth_ids)
                else None
            )
            if result.get('status') in ('ok','unconfirmed') and not matched_box:
                return {
                    **result,
                    'status':'unconfirmed',
                    'verified':False,
                    'sessionId':actual_sid,
                    'mailbox':None,
                    'reason':'Hermes exited without opening a verified Paper Plane mailbox matching its authoritative session ID and run ID.',
                    'recommendedAction':'Verify Hermes MCP consent and check `hermes gateway status` before retrying.',
                    'mailboxes':mailboxes,
                }
            return {**result, 'verified':bool(matched_box), 'sessionId':actual_sid, 'mailbox':matched_box, 'mailboxes':mailboxes}
        if method == 'pickup_hermes_plane':
            return self.pickup_hermes_plane(args)
        if method == 'run_antigravity_slash':
            from antigravity_slash import run_slash_action
            return run_slash_action(self.store, self.routing, args)
        if method == 'apply_slash_action':
            from slash_actions import apply_slash_action
            return apply_slash_action(self, args)
        if method == 'hub_account':
            return self._hub_account(args)
        if method == 'project_groups':
            return self._project_groups(args)
        if method == 'orch_map_snapshot':
            return self.orch_map_snapshot(args.get('project_id') or args.get('project'), args.get('run_id'), args.get('room_id'))
        if method == 'group_room_snapshot':
            rid = str(args.get('room_id') or args.get('thread') or '').strip()
            gr = self._group_rooms()
            return {'chat': gr.chat_projection(rid), 'mrt_map': gr.mrt_map_projection(room_id=rid)}
        if method == 'group_room_event':
            return self._group_rooms().get_event(str(args.get('event_id') or '').strip())
        if method == 'group_room_decision':
            gr = self._group_rooms()
            rid = str(args.get('room_id') or '').strip()
            title = str(args.get('title') or '').strip()
            status = str(args.get('status') or 'proposed').strip()
            ev = gr.append_event(rid, str(args.get('speaker') or 'user'), 'decision', f'{status}: {title}', visibility='map')
            return gr.record_decision(
                rid, title,
                proposed_by=str(args.get('speaker') or 'user'),
                station_event_id=ev['event_id'],
                status=status,
                body=str(args.get('body') or ''),
                reason=str(args.get('reason') or ''),
            )
        if method == 'group_room_gate_resolve':
            return self._group_rooms().resolve_gate(str(args.get('gate_id') or ''), str(args.get('answer') or ''))
        if method == 'orch_gate_resolve':
            _, mcp = self._orch()
            return mcp.call('gate_resolve', args, role='user', actor_id='workbench-user')
        if method == 'orch_dispatch_reconcile':
            _, mcp = self._orch()
            return mcp.call('dispatch_reconcile', args, role='user', actor_id='workbench-user')
        if method == 'orch_budget_preview':
            _, mcp = self._orch()
            return mcp.call('budget_preview', args, role='user', actor_id='workbench-user', allow_mutations=False)
        if method == 'enquire': return self.enquire(args)
        raise ValueError('Unknown workbench action.')

    def _orch(self):
        if not hasattr(self, '_orch_store') or self._orch_store is None:
            from motchi_orchestration import OrchestrationMCPTools, OrchestrationStore
            self._orch_store = OrchestrationStore(self.store)
            self._orch_mcp = OrchestrationMCPTools(self._orch_store)
        return self._orch_store, self._orch_mcp

    def _group_rooms(self):
        if not hasattr(self, '_group_room_store') or self._group_room_store is None:
            from motchi_orchestration.group_room import GroupRoomStore
            self._group_room_store = GroupRoomStore(self.store)
        return self._group_room_store

    def orch_map_snapshot(self, project_id, run_id=None, room_id=None):
        orch_store, _ = self._orch()
        group_map = self._group_rooms().mrt_map_projection(room_id=room_id, project_id=project_id)
        runs = orch_store.list_runs(project_id=project_id, limit=10)["runs"]
        active_run = run_id or (runs[0]["run_id"] if runs else None)
        if not active_run:
            return dict(project_id=project_id, runs=[], tasks=[], dispatches=[], gates=[], receipts=[], leases=[], evidence=[], groupRoom=group_map)
        with orch_store.connect(write=False) as c:
            tasks = [dict(r) for r in c.execute("SELECT task_id,run_id,title,spec,status,active_dispatch_id,worktree_mode FROM orch_tasks WHERE run_id=? ORDER BY seq ASC LIMIT 50", (active_run,))]
            dispatches = [dict(r) for r in c.execute("SELECT dispatch_id,task_id,run_id,agent_id,role,status,operation_id FROM orch_dispatches WHERE run_id=? ORDER BY created_at ASC LIMIT 50", (active_run,))]
            gates = []
            for r in c.execute("SELECT gate_id,run_id,question,options_json,status,resolved_answer FROM orch_gates WHERE run_id=? ORDER BY created_at ASC LIMIT 20", (active_run,)):
                item = dict(r)
                item["options"] = json.loads(item.pop("options_json"))
                gates.append(item)
            receipts = [dict(r) for r in c.execute("SELECT receipt_id,operation_id,task_id,dispatch_id,status,paper_plane_id FROM orch_receipts WHERE run_id=? ORDER BY seq DESC LIMIT 50", (active_run,))]
            leases = [dict(r) for r in c.execute("SELECT lease_id,task_id,dispatch_id,mode,worktree_path,base_revision,status FROM orch_worktree_leases WHERE run_id=? ORDER BY created_at ASC LIMIT 50", (active_run,))]
            evidence = [dict(r) for r in c.execute("SELECT evidence_id,task_id,dispatch_id,verifier_agent_id,worktree_revision,passed FROM orch_verification_evidence WHERE run_id=? ORDER BY verified_at DESC LIMIT 50", (active_run,))]
            for ev in evidence:
                ev["passed"] = bool(ev["passed"])
        return dict(project_id=project_id, runs=runs, tasks=tasks, dispatches=dispatches, gates=gates, receipts=receipts, leases=leases, evidence=evidence, groupRoom=group_map)

    def _hub_account(self, args):
        import friends_mailbox
        return friends_mailbox.handle_hub_account(self, args)

    def _project_groups(self, args):
        import re as _re
        op = str(args.get('op') or 'list').strip().lower()
        saved = self.store.setting('project_groups')
        groups = dict(saved) if isinstance(saved, dict) else {}
        default_teams = [
            {'id': 'general', 'name': 'General', 'agents': []},
            {'id': 'coding', 'name': 'Coding', 'agents': []},
            {'id': 'design', 'name': 'Design', 'agents': []},
        ]
        if op == 'create':
            pid = str(args.get('projectId') or '').strip()
            name = str(args.get('name') or '').strip()[:40]
            agents = [str(a).strip().lower() for a in (args.get('agents') or []) if isinstance(a, str) and a.strip()]
            if not pid or not name:
                raise ValueError('Project and team group name are required.')
            slug = _re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-') or 'team'
            current = [dict(t) for t in (groups.get(pid) or default_teams)]
            existing = next((t for t in current if t.get('id') == slug), None)
            if existing:
                existing['name'] = name
                existing['agents'] = agents
            else:
                current.append({'id': slug, 'name': name, 'agents': agents})
            groups[pid] = current[:16]
            self.store.setting('project_groups', groups)
            # 2-way sync into Orchestra
            if agents:
                try:
                    self.orchestra.save_from_group(pid, slug, name, agents)
                except Exception:
                    pass
        elif op == 'delete':
            pid = str(args.get('projectId') or '').strip()
            tid = str(args.get('teamId') or '').strip()
            if pid and tid and tid != 'general':
                current = list(groups.get(pid) or default_teams)
                groups[pid] = [t for t in current if t.get('id') != tid]
                self.store.setting('project_groups', groups)
                try:
                    self.orchestra.delete(pid, tid)
                except Exception:
                    pass
        elif op == 'delete_orchestra_team':
            pid = str(args.get('projectId') or args.get('project') or '').strip()
            tid = str(args.get('teamId') or args.get('id') or '').strip()
            if not pid or not tid:
                raise ValueError('Project ID and team ID are required.')
            self.orchestra.delete(pid, tid)
            if pid in groups:
                groups[pid] = [t for t in groups[pid] if t.get('id') != tid]
                self.store.setting('project_groups', groups)
        elif op == 'rename_project':
            pid = str(args.get('projectId') or '').strip()
            new_name = str(args.get('name') or '').strip()[:80]
            if not pid or not new_name:
                raise ValueError('Project ID and new name are required.')
            with self.store.connect() as db:
                db.execute('UPDATE projects SET name=? WHERE id=?', (new_name, pid))
        elif op == 'delete_project':
            pid = str(args.get('projectId') or '').strip()
            if not pid:
                raise ValueError('Project ID is required.')
            with self.store.connect() as db:
                for tbl, col in (
                    ('orchestra_teams', 'project'),
                    ('hub_workflows', 'project'),
                    ('hub_tasks', 'project'),
                    ('paper_plane_wake_sessions', 'project'),
                    ('paper_plane_wakes', 'project'),
                    ('paper_planes', 'project'),
                    ('agent_mailboxes', 'project'),
                ):
                    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tbl,)).fetchone():
                        db.execute(f'DELETE FROM {tbl} WHERE {col}=?', (pid,))
                db.execute('DELETE FROM projects WHERE id=?', (pid,))
            if pid in groups:
                groups.pop(pid, None)
                self.store.setting('project_groups', groups)
        # Return merged map for all registered projects, including Orchestra teams
        orch_by_project = {}
        for team in self.orchestra.list():
            orch_by_project.setdefault(team['project'], []).append(team)
        out = {}
        for p in self.store.list_projects():
            pid = p['id']
            merged = [dict(t) for t in (groups.get(pid) or default_teams)]
            seen = {t.get('id') for t in merged}
            for oteam in orch_by_project.get(pid, []):
                if oteam['id'] not in seen:
                    role_agents = list(dict.fromkeys(a for a in (oteam.get('roles') or {}).values() if a))
                    merged.append({'id': oteam['id'], 'name': oteam['name'], 'agents': role_agents})
                    seen.add(oteam['id'])
            out[pid] = merged
        return out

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
