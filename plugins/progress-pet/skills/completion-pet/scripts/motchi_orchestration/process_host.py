"""Phase 3 shared process/session host with bounded output, tree-kill, and restart classification.

One public process boundary for agent CLIs and helper workers:
- process-group spawn + full process-tree termination on cancel/timeout (no orphans)
- bounded stdout/stderr in memory with explicit truncation flags + log artifact file
- sanitized environment metadata (never records secret-like env vars)
- warm session pool + cold-start recovery
- restart reconciliation distinguishing `failed` vs `uncertain` without replaying work
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
from typing import Any, Mapping, Sequence

from .contracts import LifecycleState, canonical_digest

SECRET_KEY_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH", "COOKIE")


def sanitize_env_policy(env: Mapping[str, str] | None) -> dict[str, str]:
    """Return a secret-free summary of environment keys for audit metadata."""
    if not env:
        return {}
    redacted: dict[str, str] = {}
    for k, v in env.items():
        upper = k.upper()
        if any(marker in upper for marker in SECRET_KEY_MARKERS):
            redacted[k] = "<REDACTED>"
        else:
            redacted[k] = str(v)[:120]
    return redacted


@dataclass(frozen=True)
class ProcessSpec:
    command: tuple[str, ...]
    cwd: str
    agent_id: str
    run_id: str
    task_id: str
    dispatch_id: str
    session_id: str | None = None
    timeout_seconds: float = 30.0
    max_output_bytes: int = 8192
    env: Mapping[str, str] | None = None

    def __post_init__(self) -> None:
        if not self.command or any(not isinstance(arg, str) for arg in self.command):
            raise ValueError("command must be a non-empty tuple of strings.")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0.")
        if self.max_output_bytes < 64:
            raise ValueError("max_output_bytes must be >= 64.")

    @property
    def command_digest(self) -> str:
        return canonical_digest(list(self.command))


@dataclass(frozen=True)
class ProcessResult:
    agent_id: str
    run_id: str
    task_id: str
    dispatch_id: str
    session_id: str | None
    worktree_path: str
    command_digest: str
    env_policy: dict[str, str]
    status: LifecycleState  # reported | failed | cancelled | uncertain
    exit_code: int | None
    timed_out: bool
    cancelled: bool
    stdout: str
    stderr: str
    stdout_truncated: bool
    stderr_truncated: bool
    log_artifact_path: str
    duration_ms: float
    warm_reused: bool = False

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data


class ManagedProcessHandle:
    """Handle for an in-flight process allowing thread-safe process-tree cancellation."""

    def __init__(self, proc: subprocess.Popen[bytes]) -> None:
        self.proc = proc
        self.cancelled = False
        self._lock = threading.Lock()

    def cancel(self, grace_seconds: float = 0.5) -> None:
        with self._lock:
            self.cancelled = True
            _kill_process_tree(self.proc, grace_seconds=grace_seconds)


def _kill_process_tree(proc: subprocess.Popen[bytes], *, grace_seconds: float = 0.5) -> None:
    if proc.poll() is not None:
        return
    if os.name == "posix":
        try:
            pgid = os.getpgid(proc.pid)
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + grace_seconds
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                return
            time.sleep(0.02)
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass
    else:  # pragma: no cover - Windows fallback
        proc.terminate()
        try:
            proc.wait(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            proc.kill()


def _bounded_read(stream: Any, limit: int, artifact_file: Path, label: str) -> tuple[str, bool]:
    """Read stream completely into artifact file while keeping at most `limit` bytes in memory."""
    kept = bytearray()
    truncated = False
    artifact_file.parent.mkdir(parents=True, exist_ok=True)
    with artifact_file.open("ab") as log_out:
        log_out.write(f"--- {label} ---\n".encode("utf-8"))
        while True:
            chunk = stream.read(4096)
            if not chunk:
                break
            log_out.write(chunk)
            if len(kept) < limit:
                room = limit - len(kept)
                kept.extend(chunk[:room])
                if len(chunk) > room:
                    truncated = True
            else:
                truncated = True
    return kept.decode("utf-8", errors="replace"), truncated


class ProcessHost:
    """Shared process host with bounded output, tree-kill, warm session registry, and recovery."""

    def __init__(self, artifact_dir: Path | str) -> None:
        self.artifact_dir = Path(artifact_dir).resolve()
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._active: dict[str, ManagedProcessHandle] = {}
        self._warm_sessions: dict[tuple[str, str], dict[str, Any]] = {}

    def register_warm_session(self, agent_id: str, cwd: str, session_id: str) -> None:
        with self._lock:
            self._warm_sessions[(agent_id, str(Path(cwd).resolve()))] = {
                "session_id": session_id,
                "healthy": True,
                "updated_at": time.time(),
            }

    def invalidate_warm_session(self, agent_id: str, cwd: str) -> None:
        with self._lock:
            self._warm_sessions.pop((agent_id, str(Path(cwd).resolve())), None)

    def resolve_session(self, agent_id: str, cwd: str, requested_session_id: str | None) -> tuple[str | None, bool]:
        """Return (session_id, warm_reused). Falls back to cold start if no healthy warm session."""
        if requested_session_id:
            return requested_session_id, False
        key = (agent_id, str(Path(cwd).resolve()))
        with self._lock:
            entry = self._warm_sessions.get(key)
            if entry and entry.get("healthy"):
                return str(entry["session_id"]), True
        return None, False

    def cancel(self, dispatch_id: str, *, grace_seconds: float = 0.5) -> bool:
        with self._lock:
            handle = self._active.get(dispatch_id)
        if handle is None:
            return False
        handle.cancel(grace_seconds=grace_seconds)
        return True

    def run(self, spec: ProcessSpec) -> ProcessResult:
        started = time.monotonic()
        session_id, warm_reused = self.resolve_session(spec.agent_id, spec.cwd, spec.session_id)
        env_map = dict(os.environ)
        if spec.env:
            env_map.update(spec.env)
        env_policy = sanitize_env_policy(spec.env)
        artifact_path = self.artifact_dir / f"{spec.dispatch_id}-{spec.command_digest[:12]}.log"
        if artifact_path.exists():
            artifact_path.unlink()

        proc = subprocess.Popen(
            list(spec.command),
            cwd=spec.cwd,
            env=env_map,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
        handle = ManagedProcessHandle(proc)
        with self._lock:
            self._active[spec.dispatch_id] = handle

        out_box: list[tuple[str, bool]] = [("", False)]
        err_box: list[tuple[str, bool]] = [("", False)]
        t_out = threading.Thread(
            target=lambda: out_box.__setitem__(0, _bounded_read(proc.stdout, spec.max_output_bytes, artifact_path, "stdout")),
            daemon=True,
        )
        t_err = threading.Thread(
            target=lambda: err_box.__setitem__(0, _bounded_read(proc.stderr, spec.max_output_bytes, artifact_path, "stderr")),
            daemon=True,
        )
        t_out.start()
        t_err.start()

        timed_out = False
        try:
            proc.wait(timeout=spec.timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_process_tree(proc)
            proc.wait(timeout=5)
        finally:
            t_out.join(timeout=5)
            t_err.join(timeout=5)
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()
            with self._lock:
                self._active.pop(spec.dispatch_id, None)

        duration_ms = round((time.monotonic() - started) * 1000.0, 3)
        rc = proc.returncode
        if handle.cancelled:
            status = LifecycleState.CANCELLED
            self.invalidate_warm_session(spec.agent_id, spec.cwd)
        elif timed_out or rc != 0:
            status = LifecycleState.FAILED
            self.invalidate_warm_session(spec.agent_id, spec.cwd)
        else:
            status = LifecycleState.REPORTED

        return ProcessResult(
            agent_id=spec.agent_id,
            run_id=spec.run_id,
            task_id=spec.task_id,
            dispatch_id=spec.dispatch_id,
            session_id=session_id,
            worktree_path=str(Path(spec.cwd).resolve()),
            command_digest=spec.command_digest,
            env_policy=env_policy,
            status=status,
            exit_code=rc,
            timed_out=timed_out,
            cancelled=handle.cancelled,
            stdout=out_box[0][0],
            stderr=err_box[0][0],
            stdout_truncated=out_box[0][1],
            stderr_truncated=err_box[0][1],
            log_artifact_path=str(artifact_path),
            duration_ms=duration_ms,
            warm_reused=warm_reused,
        )


def classify_restart_recovery(
    *,
    had_durable_exit_code: bool,
    exit_code: int | None,
    was_cancelled: bool,
    pid_alive: bool,
) -> LifecycleState:
    """Distinguish `failed`, `cancelled`, `working`, and `uncertain` on restart without replay."""
    if was_cancelled:
        return LifecycleState.CANCELLED
    if had_durable_exit_code:
        return LifecycleState.REPORTED if exit_code == 0 else LifecycleState.FAILED
    if pid_alive:
        return LifecycleState.WORKING
    # Process vanished with no durable exit receipt -> uncertain, never blindly replay.
    return LifecycleState.UNCERTAIN
