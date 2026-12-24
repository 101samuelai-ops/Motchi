"""Phase 5 tests: sequential orchestration vertical slice, restart recovery, generation rebinding."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration import (  # noqa: E402
    AnswerConflictError,
    LifecycleState,
    OrchestrationStore,
)
from motchi_orchestration.process_host import ProcessHost  # noqa: E402
from motchi_orchestration.runner import SequentialOrchestrator  # noqa: E402
from motchi_orchestration.worktrees import HybridWorktreeManager  # noqa: E402


def _init_repo(path: Path) -> str:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@motchi.local"], cwd=str(path), check=True)
    subprocess.run(["git", "config", "user.name", "Motchi Test"], cwd=str(path), check=True)
    (path / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), check=True, capture_output=True, text=True).stdout.strip()


class Phase5VerticalSliceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        self.head = _init_repo(self.repo)
        self.state_dir = self.root / "state"
        self.wt_dir = self.root / "worktrees"
        self.art_dir = self.root / "artifacts"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _make_orch(self) -> SequentialOrchestrator:
        store = OrchestrationStore(self.state_dir)
        wt = HybridWorktreeManager(store, self.wt_dir)
        host = ProcessHost(self.art_dir)
        return SequentialOrchestrator(store, wt, host)

    def test_vertical_slice_survives_restart_requires_verification_and_blocks_uncertain_replay(self) -> None:
        orch = self._make_orch()
        orch.start_run(
            run_id="run-v1",
            project_id="proj-v1",
            chat_id="chat-v1",
            objective="Sequential vertical slice",
            operation_id="op-run-v1",
        )
        dispatched = orch.dispatch_task_with_paper_plane(
            run_id="run-v1",
            project_id="proj-v1",
            chat_id="chat-v1",
            task_id="task-v1",
            dispatch_id="disp-v1",
            operation_id="op-disp-v1",
            title="Update value",
            spec="Write marker file in worktree",
            worker_agent_id="codex",
            repo_root=str(self.repo),
            explicit_worktree=True,
        )
        self.assertEqual(dispatched["base_revision"], self.head)

        # Simulate process restart: instantiate brand-new Orchestrator against same SQLite DB.
        restarted = self._make_orch()
        rebound = restarted.rebind_after_restart(
            project_id="proj-v1",
            run_id="run-v1",
            new_coordinator_handle="coord-2",
            operation_id="op-rebind-1",
            repo_root=str(self.repo),
        )
        self.assertEqual(rebound["consumer_generation"], 2)
        self.assertIn("lease:disp-v1", rebound["worktree_reconciliation"]["quarantined"])

        # Execute worker + verifier in isolated worktree.
        res = restarted.execute_and_verify(
            project_id="proj-v1",
            chat_id="chat-v1",
            run_id="run-v1",
            task_id="task-v1",
            dispatch_id="disp-v1",
            worker_agent_id="codex",
            verifier_agent_id="claude-code",
            worktree_path=dispatched["lease"]["worktree_path"],
            expected_revision=self.head,
            worker_command=(sys.executable, "-c", "open('marker.txt', 'w').write('ok'); print('worker-ok')"),
            verify_command=(sys.executable, "-c", "assert open('marker.txt').read() == 'ok'; print('verify-ok')"),
        )
        self.assertEqual(res["status"], "completed")
        self.assertEqual(restarted.store.get_task("task-v1").status, LifecycleState.COMPLETED)

        # Linked Paper Plane receipt preserved.
        receipts = restarted.mcp.call("receipt_show", {"operation_id": "op-disp-v1"}, role="coordinator", actor_id="coord-2")
        self.assertEqual(receipts["receipts"][0]["paper_plane_id"], "plane:op-disp-v1")

        # Uncertain task cannot be double-dispatched.
        restarted.store.create_task(
            restarted.store.get_task("task-v1").__class__(
                "task-unc", "run-v1", "proj-v1", "Uncertain task", "Spec", 10.0, status=LifecycleState.UNCERTAIN, active_dispatch_id="disp-unc-1"
            )
        )
        with self.assertRaises(ValueError):
            restarted.dispatch_task_with_paper_plane(
                run_id="run-v1",
                project_id="proj-v1",
                chat_id="chat-v1",
                task_id="task-unc",
                dispatch_id="disp-unc-2",
                operation_id="op-disp-unc-2",
                title="Uncertain task",
                spec="Spec",
                worker_agent_id="codex",
                repo_root=str(self.repo),
            )

        # Decision gate conflict detection works on the vertical slice.
        restarted.mcp.call(
            "gate_create",
            {"project_id": "proj-v1", "run_id": "run-v1", "gate_id": "g1", "question": "Deploy?", "options": ["yes", "no"], "operation_id": "op-g1"},
            role="coordinator",
            actor_id="coord-2",
        )
        restarted.mcp.call(
            "gate_resolve",
            {"project_id": "proj-v1", "run_id": "run-v1", "gate_id": "g1", "answer": "no", "operation_id": "op-g1-res1"},
            role="user",
            actor_id="user-samuel",
        )
        with self.assertRaises(AnswerConflictError):
            restarted.mcp.call(
                "gate_resolve",
                {"project_id": "proj-v1", "run_id": "run-v1", "gate_id": "g1", "answer": "yes", "operation_id": "op-g1-res2"},
                role="user",
                actor_id="user-samuel",
            )


if __name__ == "__main__":
    unittest.main()
