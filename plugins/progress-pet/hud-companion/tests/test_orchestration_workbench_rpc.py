"""Tests for Workbench orchestration RPC bridge powering the Right-Rail MRT Agent Map."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from agent_store import AgentStore  # noqa: E402
from motchi_orchestration import (  # noqa: E402
    AnswerConflictError,
    BudgetPolicy,
    CorrelationIds,
    Dispatch,
    Gate,
    LifecycleState,
    OrchestrationStore,
    Run,
    Task,
)
from workbench import Workbench  # noqa: E402


class WorkbenchOrchRPCTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.agent_store = AgentStore(self.root)
        self.wb = Workbench(self.agent_store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_orch_map_snapshot_gate_resolve_reconcile_and_budget_preview(self) -> None:
        # Empty project returns empty snapshot cleanly.
        empty = self.wb.call("orch_map_snapshot", {"project_id": "proj-1"})
        self.assertEqual(empty["runs"], [])
        self.assertEqual(empty["tasks"], [])

        # Populate orchestration store sharing the exact same projects.sqlite3.
        orch = OrchestrationStore(self.agent_store)
        orch.save_budget_policy(BudgetPolicy("bud-1", 2, 4000, 0.0, "cancel", "user-samuel"))
        orch.create_run(Run("run-1", "proj-1", "chat-1", "Build MRT UI", 1.0))
        orch.create_task(Task("task-1", "run-1", "proj-1", "Implement map", "Spec", 2.0, budget_policy_id="bud-1"))
        orch.create_dispatch(
            Dispatch("disp-1", "task-1", "run-1", "proj-1", "chat-1", "codex", "implementer", "op-d1", 1, 3.0, status=LifecycleState.UNCERTAIN)
        )
        orch.create_gate(
            Gate(
                "gate-1",
                CorrelationIds("proj-1", "chat-1", "run-1", "op-g1", task_id="task-1", dispatch_id="disp-1"),
                "Clean up losing worktree?",
                ("yes", "no"),
                4.0,
            )
        )

        snap = self.wb.call("orch_map_snapshot", {"project_id": "proj-1"})
        self.assertEqual(len(snap["runs"]), 1)
        self.assertEqual(len(snap["tasks"]), 1)
        self.assertEqual(len(snap["dispatches"]), 1)
        self.assertEqual(len(snap["gates"]), 1)
        self.assertEqual(snap["gates"][0]["options"], ["yes", "no"])

        # Resolve gate via Workbench RPC; conflicting second answer raises AnswerConflictError.
        res = self.wb.call(
            "orch_gate_resolve",
            {"project_id": "proj-1", "run_id": "run-1", "gate_id": "gate-1", "answer": "yes", "operation_id": "op-ui-g1"},
        )
        self.assertEqual(res["gate"]["resolved_answer"], "yes")
        with self.assertRaises(AnswerConflictError):
            self.wb.call(
                "orch_gate_resolve",
                {"project_id": "proj-1", "run_id": "run-1", "gate_id": "gate-1", "answer": "no", "operation_id": "op-ui-g2"},
            )

        # Reconcile uncertain dispatch via Workbench RPC.
        rec = self.wb.call(
            "orch_dispatch_reconcile",
            {
                "project_id": "proj-1",
                "run_id": "run-1",
                "task_id": "task-1",
                "dispatch_id": "disp-1",
                "reconciled_status": "reported",
                "operation_id": "op-ui-rec1",
            },
        )
        self.assertEqual(rec["status"], "reported")

        # Budget preview via Workbench RPC.
        preview = self.wb.call("orch_budget_preview", {"policy_id": "bud-1", "candidate_count": 2})
        self.assertTrue(preview["allowed"])
        over = self.wb.call("orch_budget_preview", {"policy_id": "bud-1", "candidate_count": 3})
        self.assertFalse(over["allowed"])


if __name__ == "__main__":
    unittest.main()
