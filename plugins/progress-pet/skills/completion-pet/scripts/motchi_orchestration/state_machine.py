"""Orchestration lifecycle state machine and invariant guards.

Enforces:
- pending -> ready -> dispatched -> claimed -> working -> reported -> verifying -> completed
- explicit blocked, failed, cancelled, and uncertain paths
- completion requires both task_id + dispatch_id matching active attempt AND
  revision-bound VerificationEvidence (worker 'reported' alone never completes)
- first-resolution-wins gate semantics with AnswerConflictError
- explicit BudgetPolicy guard before launching fan-out candidates
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Mapping

from .contracts import (
    BudgetPolicy,
    CorrelationIds,
    Gate,
    GateStatus,
    LifecycleState,
    VerificationEvidence,
)


class InvalidTransitionError(ValueError):
    """Raised when an orchestration state transition violates the lifecycle graph."""

    def __init__(self, current: LifecycleState, target: LifecycleState, reason: str) -> None:
        self.current = current
        self.target = target
        self.reason = reason
        super().__init__(f"Invalid transition {current.value} -> {target.value}: {reason}")


class StaleDispatchError(InvalidTransitionError):
    """Raised when a stale or mismatched dispatch attempt tries to complete a task."""


class VerificationGateError(InvalidTransitionError):
    """Raised when completion is attempted without matching revision-bound evidence."""


class AnswerConflictError(ValueError):
    """Raised when a gate receives a different answer after already being resolved."""


class BudgetPolicyError(ValueError):
    """Raised when fan-out lacks an explicit, valid budget policy."""


TERMINAL_STATES: frozenset[LifecycleState] = frozenset({
    LifecycleState.COMPLETED,
    LifecycleState.FAILED,
    LifecycleState.CANCELLED,
})

ALLOWED_TRANSITIONS: Mapping[LifecycleState, frozenset[LifecycleState]] = {
    LifecycleState.PENDING: frozenset({
        LifecycleState.READY,
        LifecycleState.BLOCKED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.READY: frozenset({
        LifecycleState.DISPATCHED,
        LifecycleState.BLOCKED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.DISPATCHED: frozenset({
        LifecycleState.CLAIMED,
        LifecycleState.UNCERTAIN,
        LifecycleState.BLOCKED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.CLAIMED: frozenset({
        LifecycleState.WORKING,
        LifecycleState.UNCERTAIN,
        LifecycleState.BLOCKED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.WORKING: frozenset({
        LifecycleState.REPORTED,
        LifecycleState.UNCERTAIN,
        LifecycleState.BLOCKED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.REPORTED: frozenset({
        LifecycleState.VERIFYING,
        LifecycleState.BLOCKED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.VERIFYING: frozenset({
        LifecycleState.COMPLETED,
        LifecycleState.BLOCKED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.BLOCKED: frozenset({
        LifecycleState.READY,
        LifecycleState.WORKING,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    # Uncertain sends must be reconciled from the original receipt; never blindly
    # re-dispatched or completed without verification.
    LifecycleState.UNCERTAIN: frozenset({
        LifecycleState.CLAIMED,
        LifecycleState.WORKING,
        LifecycleState.REPORTED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
    }),
    LifecycleState.COMPLETED: frozenset(),
    LifecycleState.FAILED: frozenset(),
    LifecycleState.CANCELLED: frozenset(),
}


@dataclass(frozen=True)
class TransitionRecord:
    from_state: LifecycleState
    to_state: LifecycleState
    correlation: CorrelationIds
    at: float
    reason: str = ""
    evidence_id: str | None = None


def can_transition(current: LifecycleState, target: LifecycleState) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


def validate_completion(
    current: LifecycleState,
    *,
    task_id: str,
    dispatch_id: str,
    active_dispatch_id: str | None,
    evidence: VerificationEvidence | None,
    expected_revision: str,
) -> None:
    """Enforce Invariants 1 & 3 before allowing a transition to COMPLETED."""
    if current != LifecycleState.VERIFYING:
        raise VerificationGateError(
            current,
            LifecycleState.COMPLETED,
            "Task must pass through verifying before completion.",
        )
    if not task_id or not dispatch_id:
        raise StaleDispatchError(
            current,
            LifecycleState.COMPLETED,
            "Completion requires both task_id and dispatch_id.",
        )
    if active_dispatch_id != dispatch_id:
        raise StaleDispatchError(
            current,
            LifecycleState.COMPLETED,
            f"Stale dispatch {dispatch_id!r} cannot complete active dispatch {active_dispatch_id!r}.",
        )
    if evidence is None:
        raise VerificationGateError(
            current,
            LifecycleState.COMPLETED,
            "Completion requires VerificationEvidence; worker report alone is insufficient.",
        )
    if evidence.task_id != task_id or evidence.dispatch_id != dispatch_id:
        raise StaleDispatchError(
            current,
            LifecycleState.COMPLETED,
            "VerificationEvidence task_id/dispatch_id must match the active dispatch.",
        )
    if evidence.worktree_revision != expected_revision:
        raise VerificationGateError(
            current,
            LifecycleState.COMPLETED,
            f"Evidence revision {evidence.worktree_revision!r} does not match expected {expected_revision!r}.",
        )
    if not evidence.passed or not all(c.passed for c in evidence.checks):
        raise VerificationGateError(
            current,
            LifecycleState.COMPLETED,
            "VerificationEvidence must pass all required checks.",
        )


def apply_transition(
    current: LifecycleState,
    target: LifecycleState,
    *,
    correlation: CorrelationIds,
    at: float,
    reason: str = "",
    active_dispatch_id: str | None = None,
    evidence: VerificationEvidence | None = None,
    expected_revision: str | None = None,
) -> TransitionRecord:
    """Validate and record a lifecycle transition."""
    if current == target:
        raise InvalidTransitionError(current, target, "No-op self-transitions are rejected.")
    if not can_transition(current, target):
        raise InvalidTransitionError(
            current,
            target,
            f"Transition from {current.value!r} to {target.value!r} is not permitted.",
        )
    if target == LifecycleState.COMPLETED:
        validate_completion(
            current,
            task_id=correlation.task_id or "",
            dispatch_id=correlation.dispatch_id or "",
            active_dispatch_id=active_dispatch_id,
            evidence=evidence,
            expected_revision=expected_revision or "",
        )
    return TransitionRecord(
        from_state=current,
        to_state=target,
        correlation=correlation,
        at=at,
        reason=reason,
        evidence_id=evidence.evidence_id if evidence is not None else None,
    )


def resolve_gate(gate: Gate, *, answer: str, actor: str, resolved_at: float) -> Gate:
    """First-resolution-wins gate update; idempotent on same answer, conflict on different."""
    if gate.status == GateStatus.CANCELLED:
        raise ValueError("Cannot resolve a cancelled gate.")
    if answer not in gate.options:
        raise ValueError(f"Answer {answer!r} is not in allowed gate options.")
    if gate.status == GateStatus.RESOLVED:
        if gate.resolved_answer == answer:
            return gate
        raise AnswerConflictError(
            f"Gate {gate.gate_id} already resolved with {gate.resolved_answer!r}; "
            f"cannot overwrite with {answer!r}."
        )
    return replace(
        gate,
        status=GateStatus.RESOLVED,
        resolved_answer=answer,
        resolved_by=actor,
        resolved_at=resolved_at,
    )


def validate_fanout_budget(policy: BudgetPolicy | None, candidate_count: int) -> None:
    """Enforce Invariant 6: fan-out requires an explicit, within-cap BudgetPolicy."""
    if isinstance(candidate_count, bool) or candidate_count < 1:
        raise BudgetPolicyError("candidate_count must be >= 1.")
    if candidate_count == 1 and policy is None:
        return
    if policy is None:
        raise BudgetPolicyError("Fan-out with multiple candidates requires an explicit BudgetPolicy.")
    if candidate_count > policy.max_candidates:
        raise BudgetPolicyError(
            f"Requested {candidate_count} candidates exceeds max_candidates={policy.max_candidates}."
        )
    if policy.actual_tokens > policy.estimated_tokens:
        raise BudgetPolicyError("BudgetPolicy actual_tokens already exceeds estimated_tokens.")
    if policy.actual_credits > policy.estimated_credits:
        raise BudgetPolicyError("BudgetPolicy actual_credits already exceeds estimated_credits.")
