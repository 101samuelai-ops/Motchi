"""Phase 3 tests: shared process host, tree-kill without orphans, bounded output, secrets, recovery."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration import LifecycleState  # noqa: E402
from motchi_orchestration.process_host import (  # noqa: E402
    ProcessHost,
    ProcessSpec,
    classify_restart_recovery,
)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class Phase3ProcessHostTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.host = ProcessHost(self.root / "artifacts")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cancel_kills_entire_process_tree_without_orphans(self) -> None:
        child_pid_file = self.root / "grandchild.pid"
        # Parent spawns a grandchild sleeping for 60s, writes grandchild PID, then sleeps.
        script = (
            "import subprocess, sys, time; "
            f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
            f"open({str(child_pid_file)!r}, 'w').write(str(p.pid)); "
            "time.sleep(60)"
        )
        spec = ProcessSpec(
            command=(sys.executable, "-c", script),
            cwd=str(self.root),
            agent_id="codex",
            run_id="run-1",
            task_id="task-1",
            dispatch_id="disp-cancel",
            timeout_seconds=20.0,
        )

        result_box: list = []
        worker = threading.Thread(target=lambda: result_box.append(self.host.run(spec)))
        worker.start()

        deadline = time.monotonic() + 5.0
        while not child_pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(child_pid_file.exists(), "grandchild pid file was not written")
        grandchild_pid = int(child_pid_file.read_text(encoding="utf-8").strip())
        self.assertTrue(_pid_alive(grandchild_pid))

        self.assertTrue(self.host.cancel("disp-cancel"))
        worker.join(timeout=5.0)
        self.assertEqual(len(result_box), 1)
        self.assertEqual(result_box[0].status, LifecycleState.CANCELLED)
        self.assertTrue(result_box[0].cancelled)

        # Wait briefly for kernel reap and confirm grandchild is dead (no orphan tree).
        reap_deadline = time.monotonic() + 2.0
        while _pid_alive(grandchild_pid) and time.monotonic() < reap_deadline:
            time.sleep(0.05)
        self.assertFalse(_pid_alive(grandchild_pid), "Grandchild process survived cancellation!")

    def test_bounded_output_truncation_artifact_and_secret_redaction(self) -> None:
        spec = ProcessSpec(
            command=(sys.executable, "-c", "print('A' * 500); import sys; print('E' * 500, file=sys.stderr)"),
            cwd=str(self.root),
            agent_id="codex",
            run_id="run-1",
            task_id="task-1",
            dispatch_id="disp-bound",
            max_output_bytes=128,
            env={"GEMINI_API_KEY": "super-secret-key", "MOTCHI_MODE": "test"},
        )
        res = self.host.run(spec)
        self.assertEqual(res.status, LifecycleState.REPORTED)
        self.assertEqual(res.exit_code, 0)
        self.assertTrue(res.stdout_truncated)
        self.assertTrue(res.stderr_truncated)
        self.assertLessEqual(len(res.stdout.encode("utf-8")), 128)
        self.assertLessEqual(len(res.stderr.encode("utf-8")), 128)

        # Full output exists in bounded log artifact file.
        artifact_text = Path(res.log_artifact_path).read_text(encoding="utf-8")
        self.assertIn("A" * 500, artifact_text)
        self.assertIn("E" * 500, artifact_text)

        # Secrets are redacted in recorded env policy.
        self.assertEqual(res.env_policy["GEMINI_API_KEY"], "<REDACTED>")
        self.assertEqual(res.env_policy["MOTCHI_MODE"], "test")
        self.assertNotIn("super-secret-key", str(res.to_dict()))

    def test_timeout_warm_session_fallback_and_restart_classification(self) -> None:
        self.host.register_warm_session("codex", str(self.root), "warm-sess-1")
        ok_spec = ProcessSpec(
            command=(sys.executable, "-c", "print('ok')"),
            cwd=str(self.root),
            agent_id="codex",
            run_id="run-1",
            task_id="task-1",
            dispatch_id="disp-warm",
        )
        ok_res = self.host.run(ok_spec)
        self.assertTrue(ok_res.warm_reused)
        self.assertEqual(ok_res.session_id, "warm-sess-1")

        # Timeout marks FAILED and invalidates warm session -> next call cold-starts.
        slow_spec = ProcessSpec(
            command=(sys.executable, "-c", "import time; time.sleep(5)"),
            cwd=str(self.root),
            agent_id="codex",
            run_id="run-1",
            task_id="task-1",
            dispatch_id="disp-timeout",
            timeout_seconds=0.2,
        )
        slow_res = self.host.run(slow_spec)
        self.assertEqual(slow_res.status, LifecycleState.FAILED)
        self.assertTrue(slow_res.timed_out)

        cold_res = self.host.run(ok_spec)
        self.assertFalse(cold_res.warm_reused)
        self.assertIsNone(cold_res.session_id)

        # Restart recovery classification distinguishes failed vs uncertain without replay.
        self.assertEqual(
            classify_restart_recovery(had_durable_exit_code=True, exit_code=1, was_cancelled=False, pid_alive=False),
            LifecycleState.FAILED,
        )
        self.assertEqual(
            classify_restart_recovery(had_durable_exit_code=False, exit_code=None, was_cancelled=False, pid_alive=False),
            LifecycleState.UNCERTAIN,
        )
        self.assertEqual(
            classify_restart_recovery(had_durable_exit_code=False, exit_code=None, was_cancelled=False, pid_alive=True),
            LifecycleState.WORKING,
        )


if __name__ == "__main__":
    unittest.main()
