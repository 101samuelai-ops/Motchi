"""Phase 4 tests: permissioned MCP tools (read-only vs mutating, role guards, idempotent receipts)."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration import OrchestrationStore  # noqa: E402
from motchi_orchestration.mcp_tools import (  # noqa: E402
    MUTATING_TOOLS,
    OrchestrationMCPTools,
    PermissionDeniedError,
    READ_ONLY_TOOLS,
)


class Phase4MCPToolsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = OrchestrationStore(Path(self._tmp.name))
        self.mcp = OrchestrationMCPTools(self.store)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_tool_catalog_has_all_12_readonly_and_16_mutating_tools(self) -> None:
        catalog = self.mcp.list_tools()
        self.assertEqual(len(catalog["read_only"]), 12)
        self.assertEqual(len(catalog["mutating"]), 16)
        self.assertEqual(set(catalog["read_only"]), READ_ONLY_TOOLS)
        self.assertEqual(set(catalog["mutating"]), MUTATING_TOOLS)
        self.assertTrue(READ_ONLY_TOOLS.isdisjoint(MUTATING_TOOLS))

    def test_full_mcp_lifecycle_idempotency_and_authorization(self) -> None:
        # Read-only surface rejects mutating tool.
        with self.assertRaises(PermissionDeniedError):
            self.mcp.call(
                "run_create",
                {"project_id": "p1", "run_id": "r1", "objective": "x", "operation_id": "op-ro"},
                role="coordinator",
                actor_id="coord",
                allow_mutations=False,
            )

        # Coordinator creates run, task, dispatch.
        r1 = self.mcp.call(
            "run_create",
            {"project_id": "p1", "chat_id": "c1", "run_id": "r1", "objective": "MCP flow", "operation_id": "op-run"},
            role="coordinator",
            actor_id="coord-1",
        )
        self.assertIn("receipt_id", r1)

        t1 = self.mcp.call(
            "task_create",
            {"project_id": "p1", "chat_id": "c1", "run_id": "r1", "task_id": "t1", "title": "Build", "spec": "Do it", "operation_id": "op-task"},
            role="coordinator",
            actor_id="coord-1",
        )
        self.assertIn("receipt_id", t1)

        d1 = self.mcp.call(
            "dispatch_create",
            {"project_id": "p1", "chat_id": "c1", "run_id": "r1", "task_id": "t1", "dispatch_id": "d1", "agent_id": "codex", "operation_id": "op-disp"},
            role="coordinator",
            actor_id="coord-1",
        )
        # Repeated mutation returns original receipt idempotently.
        d1_repeat = self.mcp.call(
            "dispatch_create",
            {"project_id": "p1", "chat_id": "c1", "run_id": "r1", "task_id": "t1", "dispatch_id": "d1", "agent_id": "codex", "operation_id": "op-disp"},
            role="coordinator",
            actor_id="coord-1",
        )
        self.assertTrue(d1_repeat["duplicate"])
        self.assertEqual(d1_repeat["receipt_id"], d1["receipt_id"])

        # Worker claims and reports; worker CANNOT submit verification or complete task!
        self.mcp.call(
            "dispatch_claim",
            {"project_id": "p1", "run_id": "r1", "task_id": "t1", "dispatch_id": "d1", "operation_id": "op-claim"},
            role="worker",
            actor_id="codex",
        )
        self.mcp.call(
            "dispatch_report",
            {"project_id": "p1", "run_id": "r1", "task_id": "t1", "dispatch_id": "d1", "operation_id": "op-rep", "summary": "done"},
            role="worker",
            actor_id="codex",
        )
        with self.assertRaises(PermissionDeniedError):
            self.mcp.call(
                "task_complete",
                {"project_id": "p1", "run_id": "r1", "task_id": "t1", "dispatch_id": "d1", "evidence_id": "ev1", "expected_revision": "18f538d", "operation_id": "op-bad"},
                role="worker",
                actor_id="codex",
            )
        # Reviewer also CANNOT complete task!
        with self.assertRaises(PermissionDeniedError):
            self.mcp.call(
                "task_complete",
                {"project_id": "p1", "run_id": "r1", "task_id": "t1", "dispatch_id": "d1", "evidence_id": "ev1", "expected_revision": "18f538d", "operation_id": "op-bad2"},
                role="reviewer",
                actor_id="claude-code",
            )

        # Verifier submits revision-bound evidence and completes task.
        self.mcp.call(
            "verification_submit",
            {
                "project_id": "p1",
                "run_id": "r1",
                "task_id": "t1",
                "dispatch_id": "d1",
                "evidence_id": "ev1",
                "worktree_revision": "18f538d",
                "passed": True,
                "checks": [{"name": "unit", "command": "pytest", "passed": True, "exit_code": 0}],
                "operation_id": "op-ver",
            },
            role="verifier",
            actor_id="verifier-1",
        )
        done = self.mcp.call(
            "task_complete",
            {
                "project_id": "p1",
                "run_id": "r1",
                "task_id": "t1",
                "dispatch_id": "d1",
                "evidence_id": "ev1",
                "expected_revision": "18f538d",
                "operation_id": "op-comp",
            },
            role="verifier",
            actor_id="verifier-1",
        )
        self.assertEqual(done["task_id"], "t1")
        self.assertIn("receipt_id", done)

        # Read-only queries succeed and reflect completed state.
        shown = self.mcp.call("task_show", {"task_id": "t1"}, role="reviewer", actor_id="rev-1", allow_mutations=False)
        self.assertEqual(shown["task"]["status"], "completed")
        ev = self.mcp.call("verification_show", {"task_id": "t1"}, role="reviewer", actor_id="rev-1", allow_mutations=False)
        self.assertEqual(len(ev["evidence"]), 1)


if __name__ == "__main__":
    unittest.main()
