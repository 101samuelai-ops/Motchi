"""Typed Phase 0 orchestration contracts with strict runtime validation.

Pure Python stdlib dataclasses so frozen and local Motchi builds require no
third-party runtime dependencies. Every contract preserves exact identifiers
and serializes deterministically for canonical digests and SQLite storage.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import hashlib
import json
import re
from typing import Any

ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,199}$")
REV_PATTERN = re.compile(r"^[0-9a-fA-F]{7,64}$")


def canonical_digest(value: Any) -> str:
    """Return a deterministic SHA-256 hex digest for JSON-compatible data."""
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _require_id(value: str, name: str) -> str:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid {name}: {value!r}")
    return value


def _optional_id(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    return _require_id(value, name)


def _require_text(value: str, name: str, limit: int = 8000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {name}.")
    return value


def _require_non_negative_float(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"Invalid {name}: must be >= 0.")
    return float(value)


def _require_non_negative_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Invalid {name}: must be an int >= 0.")
    return value


class LifecycleState(str, Enum):
    PENDING = "pending"
    READY = "ready"
    DISPATCHED = "dispatched"
    CLAIMED = "claimed"
    WORKING = "working"
    REPORTED = "reported"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"
    UNCERTAIN = "uncertain"


class MessageKind(str, Enum):
    STATUS = "status"
    DISPATCH = "dispatch"
    WORKER_DONE = "worker_done"
    ESCALATION = "escalation"
    QUESTION = "question"
    HEARTBEAT = "heartbeat"
    VERIFICATION = "verification"


class GateStatus(str, Enum):
    PENDING = "pending"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"


class WorktreeMode(str, Enum):
    REUSE_CHECKOUT = "reuse_checkout"
    GIT_WORKTREE = "git_worktree"
    PINNED_CHECKPOINT = "pinned_checkpoint"


def _serialize(obj: Any) -> Any:
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: _serialize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_serialize(v) for v in obj]
    return obj


@dataclass(frozen=True)
class CorrelationIds:
    """Exact routing and event correlation identifiers (no implicit fallback)."""

    project_id: str
    chat_id: str
    run_id: str
    operation_id: str
    task_id: str | None = None
    dispatch_id: str | None = None
    agent_id: str | None = None
    reply_to: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.project_id, "project_id")
        _require_id(self.chat_id, "chat_id")
        _require_id(self.run_id, "run_id")
        _require_id(self.operation_id, "operation_id")
        _optional_id(self.task_id, "task_id")
        _optional_id(self.dispatch_id, "dispatch_id")
        _optional_id(self.agent_id, "agent_id")
        _optional_id(self.reply_to, "reply_to")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CorrelationIds:
        return cls(**data)


@dataclass(frozen=True)
class Run:
    run_id: str
    project_id: str
    chat_id: str
    objective: str
    created_at: float
    consumer_generation: int = 1
    legacy: bool = False
    status: LifecycleState = LifecycleState.PENDING
    coordinator_handle: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.run_id, "run_id")
        _require_id(self.project_id, "project_id")
        _require_id(self.chat_id, "chat_id")
        _require_text(self.objective, "objective", 4000)
        _require_non_negative_float(self.created_at, "created_at")
        if isinstance(self.consumer_generation, bool) or self.consumer_generation < 1:
            raise ValueError("consumer_generation must be >= 1.")
        if not isinstance(self.legacy, bool):
            raise ValueError("legacy must be a bool.")
        if not isinstance(self.status, LifecycleState):
            raise ValueError("status must be a LifecycleState.")
        _optional_id(self.coordinator_handle, "coordinator_handle")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Run:
        copied = dict(data)
        copied["status"] = LifecycleState(copied["status"])
        return cls(**copied)


@dataclass(frozen=True)
class Task:
    task_id: str
    run_id: str
    project_id: str
    title: str
    spec: str
    created_at: float
    status: LifecycleState = LifecycleState.PENDING
    active_dispatch_id: str | None = None
    worktree_mode: WorktreeMode = WorktreeMode.REUSE_CHECKOUT
    budget_policy_id: str | None = None
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.task_id, "task_id")
        _require_id(self.run_id, "run_id")
        _require_id(self.project_id, "project_id")
        _require_text(self.title, "title", 300)
        _require_text(self.spec, "spec", 16000)
        _require_non_negative_float(self.created_at, "created_at")
        if not isinstance(self.status, LifecycleState):
            raise ValueError("status must be a LifecycleState.")
        _optional_id(self.active_dispatch_id, "active_dispatch_id")
        if not isinstance(self.worktree_mode, WorktreeMode):
            raise ValueError("worktree_mode must be a WorktreeMode.")
        _optional_id(self.budget_policy_id, "budget_policy_id")
        if not isinstance(self.notes, tuple) or any(not isinstance(n, str) for n in self.notes):
            raise ValueError("notes must be a tuple of strings.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Task:
        copied = dict(data)
        copied["status"] = LifecycleState(copied["status"])
        copied["worktree_mode"] = WorktreeMode(copied["worktree_mode"])
        copied["notes"] = tuple(copied.get("notes", ()))
        return cls(**copied)


@dataclass(frozen=True)
class TaskDependency:
    task_id: str
    depends_on_task_id: str
    run_id: str
    required_state: LifecycleState = LifecycleState.COMPLETED

    def __post_init__(self) -> None:
        _require_id(self.task_id, "task_id")
        _require_id(self.depends_on_task_id, "depends_on_task_id")
        _require_id(self.run_id, "run_id")
        if self.task_id == self.depends_on_task_id:
            raise ValueError("A task cannot depend on itself.")
        if not isinstance(self.required_state, LifecycleState):
            raise ValueError("required_state must be a LifecycleState.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskDependency:
        copied = dict(data)
        copied["required_state"] = LifecycleState(copied["required_state"])
        return cls(**copied)


@dataclass(frozen=True)
class Dispatch:
    dispatch_id: str
    task_id: str
    run_id: str
    project_id: str
    chat_id: str
    agent_id: str
    role: str
    operation_id: str
    attempt: int
    created_at: float
    status: LifecycleState = LifecycleState.DISPATCHED
    worktree_lease_id: str | None = None
    reply_to: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.dispatch_id, "dispatch_id")
        _require_id(self.task_id, "task_id")
        _require_id(self.run_id, "run_id")
        _require_id(self.project_id, "project_id")
        _require_id(self.chat_id, "chat_id")
        _require_id(self.agent_id, "agent_id")
        _require_text(self.role, "role", 64)
        _require_id(self.operation_id, "operation_id")
        if isinstance(self.attempt, bool) or self.attempt < 1:
            raise ValueError("attempt must be >= 1.")
        _require_non_negative_float(self.created_at, "created_at")
        if not isinstance(self.status, LifecycleState):
            raise ValueError("status must be a LifecycleState.")
        _optional_id(self.worktree_lease_id, "worktree_lease_id")
        _optional_id(self.reply_to, "reply_to")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Dispatch:
        copied = dict(data)
        copied["status"] = LifecycleState(copied["status"])
        return cls(**copied)


@dataclass(frozen=True)
class WorkerClaim:
    claim_id: str
    dispatch_id: str
    task_id: str
    run_id: str
    worker_agent_id: str
    operation_id: str
    claimed_at: float
    lease_expires_at: float
    consumer_generation: int = 1

    def __post_init__(self) -> None:
        _require_id(self.claim_id, "claim_id")
        _require_id(self.dispatch_id, "dispatch_id")
        _require_id(self.task_id, "task_id")
        _require_id(self.run_id, "run_id")
        _require_id(self.worker_agent_id, "worker_agent_id")
        _require_id(self.operation_id, "operation_id")
        _require_non_negative_float(self.claimed_at, "claimed_at")
        _require_non_negative_float(self.lease_expires_at, "lease_expires_at")
        if self.lease_expires_at <= self.claimed_at:
            raise ValueError("lease_expires_at must be greater than claimed_at.")
        if isinstance(self.consumer_generation, bool) or self.consumer_generation < 1:
            raise ValueError("consumer_generation must be >= 1.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkerClaim:
        return cls(**data)


@dataclass(frozen=True)
class Message:
    message_id: str
    kind: MessageKind
    correlation: CorrelationIds
    sender: str
    recipient: str
    body: str
    created_at: float
    paper_plane_id: str | None = None
    encoding: str = "canonical"

    def __post_init__(self) -> None:
        _require_id(self.message_id, "message_id")
        if not isinstance(self.kind, MessageKind):
            raise ValueError("kind must be a MessageKind.")
        if not isinstance(self.correlation, CorrelationIds):
            raise ValueError("correlation must be a CorrelationIds instance.")
        _require_id(self.sender, "sender")
        _require_id(self.recipient, "recipient")
        if self.recipient.startswith("@"):
            raise ValueError("Implicit or broadcast recipients (e.g. @all/@idle) are forbidden.")
        _require_text(self.body, "body", 32000)
        _require_non_negative_float(self.created_at, "created_at")
        _optional_id(self.paper_plane_id, "paper_plane_id")
        if self.encoding not in ("canonical", "babeltele"):
            raise ValueError("encoding must be 'canonical' or 'babeltele'.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Message:
        copied = dict(data)
        copied["kind"] = MessageKind(copied["kind"])
        copied["correlation"] = CorrelationIds.from_dict(copied["correlation"])
        return cls(**copied)


@dataclass(frozen=True)
class Gate:
    gate_id: str
    correlation: CorrelationIds
    question: str
    options: tuple[str, ...]
    created_at: float
    status: GateStatus = GateStatus.PENDING
    resolved_answer: str | None = None
    resolved_by: str | None = None
    resolved_at: float | None = None

    def __post_init__(self) -> None:
        _require_id(self.gate_id, "gate_id")
        if not isinstance(self.correlation, CorrelationIds):
            raise ValueError("correlation must be a CorrelationIds instance.")
        _require_text(self.question, "question", 4000)
        if not isinstance(self.options, tuple) or not self.options:
            raise ValueError("Gate must define at least one option.")
        for option in self.options:
            _require_text(option, "option", 300)
        _require_non_negative_float(self.created_at, "created_at")
        if not isinstance(self.status, GateStatus):
            raise ValueError("status must be a GateStatus.")
        if self.status == GateStatus.RESOLVED:
            _require_text(self.resolved_answer or "", "resolved_answer", 300)
            _require_id(self.resolved_by or "", "resolved_by")
            _require_non_negative_float(self.resolved_at if self.resolved_at is not None else -1, "resolved_at")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Gate:
        copied = dict(data)
        copied["correlation"] = CorrelationIds.from_dict(copied["correlation"])
        copied["options"] = tuple(copied["options"])
        copied["status"] = GateStatus(copied["status"])
        return cls(**copied)


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    correlation: CorrelationIds
    status: LifecycleState
    payload_digest: str
    recorded_at: float
    paper_plane_id: str | None = None
    detail: str = ""

    def __post_init__(self) -> None:
        _require_id(self.receipt_id, "receipt_id")
        if not isinstance(self.correlation, CorrelationIds):
            raise ValueError("correlation must be a CorrelationIds instance.")
        if not isinstance(self.status, LifecycleState):
            raise ValueError("status must be a LifecycleState.")
        if not isinstance(self.payload_digest, str) or len(self.payload_digest) != 64:
            raise ValueError("payload_digest must be a 64-char SHA-256 hex digest.")
        _require_non_negative_float(self.recorded_at, "recorded_at")
        _optional_id(self.paper_plane_id, "paper_plane_id")
        if not isinstance(self.detail, str) or len(self.detail) > 2000:
            raise ValueError("Invalid detail.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Receipt:
        copied = dict(data)
        copied["correlation"] = CorrelationIds.from_dict(copied["correlation"])
        copied["status"] = LifecycleState(copied["status"])
        return cls(**copied)


@dataclass(frozen=True)
class VerificationCheck:
    name: str
    command: str
    passed: bool
    exit_code: int
    summary: str = ""

    def __post_init__(self) -> None:
        _require_text(self.name, "check name", 200)
        _require_text(self.command, "check command", 2000)
        if not isinstance(self.passed, bool):
            raise ValueError("passed must be a bool.")
        if isinstance(self.exit_code, bool) or not isinstance(self.exit_code, int):
            raise ValueError("exit_code must be an int.")
        if self.passed and self.exit_code != 0:
            raise ValueError("A passed check must have exit_code == 0.")
        if not isinstance(self.summary, str) or len(self.summary) > 2000:
            raise ValueError("Invalid summary.")


@dataclass(frozen=True)
class VerificationEvidence:
    evidence_id: str
    task_id: str
    dispatch_id: str
    run_id: str
    verifier_agent_id: str
    worktree_revision: str
    checks: tuple[VerificationCheck, ...]
    passed: bool
    verified_at: float
    artifact_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.evidence_id, "evidence_id")
        _require_id(self.task_id, "task_id")
        _require_id(self.dispatch_id, "dispatch_id")
        _require_id(self.run_id, "run_id")
        _require_id(self.verifier_agent_id, "verifier_agent_id")
        if not isinstance(self.worktree_revision, str) or not REV_PATTERN.fullmatch(self.worktree_revision):
            raise ValueError(f"Invalid worktree_revision: {self.worktree_revision!r}")
        if not isinstance(self.checks, tuple) or not self.checks:
            raise ValueError("VerificationEvidence requires at least one VerificationCheck.")
        if any(not isinstance(c, VerificationCheck) for c in self.checks):
            raise ValueError("checks must contain VerificationCheck instances.")
        if not isinstance(self.passed, bool):
            raise ValueError("passed must be a bool.")
        if self.passed and not all(c.passed for c in self.checks):
            raise ValueError("VerificationEvidence.passed cannot be True when a check failed.")
        _require_non_negative_float(self.verified_at, "verified_at")
        if not isinstance(self.artifact_refs, tuple) or any(not isinstance(r, str) for r in self.artifact_refs):
            raise ValueError("artifact_refs must be a tuple of strings.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VerificationEvidence:
        copied = dict(data)
        copied["checks"] = tuple(VerificationCheck(**c) for c in copied["checks"])
        copied["artifact_refs"] = tuple(copied.get("artifact_refs", ()))
        return cls(**copied)


@dataclass(frozen=True)
class WorktreeLease:
    lease_id: str
    run_id: str
    task_id: str
    dispatch_id: str
    owner_agent_id: str
    mode: WorktreeMode
    worktree_path: str
    base_revision: str
    created_at: float
    status: LifecycleState = LifecycleState.DISPATCHED
    branch_name: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.lease_id, "lease_id")
        _require_id(self.run_id, "run_id")
        _require_id(self.task_id, "task_id")
        _require_id(self.dispatch_id, "dispatch_id")
        _require_id(self.owner_agent_id, "owner_agent_id")
        if not isinstance(self.mode, WorktreeMode):
            raise ValueError("mode must be a WorktreeMode.")
        _require_text(self.worktree_path, "worktree_path", 1024)
        if not isinstance(self.base_revision, str) or not REV_PATTERN.fullmatch(self.base_revision):
            raise ValueError(f"Invalid base_revision: {self.base_revision!r}")
        _require_non_negative_float(self.created_at, "created_at")
        if not isinstance(self.status, LifecycleState):
            raise ValueError("status must be a LifecycleState.")
        _optional_id(self.branch_name, "branch_name")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorktreeLease:
        copied = dict(data)
        copied["mode"] = WorktreeMode(copied["mode"])
        copied["status"] = LifecycleState(copied["status"])
        return cls(**copied)


@dataclass(frozen=True)
class BudgetPolicy:
    policy_id: str
    max_candidates: int
    estimated_tokens: int
    estimated_credits: float
    cancellation_rule: str
    approving_actor: str
    actual_tokens: int = 0
    actual_credits: float = 0.0
    allow_paid_fallback: bool = False

    def __post_init__(self) -> None:
        _require_id(self.policy_id, "policy_id")
        if isinstance(self.max_candidates, bool) or self.max_candidates < 1:
            raise ValueError("max_candidates must be >= 1.")
        _require_non_negative_int(self.estimated_tokens, "estimated_tokens")
        _require_non_negative_float(self.estimated_credits, "estimated_credits")
        _require_text(self.cancellation_rule, "cancellation_rule", 500)
        _require_id(self.approving_actor, "approving_actor")
        _require_non_negative_int(self.actual_tokens, "actual_tokens")
        _require_non_negative_float(self.actual_credits, "actual_credits")
        if not isinstance(self.allow_paid_fallback, bool):
            raise ValueError("allow_paid_fallback must be a bool.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BudgetPolicy:
        return cls(**data)


@dataclass(frozen=True)
class Bot:
    bot_id: str
    project_id: str
    name: str
    provider_agent_id: str
    soul_path: str
    memory_path: str
    budget_policy_id: str
    enabled: bool = True
    memory_revision: int = 1

    def __post_init__(self) -> None:
        _require_id(self.bot_id, "bot_id")
        _require_id(self.project_id, "project_id")
        _require_text(self.name, "name", 120)
        _require_id(self.provider_agent_id, "provider_agent_id")
        _require_text(self.soul_path, "soul_path", 1024)
        _require_text(self.memory_path, "memory_path", 1024)
        _require_id(self.budget_policy_id, "budget_policy_id")
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled must be a bool.")
        if isinstance(self.memory_revision, bool) or self.memory_revision < 1:
            raise ValueError("memory_revision must be >= 1.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Bot:
        return cls(**data)


@dataclass(frozen=True)
class Trigger:
    trigger_id: str
    bot_id: str
    project_id: str
    kind: str
    dedupe_key: str
    cooldown_seconds: int
    enabled: bool = True
    schedule_expr: str | None = None
    signature_header: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.trigger_id, "trigger_id")
        _require_id(self.bot_id, "bot_id")
        _require_id(self.project_id, "project_id")
        if self.kind not in ("schedule", "webhook", "manual"):
            raise ValueError("Trigger kind must be 'schedule', 'webhook', or 'manual'.")
        _require_text(self.dedupe_key, "dedupe_key", 200)
        _require_non_negative_int(self.cooldown_seconds, "cooldown_seconds")
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled must be a bool.")
        if self.kind == "schedule" and not (isinstance(self.schedule_expr, str) and self.schedule_expr.strip()):
            raise ValueError("Schedule triggers require schedule_expr.")
        if self.kind == "webhook" and not (isinstance(self.signature_header, str) and self.signature_header.strip()):
            raise ValueError("Webhook triggers require signature_header.")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Trigger:
        return cls(**data)


@dataclass(frozen=True)
class Escalation:
    escalation_id: str
    bot_id: str
    correlation: CorrelationIds
    reason: str
    created_at: float
    status: GateStatus = GateStatus.PENDING
    gate_id: str | None = None
    receipt_id: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.escalation_id, "escalation_id")
        _require_id(self.bot_id, "bot_id")
        if not isinstance(self.correlation, CorrelationIds):
            raise ValueError("correlation must be a CorrelationIds instance.")
        _require_text(self.reason, "reason", 4000)
        _require_non_negative_float(self.created_at, "created_at")
        if not isinstance(self.status, GateStatus):
            raise ValueError("status must be a GateStatus.")
        _optional_id(self.gate_id, "gate_id")
        _optional_id(self.receipt_id, "receipt_id")

    def to_dict(self) -> dict[str, Any]:
        return _serialize(asdict(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Escalation:
        copied = dict(data)
        copied["correlation"] = CorrelationIds.from_dict(copied["correlation"])
        copied["status"] = GateStatus(copied["status"])
        return cls(**copied)
