"""Phase 6 tests: role-based BabelTele fan-out/race with isolated worktrees and evidence selection."""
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
    BudgetPolicy,
    BudgetPolicyError,
    LifecycleState,
    OrchestrationStore,
    Run,
)
from motchi_orchestration.fanout import CandidateSpec, RoleBasedFanoutCoordinator  # noqa: E402
from motchi_orchestration.process_host import ProcessHost  # noqa: E402
from motchi_orchestration.worktrees import HybridWorktreeManager  # noqa: E402


def _init_repo(path: Path) -> str:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@motchi.local"], cwd=str(path), check=True)
    subprocess.run(["git", "config", "user.name", "Motchi Test"], cwd=str(path), check=True)
    (path / "README.md").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), check=True, capture_output=True, text=True).stdout.strip()


class Phase6FanoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        self.head = _init_repo(self.repo)
        self.store = OrchestrationStore(self.root / "state")
        self.store.create_run(Run("run-f1", "proj-f1", "chat-f1", "Fan-out race", 1.0))
        self.wt = HybridWorktreeManager(self.store, self.root / "worktrees", max_concurrent_per_repo=4)
        self.host = ProcessHost(self.root / "artifacts")
        self.coord = RoleBasedFanoutCoordinator(self.store, self.wt, self.host)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_fast_failing_candidate_loses_to_slower_evidence_backed_candidate(self) -> None:
        budget = BudgetPolicy(
            policy_id="bud-f1",
            max_candidates=2,
            estimated_tokens=4000,
            estimated_credits=0.0,
            cancellation_rule="cancel-losers-after-verify",
            approving_actor="user-samuel",
        )
        # Candidate A finishes instantly but writes WRONG content (fails verify).
        # Candidate B sleeps 0.15s and writes CORRECT content (passes verify).
        cand_a = CandidateSpec(
            candidate_id="fast-bad",
            agent_id="codex",
            command=(sys.executable, "-c", "open('answer.txt', 'w').write('WRONG'); print('fast-done')"),
            estimated_tokens=600,
        )
        cand_b = CandidateSpec(
            candidate_id="slow-good",
            agent_id="claude-code",
            command=(sys.executable, "-c", "import time; time.sleep(0.15); open('answer.txt', 'w').write('PASS'); print('slow-done')"),
            estimated_tokens=700,
        )

        semantic = (
            "Goal: Write PASS into answer.txt\n"
            "Acceptance criteria: answer.txt contains exact string PASS\n"
            "Constraints: Backend only, isolated worktrees"
        )
        res = self.coord.run_fanout(
            project_id="proj-f1",
            chat_id="chat-f1",
            run_id="run-f1",
            task_id="task-f1",
            title="Evidence race",
            semantic_contract=semantic,
            protected_literals={"expected_value": "PASS", "base_revision": self.head},
            budget=budget,
            repo_root=str(self.repo),
            candidates=[cand_a, cand_b],
            verify_command=(sys.executable, "-c", "assert open('answer.txt').read() == 'PASS'"),
        )

        self.assertEqual(res["status"], "completed")
        # Evidence-selected winner is slow-good, NOT fast-bad!
        self.assertEqual(res["selected_candidate"], "slow-good")
        self.assertEqual(res["envelope_encoding"], "babeltele")
        self.assertEqual(res["canonical_fallback"], semantic)
        self.assertEqual(res["usage"]["actual_tokens"], 1300)
        self.assertEqual(self.store.get_task("task-f1").status, LifecycleState.COMPLETED)

        # Two candidates ran in distinct worktree paths with zero collision; loser cancelled with receipt preserved.
        paths = {o["worktree_path"] for o in res["outcomes"]}
        self.assertEqual(len(paths), 2)
        loser = next(o for o in res["outcomes"] if o["candidate_id"] == "fast-bad")
        self.assertTrue(loser["cancelled_as_loser"])
        self.assertFalse(loser["evidence_passed"])
        self.assertTrue(loser["receipt_id"])

    def test_fanout_rejected_when_exceeding_budget_max_candidates(self) -> None:
        tiny_budget = BudgetPolicy("bud-tiny", 1, 1000, 0.0, "cancel", "user-samuel")
        with self.assertRaises(BudgetPolicyError):
            self.coord.run_fanout(
                project_id="proj-f1",
                chat_id="chat-f1",
                run_id="run-f1",
                task_id="task-f2",
                title="Over budget",
                semantic_contract="Goal: Test",
                protected_literals={},
                budget=tiny_budget,
                repo_root=str(self.repo),
                candidates=[
                    CandidateSpec("a", "codex", (sys.executable, "-c", "print(1)")),
                    CandidateSpec("b", "claude-code", (sys.executable, "-c", "print(2)")),
                ],
                verify_command=(sys.executable, "-c", "print(1)"),
            )


if __name__ == "__main__":
    unittest.main()
