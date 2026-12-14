"""Private, bounded Codex discussion sessions, separate from implementation chats.

The dynamic read tools expose only the current request's retrieved public context.
They do not execute work, approve anything, or recursively ask Motchi a question.
Provider credentials stay with the user's configured Codex connection.
"""
import json
import copy
import queue
import threading
import time
from project_discussion import priority_candidates, recent_conversation
from codex_control import CodexConnection
from provider_access import failure_code
import motchi_prompt
from chat_runtime import TextDelta


class DiscussionFailure(RuntimeError):
    """A safe provider category, without server messages or credentials."""
    def __init__(self, message):
        self.provider_code = failure_code(message)
        super().__init__('Discussion provider: ' + self.provider_code)


TOOLS = [
    {'type': 'function', 'name': 'motchi_project_context',
     'description': 'Read the current request plan, overall checklist, accepted memory and available public history for one supplied project ID. Counts are recorded scope, not release readiness.',
     'inputSchema': {'type': 'object', 'properties': {'projectId': {'type': 'string'}},
                     'required': ['projectId'], 'additionalProperties': False}},
    {'type': 'function', 'name': 'motchi_find_evidence',
     'description': 'Search the already retrieved public history of one supplied project. Returns exact message IDs and quotes; unavailable history cannot be inspected.',
     'inputSchema': {'type': 'object', 'properties': {'projectId': {'type': 'string'}, 'query': {'type': 'string'}},
                     'required': ['projectId', 'query'], 'additionalProperties': False}},
]


def prompt_context(context):
    """Keep the first model request small; tools retain the full validated source.

    A general conversation should not pay to resend every project's transcript.
    Include bounded exact excerpts so ordinary questions do not require another
    provider round trip. Larger reads remain scoped to the same project tools.
    """
    compact = {k: v for k, v in context.items() if k not in ('projects', 'fallback', 'providerDirectory', 'conversation')}
    compact['conversation'] = recent_conversation(context.get('conversation', []))
    compact['conversationCoverage'] = 'Bounded recent exchanges from this discussion; earlier conversation may be unavailable.'
    compact['projects'] = []
    projects = context.get('projects', [])
    evidence_budget = max(160, 6000 // max(1, len(projects)))
    for project in projects:
        progress = project.get('progress', project.get('checklist', {}))
        history = project.get('history', {})
        excerpts = []
        remaining = evidence_budget
        # Context retrieval already ranks relevant/recent available history. Keep
        # exact IDs and verbatim text; do not present excerpts as exhaustive review.
        for message in reversed(history.get('messages', [])):
            if remaining < 80 or len(excerpts) >= 6: break
            excerpt = {k: message[k] for k in ('id', 'chat', 'role', 'at') if k in message}
            text = str(message.get('text', ''))
            excerpt['text'] = text[:min(1000, remaining)]
            excerpt['truncated'] = bool(message.get('truncated') or len(excerpt['text']) < len(text))
            remaining -= len(excerpt['text'])
            excerpts.append(excerpt)
        compact['projects'].append({
            'id': project['id'], 'name': project['name'],
            'progress': {k: progress[k] for k in ('scope', 'scopeLabel', 'source', 'total', 'completed', 'issue') if k in progress},
            'review': {k: project.get('review', {}).get(k) for k in ('syncing', 'coverage')},
            'activity': [{'chat': a.get('chat'), 'state': a.get('state')} for a in project.get('activity', [])[:6]],
            'historyAvailableViaTools': True,
            'hasProjectMemory': any(project.get('projectMemory', {}).get(k) for k in ('profile', 'decisions', 'ideas')),
            'agentHudActivityAvailable': project.get('agentHudActivity', {}).get('available', False),
            'priorityCandidates': [{'projectId': pid, 'taskId': tid, 'title': task['title']}
                for (pid, tid), task in priority_candidates(context, {project['id']}).items()][:9],
            'initialEvidence': {'messages': list(reversed(excerpts)), 'complete': False,
                'availableSections': history.get('availableSections'),
                'scope': 'Bounded excerpts of retrieved history. Read the project tool for missing details, memory, task IDs or conflicting evidence.'},
        })
    compact['contextPolicy'] = ('Use the supplied recorded counts and initialEvidence when they answer the question. '
        'Cite exact message IDs and verbatim excerpts for project claims. Read motchi_project_context or '
        'motchi_find_evidence when these excerpts lack needed details, accepted memory, task IDs or resolution of a conflict. '
        'When hasProjectMemory is true, read the project tool before recommending work or describing accepted decisions; saved corrections take precedence. '
        'General conversation and a goodbye need no project read. Detailed history, accepted memory '
        'and planning remain available only within the supplied project IDs. Do not invent missing evidence.')
    return compact


def read_tool(name, arguments, context):
    if not isinstance(arguments, dict) or name not in {t['name'] for t in TOOLS}:
        raise ValueError('Only Motchi public-context reads are available.')
    project = next((p for p in context.get('projects', []) if p['id'] == arguments.get('projectId')), None)
    if project is None:
        raise ValueError('This project is outside the current discussion scope.')
    if name == 'motchi_project_context':
        if len(json.dumps(project, ensure_ascii=False)) <= 30000: return project
        # Large projects used to make this read fail entirely, including the
        # accepted memory needed before recommending work. Keep that memory and
        # exact counts/IDs, while explicitly bounding the initial detail page.
        page = copy.deepcopy(project)
        messages = page.get('history', {}).get('messages', [])
        page['history'] = {**page.get('history', {}), 'complete': False,
            'messages': [{**m, 'text': m.get('text', '')[:800],
                          'truncated': bool(m.get('truncated') or len(m.get('text',''))>800)} for m in messages[-6:]]}
        page['toolCoverage'] = {'limited': True, 'historyReturned': len(page['history']['messages']),
                                'historyAvailable': len(messages), 'moreHistoryTool': 'motchi_find_evidence'}
        for key in ('checklist', 'overallChecklist'):
            tasks = page.get(key, {}).get('tasks', [])
            if key in page:
                page[key]['tasks'] = [{k: t[k] for k in ('id','title','done','status','lifecycle','priority','dependsOn') if k in t} for t in tasks[:12]]
                page['toolCoverage'][key] = {'returned':len(page[key]['tasks']), 'available':len(tasks)}
        page['activity'] = [{k:a[k] for k in ('chat','state') if k in a} for a in page.get('activity', [])[:6]]
        page['review'] = {k:page.get('review', {}).get(k) for k in ('syncing','coverage')}
        return page
    query = arguments.get('query')
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 160:
        raise ValueError('Use a short evidence search.')
    words = query.casefold().split()
    messages = project.get('history', {}).get('messages', [])
    ranked = sorted(messages, key=lambda m: sum(w in m.get('text', '').casefold() for w in words), reverse=True)
    return {'projectId': project['id'], 'coverage': project.get('review'),
            'messages': [m for m in ranked if any(w in m.get('text', '').casefold() for w in words)][:8],
            'limitedToRetrievedHistory': True}


class DiscussionSessions:
    def __init__(self, command, directory, connection_factory=CodexConnection):
        self.command, self.directory = command, str(directory)
        self.factory = connection_factory
        self.connection = None
        self.events = queue.Queue()
        self.serial = threading.Lock()
        self.sessions = {}
        self.active = None
        self.closed = False
        self.generation = 0
        self.last_used = time.monotonic()

    def discard_connection(self):
        # A timed-out transport must not poison every later question. Invalidate
        # callbacks before closing: the old reader can report EOF asynchronously.
        self.generation += 1
        connection, self.connection = self.connection, None
        self.sessions.clear()
        if connection: connection.close()

    def event(self, message):
        if message.get('method') == 'item/tool/call' and 'id' in message:
            params, active = message.get('params', {}), self.active
            try:
                if not active or params.get('threadId') != active['thread']:
                    raise ValueError('Discussion expired; no context was read.')
                if active['turn'] and params.get('turnId') != active['turn']:
                    raise ValueError('This tool belongs to a different turn.')
                if active['permitted']: active['permitted']()
                active['activity'] = time.monotonic()
                active['toolCalls'] += 1
                if active['toolCalls'] > 6: raise ValueError('Read budget reached; answer from the available evidence.')
                value = read_tool(params.get('tool'), params.get('arguments'), active['context'])
                text = json.dumps(value, ensure_ascii=False)
                if len(text) > 32000: raise ValueError('Context too large; use the evidence search.')
                result = {'success': True, 'contentItems': [{'type': 'inputText', 'text': text}]}
            except Exception:
                # No exception contents, credentials, or unrelated project IDs in tool errors.
                result = {'success': False, 'contentItems': [{'type': 'inputText', 'text': 'Read unavailable or outside this discussion scope. Use only the supplied context.'}]}
            self.connection.write({'id': message['id'], 'result': result})
        elif 'id' in message and 'method' in message:
            self.connection.write({'id': message['id'], 'error': {'code': -32601, 'message': 'Discussion cannot grant permissions or perform actions.'}})
        else:
            self.events.put(message)

    def close(self):
        self.closed = True
        self.discard_connection()

    def forget(self, key):
        session = self.sessions.pop(key, None)
        if session and self.connection and not self.connection.closed:
            try: self.connection.call('thread/unsubscribe', {'threadId': session['thread']}, timeout=2)
            except Exception: pass

    def answer(self, key, prompt, context, schema, permitted=None, timeout=45, max_seconds=180, on_delta=None, fresh=False, images=None, execution_mode=None):
        # Waiting behind another enquiry must not consume the provider's answer
        # budget. Only this private discussion connection is ever interrupted.
        queue_deadline = time.monotonic() + timeout
        while not self.serial.acquire(timeout=.1):
            if permitted: permitted()
            if time.monotonic() >= queue_deadline: raise TimeoutError('Discussion busy; question not sent.')
        deadline = time.monotonic() + max_seconds
        thread_id = turn_id = None
        try:
            if permitted: permitted()
            if self.closed: raise RuntimeError('Discussion closed.')
            if self.connection and time.monotonic() - self.last_used > 120:
                self.discard_connection()
            if self.connection is None or self.connection.closed:
                self.sessions.clear()
                self.generation += 1
                generation = self.generation
                def event(message):
                    if generation == self.generation: self.event(message)
                def disconnected():
                    if generation == self.generation: self.events.put({'method': 'motchi/disconnected'})
                self.connection = self.factory(self.command, event, disconnected)
            exec_key = execution_mode if execution_mode in ('full_access', 'smart_safety', 'manual_approval') else 'read-only'
            sandbox = 'danger-full-access' if exec_key == 'full_access' else ('workspace-write' if exec_key == 'smart_safety' else 'read-only')
            allow_shell = exec_key in ('full_access', 'smart_safety')
            policy = motchi_prompt.snapshot('discussion', exec_key) if exec_key != 'read-only' else motchi_prompt.snapshot('discussion')
            if fresh:self.forget(key)
            session = self.sessions.get(key)
            if session and (session['turns'] >= 12 or session.get('policy') != policy['sha256'] or session.get('sandbox') != sandbox):
                self.forget(key);session = None
            if session is None:
                if len(self.sessions) >= 6: self.forget(next(iter(self.sessions)))
                response = self.connection.call('thread/start', {
                    'cwd': self.directory, 'sandbox': sandbox, 'approvalPolicy': 'never', 'ephemeral': True,
                    'dynamicTools': TOOLS,
                    'config': {'features.shell_tool': allow_shell, 'features.apps': False, 'features.plugins': False,
                               'features.browser_use': False, 'features.computer_use': False, 'web_search': 'disabled'},
                    'developerInstructions': policy['instructions']},
                    timeout=max(.1, min(timeout, deadline-time.monotonic())))
                session = {'thread': response['thread']['id'], 'turns': 0, 'policy': policy['sha256'], 'sandbox': sandbox}
                self.sessions[key] = session
            thread_id = session['thread']
            while not self.events.empty(): self.events.get_nowait()
            self.active = {'thread': thread_id, 'turn': None, 'context': context, 'permitted': permitted, 'toolCalls': 0, 'activity': time.monotonic()}
            turn_input = [{'type': 'text', 'text': prompt, 'text_elements': []}]
            for image in (images or ()):
                if isinstance(image, dict) and isinstance(image.get('data_url'), str) and image['data_url'].startswith('data:image/'):
                    turn_input.append({'type': 'image', 'url': image['data_url']})
            response = self.connection.call('turn/start', {'threadId': thread_id,
                'input': turn_input,
                'outputSchema': schema, 'effort': 'low'}, timeout=max(.1, min(timeout, deadline-time.monotonic())))
            turn_id = response['turn']['id'];self.active['turn'] = turn_id
            self.active['activity'] = time.monotonic()
            final = ''
            body = TextDelta()
            streamed_item = None
            while time.monotonic() < min(deadline, self.active['activity'] + timeout):
                if permitted: permitted()
                try: message = self.events.get(timeout=.1)
                except queue.Empty: continue
                if time.monotonic() >= min(deadline, self.active['activity'] + timeout): break
                method, params = message.get('method'), message.get('params', {})
                if method == 'motchi/disconnected': raise DiscussionFailure('Connection closed.')
                if params.get('threadId') != thread_id: continue
                if params.get('turnId', turn_id) != turn_id: continue
                if method in ('item/agentMessage/delta', 'item/reasoning/textDelta',
                              'item/reasoning/summaryTextDelta', 'item/started', 'item/completed'):
                    self.active['activity'] = time.monotonic()
                if method == 'error' and params.get('willRetry') is False:
                    raise DiscussionFailure(params.get('error', {}))
                if method == 'item/agentMessage/delta' and on_delta:
                    item = params.get('itemId')
                    if streamed_item is None:streamed_item = item
                    if item == streamed_item:
                        delta = body.feed(params.get('delta',''))
                        if delta:on_delta(delta)
                if method == 'item/completed' and params.get('item', {}).get('type') == 'agentMessage':
                    final = params['item'].get('text', '')
                if method == 'turn/completed' and params.get('turn', {}).get('id') == turn_id:
                    if params['turn'].get('status') != 'completed' or not final:
                        raise DiscussionFailure(params['turn'].get('error') or 'No answer returned.')
                    session['turns'] += 1
                    return final[:20000]
            raise TimeoutError('Discussion timed out.')
        except BaseException:
            # Never replay an uncertain turn. The next human question gets a fresh session.
            if thread_id and turn_id and self.connection and not self.connection.closed:
                try: self.connection.call('turn/interrupt', {'threadId': thread_id, 'turnId': turn_id}, timeout=2)
                except Exception: pass
            self.forget(key)
            self.discard_connection()
            raise
        finally:
            self.active = None
            self.last_used = time.monotonic()
            self.serial.release()
