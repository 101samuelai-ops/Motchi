"""Agent-neutral state backed by the existing transactional project engine."""
import importlib.util
import json
import math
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

PLAN_FRESHNESS = 300
STEP_HISTORY_DAYS = 45
STEP_BASELINE_SECONDS = (60, 480)
UNPLANNED_BASELINE_SECONDS = (300, 1800)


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


def step_title_key(step):
    return state.digest(' '.join(step['title'].casefold().split()))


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
            CREATE TABLE IF NOT EXISTS run_step_times(project TEXT,agent TEXT,conversation TEXT,
                run TEXT,step TEXT,title_key TEXT,started REAL,finished REAL,
                PRIMARY KEY(project,agent,conversation,run,step));
            CREATE INDEX IF NOT EXISTS recent_step_times
                ON run_step_times(project,agent,finished DESC) WHERE finished IS NOT NULL;
            ''')

    def agent_allowed(self, agent):
        return isinstance(agent, str) and bool(re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,63}', agent))

    def event(self, method, args):
        result=super().event(method,args)
        if method=='publish_plan':
            from hub_routing import Routing
            Routing(self).plan(args)
        return result

    def _save_run_progress(self, connection, key, args, plan, status):
        super()._save_run_progress(connection, key, args, plan, status)
        now = time.time()
        previous = {row['step']: dict(row) for row in connection.execute(
            'SELECT step,title_key,started,finished FROM run_step_times '
            'WHERE project=? AND agent=? AND conversation=? AND run=?', key)}
        for step in plan:
            step_id = step['id'].strip()
            title_key = step_title_key(step)
            recorded = previous.get(step_id)
            if step['status'] == 'completed' and recorded and recorded['title_key'] == title_key:
                previous.pop(step_id)
                if recorded['finished'] is None:
                    connection.execute(
                        'UPDATE run_step_times SET finished=? WHERE project=? AND agent=? AND conversation=? AND run=? AND step=?',
                        (now, *key, step_id))
            elif step['status'] == 'in_progress' and status == 'active':
                previous.pop(step_id, None)
                if not recorded or recorded['title_key'] != title_key or recorded['finished'] is not None:
                    connection.execute('INSERT OR REPLACE INTO run_step_times VALUES(?,?,?,?,?,?,?,NULL)',
                                       (*key, step_id, title_key, now))
        connection.executemany(
            'DELETE FROM run_step_times WHERE project=? AND agent=? AND conversation=? AND run=? AND step=?',
            [(*key, step_id) for step_id in previous])

    def _step_history(self, connection, project, agent, now):
        history = {}
        # One timing per successful run and matching step title.
        for row in connection.execute(
            """SELECT t.title_key, AVG(t.finished-t.started) AS seconds
            FROM run_step_times t JOIN runs r USING(project,agent,conversation,run)
            WHERE t.project=? AND t.agent=? AND t.finished>=? AND r.status='finished'
              AND t.finished-t.started BETWEEN 1 AND 21600
            GROUP BY t.conversation,t.run,t.title_key ORDER BY MAX(t.finished) DESC LIMIT 500""",
            (project, agent, now - STEP_HISTORY_DAYS * 86400)):
            samples = history.setdefault(row['title_key'], [])
            if len(samples) < 8:
                samples.append(row['seconds'])
        return history

    @staticmethod
    def _task_eta(plan, steps, remaining, stale, waiting, history, now):
        if plan['status'] != 'active':
            return ('complete' if plan['status'] == 'finished' else 'ended'), None
        if waiting:
            return 'waiting-input', None
        if any(step['status'] == 'blocked' for step in remaining):
            return 'blocked', None
        if steps and not remaining:
            return 'confirming', None
        if plan['estimate'] and not stale:
            estimate = json.loads(plan['estimate'])
            if now - plan['updated'] < estimate['maxSeconds']:
                return 'estimated', dict(estimate, source='agent', reportedAt=plan['updated'])
        measured = [history.get(step_title_key(step), ()) for step in remaining]
        if measured and all(len(samples) >= 3 for samples in measured):
            low = sum(min(samples) for samples in measured)
            high = sum(max(samples) for samples in measured)
            return 'estimated', dict(minSeconds=math.floor(low), maxSeconds=math.ceil(high),
                basis='Recorded elapsed times for matching steps from at least three recent completed runs.',
                source='history', reportedAt=plan['updated'])
        if remaining:
            count = len(remaining)
            low, high = (seconds * count for seconds in STEP_BASELINE_SECONDS)
            basis = f'Default of 1 to 8 minutes per unfinished step across {count} steps.'
            return 'estimated', dict(minSeconds=low, maxSeconds=high, basis=basis,
                                     source='baseline', reportedAt=plan['updated'])
        return AgentStore._unplanned_eta(plan['updated'], now)

    @staticmethod
    def _unplanned_eta(updated, now):
        low, high = UNPLANNED_BASELINE_SECONDS
        if now - updated >= high:
            return 'awaiting-update', None
        return 'estimated', dict(minSeconds=low, maxSeconds=high,
            basis='Default starting range for an active task before it publishes a checklist.',
            source='baseline', reportedAt=updated)

    @staticmethod
    def progress_tables(connection):
        return {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}

    def check_plan_delivery(self, connection, key, delivery):
        tables = self.progress_tables(connection)
        if {'paper_planes','agent_mailboxes'} <= tables:
            owner = connection.execute(
                """SELECT b.project,b.agent,b.conversation,b.run
                FROM paper_planes p JOIN agent_mailboxes b ON b.id=p.recipient
                WHERE p.id=? AND p.project=b.project AND p.status IN ('received','replied')""",
                (delivery,)).fetchone()
            if owner and tuple(owner)[:3] == key[:3] and key[3] in (owner['run'], delivery):
                return
        if {'hub_tasks','hub_delivery_bindings'} <= tables:
            owner = connection.execute(
                """SELECT t.project,t.agent,t.target,b.turn_id
                FROM hub_delivery_bindings b JOIN hub_tasks t ON t.operation=b.operation
                WHERE b.receipt_id=? AND t.project=? AND t.agent=?""",
                (delivery,*key[:2])).fetchone()
            if owner:
                target = json.loads(owner['target'])
                if target.get('kind') == 'native' and (target.get('id'), owner['turn_id']) == key[2:]:
                    return
        raise ValueError('The delivery receipt does not belong to this acknowledged project, conversation and run.')

    def task_progress_for_path(self, path, conversation=None, *, limit=8):
        with self.connect() as connection:
            match = connection.execute('SELECT id FROM projects WHERE path=?', (state.canonical(path),)).fetchone()
        return self.task_progress(match['id'], conversation, limit=limit) if match else []

    def task_progress(self, project=None, conversation=None, *, limit=30):
        """Expose recent owned plans and exact receipts, with no progress inference."""
        limit = min(50, max(1, int(limit)))
        now = time.time()
        with self.connect() as connection:
            if project is not None:
                self._project(connection, project)
            paths = {row['id']: row['path'] for row in connection.execute(
                'SELECT id,path FROM projects WHERE (? IS NULL OR id=?)', (project,project))}
            plans = [dict(row) for row in connection.execute(
                """SELECT r.*, d.title,d.delivery,d.estimate FROM runs r
                LEFT JOIN run_progress d USING(project,agent,conversation,run)
                WHERE (? IS NULL OR r.project=?) AND (? IS NULL OR r.conversation=?)
                ORDER BY r.updated DESC LIMIT ?""", (project,project,conversation,conversation,limit))]
            pending_inputs = {tuple(row) for row in connection.execute(
                """SELECT q.project,q.agent,q.conversation,q.run FROM question_routes q JOIN questions i ON i.id=q.id
                WHERE (? IS NULL OR q.project=?) AND (? IS NULL OR q.conversation=?)
                  AND i.status='pending' AND i.expires>?""", (project,project,conversation,conversation,now))}
            timings = {(p, a): self._step_history(connection, p, a, now)
                       for p, a in {(row['project'], row['agent']) for row in plans if row['status']=='active'}}
            tables = self.progress_tables(connection)
            deliveries = []
            if {'hub_tasks','hub_delivery_bindings','hub_announcements'} <= tables:
                deliveries = [dict(row) for row in connection.execute(
                    """SELECT t.*, b.receipt_id,b.turn_id,a.phase,a.created
                    FROM hub_tasks t JOIN hub_delivery_bindings b ON b.operation=t.operation
                    JOIN hub_announcements a ON a.operation=t.operation
                    WHERE (? IS NULL OR t.project=?) AND a.rowid=(
                      SELECT a2.rowid FROM hub_announcements a2 WHERE a2.operation=t.operation
                      ORDER BY a2.created DESC,a2.rowid DESC LIMIT 1)
                    ORDER BY a.created DESC LIMIT ?""", (project,project,limit))]
            mailboxes = {}
            if deliveries and {'paper_planes','agent_mailboxes'} <= tables:
                ids = [row['receipt_id'] for row in deliveries]
                placeholders = ','.join('?' for _ in ids)
                mailboxes = {row['receipt_id']:dict(row) for row in connection.execute(
                    f"""SELECT p.id AS receipt_id,p.status,b.project,b.agent,b.conversation,b.run
                    FROM paper_planes p JOIN agent_mailboxes b ON b.id=p.recipient
                    WHERE p.id IN ({placeholders}) AND p.project=b.project""", ids)}
        cards = []
        represented = set()
        by_receipt = {row['receipt_id']:row for row in deliveries}
        native_runs = {}
        for delivery in deliveries:
            target = json.loads(delivery['target'])
            if target.get('kind') == 'native' and delivery['turn_id'] and target.get('id'):
                native_runs.setdefault((delivery['project'],delivery['agent'],target['id'],delivery['turn_id']),[]).append(delivery)
        for plan in plans:
            key = tuple(plan[k] for k in ('project','agent','conversation','run'))
            receipt = plan['delivery']
            matching = native_runs.get(key, [])
            delivery = by_receipt.get(receipt) if receipt else (matching[0] if len(matching) == 1 else None)
            if delivery:
                represented.add(delivery['receipt_id'])
            steps = json.loads(plan['plan'])
            remaining = [step for step in steps if step['status'] != 'completed']
            stale = plan['status'] == 'active' and now - plan['updated'] >= PLAN_FRESHNESS
            completed = len(steps) - len(remaining) if steps else None
            eta_status, estimate = self._task_eta(plan, steps, remaining, stale, key in pending_inputs,
                                                  timings.get(key[:2], {}), now)
            cards.append(dict(id=delivery['operation'] if delivery else selection(*key),
                title=delivery['title'] if delivery else plan['title'] or (steps[0]['title'] if steps else 'Agent task'),
                agent=plan['agent'],projectId=plan['project'],projectPath=paths.get(plan['project']),conversationId=plan['conversation'],
                status=plan['status'],completed=completed,total=len(steps) if steps else None,
                percent=completed * 100 // len(steps) if steps and not stale else None,
                steps=steps if len(steps)<=40 else remaining[:40],stale=stale,updatedAt=plan['updated'],
                estimate=estimate,etaStatus=eta_status,
                receiptId=receipt or (delivery['receipt_id'] if delivery else None)))
        for delivery in deliveries:
            if delivery['receipt_id'] in represented:
                continue
            target = json.loads(delivery['target'])
            mailbox = mailboxes.get(delivery['receipt_id'])
            owner = mailbox['conversation'] if mailbox else target.get('id') if target.get('kind') == 'native' else None
            if conversation is not None and owner != conversation:
                continue
            status = mailbox['status'] if mailbox else {'sent':'queued','monitoring':'started',
                    'turn-ended':'turn-ended','finished':'turn-ended'}.get(delivery['phase'],'unknown')
            eta_status, estimate = (self._unplanned_eta(delivery['created'], now) if status == 'started' else
                ({'queued':'not-started','turn-ended':'ended'}.get(status, 'awaiting-update'), None))
            cards.append(dict(id=delivery['operation'],title=delivery['title'],agent=delivery['agent'],
                projectId=delivery['project'],projectPath=paths.get(delivery['project']),conversationId=owner,status=status,completed=None,
                total=None,percent=None,steps=[],stale=False,updatedAt=delivery['created'],
                estimate=estimate,etaStatus=eta_status,receiptId=delivery['receipt_id']))
        return sorted(cards, key=lambda card: (card['status'] in ('active','started'),card['updatedAt']), reverse=True)[:limit]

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
