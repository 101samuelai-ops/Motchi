"""Phase 4 permissioned orchestration MCP tools (12 read-only, 16 mutating).

Separates read-only and mutating tool surfaces with role capability checks:
- Roles: coordinator, worker, reviewer, verifier, bot, user
- Every mutating tool requires project_id/run_id and returns operation_id + receipt_id
- Repeated identical mutations return the original receipt idempotently
- Exact destination and reply_to preserved; broadcast recipients rejected
- Bounded output by default; full output behind explicit flags/cursors
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable, Mapping

from .contracts import (
    BudgetPolicy,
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
    WorkerClaim,
    WorktreeMode,
    canonical_digest,
)
from .state_machine import apply_transition, validate_fanout_budget
from .store import OperationConflictError, OrchestrationStore, abbreviate_text
from .worktrees import HybridWorktreeManager

READ_ONLY_TOOLS: frozenset[str] = frozenset({
    "run_list",
    "run_show",
    "task_list",
    "task_show",
    "dispatch_show",
    "message_inbox",
    "receipt_show",
    "gate_list",
    "worktree_show",
    "verification_show",
    "event_read",
    "budget_preview",
})

MUTATING_TOOLS: frozenset[str] = frozenset({
    "run_create",
    "run_use",
    "task_create",
    "task_note",
    "dispatch_create",
    "dispatch_claim",
    "dispatch_report",
    "message_send",
    "gate_create",
    "gate_resolve",
    "dispatch_cancel",
    "dispatch_reconcile",
    "worktree_create",
    "worktree_release",
    "verification_submit",
    "task_complete",
})

VALID_ROLES: frozenset[str] = frozenset({
    "coordinator",
    "worker",
    "reviewer",
    "verifier",
    "bot",
    "user",
})

TOOL_ROLE_PERMISSIONS: Mapping[str, frozenset[str]] = {
    "run_create": frozenset({"coordinator", "bot", "user"}),
    "run_use": frozenset({"coordinator", "user"}),
    "task_create": frozenset({"coordinator", "bot", "user"}),
    "task_note": frozenset({"coordinator", "worker", "reviewer", "verifier", "bot", "user"}),
    "dispatch_create": frozenset({"coordinator", "bot", "user"}),
    "dispatch_claim": frozenset({"worker"}),
    "dispatch_report": frozenset({"worker"}),
    "message_send": frozenset({"coordinator", "worker", "reviewer", "verifier", "bot", "user"}),
    "gate_create": frozenset({"coordinator", "worker", "reviewer", "bot"}),
    "gate_resolve": frozenset({"coordinator", "user"}),
    "dispatch_cancel": frozenset({"coordinator", "user"}),
    "dispatch_reconcile": frozenset({"coordinator", "user"}),
    "worktree_create": frozenset({"coordinator", "user"}),
    "worktree_release": frozenset({"coordinator", "user"}),
    "verification_submit": frozenset({"verifier"}),
    "task_complete": frozenset({"verifier"}),
}


class PermissionDeniedError(PermissionError):
    """Raised when an actor/role attempts an unauthorized MCP orchestration call."""


class OrchestrationMCPTools:
    """Permissioned MCP tool surface over `OrchestrationStore` and `HybridWorktreeManager`."""

    def __init__(
        self,
        store: OrchestrationStore,
        worktrees: HybridWorktreeManager | None = None,
    ) -> None:
        self.store = store
        self.worktrees = worktrees

    def list_tools(self) -> dict[str, list[str]]:
        return {
            "read_only": sorted(READ_ONLY_TOOLS),
            "mutating": sorted(MUTATING_TOOLS),
        }

    def call(
        self,
        tool_name: str,
        args: Mapping[str, Any],
        *,
        role: str,
        actor_id: str,
        allow_mutations: bool = True,
    ) -> dict[str, Any]:
        """Dispatch an MCP tool call with strict read-only/mutating and role checks."""
        if role not in VALID_ROLES:
            raise PermissionDeniedError(f"Unknown role: {role!r}")
        if tool_name in READ_ONLY_TOOLS:
            handler: Callable[[Mapping[str, Any], str], dict[str, Any]] = getattr(self, f"_ro_{tool_name}")
            return handler(args, actor_id)
        if tool_name in MUTATING_TOOLS:
            if not allow_mutations:
                raise PermissionDeniedError(f"Mutating tool {tool_name!r} is disabled on a read-only surface.")
            allowed = TOOL_ROLE_PERMISSIONS[tool_name]
            if role not in allowed:
                raise PermissionDeniedError(f"Role {role!r} is not permitted to call {tool_name!r}.")
            if not args.get("project_id") or not args.get("run_id"):
                raise ValueError(f"Mutating tool {tool_name!r} requires project_id and run_id.")
            mut_handler: Callable[[Mapping[str, Any], str], dict[str, Any]] = getattr(self, f"_mut_{tool_name}")
            return mut_handler(args, actor_id)
        raise KeyError(f"Unknown MCP tool: {tool_name!r}")

    # ---------------- Read-only tools (12) ----------------

    def _ro_run_list(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        return self.store.list_runs(
            project_id=args.get("project_id"),
            status=args.get("status"),
            cursor=args.get("cursor"),
            limit=args.get("limit"),
        )

    def _ro_run_show(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        run_id = str(args["run_id"])
        with self.store.connect(write=False) as c:
            row = c.execute("SELECT * FROM orch_runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            raise KeyError(f"Unknown run_id: {run_id!r}")
        item = dict(row)
        if not args.get("full"):
            item["objective"] = abbreviate_text(item["objective"])
        return {"run": item}

    def _ro_task_list(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        limit = min(50, max(1, int(args.get("limit", 10))))
        clauses = ["run_id = ?"]
        params: list[Any] = [str(args["run_id"])]
        if args.get("status"):
            clauses.append("status = ?")
            params.append(str(args["status"]))
        params.append(limit)
        with self.store.connect(write=False) as c:
            rows = [dict(r) for r in c.execute(f"SELECT * FROM orch_tasks WHERE {' AND '.join(clauses)} ORDER BY seq ASC LIMIT ?", params)]
        if not args.get("full"):
            for r in rows:
                r["spec"] = abbreviate_text(r["spec"])
        return {"tasks": rows, "limit": limit}

    def _ro_task_show(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        task = self.store.get_task(str(args["task_id"]))
        if task is None:
            raise KeyError(f"Unknown task_id: {args['task_id']!r}")
        data = task.to_dict()
        if not args.get("full"):
            data["spec"] = abbreviate_text(data["spec"])
        return {"task": data}

    def _ro_dispatch_show(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        with self.store.connect(write=False) as c:
            row = c.execute("SELECT * FROM orch_dispatches WHERE dispatch_id=?", (str(args["dispatch_id"]),)).fetchone()
        if not row:
            raise KeyError(f"Unknown dispatch_id: {args['dispatch_id']!r}")
        return {"dispatch": dict(row)}

    def _ro_message_inbox(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        return self.store.list_messages(
            project_id=args.get("project_id"),
            run_id=args.get("run_id"),
            recipient=args.get("recipient"),
            cursor=args.get("cursor"),
            limit=args.get("limit"),
        )

    def _ro_receipt_show(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        with self.store.connect(write=False) as c:
            if args.get("receipt_id"):
                rows = [dict(r) for r in c.execute("SELECT * FROM orch_receipts WHERE receipt_id=?", (str(args["receipt_id"]),))]
            else:
                rows = [dict(r) for r in c.execute("SELECT * FROM orch_receipts WHERE operation_id=? ORDER BY seq ASC", (str(args["operation_id"]),))]
        return {"receipts": rows}

    def _ro_gate_list(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        with self.store.connect(write=False) as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM orch_gates WHERE run_id=? ORDER BY created_at ASC LIMIT 50", (str(args["run_id"]),))]
        for r in rows:
            r["options"] = json.loads(r.pop("options_json"))
        return {"gates": rows}

    def _ro_worktree_show(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        if self.worktrees is not None and args.get("lease_id"):
            return self.worktrees.inspect(str(args["lease_id"]))
        with self.store.connect(write=False) as c:
            if args.get("lease_id"):
                row = c.execute("SELECT * FROM orch_worktree_leases WHERE lease_id=?", (str(args["lease_id"]),)).fetchone()
                return {"lease": dict(row) if row else None}
            rows = [dict(r) for r in c.execute("SELECT * FROM orch_worktree_leases WHERE run_id=? LIMIT 50", (str(args["run_id"]),))]
            return {"leases": rows}

    def _ro_verification_show(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        with self.store.connect(write=False) as c:
            rows = [
                dict(r)
                for r in c.execute(
                    "SELECT * FROM orch_verification_evidence WHERE task_id=? ORDER BY verified_at DESC LIMIT 20",
                    (str(args["task_id"]),),
                )
            ]
        for r in rows:
            r["checks"] = json.loads(r.pop("checks_json"))
            r["artifact_refs"] = json.loads(r.pop("artifact_refs_json"))
        return {"evidence": rows}

    def _ro_event_read(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        return self.store.read_events(
            project_id=args.get("project_id"),
            run_id=args.get("run_id"),
            task_id=args.get("task_id"),
            dispatch_id=args.get("dispatch_id"),
            after_seq=int(args.get("after_seq", 0)),
            limit=args.get("limit"),
        )

    def _ro_budget_preview(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        policy_id = args.get("policy_id")
        candidates = int(args.get("candidate_count", 1))
        policy = None
        if policy_id:
            with self.store.connect(write=False) as c:
                row = c.execute("SELECT * FROM orch_budget_policies WHERE policy_id=?", (str(policy_id),)).fetchone()
            if row:
                policy = BudgetPolicy(
                    policy_id=row["policy_id"],
                    max_candidates=int(row["max_candidates"]),
                    estimated_tokens=int(row["estimated_tokens"]),
                    estimated_credits=float(row["estimated_credits"]),
                    cancellation_rule=row["cancellation_rule"],
                    approving_actor=row["approving_actor"],
                    actual_tokens=int(row["actual_tokens"]),
                    actual_credits=float(row["actual_credits"]),
                    allow_paid_fallback=bool(row["allow_paid_fallback"]),
                )
        try:
            validate_fanout_budget(policy, candidates)
            allowed, reason = True, "ok"
        except Exception as exc:
            allowed, reason = False, str(exc)
        return {
            "allowed": allowed,
            "reason": reason,
            "candidate_count": candidates,
            "policy": policy.to_dict() if policy else None,
        }

    # ---------------- Mutating tools (16) ----------------

    def _make_receipt(self, corr: CorrelationIds, status: LifecycleState, payload: Any, now: float, detail: str = "") -> Receipt:
        digest = canonical_digest(payload)
        rcpt = Receipt(
            receipt_id=f"rcpt:{corr.operation_id}:{status.value}",
            correlation=corr,
            status=status,
            payload_digest=digest,
            recorded_at=now,
            detail=detail,
        )
        saved, _ = self.store.record_receipt(rcpt)
        return saved

    def _mut_run_create(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("created_at", time.time()))
        op_id = str(args["operation_id"])
        run = Run(
            run_id=str(args["run_id"]),
            project_id=str(args["project_id"]),
            chat_id=str(args.get("chat_id", "chat-default")),
            objective=str(args["objective"]),
            created_at=now,
            coordinator_handle=args.get("coordinator_handle") or actor,
        )
        saved = self.store.create_run(run)
        corr = CorrelationIds(saved.project_id, saved.chat_id, saved.run_id, op_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.PENDING, saved.to_dict(), now, "run_created")
        return {"run": saved.to_dict(), "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_run_use(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("at", time.time()))
        op_id = str(args["operation_id"])
        run_id = str(args["run_id"])
        handle = str(args.get("coordinator_handle") or actor)
        with self.store.connect(write=True) as c:
            row = c.execute("SELECT * FROM orch_runs WHERE run_id=?", (run_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown run_id: {run_id!r}")
            new_gen = int(row["consumer_generation"]) + 1
            c.execute(
                "UPDATE orch_runs SET consumer_generation=?, coordinator_handle=? WHERE run_id=?",
                (new_gen, handle, run_id),
            )
            chat_id = row["chat_id"]
        corr = CorrelationIds(str(args["project_id"]), chat_id, run_id, op_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.READY, {"run_id": run_id, "handle": handle}, now, "run_rebound")
        return {"run_id": run_id, "consumer_generation": new_gen, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_task_create(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("created_at", time.time()))
        op_id = str(args["operation_id"])
        task = Task(
            task_id=str(args["task_id"]),
            run_id=str(args["run_id"]),
            project_id=str(args["project_id"]),
            title=str(args["title"]),
            spec=str(args["spec"]),
            created_at=now,
            status=LifecycleState(args.get("status", "ready")),
            worktree_mode=WorktreeMode(args.get("worktree_mode", "reuse_checkout")),
            budget_policy_id=args.get("budget_policy_id"),
        )
        saved = self.store.create_task(task)
        corr = CorrelationIds(saved.project_id, str(args.get("chat_id", "chat-default")), saved.run_id, op_id, task_id=saved.task_id, agent_id=actor)
        rcpt = self._make_receipt(corr, saved.status, saved.to_dict(), now, "task_created")
        return {"task": saved.to_dict(), "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_task_note(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("at", time.time()))
        op_id = str(args["operation_id"])
        task_id = str(args["task_id"])
        note = str(args["note"]).strip()
        if not note:
            raise ValueError("note cannot be empty.")
        with self.store.connect(write=True) as c:
            row = c.execute("SELECT notes_json FROM orch_tasks WHERE task_id=?", (task_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown task_id: {task_id!r}")
            notes = json.loads(row["notes_json"])
            entry = f"{actor}: {note}"
            if entry not in notes:
                notes.append(entry)
                c.execute("UPDATE orch_tasks SET notes_json=? WHERE task_id=?", (json.dumps(notes, ensure_ascii=False), task_id))
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=task_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.WORKING, {"task_id": task_id, "note": note}, now, "task_note")
        return {"task_id": task_id, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_dispatch_create(self, args: Mapping[str, Any], _actor: str) -> dict[str, Any]:
        now = float(args.get("created_at", time.time()))
        op_id = str(args["operation_id"])
        dispatch = Dispatch(
            dispatch_id=str(args["dispatch_id"]),
            task_id=str(args["task_id"]),
            run_id=str(args["run_id"]),
            project_id=str(args["project_id"]),
            chat_id=str(args.get("chat_id", "chat-default")),
            agent_id=str(args["agent_id"]),
            role=str(args.get("worker_role", "implementer")),
            operation_id=op_id,
            attempt=int(args.get("attempt", 1)),
            created_at=now,
            worktree_lease_id=args.get("worktree_lease_id"),
            reply_to=args.get("reply_to"),
        )
        saved, created = self.store.create_dispatch(dispatch)
        corr = CorrelationIds(saved.project_id, saved.chat_id, saved.run_id, op_id, task_id=saved.task_id, dispatch_id=saved.dispatch_id, agent_id=saved.agent_id, reply_to=saved.reply_to)
        rcpt_payload = saved.to_dict()
        rcpt_payload.pop("created_at", None)
        rcpt = self._make_receipt(corr, LifecycleState.DISPATCHED, rcpt_payload, now, "dispatched")
        return {"dispatch": saved.to_dict(), "duplicate": not created, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_dispatch_claim(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("claimed_at", time.time()))
        op_id = str(args["operation_id"])
        task_id = str(args["task_id"])
        dispatch_id = str(args["dispatch_id"])
        claim = WorkerClaim(
            claim_id=str(args.get("claim_id", f"claim:{dispatch_id}")),
            dispatch_id=dispatch_id,
            task_id=task_id,
            run_id=str(args["run_id"]),
            worker_agent_id=actor,
            operation_id=op_id,
            claimed_at=now,
            lease_expires_at=now + float(args.get("lease_seconds", 300.0)),
            consumer_generation=int(args.get("consumer_generation", 1)),
        )
        digest = canonical_digest(claim.to_dict())
        with self.store.connect(write=True) as c:
            old = c.execute("SELECT payload_digest FROM orch_worker_claims WHERE operation_id=?", (op_id,)).fetchone()
            if old:
                if old["payload_digest"] != digest:
                    raise OperationConflictError("Claim operation_id conflict.")
            else:
                c.execute(
                    """INSERT INTO orch_worker_claims(
                        claim_id, dispatch_id, task_id, run_id, worker_agent_id,
                        operation_id, claimed_at, lease_expires_at, consumer_generation, payload_digest
                    ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (
                        claim.claim_id, claim.dispatch_id, claim.task_id, claim.run_id,
                        claim.worker_agent_id, claim.operation_id, claim.claimed_at,
                        claim.lease_expires_at, claim.consumer_generation, digest,
                    ),
                )
                c.execute("UPDATE orch_tasks SET status='claimed' WHERE task_id=?", (task_id,))
                c.execute("UPDATE orch_dispatches SET status='claimed' WHERE dispatch_id=?", (dispatch_id,))
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=task_id, dispatch_id=dispatch_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.CLAIMED, claim.to_dict(), now, "claimed")
        return {"claim": claim.to_dict(), "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_dispatch_report(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("at", time.time()))
        op_id = str(args["operation_id"])
        task_id = str(args["task_id"])
        dispatch_id = str(args["dispatch_id"])
        outcome = str(args.get("outcome", "reported"))
        target_state = LifecycleState.REPORTED if outcome == "reported" else LifecycleState.FAILED
        with self.store.connect(write=True) as c:
            c.execute("UPDATE orch_tasks SET status=? WHERE task_id=?", (target_state.value, task_id))
            c.execute("UPDATE orch_dispatches SET status=? WHERE dispatch_id=?", (target_state.value, dispatch_id))
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=task_id, dispatch_id=dispatch_id, agent_id=actor)
        rcpt = self._make_receipt(corr, target_state, {"task_id": task_id, "dispatch_id": dispatch_id, "summary": args.get("summary", "")}, now, "worker_reported")
        return {"task_id": task_id, "dispatch_id": dispatch_id, "status": target_state.value, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_message_send(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("created_at", time.time()))
        op_id = str(args["operation_id"])
        corr = CorrelationIds(
            project_id=str(args["project_id"]),
            chat_id=str(args.get("chat_id", "chat-default")),
            run_id=str(args["run_id"]),
            operation_id=op_id,
            task_id=args.get("task_id"),
            dispatch_id=args.get("dispatch_id"),
            agent_id=actor,
            reply_to=args.get("reply_to"),
        )
        msg = Message(
            message_id=str(args.get("message_id", f"msg:{op_id}")),
            kind=MessageKind(args.get("kind", "status")),
            correlation=corr,
            sender=actor,
            recipient=str(args["recipient"]),
            body=str(args["body"]),
            created_at=now,
            encoding=str(args.get("encoding", "canonical")),
        )
        digest = canonical_digest(msg.to_dict())
        with self.store.connect(write=True) as c:
            old = c.execute("SELECT payload_digest FROM orch_messages WHERE operation_id=?", (op_id,)).fetchone()
            if old:
                if old["payload_digest"] != digest:
                    raise OperationConflictError("Message operation_id conflict.")
            else:
                c.execute(
                    """INSERT INTO orch_messages(
                        message_id, kind, project_id, chat_id, run_id, task_id,
                        dispatch_id, agent_id, operation_id, reply_to, sender,
                        recipient, body, created_at, paper_plane_id, encoding, payload_digest
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        msg.message_id, msg.kind.value, corr.project_id, corr.chat_id, corr.run_id,
                        corr.task_id, corr.dispatch_id, corr.agent_id, corr.operation_id, corr.reply_to,
                        msg.sender, msg.recipient, msg.body, msg.created_at, None, msg.encoding, digest,
                    ),
                )
        rcpt = self._make_receipt(corr, LifecycleState.DISPATCHED, msg.to_dict(), now, "message_sent")
        return {"message_id": msg.message_id, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_gate_create(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("created_at", time.time()))
        op_id = str(args["operation_id"])
        corr = CorrelationIds(
            project_id=str(args["project_id"]),
            chat_id=str(args.get("chat_id", "chat-default")),
            run_id=str(args["run_id"]),
            operation_id=op_id,
            task_id=args.get("task_id"),
            dispatch_id=args.get("dispatch_id"),
            agent_id=actor,
            reply_to=args.get("reply_to"),
        )
        gate = Gate(
            gate_id=str(args["gate_id"]),
            correlation=corr,
            question=str(args["question"]),
            options=tuple(args["options"]),
            created_at=now,
        )
        saved, created = self.store.create_gate(gate)
        rcpt = self._make_receipt(corr, LifecycleState.BLOCKED, saved.to_dict(), now, "gate_created")
        return {"gate": saved.to_dict(), "duplicate": not created, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_gate_resolve(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("resolved_at", time.time()))
        op_id = str(args["operation_id"])
        resolved = self.store.resolve_gate(str(args["gate_id"]), answer=str(args["answer"]), actor=actor, resolved_at=now)
        corr = CorrelationIds(
            project_id=str(args["project_id"]),
            chat_id=resolved.correlation.chat_id,
            run_id=str(args["run_id"]),
            operation_id=op_id,
            task_id=resolved.correlation.task_id,
            dispatch_id=resolved.correlation.dispatch_id,
            agent_id=actor,
        )
        rcpt = self._make_receipt(corr, LifecycleState.READY, {"gate_id": resolved.gate_id, "answer": resolved.resolved_answer}, now, "gate_resolved")
        return {"gate": resolved.to_dict(), "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_dispatch_cancel(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("at", time.time()))
        op_id = str(args["operation_id"])
        dispatch_id = str(args["dispatch_id"])
        task_id = str(args["task_id"])
        with self.store.connect(write=True) as c:
            c.execute("UPDATE orch_dispatches SET status='cancelled' WHERE dispatch_id=?", (dispatch_id,))
            c.execute("UPDATE orch_tasks SET status='cancelled' WHERE task_id=?", (task_id,))
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=task_id, dispatch_id=dispatch_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.CANCELLED, {"dispatch_id": dispatch_id}, now, "cancelled")
        return {"dispatch_id": dispatch_id, "status": "cancelled", "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_dispatch_reconcile(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("at", time.time()))
        op_id = str(args["operation_id"])
        dispatch_id = str(args["dispatch_id"])
        task_id = str(args["task_id"])
        reconciled_state = LifecycleState(str(args["reconciled_status"]))
        with self.store.connect(write=True) as c:
            row = c.execute("SELECT status FROM orch_dispatches WHERE dispatch_id=?", (dispatch_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown dispatch_id: {dispatch_id!r}")
            current = LifecycleState(row["status"])
            corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=task_id, dispatch_id=dispatch_id, agent_id=actor)
            if current != reconciled_state:
                apply_transition(current, reconciled_state, correlation=corr, at=now, reason="reconcile")
                c.execute("UPDATE orch_dispatches SET status=? WHERE dispatch_id=?", (reconciled_state.value, dispatch_id))
                c.execute("UPDATE orch_tasks SET status=? WHERE task_id=?", (reconciled_state.value, task_id))
        rcpt = self._make_receipt(corr, reconciled_state, {"dispatch_id": dispatch_id, "status": reconciled_state.value}, now, "reconciled")
        return {"dispatch_id": dispatch_id, "status": reconciled_state.value, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_worktree_create(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        if self.worktrees is None:
            raise RuntimeError("Worktree manager is not attached.")
        now = float(args.get("created_at", time.time()))
        op_id = str(args["operation_id"])
        lease, resolved = self.worktrees.create(
            repo_root=args["repo_root"],
            lease_id=str(args["lease_id"]),
            run_id=str(args["run_id"]),
            task_id=str(args["task_id"]),
            dispatch_id=str(args["dispatch_id"]),
            owner_agent_id=str(args.get("owner_agent_id", actor)),
            name=str(args["name"]),
            requested_ref=args.get("requested_ref"),
            mode=WorktreeMode(args.get("mode", "git_worktree")),
            created_at=now,
        )
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=lease.task_id, dispatch_id=lease.dispatch_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.DISPATCHED, lease.to_dict(), now, "worktree_created")
        return {"lease": lease.to_dict(), "base_ref_source": resolved.source, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_worktree_release(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        if self.worktrees is None:
            raise RuntimeError("Worktree manager is not attached.")
        now = float(args.get("at", time.time()))
        op_id = str(args["operation_id"])
        lease_id = str(args["lease_id"])
        result = self.worktrees.remove(args["repo_root"], lease_id, force=bool(args.get("force", False)))
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.COMPLETED, result, now, "worktree_released")
        return {**result, "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_verification_submit(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("verified_at", time.time()))
        op_id = str(args["operation_id"])
        checks = tuple(VerificationCheck(**c) for c in args["checks"])
        evidence = VerificationEvidence(
            evidence_id=str(args["evidence_id"]),
            task_id=str(args["task_id"]),
            dispatch_id=str(args["dispatch_id"]),
            run_id=str(args["run_id"]),
            verifier_agent_id=actor,
            worktree_revision=str(args["worktree_revision"]),
            checks=checks,
            passed=bool(args["passed"]),
            verified_at=now,
            artifact_refs=tuple(args.get("artifact_refs", ())),
        )
        self.store.record_verification(evidence)
        self.store.set_task_status(evidence.task_id, LifecycleState.VERIFYING)
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), evidence.run_id, op_id, task_id=evidence.task_id, dispatch_id=evidence.dispatch_id, agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.VERIFYING, evidence.to_dict(), now, "verification_submitted")
        return {"evidence": evidence.to_dict(), "operation_id": op_id, "receipt_id": rcpt.receipt_id}

    def _mut_task_complete(self, args: Mapping[str, Any], actor: str) -> dict[str, Any]:
        now = float(args.get("completed_at", time.time()))
        op_id = str(args["operation_id"])
        done = self.store.complete_task(
            task_id=str(args["task_id"]),
            dispatch_id=str(args["dispatch_id"]),
            evidence_id=str(args["evidence_id"]),
            operation_id=op_id,
            expected_revision=str(args["expected_revision"]),
            completed_at=now,
        )
        corr = CorrelationIds(str(args["project_id"]), str(args.get("chat_id", "chat-default")), str(args["run_id"]), op_id, task_id=done["task_id"], dispatch_id=done["dispatch_id"], agent_id=actor)
        rcpt = self._make_receipt(corr, LifecycleState.COMPLETED, {"task_id": done["task_id"], "dispatch_id": done["dispatch_id"], "evidence_id": done["evidence_id"]}, now, "task_completed")
        return {**done, "operation_id": op_id, "receipt_id": rcpt.receipt_id}
