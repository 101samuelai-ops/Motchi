"""Phase 6 role-based BabelTele fan-out/race with evidence-gated selection.

Staged roles:
1. Planner: compact task contract, acceptance checks, protected literals, BudgetPolicy.
2. Implementer candidate(s): isolated git worktree per candidate, BabelTele contract
   with digest-checked protected literals + human-readable canonical fallback.
3. Reviewer(s): inspect candidate revisions/evidence; zero completion authority.
4. Verifier: runs required checks on selected candidate revision; ONLY role allowed
   to mark the task complete.

Selection is strictly evidence-gated (never first-response-wins); losing candidates
are cancelled only AFTER the selected candidate passes selection, preserving their
receipts and failure evidence.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import time
from typing import Any, Callable, Sequence

from .babeltele_envelope import (
    BabelTeleEnvelope,
    decode_envelope,
    encode_envelope,
    measure_babeltele_benefit,
)
from .contracts import (
    BudgetPolicy,
    CorrelationIds,
    Dispatch,
    LifecycleState,
    Receipt,
    Task,
    VerificationCheck,
    VerificationEvidence,
    WorktreeMode,
    canonical_digest,
)
from .mcp_tools import OrchestrationMCPTools
from .process_host import ProcessHost, ProcessResult, ProcessSpec
from .state_machine import validate_fanout_budget
from .store import OrchestrationStore
from .worktrees import HybridWorktreeManager


@dataclass(frozen=True)
class CandidateSpec:
    candidate_id: str
    agent_id: str
    command: tuple[str, ...]
    estimated_tokens: int = 500
    estimated_credits: float = 0.0


@dataclass(frozen=True)
class CandidateOutcome:
    candidate_id: str
    dispatch_id: str
    agent_id: str
    lease_id: str
    worktree_path: str
    revision: str
    process_status: str
    exit_code: int | None
    duration_ms: float
    evidence_passed: bool
    summary: str
    receipt_id: str
    cancelled_as_loser: bool = False


class RoleBasedFanoutCoordinator:
    """Opt-in, budget-guarded, evidence-selected fan-out orchestrator."""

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

    def run_fanout(
        self,
        *,
        project_id: str,
        chat_id: str,
        run_id: str,
        task_id: str,
        title: str,
        semantic_contract: str,
        protected_literals: dict[str, Any],
        budget: BudgetPolicy,
        repo_root: str,
        candidates: Sequence[CandidateSpec],
        verify_command: tuple[str, ...],
        reviewer_agent_id: str = "reviewer-1",
        verifier_agent_id: str = "verifier-1",
        now: float | None = None,
    ) -> dict[str, Any]:
        """Run planner -> parallel implementer candidates -> reviewer -> verifier."""
        ts = time.time() if now is None else float(now)
        # Invariant 6: fan-out NEVER launches without an explicit valid BudgetPolicy.
        validate_fanout_budget(budget, len(candidates))
        self.store.save_budget_policy(budget)

        # Stage 1: Planner produces BabelTele-encoded contract + canonical audit sidecar.
        plan_corr = CorrelationIds(project_id, chat_id, run_id, f"op:plan:{task_id}", task_id=task_id, agent_id="planner")
        envelope: BabelTeleEnvelope = encode_envelope(
            plan_corr,
            protected_literals,
            semantic_contract,
            prefer_babeltele=True,
        )
        # Verify lossless decode and record token savings measurement.
        decoded = decode_envelope(envelope, fail_closed=True)
        token_stats = [t.to_dict() for t in measure_babeltele_benefit(semantic_contract, envelope.semantic_payload)]

        self.store.create_task(
            Task(
                task_id=task_id,
                run_id=run_id,
                project_id=project_id,
                title=title,
                spec=decoded.semantic_text,
                created_at=ts,
                status=LifecycleState.READY,
                worktree_mode=WorktreeMode.GIT_WORKTREE,
                budget_policy_id=budget.policy_id,
            )
        )

        # Stage 2: Launch implementer candidates in isolated git worktrees (no filesystem collision).
        def _run_candidate(idx_cand: tuple[int, CandidateSpec]) -> CandidateOutcome:
            idx, cand = idx_cand
            disp_id = f"{task_id}-cand-{cand.candidate_id}"
            op_id = f"op:fanout:{disp_id}"
            disp = Dispatch(
                dispatch_id=disp_id,
                task_id=task_id,
                run_id=run_id,
                project_id=project_id,
                chat_id=chat_id,
                agent_id=cand.agent_id,
                role="implementer",
                operation_id=op_id,
                attempt=idx + 1,
                created_at=ts,
            )
            self.store.create_dispatch(disp)
            lease, resolved = self.worktrees.create(
                repo_root=repo_root,
                lease_id=f"lease:{disp_id}",
                run_id=run_id,
                task_id=task_id,
                dispatch_id=disp_id,
                owner_agent_id=cand.agent_id,
                name=f"fanout-{disp_id}",
                mode=WorktreeMode.GIT_WORKTREE,
                created_at=ts,
            )
            impl_res: ProcessResult = self.process_host.run(
                ProcessSpec(
                    command=cand.command,
                    cwd=lease.worktree_path,
                    agent_id=cand.agent_id,
                    run_id=run_id,
                    task_id=task_id,
                    dispatch_id=disp_id,
                )
            )
            # Run verification check against each candidate's isolated worktree to produce evidence.
            check_res: ProcessResult = self.process_host.run(
                ProcessSpec(
                    command=verify_command,
                    cwd=lease.worktree_path,
                    agent_id=verifier_agent_id,
                    run_id=run_id,
                    task_id=task_id,
                    dispatch_id=f"{disp_id}-check",
                )
            )
            ev_passed = (
                impl_res.status == LifecycleState.REPORTED
                and check_res.status == LifecycleState.REPORTED
                and check_res.exit_code == 0
            )
            corr = CorrelationIds(project_id, chat_id, run_id, op_id, task_id=task_id, dispatch_id=disp_id, agent_id=cand.agent_id)
            rcpt = Receipt(
                receipt_id=f"rcpt:{op_id}:reported",
                correlation=corr,
                status=LifecycleState.REPORTED if ev_passed else LifecycleState.FAILED,
                payload_digest=canonical_digest({"candidate": cand.candidate_id, "passed": ev_passed, "rev": resolved.revision}),
                recorded_at=ts + 0.2,
                detail="candidate_passed_evidence" if ev_passed else "candidate_failed_evidence",
            )
            self.store.record_receipt(rcpt)
            return CandidateOutcome(
                candidate_id=cand.candidate_id,
                dispatch_id=disp_id,
                agent_id=cand.agent_id,
                lease_id=lease.lease_id,
                worktree_path=lease.worktree_path,
                revision=resolved.revision or "",
                process_status=impl_res.status.value,
                exit_code=impl_res.exit_code,
                duration_ms=impl_res.duration_ms,
                evidence_passed=ev_passed,
                summary=impl_res.stdout[:200],
                receipt_id=rcpt.receipt_id,
            )

        with ThreadPoolExecutor(max_workers=len(candidates)) as pool:
            outcomes = list(pool.map(_run_candidate, enumerate(candidates)))

        # Stage 3: Reviewer inspects candidates (read-only + note; zero completion authority).
        passing = [o for o in outcomes if o.evidence_passed]
        self.mcp.call(
            "task_note",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "operation_id": f"op:review:{task_id}",
                "note": f"Reviewed {len(outcomes)} candidates; {len(passing)} passed evidence checks.",
            },
            role="reviewer",
            actor_id=reviewer_agent_id,
        )

        # Evidence-based selection (never first-response-wins without passing evidence).
        actual_tokens = sum(c.estimated_tokens for c in candidates)
        actual_credits = sum(c.estimated_credits for c in candidates)
        self.store.save_budget_policy(
            BudgetPolicy(
                policy_id=budget.policy_id,
                max_candidates=budget.max_candidates,
                estimated_tokens=budget.estimated_tokens,
                estimated_credits=budget.estimated_credits,
                cancellation_rule=budget.cancellation_rule,
                approving_actor=budget.approving_actor,
                actual_tokens=actual_tokens,
                actual_credits=actual_credits,
                allow_paid_fallback=budget.allow_paid_fallback,
            )
        )

        if not passing:
            self.store.set_task_status(task_id, LifecycleState.FAILED)
            return {
                "selected_candidate": None,
                "status": "failed",
                "outcomes": [asdict(o) for o in outcomes],
                "envelope_encoding": envelope.encoding,
                "canonical_fallback": envelope.canonical_fallback,
                "token_measurement": token_stats,
                "usage": {"actual_tokens": actual_tokens, "actual_credits": actual_credits},
            }

        # Select the fastest candidate AMONG those that passed evidence checks.
        winner = min(passing, key=lambda o: o.duration_ms)

        # Bind active_dispatch_id to winning candidate before verifier completion.
        with self.store.connect(write=True) as c:
            c.execute(
                "UPDATE orch_tasks SET active_dispatch_id=? WHERE task_id=?",
                (winner.dispatch_id, task_id),
            )

        # Stage 4: Verifier submits revision-bound evidence and marks task complete.
        ev_id = f"ev:{task_id}:{winner.dispatch_id}"
        self.mcp.call(
            "verification_submit",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": winner.dispatch_id,
                "operation_id": f"op:verify:{winner.dispatch_id}",
                "evidence_id": ev_id,
                "worktree_revision": winner.revision,
                "passed": True,
                "verified_at": ts + 0.5,
                "checks": [
                    {
                        "name": "fanout-verifier",
                        "command": " ".join(verify_command),
                        "passed": True,
                        "exit_code": 0,
                        "summary": "verified winning candidate",
                    }
                ],
            },
            role="verifier",
            actor_id=verifier_agent_id,
        )
        completion = self.mcp.call(
            "task_complete",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": winner.dispatch_id,
                "operation_id": f"op:complete:{winner.dispatch_id}",
                "evidence_id": ev_id,
                "expected_revision": winner.revision,
                "completed_at": ts + 0.6,
            },
            role="verifier",
            actor_id=verifier_agent_id,
        )

        # Cancel losing candidates ONLY AFTER winner passes selection & verification, preserving receipts.
        final_outcomes: list[dict[str, Any]] = []
        for o in outcomes:
            is_loser = o.candidate_id != winner.candidate_id
            if is_loser:
                self.process_host.cancel(o.dispatch_id)
                with self.store.connect(write=True) as c:
                    c.execute("UPDATE orch_dispatches SET status='cancelled' WHERE dispatch_id=?", (o.dispatch_id,))
                self.worktrees.set_lease_status(o.lease_id, LifecycleState.CANCELLED)
            else:
                self.worktrees.set_lease_status(o.lease_id, LifecycleState.COMPLETED)
            item = asdict(o)
            item["cancelled_as_loser"] = is_loser
            final_outcomes.append(item)

        return {
            "selected_candidate": winner.candidate_id,
            "selected_dispatch_id": winner.dispatch_id,
            "status": "completed",
            "evidence_id": ev_id,
            "completion": completion,
            "outcomes": final_outcomes,
            "envelope_encoding": envelope.encoding,
            "canonical_fallback": envelope.canonical_fallback,
            "token_measurement": token_stats,
            "usage": {"actual_tokens": actual_tokens, "actual_credits": actual_credits},
        }
