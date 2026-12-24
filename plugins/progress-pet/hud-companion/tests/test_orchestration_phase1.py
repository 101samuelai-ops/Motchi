"""Phase 1 tests: transactional SQLite migrations, concurrency, atomicity, crash/reopen, cursors."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from agent_mailbox import Mailbox  # noqa: E402
from agent_store import AgentStore  # noqa: E402
from motchi_orchestration import (  # noqa: E402
    AnswerConflictError,
    BudgetPolicy,
    CorrelationIds,
    DEFAULT_EVENT_LIMIT,
    DEFAULT_SUMMARY_LIMIT,
    Dispatch,
    Gate,
    GateStatus,
    LifecycleState,
    MAX_PAGE_LIMIT,
    Message,
    MessageKind,
    OperationConflictError,
    OrchestrationStore,
    Receipt,
    Run,
    Task,
    TaskDependency,
    VerificationCheck,
    VerificationEvidence,
    VerificationGateError,
    canonical_digest,
)


def _corr(op_id: str, *, run_id: str = "run-01", task_id: str = "task-01", dispatch_id: str = "disp-01") -> CorrelationIds:
    return CorrelationIds(
        project_id="proj-01",
        chat_id="chat-01",
        run_id=run_id,
        operation_id=op_id,
        task_id=task_id,
        dispatch_id=dispatch_id,
        agent_id="codex",
    )


class Phase1StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_migration_is_restart_safe_and_coexists_with_agent_store(self) -> None:
        agent_store = AgentStore(self.root)
        Mailbox(agent_store)
        orch = OrchestrationStore(agent_store)
        self.assertEqual(orch.schema_versions(), [1])
        # Running migrate again and reopening is a clean no-op.
        self.assertEqual(orch.migrate(), [])
        reopened = OrchestrationStore(agent_store.db)
        self.assertEqual(reopened.schema_versions(), [1])

        with reopened.connect(write=False) as c:
            tables = {
                row["name"]
                for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")
            }
            indexes = {
                row["name"]
                for row in c.execute("SELECT name FROM sqlite_master WHERE type='index'")
            }
        expected_tables = {
            "paper_planes",
            "orch_schema_migrations",
            "orch_runs",
            "orch_tasks",
            "orch_task_dependencies",
            "orch_dispatches",
            "orch_worker_claims",
            "orch_messages",
            "orch_gates",
            "orch_receipts",
            "orch_events",
            "orch_verification_evidence",
            "orch_worker_completions",
            "orch_worktree_leases",
            "orch_budget_policies",
            "orch_bots",
            "orch_bot_memory_revisions",
            "orch_triggers",
            "orch_escalations",
        }
        self.assertTrue(expected_tables <= tables)
        self.assertIn("idx_orch_events_cursor", indexes)
        self.assertIn("idx_orch_messages_recipient", indexes)

    def test_concurrent_inserts_do_not_create_duplicate_operations(self) -> None:
        store = OrchestrationStore(self.root)
        store.create_run(Run("run-01", "proj-01", "chat-01", "Concurrency test", 1.0))
        store.create_task(Task("task-01", "run-01", "proj-01", "Task 1", "Spec", 2.0))

        dispatch = Dispatch(
            dispatch_id="disp-01",
            task_id="task-01",
            run_id="run-01",
            project_id="proj-01",
            chat_id="chat-01",
            agent_id="codex",
            role="implementer",
            operation_id="op-concurrent-disp",
            attempt=1,
            created_at=3.0,
        )
        receipt = Receipt(
            receipt_id="rcpt-01",
            correlation=_corr("op-concurrent-rcpt"),
            status=LifecycleState.DISPATCHED,
            payload_digest=canonical_digest({"step": 1}),
            recorded_at=4.0,
        )

        with ThreadPoolExecutor(max_workers=8) as pool:
            disp_results = list(pool.map(lambda _: store.create_dispatch(dispatch), range(8)))
            rcpt_results = list(pool.map(lambda _: store.record_receipt(receipt), range(8)))
            ev_results = list(
                pool.map(
                    lambda idx: store.record_event(
                        event_id=f"ev-race-{idx}",
                        event_type="dispatch_sent",
                        correlation=_corr("op-concurrent-ev"),
                        created_at=5.0,
                        to_state=LifecycleState.DISPATCHED,
                        payload={"attempt": 1},
                    ),
                    range(8),
                )
            )

        self.assertEqual(sum(1 for _, created in disp_results if created), 1)
        self.assertEqual(sum(1 for _, created in rcpt_results if created), 1)
        self.assertEqual(sum(1 for _, created in ev_results if created), 1)
        self.assertEqual(len({seq for seq, _ in ev_results}), 1)

        with store.connect(write=False) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM orch_dispatches").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM orch_receipts").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM orch_events").fetchone()[0], 1)

        # Reusing the same operation_id with a different payload must raise OperationConflictError.
        conflicting = Dispatch(
            dispatch_id="disp-02",
            task_id="task-01",
            run_id="run-01",
            project_id="proj-01",
            chat_id="chat-01",
            agent_id="claude-code",
            role="implementer",
            operation_id="op-concurrent-disp",
            attempt=2,
            created_at=6.0,
        )
        with self.assertRaises(OperationConflictError):
            store.create_dispatch(conflicting)

    def test_atomic_task_plus_paper_plane_receipt_commit_and_rollback(self) -> None:
        store = OrchestrationStore(self.root)
        store.create_run(Run("run-01", "proj-01", "chat-01", "Atomic commit test", 1.0))

        task = Task("task-atomic", "run-01", "proj-01", "Atomic task", "Full spec", 2.0)
        dispatch = Dispatch(
            dispatch_id="disp-atomic",
            task_id="task-atomic",
            run_id="run-01",
            project_id="proj-01",
            chat_id="chat-01",
            agent_id="codex",
            role="implementer",
            operation_id="op-atomic-1",
            attempt=1,
            created_at=3.0,
        )
        corr = _corr("op-atomic-1", task_id="task-atomic", dispatch_id="disp-atomic")
        plane = {
            "id": "plane-atomic-1",
            "operation": "op-atomic-1",
            "project": "proj-01",
            "sender": "mailbox:motchi",
            "recipient": "mailbox:codex",
            "body": "Canonical Paper Plane payload body",
            "reply_to": None,
            "depth": 0,
            "digest": canonical_digest("Canonical Paper Plane payload body"),
            "status": "queued",
            "created": 3.0,
        }
        msg = Message(
            message_id="msg-atomic-1",
            kind=MessageKind.DISPATCH,
            correlation=corr,
            sender="motchi",
            recipient="codex",
            body="Canonical Paper Plane payload body",
            created_at=3.0,
            paper_plane_id="plane-atomic-1",
        )
        rcpt = Receipt(
            receipt_id="rcpt-atomic-1",
            correlation=corr,
            status=LifecycleState.DISPATCHED,
            payload_digest=plane["digest"],
            recorded_at=3.0,
            paper_plane_id="plane-atomic-1",
        )

        # Simulated crash before commit must roll back ALL 6 tables atomically.
        def _boom(_conn) -> None:
            raise RuntimeError("simulated power loss")

        with self.assertRaises(RuntimeError):
            store.commit_task_with_paper_plane(
                task=task,
                dispatch=dispatch,
                message=msg,
                receipt=rcpt,
                paper_plane=plane,
                before_commit_hook=_boom,
            )

        with store.connect(write=False) as c:
            for tbl in ("orch_tasks", "orch_dispatches", "paper_planes", "orch_messages", "orch_receipts", "orch_events"):
                self.assertEqual(c.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0], 0, f"{tbl} leaked uncommitted row")

        # Now commit cleanly and verify linked Paper Plane body is NOT duplicated in orch_messages.
        result = store.commit_task_with_paper_plane(
            task=task,
            dispatch=dispatch,
            message=msg,
            receipt=rcpt,
            paper_plane=plane,
        )
        self.assertEqual(result["paper_plane_id"], "plane-atomic-1")

        with store.connect(write=False) as c:
            row = c.execute("SELECT body, paper_plane_id FROM orch_messages WHERE message_id='msg-atomic-1'").fetchone()
            self.assertIsNone(row["body"])
            self.assertEqual(row["paper_plane_id"], "plane-atomic-1")

        inbox = store.list_messages(project_id="proj-01", recipient="codex")
        self.assertEqual(len(inbox["messages"]), 1)
        self.assertEqual(inbox["messages"][0]["body_summary"], "Canonical Paper Plane payload body")
        self.assertEqual(inbox["messages"][0]["paper_plane_id"], "plane-atomic-1")

    def test_crash_reopen_preserves_state_gate_conflict_and_verified_completion(self) -> None:
        store = OrchestrationStore(self.root)
        store.save_budget_policy(
            BudgetPolicy("budget-1", 2, 4000, 0.0, "cancel-losers", "user-samuel")
        )
        store.create_run(Run("run-01", "proj-01", "chat-01", "Persist across reopen", 1.0))
        store.create_task(Task("task-01", "run-01", "proj-01", "T1", "S1", 2.0, budget_policy_id="budget-1"))
        store.create_task(
            Task("task-02", "run-01", "proj-01", "T2", "S2", 2.5),
            dependencies=(TaskDependency("task-02", "task-01", "run-01"),),
        )
        store.create_dispatch(
            Dispatch("disp-01", "task-01", "run-01", "proj-01", "chat-01", "codex", "implementer", "op-d1", 1, 3.0)
        )
        store.create_gate(Gate("gate-01", _corr("op-g1"), "Ship Phase 1?", ("yes", "no"), 4.0))
        store.resolve_gate("gate-01", answer="yes", actor="user-samuel", resolved_at=5.0)

        # Reopen fresh store instance from disk.
        reopened = OrchestrationStore(self.root)
        self.assertEqual(reopened.get_task("task-01").active_dispatch_id, "disp-01")

        # Gate resolution survived reopen and rejects conflicting answer.
        with self.assertRaises(AnswerConflictError):
            reopened.resolve_gate("gate-01", answer="no", actor="user-samuel", resolved_at=6.0)
        same = reopened.resolve_gate("gate-01", answer="yes", actor="user-samuel", resolved_at=7.0)
        self.assertEqual(same.status, GateStatus.RESOLVED)

        # Completion before verifying fails closed.
        ev = VerificationEvidence(
            evidence_id="ev-01",
            task_id="task-01",
            dispatch_id="disp-01",
            run_id="run-01",
            verifier_agent_id="claude-code",
            worktree_revision="5d4e135",
            checks=(VerificationCheck("unit", "python3 -m unittest", True, 0),),
            passed=True,
            verified_at=8.0,
        )
        reopened.record_verification(ev)
        with self.assertRaises(VerificationGateError):
            reopened.complete_task(
                task_id="task-01",
                dispatch_id="disp-01",
                evidence_id="ev-01",
                operation_id="op-complete-1",
                expected_revision="5d4e135",
                completed_at=9.0,
            )

        reopened.set_task_status("task-01", LifecycleState.VERIFYING)
        done1 = reopened.complete_task(
            task_id="task-01",
            dispatch_id="disp-01",
            evidence_id="ev-01",
            operation_id="op-complete-1",
            expected_revision="5d4e135",
            completed_at=9.0,
        )
        self.assertFalse(done1["duplicate"])
        # Repeat is idempotent; conflicting operation raises OperationConflictError.
        done2 = reopened.complete_task(
            task_id="task-01",
            dispatch_id="disp-01",
            evidence_id="ev-01",
            operation_id="op-complete-1",
            expected_revision="5d4e135",
            completed_at=9.5,
        )
        self.assertTrue(done2["duplicate"])
        with self.assertRaises(OperationConflictError):
            reopened.complete_task(
                task_id="task-01",
                dispatch_id="disp-01",
                evidence_id="ev-01",
                operation_id="op-complete-other",
                expected_revision="5d4e135",
                completed_at=10.0,
            )

    def test_bounded_reads_and_cursor_pagination(self) -> None:
        store = OrchestrationStore(self.root)
        long_obj = "Objective " + ("detail " * 50)
        for i in range(65):
            store.create_run(Run(f"run-{i:03d}", "proj-01", "chat-01", long_obj, float(i)))
            store.record_event(
                event_id=f"ev-{i:03d}",
                event_type="run_created",
                correlation=_corr(f"op-run-{i:03d}", run_id=f"run-{i:03d}"),
                created_at=float(i),
            )

        # Default run listing is bounded to DEFAULT_SUMMARY_LIMIT (10) with abbreviated text.
        default_page = store.list_runs(project_id="proj-01")
        self.assertEqual(len(default_page["runs"]), DEFAULT_SUMMARY_LIMIT)
        self.assertTrue(default_page["has_more"])
        self.assertLessEqual(len(default_page["runs"][0]["objective_summary"]), 160)

        # Requesting an unbounded/huge limit clamps to MAX_PAGE_LIMIT (50).
        clamped = store.list_runs(project_id="proj-01", limit=500)
        self.assertEqual(len(clamped["runs"]), MAX_PAGE_LIMIT)
        self.assertEqual(clamped["limit"], MAX_PAGE_LIMIT)

        # Cursor pagination walks all 65 runs with zero duplicates/omissions.
        seen_runs: list[str] = []
        cursor = None
        while True:
            page = store.list_runs(project_id="proj-01", cursor=cursor, limit=17)
            seen_runs.extend(r["run_id"] for r in page["runs"])
            if not page["has_more"]:
                self.assertIsNone(page["next_cursor"])
                break
            cursor = page["next_cursor"]
        self.assertEqual(len(seen_runs), 65)
        self.assertEqual(len(set(seen_runs)), 65)

        # Cursor-based event reads walk all 65 events in strict ascending seq order.
        default_ev = store.read_events(project_id="proj-01")
        self.assertEqual(len(default_ev["events"]), DEFAULT_EVENT_LIMIT)
        self.assertEqual(store.read_events(project_id="proj-01", limit=999)["limit"], MAX_PAGE_LIMIT)

        seen_seqs: list[int] = []
        after = 0
        while True:
            page = store.read_events(project_id="proj-01", after_seq=after, limit=19)
            seen_seqs.extend(e["seq"] for e in page["events"])
            if not page["has_more"]:
                self.assertIsNone(page["next_cursor"])
                break
            after = page["next_cursor"]
        self.assertEqual(len(seen_seqs), 65)
        self.assertEqual(seen_seqs, sorted(set(seen_seqs)))


if __name__ == "__main__":
    unittest.main()
