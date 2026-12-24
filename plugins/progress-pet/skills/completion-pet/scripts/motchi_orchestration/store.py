"""Phase 1 transactional SQLite foundation for Motchi orchestration.

Extends `projects.sqlite3` with logically separate `orch_*` tables inside the
same SQLite transaction boundary as `paper_planes`. Enforces:
- restart-safe versioned migrations
- uniqueness/idempotency constraints for operations, dispatches, receipts,
  worker completions, and gate resolutions
- atomic task + Paper Plane receipt commits (linked via `paper_plane_id`)
- cursor-based event reads and strictly bounded run/message summaries
"""
from __future__ import annotations

from contextlib import contextmanager
import inspect
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any, Callable, Iterator, Mapping, Sequence

from .contracts import (
    Bot,
    BudgetPolicy,
    CorrelationIds,
    Dispatch,
    Escalation,
    Gate,
    GateStatus,
    LifecycleState,
    Message,
    MessageKind,
    Receipt,
    Run,
    Task,
    TaskDependency,
    Trigger,
    VerificationCheck,
    VerificationEvidence,
    WorkerClaim,
    WorktreeLease,
    WorktreeMode,
    canonical_digest,
)
from .state_machine import (
    AnswerConflictError,
    resolve_gate as _resolve_gate_contract,
    validate_completion,
)

DEFAULT_SUMMARY_LIMIT = 10
DEFAULT_EVENT_LIMIT = 20
MAX_PAGE_LIMIT = 50
SUMMARY_TEXT_LIMIT = 160


class OperationConflictError(ValueError):
    """Raised when an idempotent operation_id is reused with a different payload."""


def abbreviate_text(text: str, limit: int = SUMMARY_TEXT_LIMIT) -> str:
    """Keep default list summaries token-lean (Orca-style API token discipline)."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: max(1, limit - 1)].rstrip() + "…"


def _clamp_limit(limit: int | None, default: int) -> int:
    if limit is None:
        return default
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("limit must be a positive integer.")
    return min(MAX_PAGE_LIMIT, limit)


MIGRATION_001_SQL = """
CREATE TABLE IF NOT EXISTS agent_mailboxes(
    id TEXT PRIMARY KEY,
    project TEXT,
    agent TEXT,
    conversation TEXT,
    run TEXT,
    expires REAL
);
CREATE TABLE IF NOT EXISTS paper_planes(
    id TEXT PRIMARY KEY,
    operation TEXT,
    project TEXT,
    sender TEXT,
    recipient TEXT,
    body TEXT,
    reply_to TEXT,
    depth INTEGER,
    digest TEXT,
    status TEXT,
    created REAL,
    UNIQUE(sender, operation)
);

CREATE TABLE IF NOT EXISTS orch_runs(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL UNIQUE,
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    objective TEXT NOT NULL,
    created_at REAL NOT NULL,
    consumer_generation INTEGER NOT NULL DEFAULT 1,
    legacy INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    coordinator_handle TEXT
);

CREATE TABLE IF NOT EXISTS orch_budget_policies(
    policy_id TEXT PRIMARY KEY,
    max_candidates INTEGER NOT NULL,
    estimated_tokens INTEGER NOT NULL,
    estimated_credits REAL NOT NULL,
    cancellation_rule TEXT NOT NULL,
    approving_actor TEXT NOT NULL,
    actual_tokens INTEGER NOT NULL DEFAULT 0,
    actual_credits REAL NOT NULL DEFAULT 0.0,
    allow_paid_fallback INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orch_tasks(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL UNIQUE,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    project_id TEXT NOT NULL,
    title TEXT NOT NULL,
    spec TEXT NOT NULL,
    created_at REAL NOT NULL,
    status TEXT NOT NULL,
    active_dispatch_id TEXT,
    worktree_mode TEXT NOT NULL,
    budget_policy_id TEXT REFERENCES orch_budget_policies(policy_id),
    notes_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS orch_task_dependencies(
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT NOT NULL REFERENCES orch_tasks(task_id),
    depends_on_task_id TEXT NOT NULL REFERENCES orch_tasks(task_id),
    required_state TEXT NOT NULL DEFAULT 'completed',
    PRIMARY KEY(run_id, task_id, depends_on_task_id),
    CHECK(task_id <> depends_on_task_id)
);

CREATE TABLE IF NOT EXISTS orch_dispatches(
    dispatch_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES orch_tasks(task_id),
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    role TEXT NOT NULL,
    operation_id TEXT NOT NULL UNIQUE,
    attempt INTEGER NOT NULL,
    created_at REAL NOT NULL,
    status TEXT NOT NULL,
    worktree_lease_id TEXT,
    reply_to TEXT,
    payload_digest TEXT NOT NULL,
    UNIQUE(task_id, attempt)
);

CREATE TABLE IF NOT EXISTS orch_worker_claims(
    claim_id TEXT PRIMARY KEY,
    dispatch_id TEXT NOT NULL REFERENCES orch_dispatches(dispatch_id),
    task_id TEXT NOT NULL REFERENCES orch_tasks(task_id),
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    worker_agent_id TEXT NOT NULL,
    operation_id TEXT NOT NULL UNIQUE,
    claimed_at REAL NOT NULL,
    lease_expires_at REAL NOT NULL,
    consumer_generation INTEGER NOT NULL DEFAULT 1,
    payload_digest TEXT NOT NULL,
    UNIQUE(dispatch_id, consumer_generation)
);

CREATE TABLE IF NOT EXISTS orch_messages(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT,
    dispatch_id TEXT,
    agent_id TEXT,
    operation_id TEXT NOT NULL UNIQUE,
    reply_to TEXT,
    sender TEXT NOT NULL,
    recipient TEXT NOT NULL,
    body TEXT,
    created_at REAL NOT NULL,
    paper_plane_id TEXT REFERENCES paper_planes(id),
    encoding TEXT NOT NULL DEFAULT 'canonical',
    payload_digest TEXT NOT NULL,
    CHECK(recipient NOT LIKE '@%')
);

CREATE TABLE IF NOT EXISTS orch_gates(
    gate_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT,
    dispatch_id TEXT,
    agent_id TEXT,
    operation_id TEXT NOT NULL UNIQUE,
    reply_to TEXT,
    question TEXT NOT NULL,
    options_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    status TEXT NOT NULL,
    resolved_answer TEXT,
    resolved_by TEXT,
    resolved_at REAL,
    payload_digest TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orch_receipts(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    receipt_id TEXT NOT NULL UNIQUE,
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT,
    dispatch_id TEXT,
    agent_id TEXT,
    operation_id TEXT NOT NULL,
    reply_to TEXT,
    status TEXT NOT NULL,
    payload_digest TEXT NOT NULL,
    recorded_at REAL NOT NULL,
    paper_plane_id TEXT REFERENCES paper_planes(id),
    detail TEXT NOT NULL DEFAULT '',
    UNIQUE(operation_id, status)
);

CREATE TABLE IF NOT EXISTS orch_events(
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    operation_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT,
    dispatch_id TEXT,
    agent_id TEXT,
    reply_to TEXT,
    from_state TEXT,
    to_state TEXT,
    payload_json TEXT NOT NULL DEFAULT '{}',
    payload_digest TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE(operation_id, event_type)
);

CREATE TABLE IF NOT EXISTS orch_verification_evidence(
    evidence_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES orch_tasks(task_id),
    dispatch_id TEXT NOT NULL REFERENCES orch_dispatches(dispatch_id),
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    verifier_agent_id TEXT NOT NULL,
    worktree_revision TEXT NOT NULL,
    checks_json TEXT NOT NULL,
    passed INTEGER NOT NULL,
    verified_at REAL NOT NULL,
    artifact_refs_json TEXT NOT NULL DEFAULT '[]',
    UNIQUE(task_id, dispatch_id, worktree_revision)
);

CREATE TABLE IF NOT EXISTS orch_worker_completions(
    task_id TEXT PRIMARY KEY REFERENCES orch_tasks(task_id),
    dispatch_id TEXT NOT NULL REFERENCES orch_dispatches(dispatch_id),
    evidence_id TEXT NOT NULL REFERENCES orch_verification_evidence(evidence_id),
    operation_id TEXT NOT NULL UNIQUE,
    completed_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS orch_worktree_leases(
    lease_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT NOT NULL REFERENCES orch_tasks(task_id),
    dispatch_id TEXT NOT NULL REFERENCES orch_dispatches(dispatch_id),
    owner_agent_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    worktree_path TEXT NOT NULL,
    base_revision TEXT NOT NULL,
    created_at REAL NOT NULL,
    status TEXT NOT NULL,
    branch_name TEXT
);

CREATE TABLE IF NOT EXISTS orch_bots(
    bot_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    name TEXT NOT NULL,
    provider_agent_id TEXT NOT NULL,
    soul_path TEXT NOT NULL,
    memory_path TEXT NOT NULL,
    budget_policy_id TEXT NOT NULL REFERENCES orch_budget_policies(policy_id),
    enabled INTEGER NOT NULL DEFAULT 1,
    memory_revision INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orch_bot_memory_revisions(
    bot_id TEXT NOT NULL REFERENCES orch_bots(bot_id),
    revision INTEGER NOT NULL,
    content_digest TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    PRIMARY KEY(bot_id, revision)
);

CREATE TABLE IF NOT EXISTS orch_triggers(
    trigger_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES orch_bots(bot_id),
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    dedupe_key TEXT NOT NULL,
    cooldown_seconds INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    schedule_expr TEXT,
    signature_header TEXT,
    UNIQUE(bot_id, dedupe_key)
);

CREATE TABLE IF NOT EXISTS orch_escalations(
    escalation_id TEXT PRIMARY KEY,
    bot_id TEXT NOT NULL REFERENCES orch_bots(bot_id),
    project_id TEXT NOT NULL,
    chat_id TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES orch_runs(run_id),
    task_id TEXT,
    dispatch_id TEXT,
    agent_id TEXT,
    operation_id TEXT NOT NULL UNIQUE,
    reply_to TEXT,
    reason TEXT NOT NULL,
    created_at REAL NOT NULL,
    status TEXT NOT NULL,
    gate_id TEXT REFERENCES orch_gates(gate_id),
    receipt_id TEXT REFERENCES orch_receipts(receipt_id)
);

CREATE INDEX IF NOT EXISTS idx_orch_runs_proj_status ON orch_runs(project_id, status, seq DESC);
CREATE INDEX IF NOT EXISTS idx_orch_tasks_run_status ON orch_tasks(run_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_tasks_proj_status ON orch_tasks(project_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_dispatches_task_status ON orch_dispatches(task_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_dispatches_run_agent ON orch_dispatches(run_id, agent_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_messages_recipient ON orch_messages(project_id, recipient, seq DESC);
CREATE INDEX IF NOT EXISTS idx_orch_messages_run ON orch_messages(run_id, seq DESC);
CREATE INDEX IF NOT EXISTS idx_orch_messages_plane ON orch_messages(paper_plane_id);
CREATE INDEX IF NOT EXISTS idx_orch_gates_run_status ON orch_gates(run_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_receipts_op_status ON orch_receipts(operation_id, status);
CREATE INDEX IF NOT EXISTS idx_orch_receipts_run_task ON orch_receipts(run_id, task_id, dispatch_id);
CREATE INDEX IF NOT EXISTS idx_orch_events_cursor ON orch_events(project_id, run_id, seq);
CREATE INDEX IF NOT EXISTS idx_orch_events_task_dispatch ON orch_events(task_id, dispatch_id, seq);
CREATE INDEX IF NOT EXISTS idx_orch_leases_status ON orch_worktree_leases(status, worktree_path);
CREATE INDEX IF NOT EXISTS idx_orch_escalations_status ON orch_escalations(project_id, status);
"""

MIGRATIONS: tuple[tuple[int, str, str], ...] = (
    (1, "phase1_orchestration_foundation", MIGRATION_001_SQL),
)


class OrchestrationStore:
    """Transactional SQLite store extending `projects.sqlite3` with `orch_*` tables."""

    def __init__(self, db_or_store: Path | str | Any) -> None:
        if hasattr(db_or_store, "db") and hasattr(db_or_store, "connect"):
            self._parent_store = db_or_store
            self._parent_supports_write = "write" in inspect.signature(db_or_store.connect).parameters
            self.db = Path(db_or_store.db)
        else:
            self._parent_store = None
            self._parent_supports_write = False
            target = Path(db_or_store)
            if target.suffix == ".sqlite3" or target.suffix == ".db":
                target.parent.mkdir(parents=True, exist_ok=True)
                self.db = target
            else:
                target.mkdir(parents=True, exist_ok=True)
                if os.name != "nt":
                    target.chmod(0o700)
                self.db = target / "projects.sqlite3"
            wal_conn = sqlite3.connect(self.db, timeout=10, isolation_level=None)
            try:
                wal_conn.execute("PRAGMA journal_mode=WAL")
            finally:
                wal_conn.close()
        self.migrate()
        if os.name != "nt" and self.db.exists():
            self.db.chmod(0o600)

    @contextmanager
    def connect(self, write: bool = True) -> Iterator[sqlite3.Connection]:
        if self._parent_store is not None:
            ctx = (
                self._parent_store.connect(write=write)
                if self._parent_supports_write
                else self._parent_store.connect()
            )
            with ctx as conn:
                yield conn
            return
        conn = sqlite3.connect(self.db, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN DEFERRED")
            yield conn
            if write:
                conn.commit()
            else:
                conn.rollback()
        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            conn.close()

    def migrate(self) -> list[int]:
        """Apply pending schema migrations idempotently inside a transaction."""
        applied_now: list[int] = []
        with self.connect(write=True) as c:
            c.execute(
                """CREATE TABLE IF NOT EXISTS orch_schema_migrations(
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at REAL NOT NULL
                )"""
            )
            existing = {
                row["version"]
                for row in c.execute("SELECT version FROM orch_schema_migrations")
            }
            for version, name, sql in MIGRATIONS:
                if version in existing:
                    continue
                for stmt in _split_sql(sql):
                    c.execute(stmt)
                c.execute(
                    "INSERT INTO orch_schema_migrations(version, name, applied_at) VALUES(?,?,?)",
                    (version, name, time.time()),
                )
                applied_now.append(version)
        return applied_now

    def schema_versions(self) -> list[int]:
        with self.connect(write=False) as c:
            return [
                int(r["version"])
                for r in c.execute("SELECT version FROM orch_schema_migrations ORDER BY version")
            ]

    def create_run(self, run: Run) -> Run:
        with self.connect(write=True) as c:
            old = c.execute("SELECT * FROM orch_runs WHERE run_id=?", (run.run_id,)).fetchone()
            if old:
                existing = _row_to_run(old)
                if existing != run:
                    raise OperationConflictError(f"Run {run.run_id!r} already exists with different fields.")
                return existing
            c.execute(
                """INSERT INTO orch_runs(
                    run_id, project_id, chat_id, objective, created_at,
                    consumer_generation, legacy, status, coordinator_handle
                ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    run.run_id,
                    run.project_id,
                    run.chat_id,
                    run.objective,
                    run.created_at,
                    run.consumer_generation,
                    int(run.legacy),
                    run.status.value,
                    run.coordinator_handle,
                ),
            )
        return run

    def save_budget_policy(self, policy: BudgetPolicy) -> BudgetPolicy:
        with self.connect(write=True) as c:
            c.execute(
                """INSERT INTO orch_budget_policies(
                    policy_id, max_candidates, estimated_tokens, estimated_credits,
                    cancellation_rule, approving_actor, actual_tokens, actual_credits,
                    allow_paid_fallback
                ) VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(policy_id) DO UPDATE SET
                    actual_tokens=excluded.actual_tokens,
                    actual_credits=excluded.actual_credits""",
                (
                    policy.policy_id,
                    policy.max_candidates,
                    policy.estimated_tokens,
                    policy.estimated_credits,
                    policy.cancellation_rule,
                    policy.approving_actor,
                    policy.actual_tokens,
                    policy.actual_credits,
                    int(policy.allow_paid_fallback),
                ),
            )
        return policy

    def create_task(
        self,
        task: Task,
        dependencies: Sequence[TaskDependency] = (),
    ) -> Task:
        with self.connect(write=True) as c:
            self._insert_task_tx(c, task, dependencies)
        return task

    def _insert_task_tx(
        self,
        c: sqlite3.Connection,
        task: Task,
        dependencies: Sequence[TaskDependency] = (),
    ) -> None:
        old = c.execute("SELECT * FROM orch_tasks WHERE task_id=?", (task.task_id,)).fetchone()
        if old:
            if _row_to_task(old) != task:
                raise OperationConflictError(f"Task {task.task_id!r} already exists with different fields.")
            return
        c.execute(
            """INSERT INTO orch_tasks(
                task_id, run_id, project_id, title, spec, created_at,
                status, active_dispatch_id, worktree_mode, budget_policy_id, notes_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                task.task_id,
                task.run_id,
                task.project_id,
                task.title,
                task.spec,
                task.created_at,
                task.status.value,
                task.active_dispatch_id,
                task.worktree_mode.value,
                task.budget_policy_id,
                json.dumps(list(task.notes), ensure_ascii=False),
            ),
        )
        for dep in dependencies:
            c.execute(
                """INSERT OR IGNORE INTO orch_task_dependencies(
                    run_id, task_id, depends_on_task_id, required_state
                ) VALUES(?,?,?,?)""",
                (dep.run_id, dep.task_id, dep.depends_on_task_id, dep.required_state.value),
            )

    def create_dispatch(self, dispatch: Dispatch) -> tuple[Dispatch, bool]:
        """Idempotently create a dispatch; returns (dispatch, created_new)."""
        digest = _dispatch_idempotency_digest(dispatch)
        with self.connect(write=True) as c:
            return self._insert_dispatch_tx(c, dispatch, digest)

    def _insert_dispatch_tx(
        self,
        c: sqlite3.Connection,
        dispatch: Dispatch,
        digest: str,
    ) -> tuple[Dispatch, bool]:
        old = c.execute(
            "SELECT * FROM orch_dispatches WHERE operation_id=?",
            (dispatch.operation_id,),
        ).fetchone()
        if old:
            if old["payload_digest"] != digest:
                raise OperationConflictError(
                    f"Dispatch operation_id {dispatch.operation_id!r} conflict."
                )
            return _row_to_dispatch(old), False
        c.execute(
            """INSERT INTO orch_dispatches(
                dispatch_id, task_id, run_id, project_id, chat_id, agent_id,
                role, operation_id, attempt, created_at, status, worktree_lease_id,
                reply_to, payload_digest
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                dispatch.dispatch_id,
                dispatch.task_id,
                dispatch.run_id,
                dispatch.project_id,
                dispatch.chat_id,
                dispatch.agent_id,
                dispatch.role,
                dispatch.operation_id,
                dispatch.attempt,
                dispatch.created_at,
                dispatch.status.value,
                dispatch.worktree_lease_id,
                dispatch.reply_to,
                digest,
            ),
        )
        c.execute(
            "UPDATE orch_tasks SET active_dispatch_id=?, status=? WHERE task_id=?",
            (dispatch.dispatch_id, dispatch.status.value, dispatch.task_id),
        )
        return dispatch, True

    def record_receipt(self, receipt: Receipt) -> tuple[Receipt, bool]:
        """Idempotently record a receipt transition keyed by (operation_id, status)."""
        with self.connect(write=True) as c:
            return self._insert_receipt_tx(c, receipt)

    def _insert_receipt_tx(
        self,
        c: sqlite3.Connection,
        receipt: Receipt,
    ) -> tuple[Receipt, bool]:
        old = c.execute(
            "SELECT * FROM orch_receipts WHERE operation_id=? AND status=?",
            (receipt.correlation.operation_id, receipt.status.value),
        ).fetchone()
        if old:
            if old["payload_digest"] != receipt.payload_digest:
                raise OperationConflictError(
                    f"Receipt conflict for ({receipt.correlation.operation_id!r}, {receipt.status.value!r})."
                )
            return _row_to_receipt(old), False
        corr = receipt.correlation
        c.execute(
            """INSERT INTO orch_receipts(
                receipt_id, project_id, chat_id, run_id, task_id, dispatch_id,
                agent_id, operation_id, reply_to, status, payload_digest,
                recorded_at, paper_plane_id, detail
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                receipt.receipt_id,
                corr.project_id,
                corr.chat_id,
                corr.run_id,
                corr.task_id,
                corr.dispatch_id,
                corr.agent_id,
                corr.operation_id,
                corr.reply_to,
                receipt.status.value,
                receipt.payload_digest,
                receipt.recorded_at,
                receipt.paper_plane_id,
                receipt.detail,
            ),
        )
        return receipt, True

    def record_event(
        self,
        *,
        event_id: str,
        event_type: str,
        correlation: CorrelationIds,
        created_at: float,
        from_state: LifecycleState | None = None,
        to_state: LifecycleState | None = None,
        payload: Mapping[str, Any] | None = None,
    ) -> tuple[int, bool]:
        """Idempotently append an orchestration event; returns (seq, created_new)."""
        body = dict(payload or {})
        digest = canonical_digest([event_type, correlation.to_dict(), from_state.value if from_state else None, to_state.value if to_state else None, body])
        with self.connect(write=True) as c:
            return self._insert_event_tx(
                c,
                event_id=event_id,
                event_type=event_type,
                correlation=correlation,
                created_at=created_at,
                from_state=from_state,
                to_state=to_state,
                body=body,
                digest=digest,
            )

    def _insert_event_tx(
        self,
        c: sqlite3.Connection,
        *,
        event_id: str,
        event_type: str,
        correlation: CorrelationIds,
        created_at: float,
        from_state: LifecycleState | None,
        to_state: LifecycleState | None,
        body: Mapping[str, Any],
        digest: str,
    ) -> tuple[int, bool]:
        old = c.execute(
            "SELECT seq, payload_digest FROM orch_events WHERE operation_id=? AND event_type=?",
            (correlation.operation_id, event_type),
        ).fetchone()
        if old:
            if old["payload_digest"] != digest:
                raise OperationConflictError(
                    f"Event conflict for ({correlation.operation_id!r}, {event_type!r})."
                )
            return int(old["seq"]), False
        cur = c.execute(
            """INSERT INTO orch_events(
                event_id, operation_id, event_type, project_id, chat_id, run_id,
                task_id, dispatch_id, agent_id, reply_to, from_state, to_state,
                payload_json, payload_digest, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                event_id,
                correlation.operation_id,
                event_type,
                correlation.project_id,
                correlation.chat_id,
                correlation.run_id,
                correlation.task_id,
                correlation.dispatch_id,
                correlation.agent_id,
                correlation.reply_to,
                from_state.value if from_state else None,
                to_state.value if to_state else None,
                json.dumps(body, sort_keys=True, ensure_ascii=False),
                digest,
                created_at,
            ),
        )
        assert cur.lastrowid is not None
        return int(cur.lastrowid), True

    def commit_task_with_paper_plane(
        self,
        *,
        task: Task,
        dispatch: Dispatch,
        message: Message,
        receipt: Receipt,
        paper_plane: Mapping[str, Any],
        dependencies: Sequence[TaskDependency] = (),
        before_commit_hook: Callable[[sqlite3.Connection], None] | None = None,
    ) -> dict[str, Any]:
        """Atomically commit a task, dispatch, Paper Plane, linked message, receipt, and event.

        Links `orch_messages` and `orch_receipts` to `paper_planes(id)` via
        `paper_plane_id` without duplicating the Paper Plane body in `orch_messages`.
        """
        plane_id = str(paper_plane["id"])
        if message.paper_plane_id != plane_id or receipt.paper_plane_id != plane_id:
            raise ValueError("message.paper_plane_id and receipt.paper_plane_id must match paper_plane['id'].")
        disp_digest = _dispatch_idempotency_digest(dispatch)
        msg_digest = canonical_digest([message.correlation.to_dict(), message.sender, message.recipient, plane_id])
        ev_body = {"paper_plane_id": plane_id, "receipt_id": receipt.receipt_id}
        ev_digest = canonical_digest(["task_dispatched", receipt.correlation.to_dict(), task.status.value, dispatch.status.value, ev_body])

        with self.connect(write=True) as c:
            self._insert_task_tx(c, task, dependencies)
            c.execute(
                """INSERT OR IGNORE INTO paper_planes(
                    id, operation, project, sender, recipient, body, reply_to,
                    depth, digest, status, created
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    plane_id,
                    paper_plane["operation"],
                    paper_plane["project"],
                    paper_plane["sender"],
                    paper_plane["recipient"],
                    paper_plane["body"],
                    paper_plane.get("reply_to"),
                    int(paper_plane.get("depth", 0)),
                    paper_plane["digest"],
                    paper_plane.get("status", "queued"),
                    float(paper_plane["created"]),
                ),
            )
            saved_dispatch, _ = self._insert_dispatch_tx(c, dispatch, disp_digest)
            # Store NULL body when linked to paper_planes so the plane body is not duplicated.
            old_msg = c.execute(
                "SELECT payload_digest FROM orch_messages WHERE operation_id=?",
                (message.correlation.operation_id,),
            ).fetchone()
            if old_msg:
                if old_msg["payload_digest"] != msg_digest:
                    raise OperationConflictError("Message operation_id conflict.")
            else:
                corr = message.correlation
                c.execute(
                    """INSERT INTO orch_messages(
                        message_id, kind, project_id, chat_id, run_id, task_id,
                        dispatch_id, agent_id, operation_id, reply_to, sender,
                        recipient, body, created_at, paper_plane_id, encoding, payload_digest
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        message.message_id,
                        message.kind.value,
                        corr.project_id,
                        corr.chat_id,
                        corr.run_id,
                        corr.task_id,
                        corr.dispatch_id,
                        corr.agent_id,
                        corr.operation_id,
                        corr.reply_to,
                        message.sender,
                        message.recipient,
                        None,
                        message.created_at,
                        plane_id,
                        message.encoding,
                        msg_digest,
                    ),
                )
            saved_receipt, _ = self._insert_receipt_tx(c, receipt)
            seq, _ = self._insert_event_tx(
                c,
                event_id=f"ev:{receipt.receipt_id}",
                event_type="task_dispatched",
                correlation=receipt.correlation,
                created_at=receipt.recorded_at,
                from_state=task.status,
                to_state=dispatch.status,
                body=ev_body,
                digest=ev_digest,
            )
            if before_commit_hook is not None:
                before_commit_hook(c)

        return {
            "task_id": task.task_id,
            "dispatch_id": saved_dispatch.dispatch_id,
            "paper_plane_id": plane_id,
            "receipt_id": saved_receipt.receipt_id,
            "event_seq": seq,
        }

    def create_gate(self, gate: Gate) -> tuple[Gate, bool]:
        digest = canonical_digest(gate.to_dict())
        with self.connect(write=True) as c:
            old = c.execute(
                "SELECT * FROM orch_gates WHERE operation_id=?",
                (gate.correlation.operation_id,),
            ).fetchone()
            if old:
                if old["payload_digest"] != digest:
                    raise OperationConflictError(f"Gate operation_id {gate.correlation.operation_id!r} conflict.")
                return _row_to_gate(old), False
            corr = gate.correlation
            c.execute(
                """INSERT INTO orch_gates(
                    gate_id, project_id, chat_id, run_id, task_id, dispatch_id,
                    agent_id, operation_id, reply_to, question, options_json,
                    created_at, status, resolved_answer, resolved_by, resolved_at, payload_digest
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    gate.gate_id,
                    corr.project_id,
                    corr.chat_id,
                    corr.run_id,
                    corr.task_id,
                    corr.dispatch_id,
                    corr.agent_id,
                    corr.operation_id,
                    corr.reply_to,
                    gate.question,
                    json.dumps(list(gate.options), ensure_ascii=False),
                    gate.created_at,
                    gate.status.value,
                    gate.resolved_answer,
                    gate.resolved_by,
                    gate.resolved_at,
                    digest,
                ),
            )
            return gate, True

    def resolve_gate(
        self,
        gate_id: str,
        *,
        answer: str,
        actor: str,
        resolved_at: float,
    ) -> Gate:
        """Transactional first-resolution-wins gate update."""
        with self.connect(write=True) as c:
            row = c.execute("SELECT * FROM orch_gates WHERE gate_id=?", (gate_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown gate_id: {gate_id!r}")
            current = _row_to_gate(row)
            updated = _resolve_gate_contract(current, answer=answer, actor=actor, resolved_at=resolved_at)
            if updated != current:
                c.execute(
                    """UPDATE orch_gates
                       SET status=?, resolved_answer=?, resolved_by=?, resolved_at=?
                       WHERE gate_id=? AND status='pending'""",
                    (
                        updated.status.value,
                        updated.resolved_answer,
                        updated.resolved_by,
                        updated.resolved_at,
                        gate_id,
                    ),
                )
            return updated

    def record_verification(self, evidence: VerificationEvidence) -> VerificationEvidence:
        with self.connect(write=True) as c:
            c.execute(
                """INSERT OR IGNORE INTO orch_verification_evidence(
                    evidence_id, task_id, dispatch_id, run_id, verifier_agent_id,
                    worktree_revision, checks_json, passed, verified_at, artifact_refs_json
                ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    evidence.evidence_id,
                    evidence.task_id,
                    evidence.dispatch_id,
                    evidence.run_id,
                    evidence.verifier_agent_id,
                    evidence.worktree_revision,
                    json.dumps([c_item.__dict__ for c_item in evidence.checks], ensure_ascii=False),
                    int(evidence.passed),
                    evidence.verified_at,
                    json.dumps(list(evidence.artifact_refs), ensure_ascii=False),
                ),
            )
        return evidence

    def complete_task(
        self,
        *,
        task_id: str,
        dispatch_id: str,
        evidence_id: str,
        operation_id: str,
        expected_revision: str,
        completed_at: float,
    ) -> dict[str, Any]:
        """Idempotent, evidence-gated worker completion bound to (task_id, dispatch_id)."""
        with self.connect(write=True) as c:
            existing = c.execute(
                "SELECT * FROM orch_worker_completions WHERE task_id=?",
                (task_id,),
            ).fetchone()
            if existing:
                if (
                    existing["dispatch_id"] == dispatch_id
                    and existing["evidence_id"] == evidence_id
                    and existing["operation_id"] == operation_id
                ):
                    return dict(existing) | {"duplicate": True}
                raise OperationConflictError(
                    f"Task {task_id!r} already completed by dispatch {existing['dispatch_id']!r}."
                )
            task_row = c.execute("SELECT * FROM orch_tasks WHERE task_id=?", (task_id,)).fetchone()
            if not task_row:
                raise KeyError(f"Unknown task_id: {task_id!r}")
            ev_row = c.execute(
                "SELECT * FROM orch_verification_evidence WHERE evidence_id=?",
                (evidence_id,),
            ).fetchone()
            evidence = _row_to_evidence(ev_row) if ev_row else None
            validate_completion(
                LifecycleState(task_row["status"]),
                task_id=task_id,
                dispatch_id=dispatch_id,
                active_dispatch_id=task_row["active_dispatch_id"],
                evidence=evidence,
                expected_revision=expected_revision,
            )
            c.execute(
                """INSERT INTO orch_worker_completions(
                    task_id, dispatch_id, evidence_id, operation_id, completed_at
                ) VALUES(?,?,?,?,?)""",
                (task_id, dispatch_id, evidence_id, operation_id, completed_at),
            )
            c.execute("UPDATE orch_tasks SET status='completed' WHERE task_id=?", (task_id,))
            c.execute("UPDATE orch_dispatches SET status='completed' WHERE dispatch_id=?", (dispatch_id,))
            return {
                "task_id": task_id,
                "dispatch_id": dispatch_id,
                "evidence_id": evidence_id,
                "operation_id": operation_id,
                "completed_at": completed_at,
                "duplicate": False,
            }

    def set_task_status(self, task_id: str, status: LifecycleState) -> None:
        with self.connect(write=True) as c:
            c.execute("UPDATE orch_tasks SET status=? WHERE task_id=?", (status.value, task_id))

    def get_task(self, task_id: str) -> Task | None:
        with self.connect(write=False) as c:
            row = c.execute("SELECT * FROM orch_tasks WHERE task_id=?", (task_id,)).fetchone()
            return _row_to_task(row) if row else None

    def read_events(
        self,
        *,
        project_id: str | None = None,
        run_id: str | None = None,
        task_id: str | None = None,
        dispatch_id: str | None = None,
        after_seq: int = 0,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Cursor-based bounded event read ordered by monotonic `seq`."""
        page_limit = _clamp_limit(limit, DEFAULT_EVENT_LIMIT)
        clauses = ["seq > ?"]
        params: list[Any] = [int(after_seq)]
        for col, val in (
            ("project_id", project_id),
            ("run_id", run_id),
            ("task_id", task_id),
            ("dispatch_id", dispatch_id),
        ):
            if val is not None:
                clauses.append(f"{col} = ?")
                params.append(val)
        params.append(page_limit + 1)
        sql = f"SELECT * FROM orch_events WHERE {' AND '.join(clauses)} ORDER BY seq ASC LIMIT ?"
        with self.connect(write=False) as c:
            rows = [dict(r) for r in c.execute(sql, params)]
        has_more = len(rows) > page_limit
        page = rows[:page_limit]
        for item in page:
            item["payload"] = json.loads(item.pop("payload_json"))
        next_cursor = int(page[-1]["seq"]) if (page and has_more) else None
        return {"events": page, "next_cursor": next_cursor, "has_more": has_more, "limit": page_limit}

    def list_runs(
        self,
        *,
        project_id: str | None = None,
        status: str | None = None,
        cursor: int | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Bounded run summaries (defaults to 10; abbreviated objectives)."""
        page_limit = _clamp_limit(limit, DEFAULT_SUMMARY_LIMIT)
        clauses: list[str] = []
        params: list[Any] = []
        if cursor is not None:
            clauses.append("seq < ?")
            params.append(int(cursor))
        if project_id is not None:
            clauses.append("project_id = ?")
            params.append(project_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(page_limit + 1)
        with self.connect(write=False) as c:
            rows = [dict(r) for r in c.execute(f"SELECT * FROM orch_runs {where} ORDER BY seq DESC LIMIT ?", params)]
        has_more = len(rows) > page_limit
        page = rows[:page_limit]
        summaries = [
            {
                "seq": int(r["seq"]),
                "run_id": r["run_id"],
                "project_id": r["project_id"],
                "chat_id": r["chat_id"],
                "objective_summary": abbreviate_text(r["objective"]),
                "status": r["status"],
                "consumer_generation": int(r["consumer_generation"]),
                "legacy": bool(r["legacy"]),
                "created_at": r["created_at"],
            }
            for r in page
        ]
        next_cursor = summaries[-1]["seq"] if (summaries and has_more) else None
        return {"runs": summaries, "next_cursor": next_cursor, "has_more": has_more, "limit": page_limit}

    def list_messages(
        self,
        *,
        project_id: str | None = None,
        run_id: str | None = None,
        recipient: str | None = None,
        cursor: int | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Bounded inbox listing resolving linked `paper_planes` rows without duplication."""
        page_limit = _clamp_limit(limit, DEFAULT_SUMMARY_LIMIT)
        clauses: list[str] = []
        params: list[Any] = []
        if cursor is not None:
            clauses.append("m.seq < ?")
            params.append(int(cursor))
        if project_id is not None:
            clauses.append("m.project_id = ?")
            params.append(project_id)
        if run_id is not None:
            clauses.append("m.run_id = ?")
            params.append(run_id)
        if recipient is not None:
            clauses.append("m.recipient = ?")
            params.append(recipient)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(page_limit + 1)
        sql = f"""
            SELECT m.*, p.body AS plane_body, p.status AS plane_status
            FROM orch_messages m
            LEFT JOIN paper_planes p ON p.id = m.paper_plane_id
            {where}
            ORDER BY m.seq DESC
            LIMIT ?
        """
        with self.connect(write=False) as c:
            rows = [dict(r) for r in c.execute(sql, params)]
        has_more = len(rows) > page_limit
        page = rows[:page_limit]
        items = []
        for r in page:
            body_text = r["plane_body"] if r["paper_plane_id"] else (r["body"] or "")
            items.append(
                {
                    "seq": int(r["seq"]),
                    "message_id": r["message_id"],
                    "kind": r["kind"],
                    "project_id": r["project_id"],
                    "run_id": r["run_id"],
                    "task_id": r["task_id"],
                    "dispatch_id": r["dispatch_id"],
                    "operation_id": r["operation_id"],
                    "sender": r["sender"],
                    "recipient": r["recipient"],
                    "paper_plane_id": r["paper_plane_id"],
                    "plane_status": r["plane_status"],
                    "body_summary": abbreviate_text(body_text),
                    "encoding": r["encoding"],
                    "created_at": r["created_at"],
                }
            )
        next_cursor = items[-1]["seq"] if (items and has_more) else None
        return {"messages": items, "next_cursor": next_cursor, "has_more": has_more, "limit": page_limit}


def _dispatch_idempotency_digest(dispatch: Dispatch) -> str:
    """Hash semantic dispatch fields (excluding wall-clock created_at) for safe retries."""
    data = dispatch.to_dict()
    data.pop("created_at", None)
    return canonical_digest(data)


def _split_sql(script: str) -> list[str]:
    return [stmt.strip() for stmt in script.split(";") if stmt.strip()]


def _row_to_run(row: sqlite3.Row) -> Run:
    return Run(
        run_id=row["run_id"],
        project_id=row["project_id"],
        chat_id=row["chat_id"],
        objective=row["objective"],
        created_at=float(row["created_at"]),
        consumer_generation=int(row["consumer_generation"]),
        legacy=bool(row["legacy"]),
        status=LifecycleState(row["status"]),
        coordinator_handle=row["coordinator_handle"],
    )


def _row_to_task(row: sqlite3.Row) -> Task:
    return Task(
        task_id=row["task_id"],
        run_id=row["run_id"],
        project_id=row["project_id"],
        title=row["title"],
        spec=row["spec"],
        created_at=float(row["created_at"]),
        status=LifecycleState(row["status"]),
        active_dispatch_id=row["active_dispatch_id"],
        worktree_mode=WorktreeMode(row["worktree_mode"]),
        budget_policy_id=row["budget_policy_id"],
        notes=tuple(json.loads(row["notes_json"])),
    )


def _row_to_dispatch(row: sqlite3.Row) -> Dispatch:
    return Dispatch(
        dispatch_id=row["dispatch_id"],
        task_id=row["task_id"],
        run_id=row["run_id"],
        project_id=row["project_id"],
        chat_id=row["chat_id"],
        agent_id=row["agent_id"],
        role=row["role"],
        operation_id=row["operation_id"],
        attempt=int(row["attempt"]),
        created_at=float(row["created_at"]),
        status=LifecycleState(row["status"]),
        worktree_lease_id=row["worktree_lease_id"],
        reply_to=row["reply_to"],
    )


def _row_to_receipt(row: sqlite3.Row) -> Receipt:
    return Receipt(
        receipt_id=row["receipt_id"],
        correlation=CorrelationIds(
            project_id=row["project_id"],
            chat_id=row["chat_id"],
            run_id=row["run_id"],
            operation_id=row["operation_id"],
            task_id=row["task_id"],
            dispatch_id=row["dispatch_id"],
            agent_id=row["agent_id"],
            reply_to=row["reply_to"],
        ),
        status=LifecycleState(row["status"]),
        payload_digest=row["payload_digest"],
        recorded_at=float(row["recorded_at"]),
        paper_plane_id=row["paper_plane_id"],
        detail=row["detail"],
    )


def _row_to_gate(row: sqlite3.Row) -> Gate:
    return Gate(
        gate_id=row["gate_id"],
        correlation=CorrelationIds(
            project_id=row["project_id"],
            chat_id=row["chat_id"],
            run_id=row["run_id"],
            operation_id=row["operation_id"],
            task_id=row["task_id"],
            dispatch_id=row["dispatch_id"],
            agent_id=row["agent_id"],
            reply_to=row["reply_to"],
        ),
        question=row["question"],
        options=tuple(json.loads(row["options_json"])),
        created_at=float(row["created_at"]),
        status=GateStatus(row["status"]),
        resolved_answer=row["resolved_answer"],
        resolved_by=row["resolved_by"],
        resolved_at=float(row["resolved_at"]) if row["resolved_at"] is not None else None,
    )


def _row_to_evidence(row: sqlite3.Row) -> VerificationEvidence:
    checks = tuple(VerificationCheck(**c) for c in json.loads(row["checks_json"]))
    return VerificationEvidence(
        evidence_id=row["evidence_id"],
        task_id=row["task_id"],
        dispatch_id=row["dispatch_id"],
        run_id=row["run_id"],
        verifier_agent_id=row["verifier_agent_id"],
        worktree_revision=row["worktree_revision"],
        checks=checks,
        passed=bool(row["passed"]),
        verified_at=float(row["verified_at"]),
        artifact_refs=tuple(json.loads(row["artifact_refs_json"])),
    )
