"""Phase 0 tests: typed contracts, lifecycle state machine, BabelTele envelope, and benchmarks."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration import (  # noqa: E402
    AnswerConflictError,
    BENCHMARK_STAGES,
    BabelTeleEnvelope,
    BenchmarkEvent,
    BenchmarkStage,
    Bot,
    BudgetPolicy,
    BudgetPolicyError,
    CorrelationIds,
    Dispatch,
    EnvelopeDecodeError,
    EnvelopeIntegrityError,
    Escalation,
    Gate,
    GateStatus,
    InvalidTransitionError,
    LifecycleState,
    Message,
    MessageKind,
    Receipt,
    Run,
    StaleDispatchError,
    Task,
    TaskDependency,
    Trigger,
    VerificationCheck,
    VerificationEvidence,
    VerificationGateError,
    WorkerClaim,
    WorktreeLease,
    WorktreeMode,
    apply_transition,
    canonical_digest,
    compute_benchmark_report,
    decode_envelope,
    encode_envelope,
    measure_babeltele_benefit,
    resolve_gate,
    run_benchmark_fixture,
    validate_fanout_budget,
)


def _sample_corr(*, task_id: str | None = "task-01", dispatch_id: str | None = "disp-01") -> CorrelationIds:
    return CorrelationIds(
        project_id="proj-motchi",
        chat_id="chat-main",
        run_id="run-001",
        operation_id="op-0001",
        task_id=task_id,
        dispatch_id=dispatch_id,
        agent_id="codex",
        reply_to="plane-0000",
    )


def _sample_evidence(
    *,
    task_id: str = "task-01",
    dispatch_id: str = "disp-01",
    revision: str = "4a6eec2",
    passed: bool = True,
) -> VerificationEvidence:
    checks = (
        VerificationCheck(
            name="phase0-unit-tests",
            command="python3 -m unittest test_orchestration_phase0.py",
            passed=passed,
            exit_code=0 if passed else 1,
            summary="all checks passed" if passed else "1 failure",
        ),
    )
    return VerificationEvidence(
        evidence_id="ev-01",
        task_id=task_id,
        dispatch_id=dispatch_id,
        run_id="run-001",
        verifier_agent_id="claude-code",
        worktree_revision=revision,
        checks=checks,
        passed=passed,
        verified_at=100.0,
        artifact_refs=("logs/verify-01.txt",),
    )


class Phase0ContractsTests(unittest.TestCase):
    def test_all_fourteen_schemas_validate_and_roundtrip(self) -> None:
        corr = _sample_corr()
        digest = canonical_digest({"ok": True})

        run = Run(
            run_id="run-001",
            project_id="proj-motchi",
            chat_id="chat-main",
            objective="Phase 0 backend contracts",
            created_at=1.0,
            consumer_generation=2,
            coordinator_handle="coord-1",
        )
        task = Task(
            task_id="task-01",
            run_id="run-001",
            project_id="proj-motchi",
            title="Define schemas",
            spec="Implement typed contracts",
            created_at=2.0,
            active_dispatch_id="disp-01",
            worktree_mode=WorktreeMode.GIT_WORKTREE,
            budget_policy_id="budget-1",
            notes=("started",),
        )
        dep = TaskDependency(task_id="task-02", depends_on_task_id="task-01", run_id="run-001")
        dispatch = Dispatch(
            dispatch_id="disp-01",
            task_id="task-01",
            run_id="run-001",
            project_id="proj-motchi",
            chat_id="chat-main",
            agent_id="codex",
            role="implementer",
            operation_id="op-0001",
            attempt=1,
            created_at=3.0,
            worktree_lease_id="lease-01",
            reply_to="plane-0000",
        )
        claim = WorkerClaim(
            claim_id="claim-01",
            dispatch_id="disp-01",
            task_id="task-01",
            run_id="run-001",
            worker_agent_id="codex",
            operation_id="op-0002",
            claimed_at=4.0,
            lease_expires_at=304.0,
        )
        msg = Message(
            message_id="msg-01",
            kind=MessageKind.DISPATCH,
            correlation=corr,
            sender="motchi",
            recipient="codex",
            body="Start task-01",
            created_at=5.0,
            paper_plane_id="plane-0001",
            encoding="babeltele",
        )
        gate = Gate(
            gate_id="gate-01",
            correlation=corr,
            question="Proceed with worktree?",
            options=("yes", "no"),
            created_at=6.0,
        )
        receipt = Receipt(
            receipt_id="rcpt-01",
            correlation=corr,
            status=LifecycleState.DISPATCHED,
            payload_digest=digest,
            recorded_at=7.0,
            paper_plane_id="plane-0001",
        )
        evidence = _sample_evidence()
        lease = WorktreeLease(
            lease_id="lease-01",
            run_id="run-001",
            task_id="task-01",
            dispatch_id="disp-01",
            owner_agent_id="codex",
            mode=WorktreeMode.GIT_WORKTREE,
            worktree_path="/tmp/motchi-wt-01",
            base_revision="4a6eec2",
            created_at=8.0,
            branch_name="motchi/task-01",
        )
        budget = BudgetPolicy(
            policy_id="budget-1",
            max_candidates=2,
            estimated_tokens=8000,
            estimated_credits=0.0,
            cancellation_rule="cancel-losers-after-verify",
            approving_actor="user-samuel",
        )
        bot = Bot(
            bot_id="bot-triage",
            project_id="proj-motchi",
            name="Triage Bot",
            provider_agent_id="codex",
            soul_path="bots/triage/SOUL.md",
            memory_path="bots/triage/MEMORY.md",
            budget_policy_id="budget-1",
        )
        trigger = Trigger(
            trigger_id="trig-01",
            bot_id="bot-triage",
            project_id="proj-motchi",
            kind="webhook",
            dedupe_key="gh-pr-42",
            cooldown_seconds=60,
            signature_header="X-Hub-Signature-256",
        )
        escalation = Escalation(
            escalation_id="esc-01",
            bot_id="bot-triage",
            correlation=corr,
            reason="Requires user approval on gate-01",
            created_at=9.0,
            gate_id="gate-01",
            receipt_id="rcpt-01",
        )

        pairs = [
            (Run, run),
            (Task, task),
            (TaskDependency, dep),
            (Dispatch, dispatch),
            (WorkerClaim, claim),
            (Message, msg),
            (Gate, gate),
            (Receipt, receipt),
            (VerificationEvidence, evidence),
            (WorktreeLease, lease),
            (BudgetPolicy, budget),
            (Bot, bot),
            (Trigger, trigger),
            (Escalation, escalation),
        ]
        for cls, instance in pairs:
            self.assertEqual(cls.from_dict(instance.to_dict()), instance)

    def test_contract_validation_rejects_bad_inputs(self) -> None:
        corr = _sample_corr()
        with self.assertRaises(ValueError):
            TaskDependency(task_id="task-01", depends_on_task_id="task-01", run_id="run-001")
        with self.assertRaises(ValueError):
            Message(
                message_id="msg-bad",
                kind=MessageKind.DISPATCH,
                correlation=corr,
                sender="motchi",
                recipient="@all",
                body="broadcast forbidden",
                created_at=1.0,
            )
        with self.assertRaises(ValueError):
            VerificationEvidence(
                evidence_id="ev-bad",
                task_id="task-01",
                dispatch_id="disp-01",
                run_id="run-001",
                verifier_agent_id="claude-code",
                worktree_revision="4a6eec2",
                checks=(VerificationCheck("t", "pytest", False, 1),),
                passed=True,
                verified_at=1.0,
            )
        with self.assertRaises(ValueError):
            Trigger(
                trigger_id="trig-bad",
                bot_id="bot-1",
                project_id="proj-1",
                kind="schedule",
                dedupe_key="daily",
                cooldown_seconds=60,
                schedule_expr=None,
            )


class Phase0StateMachineTests(unittest.TestCase):
    def test_happy_path_requires_verification_and_matching_dispatch(self) -> None:
        corr = _sample_corr()
        evidence = _sample_evidence()
        chain = [
            LifecycleState.PENDING,
            LifecycleState.READY,
            LifecycleState.DISPATCHED,
            LifecycleState.CLAIMED,
            LifecycleState.WORKING,
            LifecycleState.REPORTED,
            LifecycleState.VERIFYING,
            LifecycleState.COMPLETED,
        ]
        for idx, (src, dst) in enumerate(zip(chain[:-1], chain[1:]), start=1):
            rec = apply_transition(
                src,
                dst,
                correlation=corr,
                at=float(idx),
                active_dispatch_id="disp-01",
                evidence=evidence if dst == LifecycleState.COMPLETED else None,
                expected_revision="4a6eec2" if dst == LifecycleState.COMPLETED else None,
            )
            self.assertEqual(rec.from_state, src)
            self.assertEqual(rec.to_state, dst)
            if dst == LifecycleState.COMPLETED:
                self.assertEqual(rec.evidence_id, evidence.evidence_id)

    def test_invalid_transitions_and_completion_invariants_rejected(self) -> None:
        corr = _sample_corr()
        evidence = _sample_evidence()

        # Worker reported alone cannot complete without verifying.
        with self.assertRaises(InvalidTransitionError):
            apply_transition(
                LifecycleState.REPORTED,
                LifecycleState.COMPLETED,
                correlation=corr,
                at=10.0,
                active_dispatch_id="disp-01",
                evidence=evidence,
                expected_revision="4a6eec2",
            )

        # Stale dispatch_id cannot complete active dispatch.
        stale_corr = _sample_corr(dispatch_id="disp-old")
        with self.assertRaises(StaleDispatchError):
            apply_transition(
                LifecycleState.VERIFYING,
                LifecycleState.COMPLETED,
                correlation=stale_corr,
                at=11.0,
                active_dispatch_id="disp-new",
                evidence=_sample_evidence(dispatch_id="disp-old"),
                expected_revision="4a6eec2",
            )

        # Revision mismatch cannot complete.
        with self.assertRaises(VerificationGateError):
            apply_transition(
                LifecycleState.VERIFYING,
                LifecycleState.COMPLETED,
                correlation=corr,
                at=12.0,
                active_dispatch_id="disp-01",
                evidence=_sample_evidence(revision="deadbee"),
                expected_revision="4a6eec2",
            )

        # Uncertain send cannot blindly re-dispatch or jump to completed.
        with self.assertRaises(InvalidTransitionError):
            apply_transition(LifecycleState.UNCERTAIN, LifecycleState.DISPATCHED, correlation=corr, at=13.0)
        with self.assertRaises(InvalidTransitionError):
            apply_transition(LifecycleState.UNCERTAIN, LifecycleState.COMPLETED, correlation=corr, at=14.0)

        # Reconciling uncertain -> reported -> verifying -> completed is valid.
        rec = apply_transition(LifecycleState.UNCERTAIN, LifecycleState.REPORTED, correlation=corr, at=15.0)
        self.assertEqual(rec.to_state, LifecycleState.REPORTED)

        # Terminal states cannot transition further.
        for terminal in (LifecycleState.COMPLETED, LifecycleState.FAILED, LifecycleState.CANCELLED):
            with self.assertRaises(InvalidTransitionError):
                apply_transition(terminal, LifecycleState.READY, correlation=corr, at=16.0)

    def test_gate_first_resolution_wins_and_conflict(self) -> None:
        gate = Gate(
            gate_id="gate-01",
            correlation=_sample_corr(),
            question="Approve fan-out?",
            options=("approve", "reject"),
            created_at=1.0,
        )
        resolved = resolve_gate(gate, answer="approve", actor="user-samuel", resolved_at=2.0)
        self.assertEqual(resolved.status, GateStatus.RESOLVED)
        self.assertEqual(resolved.resolved_answer, "approve")

        # Same answer is idempotent.
        self.assertEqual(
            resolve_gate(resolved, answer="approve", actor="user-samuel", resolved_at=3.0),
            resolved,
        )
        # Different answer raises AnswerConflictError.
        with self.assertRaises(AnswerConflictError):
            resolve_gate(resolved, answer="reject", actor="user-samuel", resolved_at=4.0)

    def test_fanout_budget_policy_guard(self) -> None:
        # Single path does not require fan-out policy.
        validate_fanout_budget(None, 1)
        # Multiple candidates require explicit policy.
        with self.assertRaises(BudgetPolicyError):
            validate_fanout_budget(None, 2)

        policy = BudgetPolicy(
            policy_id="budget-1",
            max_candidates=2,
            estimated_tokens=5000,
            estimated_credits=0.0,
            cancellation_rule="cancel-losers-after-verify",
            approving_actor="user-samuel",
        )
        validate_fanout_budget(policy, 2)
        with self.assertRaises(BudgetPolicyError):
            validate_fanout_budget(policy, 3)


class Phase0BabelTeleTests(unittest.TestCase):
    def test_canonical_and_babeltele_roundtrip_preserves_protected_literals(self) -> None:
        corr = _sample_corr()
        literals = {
            "task_id": "task-01",
            "dispatch_id": "disp-01",
            "revision": "4a6eec2",
            "command": "python3 -m unittest discover -s tests",
            "path": "plugins/progress-pet/skills/completion-pet/scripts/motchi_orchestration/contracts.py",
            "approval_id": "apr-987654",
            "sha256": "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
            "max_candidates": 2,
            "budget_credits": 0.0,
        }
        semantic = (
            "Goal: Implement Phase 0 contracts and state machine\n"
            "Acceptance criteria: All schemas validate and invalid transitions fail\n"
            "Constraints: Backend only, no UI files, no paid fallback\n"
            "Next action: Run unittest suite and report commit hash"
        )

        # BabelTele encoding
        bt_env = encode_envelope(corr, literals, semantic, prefer_babeltele=True)
        self.assertEqual(bt_env.encoding, "babeltele")
        self.assertTrue(bt_env.semantic_payload.startswith("@["))
        reloaded = BabelTeleEnvelope.from_dict(bt_env.to_dict())
        decoded = decode_envelope(reloaded)
        self.assertFalse(decoded.used_fallback)
        self.assertEqual(decoded.semantic_text, semantic)
        self.assertEqual(decoded.literal_manifest, literals)

        # Canonical encoding
        can_env = encode_envelope(corr, literals, semantic, prefer_babeltele=False)
        self.assertEqual(can_env.encoding, "canonical")
        can_decoded = decode_envelope(can_env)
        self.assertEqual(can_decoded.semantic_text, semantic)
        self.assertEqual(can_decoded.literal_manifest, literals)

    def test_literal_tamper_fails_closed_and_semantic_decode_error_falls_back(self) -> None:
        corr = _sample_corr()
        literals = {"revision": "4a6eec2", "exit_code": 0}
        semantic = "Goal: Check integrity\nConstraints: Keep literals exact"
        env = encode_envelope(corr, literals, semantic, prefer_babeltele=True)

        # Tampering with a protected literal MUST fail closed even when fail_closed=False.
        tampered_lit = replace(env, literal_manifest={"revision": "0000000", "exit_code": 0})
        with self.assertRaises(EnvelopeIntegrityError):
            decode_envelope(tampered_lit, fail_closed=False)

        # Corrupted BabelTele semantic payload falls back to verified canonical_fallback.
        corrupted_sem = replace(env, semantic_payload="@[broken-legend-without-equals\nG=Check")
        fallback_res = decode_envelope(corrupted_sem, fail_closed=False)
        self.assertTrue(fallback_res.used_fallback)
        self.assertEqual(fallback_res.semantic_text, semantic)
        self.assertEqual(fallback_res.literal_manifest, literals)

        # With fail_closed=True, semantic decode error raises EnvelopeDecodeError.
        with self.assertRaises(EnvelopeDecodeError):
            decode_envelope(corrupted_sem, fail_closed=True)

    def test_tokenizer_net_benefit_measurement_never_assumes_savings(self) -> None:
        # Short single-line payload: @[G=Goal]\n adds overhead over "Goal: Hi".
        short_canonical = "Goal: Hi"
        short_env = encode_envelope(_sample_corr(), {"id": "1"}, short_canonical, prefer_babeltele=True)
        short_stats = measure_babeltele_benefit(short_canonical, short_env.semantic_payload)
        self.assertTrue(len(short_stats) >= 2)
        self.assertTrue(any(not item.net_benefit for item in short_stats))

        # When require_net_savings=True, short payload stays canonical!
        guarded = encode_envelope(
            _sample_corr(),
            {"id": "1"},
            short_canonical,
            prefer_babeltele=True,
            require_net_savings=True,
        )
        self.assertEqual(guarded.encoding, "canonical")

        # Repeated labelled fields yield positive net savings.
        repeated = "\n".join(
            [
                "Acceptance criteria: Schemas validate",
                "Acceptance criteria: Invalid transitions rejected",
                "Acceptance criteria: Protected literals unchanged",
                "Acceptance criteria: Benchmarks emit p50 and p95",
            ]
        )
        rep_env = encode_envelope(_sample_corr(), {"id": "2"}, repeated, prefer_babeltele=True)
        rep_stats = measure_babeltele_benefit(repeated, rep_env.semantic_payload)
        self.assertTrue(any(item.net_benefit and item.saved_tokens > 0 for item in rep_stats))


class Phase0BenchmarkTests(unittest.TestCase):
    def test_fixture_emits_all_eight_stages_p50_p95_and_sample_counts(self) -> None:
        warm = run_benchmark_fixture(samples=25, mode="warm", source="fixture")
        cold = run_benchmark_fixture(samples=15, mode="cold", source="fixture")

        self.assertEqual(warm.mode, "warm")
        self.assertEqual(warm.source, "fixture")
        self.assertEqual(warm.trace_count, 25)
        self.assertEqual(warm.event_count, 25 * len(BENCHMARK_STAGES))

        expected_metrics = [
            f"{a.value}_to_{b.value}"
            for a, b in zip(BENCHMARK_STAGES[:-1], BENCHMARK_STAGES[1:])
        ] + ["end_to_end"]
        for metric in expected_metrics:
            self.assertIn(metric, warm.metrics)
            stat = warm.metrics[metric]
            self.assertEqual(stat.sample_count, 25)
            self.assertGreaterEqual(stat.p50_ms, stat.min_ms)
            self.assertGreaterEqual(stat.p95_ms, stat.p50_ms)
            self.assertGreaterEqual(stat.max_ms, stat.p95_ms)

        self.assertGreater(cold.metrics["end_to_end"].p50_ms, warm.metrics["end_to_end"].p50_ms)

    def test_benchmark_validation_rejects_missing_correlation_or_negative_latency(self) -> None:
        with self.assertRaises(ValueError):
            BenchmarkEvent(
                event_id="ev-bad",
                stage=BenchmarkStage.UI_ECHO,
                timestamp_ms=10.0,
                correlation=_sample_corr(task_id=None),
            )

        corr = _sample_corr()
        e1 = BenchmarkEvent("e1", BenchmarkStage.UI_ECHO, 100.0, corr)
        e2 = BenchmarkEvent("e2", BenchmarkStage.DURABLE_ACCEPTANCE, 90.0, corr)
        with self.assertRaises(ValueError):
            compute_benchmark_report([e1, e2])


if __name__ == "__main__":
    unittest.main()
