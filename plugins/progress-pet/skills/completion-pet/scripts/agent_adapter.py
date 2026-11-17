"""Present agent-neutral MCP state in the existing native dog conversation."""
import json
from pathlib import Path
import time

from agent_store import AgentStore, native_store, selection
import progress_scope


class AgentAdapter:
    def __init__(self, bridge, root=None, native_live=True):
        self.bridge = bridge
        self.native_live = native_live
        self.store = AgentStore(root) if root is not None else native_store(bridge)
        self.projects = {}
        self.ui_request = None
        self.ui_notice = None

    @staticmethod
    def overall(project):
        tasks = [{**t, 'done': t['status'] == 'completed', 'manualOverride': t['manual'],
                  'dependsOn': t['dependencies'], 'lifecycle': t['status'] if t['status'] in ('deferred', 'superseded') else 'active'} for t in project['tasks']]
        return {**project['overall'], 'name': project['name'], 'tasks': tasks,
                'revision': project['revision'], 'source': 'checklist'}

    def view(self, project):
        context = self.store.context(project['id'])
        pending_sources = {(s['agent'], s['conversation'], s['run']) for s in context['sources'] if s['status'] == 'pending'}
        count = len(context['messages'])
        pending = sum((m['agent'], m['conversation'], m['run']) in pending_sources for m in context['messages'])
        changes = []
        with self.store.connect() as c:
            row = c.execute('SELECT * FROM changes WHERE project=? AND revision=?',
                            (project['id'], project['revision'])).fetchone()
            if row:
                changes = [{'id': 'agent-revision:' + str(row['revision']), 'kind': 'update',
                            'title': 'Project checklist', 'reason': row['reason'], 'canUndo': True}]
        return {'tasks': self.overall(project)['tasks'], 'revision': project['revision'],
                'remainingTasks': progress_scope.unfinished(self.overall(project)['tasks']),
                'questions': [], 'mode': 'automatic', 'changes': changes,
                'coverage': {'total': count, 'reviewed': count-pending,
                             'pending': pending, 'chats': len(context['sources']),
                             'limitedSources': True, 'lastReviewedAt': project['updated']},
                'issue': 'Uses supplied agent history. Unavailable conversations were not inspected.'}

    def project_for(self, cwd):
        identity = self.projects.get(str(Path(cwd).resolve()))
        return self.store.project(identity) if identity else None

    def history(self, project, budget=10000):
        context = self.store.context(project['id'])
        messages, used = [], 0
        for row in reversed(context['messages']):
            if used >= budget:
                break
            snippet = row['body'][:min(2500, budget-used)]
            used += len(snippet)
            chat = selection(project['id'], row['agent'], row['conversation'], row['run'])
            messages.append({'id': row['id'], 'chat': chat, 'role': row['role'], 'text': snippet,
                             'at': row['at'], 'truncated': len(snippet) < len(row['body'])})
        return {'messages': list(reversed(messages)), 'availableSections': len(context['messages']),
                'selectedSections': len(messages), 'complete': False, 'scope': context['coverage_limit'],
                'comments': self.store.messages('comments', project['id'])}

    def items(self):
        rows = {}
        projects = self.store.list_projects()
        self.projects = {p['path']: p['id'] for p in projects}
        questions = self.store.questions()
        drafts = self.store.drafts()
        for project in projects:
            self.store.import_legacy(project['id'])
            project = self.store.project(project['id'])
            context = self.store.context(project['id'])
            runs = {(r['agent'], r['conversation'], r['run']): r for r in project['runs']}
            displayed = self.store.messages('companion_messages', project['id'])
            for message in displayed:
                key = tuple(message[k] for k in ('agent', 'conversation', 'run'))
                runs.setdefault(key, dict(zip(('agent', 'conversation', 'run'), key), status='idle', updated=message['created']))
            for question in questions:
                if question['project'] != project['id']:
                    continue
                route = self.store.question_route(question['id'])
                key = tuple(route[k] for k in ('agent', 'conversation', 'run'))
                runs.setdefault(key, dict(zip(('agent', 'conversation', 'run'), key), status='idle', updated=time.time()))
            if not runs:
                runs[('mcp', 'project', 'none')] = dict(agent='mcp', conversation='project', run='none', status='idle', updated=project['updated'])
            for key, run in runs.items():
                sid = selection(project['id'], *key)
                fresh = time.time()-run['updated'] < 300
                with self.store.connect() as c:
                    record = c.execute('SELECT plan FROM runs WHERE project=? AND agent=? AND conversation=? AND run=?',
                                       (project['id'], *key)).fetchone()
                plan = json.loads(record[0]) if record and fresh else []
                activity = {'state': run['status'], 'turnId': key[2], 'planTurnId': key[2],
                            'plan': plan, 'historyCoverage': 'supplied-only',
                            'notes': [m['body'] for m in context['messages'] if (m['agent'], m['conversation'], m['run']) == key][-4:]}
                entry = {'id': sid, 'threadId': None, 'title': project['name']+' · '+key[0],
                         'cwd': project['path'], 'updatedAt': run['updated'], 'status': run['status'],
                         'agentConnected': True, 'agentProjectId': project['id'],
                         'agentContext': dict(project_id=project['id'], agent_id=key[0], conversation_id=key[1], run_id=key[2]),
                         'activity': activity, 'questions': [], 'approvals': [],
                         'agentMessages': [m for m in displayed if (m['agent'], m['conversation'], m['run']) == key],
                         'agentDrafts': [d for d in drafts if d['project'] == project['id'] and
                                         (d['agent'], d['conversation'], d['run']) == key and d['status'] != 'discarded']}
                if run['status'] == 'active':
                    entry['trackingKey'] = sid + ':' + key[2]
                for question in questions:
                    if question['project'] != project['id']:
                        continue
                    route = self.store.question_route(question['id'])
                    if tuple(route[k] for k in ('agent', 'conversation', 'run')) == key:
                        entry['questions'].append({'id': 'agent-question:'+question['id'], 'question': question['question'],
                                                   'options': json.loads(question['options']), 'canReply': True,
                                                   'createdAt': question['expires']-540, 'source': 'agent'})
                        entry['status'] = 'waitingOnInput'
                rows[sid] = entry
        portal = getattr(self.bridge, 'android_portal', None)
        desktop = getattr(portal, 'desktop_voice', None)
        if self.native_live:
            self.store.setting('native_status', {'at': time.time(), 'platform': 'macOS',
                'microphoneEnabled': bool(desktop and desktop.enabled),
                'settings': portal.settings.read() if portal else {}, 'calendarNetworking': False})
        request = self.store.setting('ui_request')
        if self.native_live and request and request['id'] != self.ui_request and time.time()-request['at'] < 15:
            self.ui_request = request['id']
            if request['action'] == 'pause_microphone' and desktop:
                desktop.set_enabled(False)
            elif request['action'] != 'pause_microphone':
                self.ui_notice = request
                # The native app already owns this report signal; no new window process.
                (self.bridge.root.parent / 'hub.lock.report').write_text('report\n')
        return rows

    def handle(self, request, item):
        project = self.project_for(item['cwd'])
        if project is None:
            raise ValueError('Refresh the registered project before editing.')
        action = request['action']
        if action == 'setChecklistDone':
            if type(request.get('done')) is not bool:
                raise ValueError('Choose a checkbox state.')
            self.store.manual_task(project['id'], request['taskId'], 'completed' if request['done'] else 'pending', request['revision'])
        elif action == 'undoChecklistChange':
            if request.get('changeId') != 'agent-revision:'+str(request.get('revision')):
                raise ValueError('Refresh the checklist before Undo.')
            self.store.undo(project['id'], request['revision'])
        elif action == 'replyQuestion' and str(request.get('questionId', '')).startswith('agent-question:'):
            qid = request['questionId'].split(':', 1)[1]
            route = self.store.question_route(qid)
            if selection(route['project'], route['agent'], route['conversation'], route['run']) != item['id']:
                raise ValueError('Question belongs to another conversation.')
            self.store.reply(qid, request['text'])
        elif action in ('agentConfirmWork', 'agentDiscardWork'):
            draft = next((d for d in self.store.drafts() if d['id'] == request.get('operationId')), None)
            if not draft or selection(draft['project'], draft['agent'], draft['conversation'], draft['run']) != item['id']:
                raise ValueError('Draft belongs to another conversation.')
            if action == 'agentConfirmWork':
                if request.get('confirmed') is not True:
                    raise ValueError('Review and confirm the editable draft first.')
                self.store.confirm_work(draft['id'], request['text'], request.get('expectedDigest'))
                return {'text': 'Queued for this agent and run to pick up. It has not yet confirmed receipt.',
                        'routedSelection': item['id'], 'deliveryStatus': 'queued'}
            self.store.discard_work(draft['id'], project['id'])
        elif action == 'addChecklist':
            # This local UI action saves a commitment; it never queues execution.
            operation = request['operationId']
            text = request['text']
            context = dict(project_id=project['id'], agent_id='motchi-ui', conversation_id=item['id'], run_id='checklist')
            self.store.event('record_update', {**context, 'event_id': operation,
                'messages': [{'id': operation, 'role': 'user', 'text': text}],
                'tasks': [{'title': text[:1000], 'acceptance': text[:3000], 'status': 'pending',
                           'evidence': {'message_id': operation, 'quote': text[:4000]}}],
                'coverage': {'reviewed': True, 'scope': 'explicit UI checklist addition only'}})
            return {'text': 'Saved to the project checklist. No instructions were sent.', 'routedSelection': item['id']}
        elif action == 'agentProposeWork':
            self.store.propose_work({**item['agentContext'], 'operation_id': request['operationId'], 'instruction': request['text']})
            return {'text': 'Review the editable draft before confirming.', 'routedSelection': item['id']}
        else:
            raise ValueError('This agent action is unavailable. Use its supported native interface.')
        return {'text': 'Updated in Motchi.', 'routedSelection': item['id']}

    def close(self):
        if self.native_live:
            self.store.setting('native_status', {'at': 0, 'available': False})
