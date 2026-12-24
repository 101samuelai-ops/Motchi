"""Phase 2 hybrid Git worktree manager with base-ref resolution, leases, and recovery.

Policy:
- Simple sequential work may reuse the current checkout (`REUSE_CHECKOUT`).
- Parallel candidates, risky tasks, long-running tasks, or explicit requests
  force an isolated `git worktree` (`GIT_WORKTREE`).
- Read-only reviews use `PINNED_CHECKPOINT`.

Safeguards:
- Base-ref resolution: requested ref -> usable persisted repo ref -> detected
  default -> None (clear `GitUnavailableError` if git lookup fails).
- Safe name/path allocator with path reservation, in-flight dedup, and per-repo
  concurrency limit.
- Restart reconciliation quarantines active/uncertain worktrees and NEVER
  deletes a worktree tied to an active or uncertain dispatch.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time
from typing import Any

from .contracts import LifecycleState, WorktreeLease, WorktreeMode
from .store import OrchestrationStore

SAFE_NAME_RE = re.compile(r"[^a-zA-Z0-9._-]+")
ACTIVE_LEASE_STATES = frozenset({
    LifecycleState.DISPATCHED,
    LifecycleState.CLAIMED,
    LifecycleState.WORKING,
    LifecycleState.REPORTED,
    LifecycleState.VERIFYING,
    LifecycleState.BLOCKED,
    LifecycleState.UNCERTAIN,
})


class GitUnavailableError(RuntimeError):
    """Raised when git is unavailable or the target directory is not a valid git repo."""


class WorktreeConflictError(ValueError):
    """Raised when a path/lease is already reserved, in-flight, or protected."""


class WorktreeConcurrencyError(RuntimeError):
    """Raised when per-repository concurrent worktree creation exceeds the limit."""


@dataclass(frozen=True)
class BaseRefResolution:
    ref: str | None
    revision: str | None
    source: str  # requested | persisted | detected_default | none
    fell_back_from: str | None = None


def choose_worktree_mode(
    *,
    parallel_candidates: int = 1,
    risky: bool = False,
    long_running: bool = False,
    explicit_worktree: bool = False,
    read_only_review: bool = False,
) -> WorktreeMode:
    """Decide whether to reuse checkout, force a real git worktree, or use a pinned checkpoint."""
    if read_only_review and not explicit_worktree:
        return WorktreeMode.PINNED_CHECKPOINT
    if explicit_worktree or parallel_candidates > 1 or risky or long_running:
        return WorktreeMode.GIT_WORKTREE
    return WorktreeMode.REUSE_CHECKOUT


def _git(repo_root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitUnavailableError(f"Git execution failed: {exc}") from exc
    if check and proc.returncode != 0:
        raise GitUnavailableError(
            f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}"
        )
    return proc


def _resolve_rev(repo_root: Path, ref: str) -> str | None:
    proc = _git(repo_root, "rev-parse", "--verify", f"{ref}^{{commit}}", check=False)
    if proc.returncode != 0:
        return None
    rev = proc.stdout.strip()
    return rev if rev else None


def resolve_base_ref(
    repo_root: Path | str,
    *,
    requested_ref: str | None = None,
    persisted_ref: str | None = None,
) -> BaseRefResolution:
    """Resolve base ref: requested -> persisted -> detected default -> None."""
    root = Path(repo_root).resolve()
    probe = _git(root, "rev-parse", "--is-inside-work-tree", check=False)
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        raise GitUnavailableError(f"{root} is not a valid git repository.")

    stale_from: str | None = None
    if requested_ref:
        rev = _resolve_rev(root, requested_ref)
        if rev:
            return BaseRefResolution(ref=requested_ref, revision=rev, source="requested")
        stale_from = requested_ref

    if persisted_ref:
        rev = _resolve_rev(root, persisted_ref)
        if rev:
            return BaseRefResolution(
                ref=persisted_ref,
                revision=rev,
                source="persisted",
                fell_back_from=stale_from,
            )
        stale_from = stale_from or persisted_ref

    sym = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    candidates: list[str] = []
    if sym.returncode == 0 and sym.stdout.strip():
        candidates.append(sym.stdout.strip())
    candidates.extend(["main", "master", "HEAD"])
    for cand in candidates:
        rev = _resolve_rev(root, cand)
        if rev:
            return BaseRefResolution(
                ref=cand,
                revision=rev,
                source="detected_default",
                fell_back_from=stale_from,
            )
    return BaseRefResolution(ref=None, revision=None, source="none", fell_back_from=stale_from)


def _safe_slug(name: str) -> str:
    cleaned = SAFE_NAME_RE.sub("-", name.strip()).strip("-.")
    if not cleaned or cleaned in (".", ".."):
        raise ValueError(f"Invalid worktree name: {name!r}")
    return cleaned[:80]


class HybridWorktreeManager:
    """Thread-safe worktree manager with lease persistence in `OrchestrationStore`."""

    def __init__(
        self,
        store: OrchestrationStore,
        worktree_root: Path | str,
        *,
        max_concurrent_per_repo: int = 2,
    ) -> None:
        self.store = store
        self.worktree_root = Path(worktree_root).resolve()
        self.worktree_root.mkdir(parents=True, exist_ok=True)
        self.max_concurrent_per_repo = max(1, int(max_concurrent_per_repo))
        self._lock = threading.Lock()
        self._in_flight_paths: set[str] = set()
        self._repo_active_creates: dict[str, int] = {}

    def _reserve_slot(self, repo_key: str, target_path: Path) -> None:
        key = str(target_path.resolve())
        with self._lock:
            if key in self._in_flight_paths:
                raise WorktreeConflictError(f"Worktree path {key!r} creation is already in flight.")
            if target_path.exists():
                raise WorktreeConflictError(f"Worktree path {key!r} already exists on disk.")
            active = self._repo_active_creates.get(repo_key, 0)
            if active >= self.max_concurrent_per_repo:
                raise WorktreeConcurrencyError(
                    f"Per-repo concurrent worktree creation limit ({self.max_concurrent_per_repo}) reached."
                )
            self._in_flight_paths.add(key)
            self._repo_active_creates[repo_key] = active + 1

    def _release_slot(self, repo_key: str, target_path: Path) -> None:
        key = str(target_path.resolve())
        with self._lock:
            self._in_flight_paths.discard(key)
            remaining = self._repo_active_creates.get(repo_key, 1) - 1
            if remaining <= 0:
                self._repo_active_creates.pop(repo_key, None)
            else:
                self._repo_active_creates[repo_key] = remaining

    def _save_lease(self, lease: WorktreeLease) -> None:
        with self.store.connect(write=True) as c:
            c.execute(
                """INSERT INTO orch_worktree_leases(
                    lease_id, run_id, task_id, dispatch_id, owner_agent_id,
                    mode, worktree_path, base_revision, created_at, status, branch_name
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(lease_id) DO UPDATE SET
                    worktree_path=excluded.worktree_path,
                    status=excluded.status,
                    branch_name=excluded.branch_name""",
                (
                    lease.lease_id,
                    lease.run_id,
                    lease.task_id,
                    lease.dispatch_id,
                    lease.owner_agent_id,
                    lease.mode.value,
                    lease.worktree_path,
                    lease.base_revision,
                    lease.created_at,
                    lease.status.value,
                    lease.branch_name,
                ),
            )

    def create(
        self,
        *,
        repo_root: Path | str,
        lease_id: str,
        run_id: str,
        task_id: str,
        dispatch_id: str,
        owner_agent_id: str,
        name: str,
        requested_ref: str | None = None,
        persisted_ref: str | None = None,
        branch_name: str | None = None,
        sparse_paths: tuple[str, ...] = (),
        mode: WorktreeMode = WorktreeMode.GIT_WORKTREE,
        created_at: float | None = None,
    ) -> tuple[WorktreeLease, BaseRefResolution]:
        """Allocate and create a worktree (or reuse checkout) and persist its lease."""
        root = Path(repo_root).resolve()
        resolved = resolve_base_ref(root, requested_ref=requested_ref, persisted_ref=persisted_ref)
        if not resolved.revision:
            raise GitUnavailableError("Repository has no commits to base a worktree on.")

        now = time.time() if created_at is None else float(created_at)
        if mode == WorktreeMode.REUSE_CHECKOUT:
            lease = WorktreeLease(
                lease_id=lease_id,
                run_id=run_id,
                task_id=task_id,
                dispatch_id=dispatch_id,
                owner_agent_id=owner_agent_id,
                mode=WorktreeMode.REUSE_CHECKOUT,
                worktree_path=str(root),
                base_revision=resolved.revision,
                created_at=now,
                status=LifecycleState.DISPATCHED,
                branch_name=resolved.ref,
            )
            self._save_lease(lease)
            return lease, resolved

        slug = _safe_slug(name)
        target = (self.worktree_root / slug).resolve()
        if not str(target).startswith(str(self.worktree_root) + os.sep):
            raise WorktreeConflictError("Worktree path escapes worktree_root.")

        repo_key = str(root)
        self._reserve_slot(repo_key, target)
        try:
            with self.store.connect(write=False) as c:
                conflict = c.execute(
                    "SELECT lease_id FROM orch_worktree_leases WHERE worktree_path=? AND status NOT IN ('completed','failed','cancelled')",
                    (str(target),),
                ).fetchone()
                if conflict:
                    raise WorktreeConflictError(f"Path {str(target)!r} already has active lease {conflict['lease_id']!r}.")

            cmd = ["worktree", "add"]
            if branch_name:
                cmd.extend(["-b", branch_name, str(target), resolved.revision])
            else:
                cmd.extend(["--detach", str(target), resolved.revision])
            _git(root, *cmd)

            if sparse_paths:
                _git(target, "sparse-checkout", "init", "--cone")
                _git(target, "sparse-checkout", "set", *sparse_paths)

            lease = WorktreeLease(
                lease_id=lease_id,
                run_id=run_id,
                task_id=task_id,
                dispatch_id=dispatch_id,
                owner_agent_id=owner_agent_id,
                mode=mode,
                worktree_path=str(target),
                base_revision=resolved.revision,
                created_at=now,
                status=LifecycleState.DISPATCHED,
                branch_name=branch_name,
            )
            self._save_lease(lease)
            return lease, resolved
        finally:
            self._release_slot(repo_key, target)

    def catalog(self, *, run_id: str | None = None, active_only: bool = False) -> list[WorktreeLease]:
        clauses: list[str] = []
        params: list[Any] = []
        if run_id is not None:
            clauses.append("run_id = ?")
            params.append(run_id)
        if active_only:
            clauses.append("status NOT IN ('completed', 'failed', 'cancelled')")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.store.connect(write=False) as c:
            rows = c.execute(f"SELECT * FROM orch_worktree_leases {where} ORDER BY created_at ASC", params).fetchall()
        return [_row_to_lease(r) for r in rows]

    def inspect(self, lease_id: str) -> dict[str, Any]:
        with self.store.connect(write=False) as c:
            row = c.execute("SELECT * FROM orch_worktree_leases WHERE lease_id=?", (lease_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown lease_id: {lease_id!r}")
        lease = _row_to_lease(row)
        wt_path = Path(lease.worktree_path)
        exists = wt_path.exists()
        head_rev = _resolve_rev(wt_path, "HEAD") if exists else None
        dirty = False
        if exists:
            st = _git(wt_path, "status", "--porcelain", check=False)
            dirty = bool(st.stdout.strip())
        return {
            "lease": lease.to_dict(),
            "exists": exists,
            "head_revision": head_rev,
            "dirty": dirty,
        }

    def move(self, repo_root: Path | str, lease_id: str, new_name: str) -> WorktreeLease:
        info = self.inspect(lease_id)
        lease = WorktreeLease.from_dict(info["lease"])
        if lease.mode == WorktreeMode.REUSE_CHECKOUT:
            raise WorktreeConflictError("Cannot move a REUSE_CHECKOUT lease.")
        new_target = (self.worktree_root / _safe_slug(new_name)).resolve()
        if new_target.exists():
            raise WorktreeConflictError(f"Destination {str(new_target)!r} already exists.")
        _git(Path(repo_root).resolve(), "worktree", "move", lease.worktree_path, str(new_target))
        updated = WorktreeLease(
            lease_id=lease.lease_id,
            run_id=lease.run_id,
            task_id=lease.task_id,
            dispatch_id=lease.dispatch_id,
            owner_agent_id=lease.owner_agent_id,
            mode=lease.mode,
            worktree_path=str(new_target),
            base_revision=lease.base_revision,
            created_at=lease.created_at,
            status=lease.status,
            branch_name=lease.branch_name,
        )
        self._save_lease(updated)
        return updated

    def set_lease_status(self, lease_id: str, status: LifecycleState) -> None:
        with self.store.connect(write=True) as c:
            c.execute("UPDATE orch_worktree_leases SET status=? WHERE lease_id=?", (status.value, lease_id))

    def remove(self, repo_root: Path | str, lease_id: str, *, force: bool = False) -> dict[str, Any]:
        """Explicitly remove a non-active worktree; NEVER deletes an active or uncertain lease."""
        info = self.inspect(lease_id)
        lease = WorktreeLease.from_dict(info["lease"])
        with self.store.connect(write=False) as c:
            disp = c.execute(
                "SELECT status FROM orch_dispatches WHERE dispatch_id=?",
                (lease.dispatch_id,),
            ).fetchone()
        dispatch_state = LifecycleState(disp["status"]) if disp else lease.status
        if lease.status in ACTIVE_LEASE_STATES or dispatch_state in ACTIVE_LEASE_STATES:
            raise WorktreeConflictError(
                f"Refusing to delete worktree {lease.lease_id!r} while lease={lease.status.value} "
                f"or dispatch={dispatch_state.value} is active/uncertain."
            )
        if lease.mode == WorktreeMode.REUSE_CHECKOUT:
            return {"lease_id": lease.lease_id, "removed": False, "reason": "reuse_checkout_preserved"}

        root = Path(repo_root).resolve()
        if Path(lease.worktree_path).exists():
            args = ["worktree", "remove"]
            if force:
                args.append("--force")
            args.append(lease.worktree_path)
            _git(root, *args)
        _git(root, "worktree", "prune", check=False)
        return {"lease_id": lease.lease_id, "removed": True, "path": lease.worktree_path}

    def reconcile_after_restart(self, repo_root: Path | str) -> dict[str, list[str]]:
        """Reconcile leases after restart: preserve/quarantine active or uncertain work, never delete it."""
        quarantined: list[str] = []
        cleanable: list[str] = []
        missing: list[str] = []
        for lease in self.catalog():
            exists = Path(lease.worktree_path).exists()
            if lease.status in ACTIVE_LEASE_STATES:
                if exists:
                    quarantined.append(lease.lease_id)
                else:
                    missing.append(lease.lease_id)
            else:
                if exists and lease.mode != WorktreeMode.REUSE_CHECKOUT:
                    cleanable.append(lease.lease_id)
        _git(Path(repo_root).resolve(), "worktree", "prune", check=False)
        return {
            "quarantined": quarantined,
            "cleanable": cleanable,
            "missing": missing,
        }

    def cleanup_completed(self, repo_root: Path | str) -> list[str]:
        """Explicitly clean up only completed/failed/cancelled worktrees (never active/uncertain)."""
        removed: list[str] = []
        for lease in self.catalog():
            if lease.status in ACTIVE_LEASE_STATES or lease.mode == WorktreeMode.REUSE_CHECKOUT:
                continue
            if Path(lease.worktree_path).exists():
                self.remove(repo_root, lease.lease_id, force=True)
                removed.append(lease.lease_id)
        return removed


def _row_to_lease(row: Any) -> WorktreeLease:
    return WorktreeLease(
        lease_id=row["lease_id"],
        run_id=row["run_id"],
        task_id=row["task_id"],
        dispatch_id=row["dispatch_id"],
        owner_agent_id=row["owner_agent_id"],
        mode=WorktreeMode(row["mode"]),
        worktree_path=row["worktree_path"],
        base_revision=row["base_revision"],
        created_at=float(row["created_at"]),
        status=LifecycleState(row["status"]),
        branch_name=row["branch_name"],
    )
