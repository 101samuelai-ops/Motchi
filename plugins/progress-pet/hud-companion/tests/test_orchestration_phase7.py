"""Phase 7 tests: bot backend (SOUL/MEMORY, signed triggers, replay/cooldown/budget, escalations)."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration import (  # noqa: E402
    BudgetPolicy,
    BudgetPolicyError,
    OrchestrationStore,
    Trigger,
)
from motchi_orchestration.bots import (  # noqa: E402
    BotBackendService,
    BotTriggerError,
    sign_webhook_payload,
)


class Phase7BotBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.store = OrchestrationStore(self.root / "state")
        self.bots = BotBackendService(self.store, self.root / "bots")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_bot_trigger_routes_to_normal_run_escalates_gate_and_enforces_guards(self) -> None:
        budget = BudgetPolicy("bud-bot", 1, 500, 0.0, "stop", "user-samuel")
        bot = self.bots.register_bot(
            bot_id="bot-ci",
            project_id="proj-1",
            name="CI Watcher",
            provider_agent_id="codex",
            soul_text="# SOUL\nStay concise and evidence-driven.\n",
            memory_text="# MEMORY\nInitial state.\n",
            budget=budget,
            now=100.0,
        )
        self.assertTrue(Path(bot.soul_path).exists())
        rev2 = self.bots.update_memory("bot-ci", "# MEMORY\nLearned check.\n", "added check", now=101.0)
        self.assertEqual(rev2, 2)

        self.bots.register_trigger(
            Trigger(
                trigger_id="trig-wh",
                bot_id="bot-ci",
                project_id="proj-1",
                kind="webhook",
                dedupe_key="gh-push",
                cooldown_seconds=60,
                signature_header="X-Hub-Signature-256",
            )
        )

        payload = b'{"event":"push","sha":"18f538d"}'
        secret = "test-webhook-secret"
        good_sig = sign_webhook_payload(secret, payload)

        # Invalid signature fails closed.
        with self.assertRaises(BotTriggerError):
            self.bots.fire_trigger(
                trigger_id="trig-wh",
                delivery_id="deliv-1",
                chat_id="chat-1",
                objective="Check push",
                task_title="Verify build",
                task_spec="Run tests",
                payload_bytes=payload,
                webhook_secret=secret,
                provided_signature="sha256=deadbeef",
                estimated_cost_tokens=300,
                now=200.0,
            )

        # Valid trigger creates a normal Run/Task/Dispatch.
        fired = self.bots.fire_trigger(
            trigger_id="trig-wh",
            delivery_id="deliv-1",
            chat_id="chat-1",
            objective="Check push",
            task_title="Verify build",
            task_spec="Run tests",
            payload_bytes=payload,
            webhook_secret=secret,
            provided_signature=good_sig,
            estimated_cost_tokens=300,
            now=200.0,
        )
        self.assertFalse(fired["duplicate"])
        self.assertIsNotNone(self.store.get_task(fired["task_id"]))

        # Replaying the exact same delivery_id is idempotent (no second run).
        replay = self.bots.fire_trigger(
            trigger_id="trig-wh",
            delivery_id="deliv-1",
            chat_id="chat-1",
            objective="Check push",
            task_title="Verify build",
            task_spec="Run tests",
            payload_bytes=payload,
            webhook_secret=secret,
            provided_signature=good_sig,
            estimated_cost_tokens=300,
            now=205.0,
        )
        self.assertTrue(replay["duplicate"])
        self.assertEqual(replay["run_id"], fired["run_id"])

        # New delivery inside cooldown window is rejected.
        with self.assertRaises(BotTriggerError):
            self.bots.fire_trigger(
                trigger_id="trig-wh",
                delivery_id="deliv-2",
                chat_id="chat-1",
                objective="Second push",
                task_title="Verify",
                task_spec="Run",
                payload_bytes=payload,
                webhook_secret=secret,
                provided_signature=good_sig,
                estimated_cost_tokens=100,
                now=220.0,
            )

        # After cooldown, exceeding budget cap (300 + 300 > 500) is rejected.
        with self.assertRaises(BudgetPolicyError):
            self.bots.fire_trigger(
                trigger_id="trig-wh",
                delivery_id="deliv-3",
                chat_id="chat-1",
                objective="Over budget push",
                task_title="Verify",
                task_spec="Run",
                payload_bytes=payload,
                webhook_secret=secret,
                provided_signature=good_sig,
                estimated_cost_tokens=300,
                now=300.0,
            )

        # Escalate a blocked gate and confirm durability across store reopen.
        esc = self.bots.escalate_blocked_gate(
            escalation_id="esc-1",
            bot_id="bot-ci",
            project_id="proj-1",
            chat_id="chat-1",
            run_id=fired["run_id"],
            task_id=fired["task_id"],
            dispatch_id=fired["dispatch_id"],
            gate_id="gate-ci-1",
            question="Approve hotfix?",
            options=("approve", "reject"),
            reason="CI found flaky check needing user choice",
            operation_id="op-esc-1",
            reply_to="plane-001",
            now=210.0,
        )
        self.assertEqual(esc.gate_id, "gate-ci-1")

        reopened_bots = BotBackendService(OrchestrationStore(self.root / "state"), self.root / "bots")
        pending = reopened_bots.list_escalations(project_id="proj-1")
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["reply_to"], "plane-001")

        # Revoking bot blocks future triggers.
        reopened_bots.revoke_bot("bot-ci")
        with self.assertRaises(BotTriggerError):
            reopened_bots.fire_trigger(
                trigger_id="trig-wh",
                delivery_id="deliv-4",
                chat_id="chat-1",
                objective="After revoke",
                task_title="Verify",
                task_spec="Run",
                payload_bytes=payload,
                webhook_secret=secret,
                provided_signature=good_sig,
                estimated_cost_tokens=50,
                now=500.0,
            )


if __name__ == "__main__":
    unittest.main()
