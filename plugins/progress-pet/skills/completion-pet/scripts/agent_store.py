"""Agent-neutral state backed by the existing transactional project engine."""
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid


def state_source():
    here = Path(__file__).resolve()
    bundled = here.with_name('agent_state.py')
    return bundled if bundled.is_file() else here.parents[3] / 'desktop/service/store.py'


spec = importlib.util.spec_from_file_location('motchi_agent_state', state_source())
state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state)


def default_root():
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/Mochi/agents'
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'Motchi/agents'
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'Motchi/agents'


def native_store(owner):
    """Reuse the native adapter's canonical store; explicit roots isolate fixtures."""
    for store in (getattr(owner, 'agent_store', None),
                  getattr(getattr(owner, 'agents', None), 'store', None),
                  getattr(owner, 'store', None)):
        if isinstance(store, AgentStore):
            return store
    root = getattr(owner, 'agent_store_root', None)
    if root is None:
        runtime = getattr(owner, 'root', None)
        root = Path(runtime)/'agents' if runtime is not None else None
    return AgentStore(root)


def selection(project, agent, conversation, run):
    return 'agent:' + state.digest([project, agent, conversation, run])[:32]


class AgentStore(state.Store):
    def __init__(self, root=None):
        super().__init__(root or default_root())
        with self.connect() as c:
            c.executescript('''
            CREATE TABLE IF NOT EXISTS companion_messages(id TEXT PRIMARY KEY,project TEXT,
                agent TEXT,conversation TEXT,run TEXT,body TEXT,digest TEXT,created REAL);
            CREATE TABLE IF NOT EXISTS comments(id TEXT PRIMARY KEY,project TEXT,agent TEXT,
                conversation TEXT,run TEXT,body TEXT,digest TEXT,created REAL);
            CREATE TABLE IF NOT EXISTS question_routes(id TEXT PRIMARY KEY,project TEXT,agent TEXT,
                conversation TEXT,run TEXT,operation TEXT,digest TEXT,
                UNIQUE(project,agent,conversation,run,operation));
            ''')

    def agent_allowed(self, agent):
        return isinstance(agent, str) and bool(re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,63}', agent))

    def event(self, method, args):
        result=super().event(method,args)
        if method=='publish_plan':
            from hub_routing import Routing
            Routing(self).plan(args)
        return result

    def append(self, table, args):
        if table not in ('comments', 'companion_messages'):
            raise ValueError('Unknown message destination.')
        key = state.identity(args)
        operation = state.text(args.get('operation_id'), 'operation_id', 200)
        body = state.text(args.get('text'), 'text', 8000)
        hashed = state.digest([key, body])
        with self.connect() as c:
            self._project(c, key[0])
            old = c.execute(f'SELECT digest FROM {table} WHERE id=?', (operation,)).fetchone()
            if old and old[0] != hashed:
                raise ValueError('Operation identity conflict.')
            c.execute(f'INSERT OR IGNORE INTO {table} VALUES(?,?,?,?,?,?,?,?)',
                      (operation, *key, body, hashed, time.time()))
        return {'operation_id': operation, 'status': 'saved' if table == 'comments' else 'queued-for-display',
                'duplicate': bool(old)}

    def messages(self, table, project):
        if table not in ('comments', 'companion_messages'):
            raise ValueError('Unknown message source.')
        with self.connect() as c:
            self._project(c, project)
            rows = [dict(r) for r in c.execute(f'SELECT * FROM {table} WHERE project=? ORDER BY created DESC LIMIT 50', (project,))]
        return list(reversed(rows))

    def ask(self, args):
        key = state.identity(args)
        operation = state.text(args.get('operation_id'), 'operation_id', 200)
        question = state.text(args.get('question'), 'question', 8000)
        options = args.get('options', [])
        if not isinstance(options, list) or len(options) > 6:
            raise ValueError('At most six choices.')
        for option in options:
            state.text(option, 'option', 300)
        hashed = state.digest([key, question, options])
        with self.connect() as c:
            project = self._project(c, key[0])
            old = c.execute('SELECT id,digest FROM question_routes WHERE project=? AND agent=? AND conversation=? AND run=? AND operation=?', (*key, operation)).fetchone()
            if old:
                if old['digest'] != hashed:
                    raise ValueError('Question operation identity conflict.')
                return {'question_id': old['id'], 'status': 'existing-question'}
            identity = str(uuid.uuid4())
            c.execute('INSERT INTO questions VALUES(?,?,?,?,?,?,?,?)',
                      (identity, key[0], project['name'], question, json.dumps(options), 'pending', None, time.time()+540))
            c.execute('INSERT INTO question_routes VALUES(?,?,?,?,?,?,?)', (identity, *key, operation, hashed))
        return {'question_id': identity, 'status': 'waitingForReply'}

    def question_route(self, identity):
        with self.connect() as c:
            row = c.execute('SELECT * FROM question_routes WHERE id=?', (identity,)).fetchone()
            if not row:
                raise ValueError('Unknown question destination.')
            return dict(row)

    def native_status(self):
        status = self.setting('native_status') or {}
        return {**status, 'available': time.time()-status.get('at', 0) < 15}

    def ui_request(self, action, project=None):
        if action not in ('show', 'settings', 'pause_microphone'):
            raise ValueError('Unknown companion control.')
        status = self.native_status()
        if not status['available']:
            raise ValueError('Open the updated native Motchi companion first.')
        if project:
            self.project(project)
        self.setting('ui_request', {'action': action, 'project_id': project,
                                    'id': str(uuid.uuid4()), 'at': time.time()})
        return {'status': 'requested', 'action': action}

    def pending_work(self, args):
        # Do not deliver queued work into a run that ended after confirmation.
        key = state.identity(args)
        with self.connect() as c:
            run = c.execute('SELECT status FROM runs WHERE project=? AND agent=? AND conversation=? AND run=?', key).fetchone()
            if not run or run[0] != 'active':
                return []
            rows = c.execute("SELECT * FROM drafts WHERE project=? AND agent=? AND conversation=? AND run=? AND status='queued'", key).fetchall()
            for row in rows:
                c.execute("UPDATE drafts SET status='uncertain' WHERE id=?", (row['id'],))
            return [{**dict(row), 'status': 'offered'} for row in rows]

    def discard_work(self, operation, project):
        with self.connect() as c:
            row = c.execute('SELECT status FROM drafts WHERE id=? AND project=?', (operation, project)).fetchone()
            if not row or row[0] != 'draft':
                raise ValueError('Only an unconfirmed draft can be discarded.')
            c.execute("UPDATE drafts SET status='discarded' WHERE id=?", (operation,))
        return {'status': 'discarded'}
