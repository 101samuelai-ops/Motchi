"""Phase 2 tests: hybrid worktree manager, base-ref fallback, concurrency, leases, recovery."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration import (  # noqa: E402
    Dispatch,
    LifecycleState,
    OrchestrationStore,
    Run,
    Task,
    WorktreeMode,
)
from motchi_orchestration.worktrees import (  # noqa: E402
    GitUnavailableError,
    HybridWorktreeManager,
    WorktreeConflictError,
    choose_worktree_mode,
    resolve_base_ref,
)


def _init_repo(path: Path) -> str:
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main"], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@motchi.local"], cwd=str(path), check=True)
    subprocess.run(["git", "config", "user.name", "Motchi Test"], cwd=str(path), check=True)
    (path / "README.md").write_text("hello\n", encoding="utf-8")
    (path / "sub").mkdir()
    (path / "sub" / "a.txt").write_text("a\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(path), check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(path), check=True, capture_output=True)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), check=True, capture_output=True, text=True).stdout.strip()


class Phase2WorktreeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.repo = self.root / "repo"
        self.wt_root = self.root / "worktrees"
        self.head = _init_repo(self.repo)
        self.store = OrchestrationStore(self.root / "state")
        self.store.create_run(Run("run-1", "proj-1", "chat-1", "Phase 2 worktree tests", 1.0))
        self.store.create_task(Task("task-1", "run-1", "proj-1", "T1", "S1", 2.0))
        self.store.create_dispatch(
            Dispatch("disp-1", "task-1", "run-1", "proj-1", "chat-1", "codex", "implementer", "op-1", 1, 3.0)
        )
        self.mgr = HybridWorktreeManager(self.store, self.wt_root, max_concurrent_per_repo=2)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_hybrid_mode_selection_policy(self) -> None:
        self.assertEqual(choose_worktree_mode(), WorktreeMode.REUSE_CHECKOUT)
        self.assertEqual(choose_worktree_mode(parallel_candidates=2), WorktreeMode.GIT_WORKTREE)
        self.assertEqual(choose_worktree_mode(risky=True), WorktreeMode.GIT_WORKTREE)
        self.assertEqual(choose_worktree_mode(long_running=True), WorktreeMode.GIT_WORKTREE)
        self.assertEqual(choose_worktree_mode(explicit_worktree=True), WorktreeMode.GIT_WORKTREE)
        self.assertEqual(choose_worktree_mode(read_only_review=True), WorktreeMode.PINNED_CHECKPOINT)

    def test_stale_custom_ref_falls_back_safely_and_invalid_repo_fails_clearly(self) -> None:
        res = resolve_base_ref(self.repo, requested_ref="refs/heads/does-not-exist", persisted_ref="main")
        self.assertEqual(res.source, "persisted")
        self.assertEqual(res.revision, self.head)
        self.assertEqual(res.fell_back_from, "refs/heads/does-not-exist")

        res2 = resolve_base_ref(self.repo, requested_ref="stale-a", persisted_ref="stale-b")
        self.assertEqual(res2.source, "detected_default")
        self.assertEqual(res2.revision, self.head)

        not_a_repo = self.root / "not-a-repo"
        not_a_repo.mkdir()
        with self.assertRaises(GitUnavailableError):
            resolve_base_ref(not_a_repo)

    def test_concurrent_same_name_create_allows_only_one_winner(self) -> None:
        def _attempt(idx: int) -> str:
            try:
                lease, _ = self.mgr.create(
                    repo_root=self.repo,
                    lease_id=f"lease-{idx}",
                    run_id="run-1",
                    task_id="task-1",
                    dispatch_id="disp-1",
                    owner_agent_id="codex",
                    name="shared-candidate",
                    requested_ref="main",
                )
                return f"ok:{lease.worktree_path}"
            except WorktreeConflictError:
                return "conflict"

        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes = list(pool.map(_attempt, range(4)))
        winners = [o for o in outcomes if o.startswith("ok:")]
        self.assertEqual(len(winners), 1)
        self.assertEqual(outcomes.count("conflict"), 3)

    def test_worktree_lifecycle_restart_quarantine_and_active_delete_protection(self) -> None:
        lease, resolved = self.mgr.create(
            repo_root=self.repo,
            lease_id="lease-active",
            run_id="run-1",
            task_id="task-1",
            dispatch_id="disp-1",
            owner_agent_id="codex",
            name="cand-a",
            requested_ref="main",
            branch_name="motchi/cand-a",
            sparse_paths=("sub",),
        )
        self.assertEqual(lease.base_revision, self.head)
        self.assertEqual(resolved.revision, self.head)
        info = self.mgr.inspect("lease-active")
        self.assertTrue(info["exists"])
        self.assertEqual(info["head_revision"], self.head)

        # Move works cleanly.
        moved = self.mgr.move(self.repo, "lease-active", "cand-a-moved")
        self.assertTrue(Path(moved.worktree_path).exists())

        # Active or uncertain lease CANNOT be deleted.
        with self.assertRaises(WorktreeConflictError):
            self.mgr.remove(self.repo, "lease-active")
        self.mgr.set_lease_status("lease-active", LifecycleState.UNCERTAIN)
        with self.assertRaises(WorktreeConflictError):
            self.mgr.remove(self.repo, "lease-active")

        # Restart reconciliation quarantines uncertain lease and never deletes it.
        report = self.mgr.reconcile_after_restart(self.repo)
        self.assertIn("lease-active", report["quarantined"])
        self.assertEqual(self.mgr.cleanup_completed(self.repo), [])
        self.assertTrue(Path(moved.worktree_path).exists())

        # Once both dispatch and lease reach terminal state, explicit cleanup removes it.
        with self.store.connect(write=True) as c:
            c.execute("UPDATE orch_dispatches SET status='completed' WHERE dispatch_id='disp-1'")
        self.mgr.set_lease_status("lease-active", LifecycleState.COMPLETED)
        cleaned = self.mgr.cleanup_completed(self.repo)
        self.assertEqual(cleaned, ["lease-active"])
        self.assertFalse(Path(moved.worktree_path).exists())


if __name__ == "__main__":
    unittest.main()
