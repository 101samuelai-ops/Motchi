"""Local, transactional project state shared by the companion and MCP clients.

Legacy checklists are imported read-only. No application secrets or skill text
belong in this database. All agent writes are bound to a registered project/run.
"""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid

VERSION = "0.1.0"
AGENTS = ("codex", "claude-code", "cursor")
STATUSES = ("pending", "in_progress", "completed", "blocked")


def text(value, name, limit=1000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {name}.")
    return value.strip()


def identity(args):
    return tuple(text(args.get(k), k, 200) for k in
                 ("project_id", "agent_id", "conversation_id", "run_id"))


def canonical(value):
    p = Path(value).expanduser().resolve(strict=True)
    if not p.is_dir():
        raise ValueError("Choose an existing project folder.")
    return os.path.normcase(str(p))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            self.folder.chmod(0o700)
        self.db = self.folder / "projects.sqlite3"
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,path TEXT UNIQUE,name TEXT,
                revision INTEGER NOT NULL DEFAULT 0,updated REAL NOT NULL,coverage TEXT NOT NULL DEFAULT '{}');
            CREATE TABLE IF NOT EXISTS tasks(project TEXT,id TEXT,title TEXT,acceptance TEXT,status TEXT,
                priority TEXT,dependencies TEXT,evidence TEXT,manual INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(project,id));
            CREATE TABLE IF NOT EXISTS runs(project TEXT,agent TEXT,conversation TEXT,run TEXT,
                status TEXT,sequence INTEGER,plan TEXT,updated REAL,
                PRIMARY KEY(project,agent,conversation,run));
            CREATE TABLE IF NOT EXISTS run_progress(project TEXT,agent TEXT,conversation TEXT,run TEXT,
                title TEXT NOT NULL,delivery TEXT,estimate TEXT,
                PRIMARY KEY(project,agent,conversation,run), UNIQUE(project,delivery));
            CREATE TABLE IF NOT EXISTS events(project TEXT,agent TEXT,conversation TEXT,run TEXT,id TEXT,
                digest TEXT,result TEXT,PRIMARY KEY(project,agent,conversation,run,id));
            CREATE TABLE IF NOT EXISTS messages(project TEXT,agent TEXT,conversation TEXT,run TEXT,
                id TEXT,role TEXT,body TEXT,at REAL,PRIMARY KEY(project,agent,conversation,run,id));
            CREATE TABLE IF NOT EXISTS changes(project TEXT,revision INTEGER,before_json TEXT,
                after_json TEXT,reason TEXT,PRIMARY KEY(project,revision));
            CREATE TABLE IF NOT EXISTS drafts(id TEXT PRIMARY KEY,project TEXT,agent TEXT,
                conversation TEXT,run TEXT,body TEXT,digest TEXT,status TEXT,receipt TEXT,created REAL);
            CREATE TABLE IF NOT EXISTS questions(id TEXT PRIMARY KEY,project TEXT,name TEXT,
                question TEXT,options TEXT,status TEXT,answer TEXT,expires REAL);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS removed(project TEXT,fingerprint TEXT,
                PRIMARY KEY(project,fingerprint));
            CREATE TABLE IF NOT EXISTS imports(project TEXT PRIMARY KEY,fingerprint TEXT);
            CREATE TABLE IF NOT EXISTS import_items(project TEXT,id TEXT,fingerprint TEXT,
                PRIMARY KEY(project,id));
            CREATE TABLE IF NOT EXISTS reviews(project TEXT,agent TEXT,conversation TEXT,run TEXT,
                generation INTEGER,status TEXT,coverage TEXT,updated REAL,
                PRIMARY KEY(project,agent,conversation,run));
            """)
        if os.name != "nt":
            self.db.chmod(0o600)

    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.db, timeout=8)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def allow_root(self, path):
        path = canonical(path)
        with self.connect() as c:
            c.execute("INSERT OR IGNORE INTO roots VALUES(?)", (path,))
        return path

    def agent_allowed(self, agent):
        return agent in AGENTS

    def check_plan_delivery(self, connection, key, delivery):
        raise ValueError('Task delivery binding requires the Motchi Hub store.')

    def _save_run_progress(self, connection, key, args, plan, status):
        prior = connection.execute(
            'SELECT title,delivery FROM run_progress WHERE project=? AND agent=? AND conversation=? AND run=?',
            key).fetchone()
        title = text(args['title'], 'task title', 200) if 'title' in args else (prior['title'] if prior else '')
        delivery = text(args['delivery_id'], 'delivery receipt', 200) if 'delivery_id' in args else None
        if prior and prior['delivery']:
            if delivery and delivery != prior['delivery']:
                raise ValueError('The published plan already belongs to another delivery.')
            delivery = prior['delivery']
        if delivery:
            self.check_plan_delivery(connection, key, delivery)
            owner = connection.execute(
                'SELECT agent,conversation,run FROM run_progress WHERE project=? AND delivery=?',
                (key[0], delivery)).fetchone()
            if owner and tuple(owner) != key[1:]:
                raise ValueError('The delivery already has a plan in another run.')
        estimate = args.get('estimate')
        if estimate is not None:
            if not isinstance(estimate, dict) or set(estimate) != {'min_seconds','max_seconds','basis'}:
                raise ValueError('Supply a remaining-time range and a basis.')
            low, high = estimate['min_seconds'], estimate['max_seconds']
            if type(low) is not int or type(high) is not int or not 0 <= low <= high <= 604800 or high == 0:
                raise ValueError('Remaining-time range must be within seven days.')
            if status != 'active' or not any(s['status'] in ('pending','in_progress') for s in plan):
                raise ValueError('Estimate only the remaining work in an active plan.')
            estimate = dict(minSeconds=low, maxSeconds=high, basis=text(estimate['basis'], 'estimate basis', 300))
        connection.execute('INSERT OR REPLACE INTO run_progress VALUES(?,?,?,?,?,?,?)',
                           (*key, title, delivery, json.dumps(estimate) if estimate is not None else None))

    def register(self, args):
        path = canonical(text(args.get("project_path"), "project_path", 4096))
        with self.connect() as c:
            roots = [Path(r[0]) for r in c.execute("SELECT path FROM roots")]
            if not any(Path(path) == r or r in Path(path).parents for r in roots):
                raise ValueError("Select this project folder in Motchi first. Agents cannot grant file access.")
            project = str(uuid.uuid5(uuid.NAMESPACE_URL, path))
            name = text(args.get("project_name") or Path(path).name, "project_name", 200)
            c.execute("INSERT OR IGNORE INTO projects(id,path,name,updated) VALUES(?,?,?,?)",
                      (project, path, name, time.time()))
        self.import_legacy(project)
        return self.project(project)

    def _project(self, c, project):
        row = c.execute("SELECT * FROM projects WHERE id=?", (project,)).fetchone()
        if not row:
            raise ValueError("Unknown project. Register its approved folder first.")
        return dict(row)

    def _tasks(self, c, project):
        return [dict(r) for r in c.execute("SELECT * FROM tasks WHERE project=? ORDER BY rowid", (project,))]

    def _save_task(self, c, task):
        c.execute("INSERT OR REPLACE INTO tasks VALUES(:project,:id,:title,:acceptance,:status,"
                  ":priority,:dependencies,:evidence,:manual)", task)

    def _change(self, c, project, before, reason):
        after = self._tasks(c, project)
        c.execute("UPDATE projects SET revision=revision+1,updated=? WHERE id=?", (time.time(), project))
        revision = self._project(c, project)["revision"]
        c.execute("INSERT INTO changes VALUES(?,?,?,?,?)",
                  (project, revision, json.dumps(before), json.dumps(after), reason))

    def import_legacy(self, project):
        with self.connect() as c:
            p = self._project(c, project)
            file = Path(p["path"]) / ".progress-pet.json"
            try:
                if not file.is_file() or file.is_symlink() or file.stat().st_size > 4_000_000:
                    return
                raw = file.read_bytes()
                source_hash = hashlib.sha256(raw).hexdigest()
                imported = c.execute("SELECT fingerprint FROM imports WHERE project=?", (project,)).fetchone()
                if imported and imported[0] == source_hash:
                    return
                value = json.loads(raw.decode('utf8'))
                if not isinstance(value.get("tasks"), list):
                    return
            except (ValueError, OSError, TypeError):
                return
            old = self._tasks(c, project)
            for item in value["tasks"]:
                if not isinstance(item, dict) or not item.get("id") or not item.get("title"):
                    continue
                item_hash = digest(item)
                prior = c.execute("SELECT fingerprint FROM import_items WHERE project=? AND id=?",
                                  (project, str(item['id']))).fetchone()
                if prior and prior[0] == item_hash:
                    continue
                c.execute("INSERT OR REPLACE INTO import_items VALUES(?,?,?)",
                          (project, str(item['id']), item_hash))
                existing = c.execute("SELECT manual FROM tasks WHERE project=? AND id=?",
                                     (project, str(item["id"]))).fetchone()
                if existing and existing[0] == 1:
                    continue
                task = dict(project=project, id=str(item["id"]), title=str(item["title"])[:1000],
                            acceptance=str(item.get("acceptance", ""))[:3000],
                            status=item["lifecycle"] if item.get("lifecycle") in ("deferred", "superseded") else "completed" if item.get("done") is True else "pending",
                            priority=item.get("priority", "normal"),
                            dependencies=json.dumps(item.get("dependencies", [])),
                            evidence=json.dumps({"legacy": item.get("evidence"), "source": ".progress-pet.json"}),
                            manual=2 if item.get("manualOverride") is True else 0)
                if self._removed(c, project, task["title"], task["acceptance"]):
                    continue
                self._save_task(c, task)
            if self._tasks(c, project) != old:
                self._change(c, project, old, "Imported existing checklist without modifying its file")
            c.execute("INSERT OR REPLACE INTO imports VALUES(?,?)", (project, source_hash))

    def list_projects(self):
        with self.connect() as c:
            ids = [r[0] for r in c.execute("SELECT id FROM projects ORDER BY updated DESC")]
        return [self.project(p) for p in ids]

    def project(self, project):
        with self.connect() as c:
            p = self._project(c, project)
            tasks = self._tasks(c, project)
            active_tasks = [t for t in tasks if t["status"] not in ("deferred", "superseded")]
            done = sum(t["status"] == "completed" for t in active_tasks)
            overall = dict(scope="project", completed=done, total=len(active_tasks),
                           percent=round(done / len(active_tasks) * 100) if active_tasks else None)
            rows = [dict(r) for r in c.execute("SELECT * FROM runs WHERE project=? ORDER BY updated DESC", (project,))]
            active = [r for r in rows if r["status"] == "active"]
            current = None
            if active:
                run = active[0]
                plan = json.loads(run["plan"])
                fresh = time.time() - run["updated"] < 300
                n = sum(s["status"] == "completed" for s in plan)
                current = dict(scope="request", agent_id=run["agent"], conversation_id=run["conversation"],
                               run_id=run["run"], completed=n if fresh and plan else None,
                               total=len(plan) if fresh and plan else None,
                               percent=round(n / len(plan) * 100) if fresh and plan else None,
                               stale=not fresh, active_runs=len(active), steps=plan if fresh else [])
            for t in tasks:
                t["dependencies"] = json.loads(t["dependencies"])
                t["evidence"] = json.loads(t["evidence"])
                t["manual"] = bool(t["manual"])
            complete_ids = {t["id"] for t in tasks if t["status"] == "completed"}
            priority = {"critical": 0, "high": 1, "normal": 2, "low": 3}
            remaining = sorted((t for t in tasks if t["status"] not in ("completed", "deferred", "superseded")),
                               key=lambda t: (not set(t["dependencies"]).issubset(complete_ids),
                                              priority.get(t["priority"], 2)))
            pending = c.execute("SELECT count(*) FROM questions WHERE project=? AND status='pending' AND expires>?",
                                (project, time.time())).fetchone()[0]
            source_coverage = [dict(r) for r in c.execute("SELECT agent,conversation,run,coverage,status,updated FROM reviews WHERE project=? ORDER BY updated DESC LIMIT 20", (project,))]
            for source in source_coverage:
                source["coverage"] = json.loads(source["coverage"])
            return {**p, "coverage": json.loads(p["coverage"]), "overall": overall,
                    "progress": current or overall, "tasks": tasks, "remaining": remaining,
                    "source_coverage":source_coverage,
                    "needs_input": pending, "runs": [{k:v for k,v in r.items() if k != "plan"} for r in rows]}

    def event(self, method, args):
        project, agent, conversation, run = identity(args)
        event_id = text(args.get("event_id"), "event_id", 200)
        if not self.agent_allowed(agent):
            raise ValueError("Agent not enabled in this prototype.")
        fingerprint = digest({"method": method, "arguments": args})
        with self.connect() as c:
            self._project(c, project)
            key = (project, agent, conversation, run, event_id)
            previous = c.execute("SELECT * FROM events WHERE project=? AND agent=? AND conversation=? AND run=? AND id=?", key).fetchone()
            if previous:
                if previous["digest"] != fingerprint:
                    raise ValueError("Event ID was reused with different content.")
                return {**json.loads(previous["result"]), "duplicate": True}
            before = self._tasks(c, project)
            if method == "publish_plan":
                sequence = args.get("sequence")
                if type(sequence) is not int or sequence < 0:
                    raise ValueError("A nonnegative plan sequence is required.")
                old = c.execute("SELECT * FROM runs WHERE project=? AND agent=? AND conversation=? AND run=?", key[:4]).fetchone()
                if old and (sequence <= old["sequence"] or old["status"] != "active"):
                    raise ValueError("Stale or ended run update.")
                plan = args.get("steps", [])
                if not isinstance(plan, list) or len(plan) > 200:
                    raise ValueError("Invalid plan.")
                seen = set()
                for s in plan:
                    if not isinstance(s, dict) or s.get("status") not in STATUSES:
                        raise ValueError("Invalid plan step status.")
                    sid = text(s.get("id"), "step id", 200)
                    text(s.get("title"), "step title")
                    if sid in seen:
                        raise ValueError("Duplicate plan step.")
                    seen.add(sid)
                status = args.get("status", "active")
                if status not in ("active", "finished", "failed", "interrupted"):
                    raise ValueError("Invalid run status.")
                self._save_run_progress(c, key[:4], args, plan, status)
                c.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?,?,?,?,?)",
                          (*key[:4], status, sequence, json.dumps(plan), time.time()))
            elif method == "record_update":
                messages = args.get("messages", [])
                if not isinstance(messages, list) or len(messages) > 100:
                    raise ValueError("Invalid visible history.")
                inserted = 0
                for m in messages:
                    if m.get("role") not in ("user", "assistant"):
                        raise ValueError("Only visible user/assistant messages may be recorded.")
                    mid = text(m.get("id"), "message id", 200)
                    body = text(m.get("text"), "message text", 20000)
                    old = c.execute("SELECT role,body FROM messages WHERE project=? AND agent=? AND conversation=? AND run=? AND id=?", (*key[:4], mid)).fetchone()
                    if old and (old[0] != m["role"] or old[1] != body):
                        raise ValueError("Message identity conflict.")
                    c.execute("INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?,?,?,?)",
                              (*key[:4], mid, m["role"], body, time.time()))
                    inserted += c.execute("SELECT changes()").fetchone()[0]
                updates = args.get("tasks", [])
                if not isinstance(updates, list) or len(updates) > 200:
                    raise ValueError("Invalid task updates.")
                for update in updates:
                    self._agent_task(c, key[:4], update)
                coverage = args.get("coverage", {})
                if not isinstance(coverage, dict) or len(json.dumps(coverage)) > 4000:
                    raise ValueError("Invalid coverage.")
                c.execute("UPDATE projects SET coverage=?,updated=? WHERE id=?",
                          (json.dumps({**coverage, "received_at": time.time()}), time.time(), project))
                if inserted or updates or coverage.get("reviewed") is True:
                    previous_review = c.execute("SELECT generation FROM reviews WHERE project=? AND agent=? AND conversation=? AND run=?", key[:4]).fetchone()
                    c.execute("INSERT OR REPLACE INTO reviews VALUES(?,?,?,?,?,?,?,?)",
                              (*key[:4], previous_review[0]+1 if previous_review else 1,
                               "agent_reviewed" if updates or coverage.get("reviewed") is True else "pending", json.dumps(coverage), time.time()))
                if self._tasks(c, project) != before:
                    self._change(c, project, before, "Evidence-backed agent update")
            else:
                raise ValueError("Unknown event type.")
            result = {"accepted": True, "event_id": event_id, "project_id": project}
            c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)", (*key, fingerprint, json.dumps(result)))
            return result

    def _agent_task(self, c, key, update):
        project, agent, conversation, run = key
        title = text(update.get("title"), "task title")
        acceptance = text(update.get("acceptance"), "acceptance criteria", 3000)
        if self._removed(c, project, title, acceptance):
            return
        status = update.get("status", "pending")
        if status not in STATUSES:
            raise ValueError("Invalid task status.")
        evidence = update.get("evidence", {})
        mid = text(evidence.get("message_id"), "evidence message id", 200)
        quote = text(evidence.get("quote"), "source quote", 4000)
        message = c.execute("SELECT * FROM messages WHERE project=? AND agent=? AND conversation=? AND run=? AND id=?", (*key, mid)).fetchone()
        if not message or quote not in message["body"]:
            raise ValueError("Evidence must quote a recorded message from this exact project/run.")
        if status == "completed" and (message["role"] != "assistant" or evidence.get("outcome") not in ("implemented", "verified", "accepted")):
            raise ValueError("Completion needs an assistant outcome, not an intention or user request.")
        tid = update.get("id")
        old = c.execute("SELECT * FROM tasks WHERE project=? AND id=?", (project, tid)).fetchone() if tid else None
        if tid and not old:
            raise ValueError("Unknown existing task ID.")
        if not old:
            # Exact outcome/acceptance duplicates are deterministic. Semantic
            # overlap is resolved by the agent skill with a real existing ID.
            norm = lambda s: re.sub(r"\W+", "", s.casefold())
            old = next((r for r in self._tasks(c, project) if norm(r["title"]) == norm(title)
                        and norm(r["acceptance"]) == norm(acceptance)), None)
        if old and old["manual"]:
            return
        if old and old["status"] == "completed" and status != "completed" and update.get("reopen") is not True:
            raise ValueError("Reopening needs an explicit evidence-backed reopen action.")
        priority = update.get("priority", old["priority"] if old else "normal")
        if priority not in ("critical", "high", "normal", "low"):
            raise ValueError("Invalid priority.")
        dependencies = update.get("dependencies", json.loads(old['dependencies']) if old else [])
        if not isinstance(dependencies, list) or any(not isinstance(v, str) for v in dependencies):
            raise ValueError("Invalid dependencies.")
        tid = old["id"] if old else str(uuid.uuid4())
        self._save_task(c, dict(project=project, id=tid, title=title, acceptance=acceptance, status=status,
                               priority=priority, dependencies=json.dumps(dependencies), manual=0,
                               evidence=json.dumps({**evidence, "agent_id": agent, "conversation_id": conversation,
                                                    "run_id": run, "recorded_at": time.time()})))

    def manual_task(self, project, tid, status, revision):
        if status not in STATUSES:
            raise ValueError("Invalid status.")
        with self.connect() as c:
            if self._project(c, project)["revision"] != revision:
                raise ValueError("Checklist changed. Refresh before editing.")
            before = self._tasks(c, project)
            if not any(t["id"] == tid for t in before):
                raise ValueError("Unknown overall-checklist task.")
            c.execute("UPDATE tasks SET status=?,manual=1 WHERE project=? AND id=?", (status, project, tid))
            self._change(c, project, before, "User correction")
        return self.project(project)

    def undo(self, project, revision):
        with self.connect() as c:
            if self._project(c, project)["revision"] != revision:
                raise ValueError("Checklist changed. Refresh before Undo.")
            row = c.execute("SELECT before_json FROM changes WHERE project=? AND revision=?", (project, revision)).fetchone()
            if not row:
                raise ValueError("No change to undo.")
            before = self._tasks(c, project)
            restored = json.loads(row[0])
            restored_ids = {t["id"] for t in restored}
            for t in before:
                if t["id"] not in restored_ids:
                    c.execute("INSERT OR IGNORE INTO removed VALUES(?,?)",
                              (project, self._fingerprint(t["title"], t["acceptance"])))
            c.execute("DELETE FROM tasks WHERE project=?", (project,))
            current_by_id = {t["id"]:t for t in before}
            for t in restored:
                if t != current_by_id.get(t["id"]):
                    t["manual"] = 1
                self._save_task(c, t)
            self._change(c, project, before, "User Undo; restored tasks protected")
        return self.project(project)

    def propose_work(self, args):
        key = identity(args)
        body = text(args.get("instruction"), "instruction", 8000)
        operation = text(args.get("operation_id"), "operation_id", 200)
        data = dict(project=key[0], agent=key[1], conversation=key[2], run=key[3], body=body)
        hashed = digest(data)
        with self.connect() as c:
            self._project(c, key[0])
            if not self.agent_allowed(key[1]) or not c.execute("SELECT 1 FROM runs WHERE project=? AND agent=? AND conversation=? AND run=?", key).fetchone():
                raise ValueError("Choose a registered agent/conversation/run before drafting work.")
            old = c.execute("SELECT * FROM drafts WHERE id=?", (operation,)).fetchone()
            if old:
                if old["digest"] != hashed:
                    raise ValueError("Operation identity conflict.")
                return dict(old)
            same_body = next((r for r in c.execute("SELECT * FROM drafts WHERE project=? AND agent=? AND conversation=? AND run=? AND status NOT IN ('failed','discarded')", key)
                              if re.sub(r"\s+", " ", r["body"].casefold()).strip() == re.sub(r"\s+", " ", body.casefold()).strip()), None)
            if same_body:
                return {**dict(same_body), "duplicate":True}
            duplicate = c.execute("SELECT * FROM drafts WHERE digest=? AND status NOT IN ('failed','discarded')", (hashed,)).fetchone()
            if duplicate:
                return {**dict(duplicate), "duplicate": True}
            c.execute("INSERT INTO drafts VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (operation, *key, body, hashed, "draft", None, time.time()))
            return dict(c.execute("SELECT * FROM drafts WHERE id=?", (operation,)).fetchone())

    def confirm_work(self, operation, body, expected_digest, task_id=None):
        body = text(body, "instruction", 8000)
        with self.connect() as c:
            row = c.execute("SELECT * FROM drafts WHERE id=?", (operation,)).fetchone()
            if not row or row["status"] != "draft" or row["digest"] != expected_digest:
                raise ValueError("Draft changed or was already confirmed.")
            target = c.execute("SELECT status FROM runs WHERE project=? AND agent=? AND conversation=? AND run=?",
                               tuple(row[k] for k in ("project","agent","conversation","run"))).fetchone()
            if not target or target[0] != "active":
                raise ValueError("This run ended. Keep the draft and connect a new active run before submitting work.")
            duplicate = c.execute("SELECT id FROM drafts WHERE project=? AND agent=? AND conversation=? AND run=? AND body=? AND id!=? AND status IN ('queued','uncertain','accepted')",
                                  (*tuple(row[k] for k in ("project","agent","conversation","run")),body,operation)).fetchone()
            if duplicate:
                raise ValueError("This instruction is already queued or may have been delivered. Check its existing receipt.")
            # Confirmation queues work for exact-host pickup. It is not a claim
            # that an idle or unsupported host accepted an injected prompt.
            c.execute("UPDATE drafts SET body=?,status='queued' WHERE id=?", (body, operation))
            before = self._tasks(c, row["project"])
            if task_id:
                if not any(t["id"] == task_id for t in before):
                    raise ValueError("Related task is no longer available. Review the draft again.")
            else:
                self._save_task(c, dict(project=row["project"], id="work:"+operation,
                    title=body[:1000], acceptance=body[:3000], status="pending", priority="normal",
                    dependencies="[]", manual=0,
                    evidence=json.dumps({"source":"user-confirmed draft", "operation_id":operation,
                                         "delivery":"queued; acceptance not yet received"})))
                self._change(c, row["project"], before, "User-confirmed additional task")
            return {"status": "queued", "operation_id": operation, "delivery": "Awaiting exact agent/run pickup"}

    @staticmethod
    def _fingerprint(title, acceptance):
        return digest([re.sub(r"\W+", "", v.casefold()) for v in (title, acceptance)])

    def _removed(self, c, project, title, acceptance):
        return bool(c.execute("SELECT 1 FROM removed WHERE project=? AND fingerprint=?",
                              (project, self._fingerprint(title, acceptance))).fetchone())

    def context(self, project):
        with self.connect() as c:
            self._project(c, project)
            rows = [dict(r) for r in c.execute("SELECT agent,conversation,run,id,role,body,at FROM messages WHERE project=? ORDER BY at DESC,rowid DESC LIMIT 60", (project,))]
            sources = [dict(r) for r in c.execute("SELECT agent,conversation,run,coverage,updated,status FROM reviews WHERE project=?", (project,))]
            for source in sources:
                source["coverage"] = json.loads(source["coverage"])
            # Bound submitted context without silently claiming full history.
            kept, size = [], 0
            for row in rows:
                if size + len(row["body"]) > 60000:
                    break
                kept.append(row)
                size += len(row["body"])
            return {"project_id":project, "messages":list(reversed(kept)), "sources":sources,
                    "coverage_limit":"At most 60 supplied visible messages / 60,000 characters. No hidden reasoning or unavailable chats."}

    def pending_reviews(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM reviews WHERE status='pending' ORDER BY updated LIMIT 10")]

    def apply_review(self, args):
        key = identity(args)
        with self.connect() as c:
            row = c.execute("SELECT * FROM reviews WHERE project=? AND agent=? AND conversation=? AND run=?", key).fetchone()
            if not row or row["generation"] != args.get("generation") or row["status"] != "pending":
                raise ValueError("History changed while reviewing. A fresh review is required.")
            before = self._tasks(c, key[0])
            updates = args.get("tasks", [])
            if not isinstance(updates, list) or len(updates) > 100:
                raise ValueError("Invalid review changes.")
            for update in updates:
                self._agent_task(c, key, update)
            if before != self._tasks(c, key[0]):
                self._change(c, key[0], before, "Automatic review of supplied visible history")
            c.execute("UPDATE reviews SET status='reviewed' WHERE project=? AND agent=? AND conversation=? AND run=?", key)
        return self.project(key[0])

    def pending_work(self, args):
        key = identity(args)
        with self.connect() as c:
            rows = c.execute("SELECT * FROM drafts WHERE project=? AND agent=? AND conversation=? AND run=? AND status='queued'", key).fetchall()
            # Once exposed, delivery may have occurred. A reconnect must not
            # return it again without an explicit receipt/reconciliation.
            for row in rows:
                c.execute("UPDATE drafts SET status='uncertain' WHERE id=?", (row["id"],))
            return [{**dict(row), "status": "offered"} for row in rows]

    def receipt(self, args):
        key = identity(args)
        operation = text(args.get("operation_id"), "operation_id", 200)
        status = args.get("status")
        if status not in ("accepted", "failed"):
            raise ValueError("Receipt must be accepted or failed.")
        with self.connect() as c:
            row = c.execute("SELECT * FROM drafts WHERE id=?", (operation,)).fetchone()
            if not row or tuple(row[k] for k in ("project", "agent", "conversation", "run")) != key:
                raise ValueError("Wrong work destination.")
            if row["status"] == status:
                return {"status": status, "duplicate": True}
            if row["status"] != "uncertain":
                raise ValueError("No offered work awaiting this receipt.")
            c.execute("UPDATE drafts SET status=?,receipt=? WHERE id=?", (status, json.dumps({"at": time.time()}), operation))
        return {"status": status}

    def drafts(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM drafts ORDER BY created DESC LIMIT 50")]

    def ask_user(self, args):
        if not args.get("project_id"):
            project = self.register(args)["id"]
        else:
            project = text(args.get("project_id"), "project_id", 200)
        question = text(args.get("question"), "question", 8000)
        options = args.get("options", [])
        if not isinstance(options, list) or len(options) > 6:
            raise ValueError("At most six choices.")
        for choice in options:
            text(choice, "choice", 300)
        with self.connect() as c:
            p = self._project(c, project)
            qid = str(uuid.uuid4())
            c.execute("INSERT INTO questions VALUES(?,?,?,?,?,?,?,?)",
                      (qid, project, p["name"], question, json.dumps(options), "pending", None, time.time()+540))
        return {"question_id": qid, "status": "waitingForReply"}

    def reply(self, qid, answer):
        answer = text(answer, "answer", 8000)
        with self.connect() as c:
            row = c.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
            if not row or row["status"] != "pending" or row["expires"] <= time.time():
                raise ValueError("Question expired or already answered.")
            c.execute("UPDATE questions SET status='answered',answer=? WHERE id=?", (answer, qid))
        return {"status": "answered"}

    def questions(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM questions WHERE status='pending' AND expires>?", (time.time(),))]

    def wait_reply(self, qid, seconds=0):
        deadline = time.monotonic() + min(max(seconds, 0), 45)
        while True:
            with self.connect() as c:
                row = c.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
            if not row:
                raise ValueError("Unknown question.")
            if row["status"] == "answered":
                return {"question_id": qid, "status": "answered", "answer": row["answer"]}
            if row["expires"] <= time.time():
                return {"question_id": qid, "status": "expired"}
            if time.monotonic() >= deadline:
                return {"question_id": qid, "status": "waitingForReply"}
            time.sleep(.15)

    def setting(self, key, value=None):
        with self.connect() as c:
            if value is not None:
                c.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))
            row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return json.loads(row[0]) if row else None
