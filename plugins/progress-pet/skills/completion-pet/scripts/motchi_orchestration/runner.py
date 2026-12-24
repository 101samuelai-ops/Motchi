"""Phase 5 sequential orchestration vertical slice with restart recovery and generation rebinding.

Reliable one-worker path:
  Run -> Task -> Dispatch (+ Paper Plane receipt) -> worktree/session ->
  worker claim -> working -> worker report -> verifier -> evidence-gated completion

Also supports:
- decision gates with first-resolution-wins conflict detection
- restart recovery with `consumer_generation` rebinding
- reconciling `uncertain` dispatches from original receipt without double-dispatching
"""
from __future__ import annotations

import time
from typing import Any, Callable, Mapping

from .contracts import (
    CorrelationIds,
    Dispatch,
    Gate,
    LifecycleState,
    Message,
    MessageKind,
    Receipt,
    Run,
    Task,
    VerificationCheck,
    VerificationEvidence,
    WorktreeMode,
    canonical_digest,
)
from .mcp_tools import OrchestrationMCPTools
from .process_host import ProcessHost, ProcessResult, ProcessSpec
from .state_machine import apply_transition
from .store import OrchestrationStore
from .worktrees import HybridWorktreeManager, choose_worktree_mode


class SequentialOrchestrator:
    """End-to-end sequential orchestration driver backed by SQLite, worktrees, and ProcessHost."""

    def __init__(
        self,
        store: OrchestrationStore,
        worktrees: HybridWorktreeManager,
        process_host: ProcessHost,
    ) -> None:
        self.store = store
        self.worktrees = worktrees
        self.process_host = process_host
        self.mcp = OrchestrationMCPTools(store, worktrees)

    def start_run(
        self,
        *,
        run_id: str,
        project_id: str,
        chat_id: str,
        objective: str,
        operation_id: str,
        coordinator_handle: str = "coord-1",
        now: float | None = None,
    ) -> dict[str, Any]:
        ts = time.time() if now is None else float(now)
        return self.mcp.call(
            "run_create",
            {
                "run_id": run_id,
                "project_id": project_id,
                "chat_id": chat_id,
                "objective": objective,
                "operation_id": operation_id,
                "coordinator_handle": coordinator_handle,
                "created_at": ts,
            },
            role="coordinator",
            actor_id=coordinator_handle,
        )

    def dispatch_task_with_paper_plane(
        self,
        *,
        run_id: str,
        project_id: str,
        chat_id: str,
        task_id: str,
        dispatch_id: str,
        operation_id: str,
        title: str,
        spec: str,
        worker_agent_id: str,
        repo_root: str,
        risky: bool = False,
        explicit_worktree: bool = False,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Atomically create task, dispatch, linked Paper Plane, receipt, and worktree lease."""
        ts = time.time() if now is None else float(now)
        # Guard against double-dispatching an uncertain task.
        existing_task = self.store.get_task(task_id)
        if existing_task is not None and existing_task.status == LifecycleState.UNCERTAIN:
            raise ValueError(
                f"Task {task_id!r} has an uncertain dispatch ({existing_task.active_dispatch_id}); "
                "reconcile from its original receipt instead of double-dispatching."
            )

        mode = choose_worktree_mode(risky=risky, explicit_worktree=explicit_worktree)
        task = Task(
            task_id=task_id,
            run_id=run_id,
            project_id=project_id,
            title=title,
            spec=spec,
            created_at=ts,
            status=LifecycleState.READY,
            worktree_mode=mode,
        )
        dispatch = Dispatch(
            dispatch_id=dispatch_id,
            task_id=task_id,
            run_id=run_id,
            project_id=project_id,
            chat_id=chat_id,
            agent_id=worker_agent_id,
            role="implementer",
            operation_id=operation_id,
            attempt=1,
            created_at=ts,
        )
        plane_id = f"plane:{operation_id}"
        corr = CorrelationIds(project_id, chat_id, run_id, operation_id, task_id=task_id, dispatch_id=dispatch_id, agent_id=worker_agent_id)
        body = f"Goal: {title}\nConstraints: {spec}"
        plane = {
            "id": plane_id,
            "operation": operation_id,
            "project": project_id,
            "sender": "mailbox:motchi",
            "recipient": f"mailbox:{worker_agent_id}",
            "body": body,
            "reply_to": None,
            "depth": 0,
            "digest": canonical_digest(body),
            "status": "queued",
            "created": ts,
        }
        msg = Message(
            message_id=f"msg:{operation_id}",
            kind=MessageKind.DISPATCH,
            correlation=corr,
            sender="motchi",
            recipient=worker_agent_id,
            body=body,
            created_at=ts,
            paper_plane_id=plane_id,
        )
        rcpt = Receipt(
            receipt_id=f"rcpt:{operation_id}:dispatched",
            correlation=corr,
            status=LifecycleState.DISPATCHED,
            payload_digest=plane["digest"],
            recorded_at=ts,
            paper_plane_id=plane_id,
            detail="queued",
        )
        committed = self.store.commit_task_with_paper_plane(
            task=task,
            dispatch=dispatch,
            message=msg,
            receipt=rcpt,
            paper_plane=plane,
        )
        lease, resolved = self.worktrees.create(
            repo_root=repo_root,
            lease_id=f"lease:{dispatch_id}",
            run_id=run_id,
            task_id=task_id,
            dispatch_id=dispatch_id,
            owner_agent_id=worker_agent_id,
            name=f"{task_id}-{dispatch_id}",
            mode=mode,
            created_at=ts,
        )
        return {**committed, "lease": lease.to_dict(), "base_revision": resolved.revision}

    def execute_and_verify(
        self,
        *,
        project_id: str,
        chat_id: str,
        run_id: str,
        task_id: str,
        dispatch_id: str,
        worker_agent_id: str,
        verifier_agent_id: str,
        worktree_path: str,
        expected_revision: str,
        worker_command: tuple[str, ...],
        verify_command: tuple[str, ...],
        now: float | None = None,
    ) -> dict[str, Any]:
        """Claim -> working -> run worker -> report -> run verifier -> evidence-gated complete."""
        ts = time.time() if now is None else float(now)
        self.mcp.call(
            "dispatch_claim",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": dispatch_id,
                "operation_id": f"op:claim:{dispatch_id}",
                "claimed_at": ts,
            },
            role="worker",
            actor_id=worker_agent_id,
        )
        self.store.set_task_status(task_id, LifecycleState.WORKING)
        work_corr = CorrelationIds(project_id, chat_id, run_id, f"op:working:{dispatch_id}", task_id=task_id, dispatch_id=dispatch_id, agent_id=worker_agent_id)
        self.store.record_event(
            event_id=f"ev:working:{dispatch_id}",
            event_type="worker_started",
            correlation=work_corr,
            created_at=ts + 0.1,
            from_state=LifecycleState.CLAIMED,
            to_state=LifecycleState.WORKING,
        )

        proc_res: ProcessResult = self.process_host.run(
            ProcessSpec(
                command=worker_command,
                cwd=worktree_path,
                agent_id=worker_agent_id,
                run_id=run_id,
                task_id=task_id,
                dispatch_id=dispatch_id,
            )
        )
        self.mcp.call(
            "dispatch_report",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": dispatch_id,
                "operation_id": f"op:report:{dispatch_id}",
                "outcome": "reported" if proc_res.status == LifecycleState.REPORTED else "failed",
                "summary": proc_res.stdout[:200],
                "at": ts + 0.2,
            },
            role="worker",
            actor_id=worker_agent_id,
        )
        if proc_res.status != LifecycleState.REPORTED:
            return {"status": "failed", "worker_result": proc_res.to_dict()}

        verify_res: ProcessResult = self.process_host.run(
            ProcessSpec(
                command=verify_command,
                cwd=worktree_path,
                agent_id=verifier_agent_id,
                run_id=run_id,
                task_id=task_id,
                dispatch_id=f"{dispatch_id}-verify",
            )
        )
        passed = verify_res.status == LifecycleState.REPORTED and verify_res.exit_code == 0
        ev_id = f"ev:{task_id}:{dispatch_id}"
        self.mcp.call(
            "verification_submit",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": dispatch_id,
                "operation_id": f"op:verify:{dispatch_id}",
                "evidence_id": ev_id,
                "worktree_revision": expected_revision,
                "passed": passed,
                "verified_at": ts + 0.3,
                "checks": [
                    {
                        "name": "verifier-command",
                        "command": " ".join(verify_command),
                        "passed": passed,
                        "exit_code": verify_res.exit_code if verify_res.exit_code is not None else 1,
                        "summary": verify_res.stdout[:200],
                    }
                ],
                "artifact_refs": [verify_res.log_artifact_path],
            },
            role="verifier",
            actor_id=verifier_agent_id,
        )
        if not passed:
            self.store.set_task_status(task_id, LifecycleState.FAILED)
            return {"status": "failed", "verification_passed": False, "evidence_id": ev_id}

        completed = self.mcp.call(
            "task_complete",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": dispatch_id,
                "operation_id": f"op:complete:{dispatch_id}",
                "evidence_id": ev_id,
                "expected_revision": expected_revision,
                "completed_at": ts + 0.4,
            },
            role="verifier",
            actor_id=verifier_agent_id,
        )
        return {"status": "completed", "evidence_id": ev_id, "completion": completed}

    def rebind_after_restart(
        self,
        *,
        project_id: str,
        run_id: str,
        new_coordinator_handle: str,
        operation_id: str,
        repo_root: str,
    ) -> dict[str, Any]:
        """Rebind consumer_generation after restart and quarantine/list uncertain dispatches."""
        rebound = self.mcp.call(
            "run_use",
            {
                "project_id": project_id,
                "run_id": run_id,
                "operation_id": operation_id,
                "coordinator_handle": new_coordinator_handle,
            },
            role="coordinator",
            actor_id=new_coordinator_handle,
        )
        wt_report = self.worktrees.reconcile_after_restart(repo_root)
        with self.store.connect(write=False) as c:
            uncertain = [
                dict(r)
                for r in c.execute(
                    "SELECT dispatch_id, task_id, operation_id, status FROM orch_dispatches WHERE run_id=? AND status='uncertain'",
                    (run_id,),
                )
            ]
        return {
            "consumer_generation": rebound["consumer_generation"],
            "worktree_reconciliation": wt_report,
            "uncertain_dispatches": uncertain,
        }
