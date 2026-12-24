"""Phase 7 bot backend: SOUL.md, versioned MEMORY.md, verified triggers, budgets, escalations.

Backend only (no UI):
- Bot identity, provider binding, SOUL.md & versioned MEMORY.md persistence
- Scheduled and webhook triggers with HMAC-SHA256 signature validation,
  deduplication, cooldowns, and replay protection
- Every trigger routes into a normal Run/Task/Dispatch (no special execution path)
- Durable "Needs you" escalation queue with exact return routing and linked receipts
- Bot pause/resume, revoke, and budget exhaustion enforcement
"""
from __future__ import annotations

import hashlib
import hmac
from pathlib import Path
import time
from typing import Any

from .contracts import (
    Bot,
    BudgetPolicy,
    CorrelationIds,
    Escalation,
    GateStatus,
    LifecycleState,
    Receipt,
    Trigger,
    canonical_digest,
)
from .mcp_tools import OrchestrationMCPTools
from .state_machine import BudgetPolicyError
from .store import OrchestrationStore


class BotTriggerError(ValueError):
    """Raised when a bot trigger is unauthorized, replayed, in cooldown, paused, or over budget."""


def sign_webhook_payload(secret: str, payload: bytes) -> str:
    """Compute hex HMAC-SHA256 signature for webhook trigger verification."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


class BotBackendService:
    """Backend-only bot registry, trigger router, memory store, and escalation queue."""

    def __init__(self, store: OrchestrationStore, bots_root: Path | str) -> None:
        self.store = store
        self.mcp = OrchestrationMCPTools(store)
        self.bots_root = Path(bots_root).resolve()
        self.bots_root.mkdir(parents=True, exist_ok=True)
        with self.store.connect(write=True) as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS orch_bot_trigger_runs(
                    trigger_id TEXT NOT NULL,
                    delivery_id TEXT NOT NULL,
                    bot_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    fired_at REAL NOT NULL,
                    PRIMARY KEY(trigger_id, delivery_id)
                );
                CREATE INDEX IF NOT EXISTS idx_bot_trigger_fired ON orch_bot_trigger_runs(trigger_id, fired_at DESC);
                """
            )

    def register_bot(
        self,
        *,
        bot_id: str,
        project_id: str,
        name: str,
        provider_agent_id: str,
        soul_text: str,
        memory_text: str,
        budget: BudgetPolicy,
        now: float | None = None,
    ) -> Bot:
        ts = time.time() if now is None else float(now)
        self.store.save_budget_policy(budget)
        bot_dir = self.bots_root / bot_id
        bot_dir.mkdir(parents=True, exist_ok=True)
        soul_path = bot_dir / "SOUL.md"
        memory_path = bot_dir / "MEMORY.md"
        soul_path.write_text(soul_text, encoding="utf-8")
        memory_path.write_text(memory_text, encoding="utf-8")

        bot = Bot(
            bot_id=bot_id,
            project_id=project_id,
            name=name,
            provider_agent_id=provider_agent_id,
            soul_path=str(soul_path),
            memory_path=str(memory_path),
            budget_policy_id=budget.policy_id,
            enabled=True,
            memory_revision=1,
        )
        with self.store.connect(write=True) as c:
            c.execute(
                """INSERT INTO orch_bots(
                    bot_id, project_id, name, provider_agent_id, soul_path,
                    memory_path, budget_policy_id, enabled, memory_revision
                ) VALUES(?,?,?,?,?,?,?,?,?)
                ON CONFLICT(bot_id) DO UPDATE SET
                    name=excluded.name,
                    provider_agent_id=excluded.provider_agent_id,
                    enabled=excluded.enabled""",
                (
                    bot.bot_id, bot.project_id, bot.name, bot.provider_agent_id,
                    bot.soul_path, bot.memory_path, bot.budget_policy_id, 1, 1,
                ),
            )
            c.execute(
                """INSERT OR IGNORE INTO orch_bot_memory_revisions(
                    bot_id, revision, content_digest, summary, created_at
                ) VALUES(?,?,?,?,?)""",
                (bot.bot_id, 1, canonical_digest(memory_text), "initial memory", ts),
            )
        return bot

    def update_memory(self, bot_id: str, new_memory: str, summary: str, *, now: float | None = None) -> int:
        ts = time.time() if now is None else float(now)
        with self.store.connect(write=True) as c:
            row = c.execute("SELECT memory_path, memory_revision FROM orch_bots WHERE bot_id=?", (bot_id,)).fetchone()
            if not row:
                raise KeyError(f"Unknown bot_id: {bot_id!r}")
            next_rev = int(row["memory_revision"]) + 1
            Path(row["memory_path"]).write_text(new_memory, encoding="utf-8")
            c.execute("UPDATE orch_bots SET memory_revision=? WHERE bot_id=?", (next_rev, bot_id))
            c.execute(
                """INSERT INTO orch_bot_memory_revisions(
                    bot_id, revision, content_digest, summary, created_at
                ) VALUES(?,?,?,?,?)""",
                (bot_id, next_rev, canonical_digest(new_memory), summary, ts),
            )
            return next_rev

    def set_bot_enabled(self, bot_id: str, enabled: bool) -> None:
        with self.store.connect(write=True) as c:
            c.execute("UPDATE orch_bots SET enabled=? WHERE bot_id=?", (int(enabled), bot_id))

    def revoke_bot(self, bot_id: str) -> None:
        """Disable a bot and all of its triggers."""
        with self.store.connect(write=True) as c:
            c.execute("UPDATE orch_bots SET enabled=0 WHERE bot_id=?", (bot_id,))
            c.execute("UPDATE orch_triggers SET enabled=0 WHERE bot_id=?", (bot_id,))

    def register_trigger(self, trigger: Trigger) -> Trigger:
        with self.store.connect(write=True) as c:
            c.execute(
                """INSERT OR IGNORE INTO orch_triggers(
                    trigger_id, bot_id, project_id, kind, dedupe_key,
                    cooldown_seconds, enabled, schedule_expr, signature_header
                ) VALUES(?,?,?,?,?,?,?,?,?)""",
                (
                    trigger.trigger_id, trigger.bot_id, trigger.project_id, trigger.kind,
                    trigger.dedupe_key, trigger.cooldown_seconds, int(trigger.enabled),
                    trigger.schedule_expr, trigger.signature_header,
                ),
            )
        return trigger

    def fire_trigger(
        self,
        *,
        trigger_id: str,
        delivery_id: str,
        chat_id: str,
        objective: str,
        task_title: str,
        task_spec: str,
        payload_bytes: bytes = b"",
        webhook_secret: str | None = None,
        provided_signature: str | None = None,
        estimated_cost_tokens: int = 200,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Validate signature/cooldown/budget/replay and route into a normal Run/Task/Dispatch."""
        ts = time.time() if now is None else float(now)
        with self.store.connect(write=False) as c:
            trig = c.execute("SELECT * FROM orch_triggers WHERE trigger_id=?", (trigger_id,)).fetchone()
            if not trig:
                raise KeyError(f"Unknown trigger_id: {trigger_id!r}")
            bot = c.execute("SELECT * FROM orch_bots WHERE bot_id=?", (trig["bot_id"],)).fetchone()
            if not bot or not bot["enabled"] or not trig["enabled"]:
                raise BotTriggerError(f"Bot {trig['bot_id']!r} or trigger {trigger_id!r} is paused/revoked.")

            # Webhook signature verification.
            if trig["kind"] == "webhook":
                if not webhook_secret or not provided_signature:
                    raise BotTriggerError("Webhook trigger requires secret and signature.")
                expected = sign_webhook_payload(webhook_secret, payload_bytes)
                if not hmac.compare_digest(expected, provided_signature):
                    raise BotTriggerError("Invalid webhook signature.")

            # Replay / duplicate delivery protection (idempotent return of original run).
            existing = c.execute(
                "SELECT run_id FROM orch_bot_trigger_runs WHERE trigger_id=? AND delivery_id=?",
                (trigger_id, delivery_id),
            ).fetchone()
            if existing:
                return {"run_id": existing["run_id"], "duplicate": True, "bot_id": bot["bot_id"]}

            # Cooldown enforcement.
            last_fire = c.execute(
                "SELECT fired_at FROM orch_bot_trigger_runs WHERE trigger_id=? ORDER BY fired_at DESC LIMIT 1",
                (trigger_id,),
            ).fetchone()
            if last_fire and (ts - float(last_fire["fired_at"])) < int(trig["cooldown_seconds"]):
                raise BotTriggerError(f"Trigger {trigger_id!r} is in cooldown.")

            # Per-bot budget enforcement.
            bud = c.execute(
                "SELECT * FROM orch_budget_policies WHERE policy_id=?",
                (bot["budget_policy_id"],),
            ).fetchone()
            if int(bud["actual_tokens"]) + estimated_cost_tokens > int(bud["estimated_tokens"]):
                raise BudgetPolicyError(f"Bot {bot['bot_id']!r} budget exhausted.")

        run_id = f"run:bot:{bot['bot_id']}:{delivery_id}"
        task_id = f"task:bot:{bot['bot_id']}:{delivery_id}"
        disp_id = f"disp:bot:{bot['bot_id']}:{delivery_id}"

        # Route into normal Run -> Task -> Dispatch via MCP tools (no special execution path).
        self.mcp.call(
            "run_create",
            {
                "project_id": bot["project_id"],
                "chat_id": chat_id,
                "run_id": run_id,
                "objective": objective,
                "operation_id": f"op:run:{delivery_id}",
                "created_at": ts,
            },
            role="bot",
            actor_id=bot["bot_id"],
        )
        self.mcp.call(
            "task_create",
            {
                "project_id": bot["project_id"],
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "title": task_title,
                "spec": task_spec,
                "operation_id": f"op:task:{delivery_id}",
                "created_at": ts,
            },
            role="bot",
            actor_id=bot["bot_id"],
        )
        disp = self.mcp.call(
            "dispatch_create",
            {
                "project_id": bot["project_id"],
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": disp_id,
                "agent_id": bot["provider_agent_id"],
                "operation_id": f"op:disp:{delivery_id}",
                "created_at": ts,
            },
            role="bot",
            actor_id=bot["bot_id"],
        )

        with self.store.connect(write=True) as c:
            c.execute(
                "INSERT INTO orch_bot_trigger_runs VALUES(?,?,?,?,?)",
                (trigger_id, delivery_id, bot["bot_id"], run_id, ts),
            )
            c.execute(
                "UPDATE orch_budget_policies SET actual_tokens = actual_tokens + ? WHERE policy_id=?",
                (estimated_cost_tokens, bot["budget_policy_id"]),
            )
        return {
            "bot_id": bot["bot_id"],
            "run_id": run_id,
            "task_id": task_id,
            "dispatch_id": disp_id,
            "receipt_id": disp["receipt_id"],
            "duplicate": False,
        }

    def escalate_blocked_gate(
        self,
        *,
        escalation_id: str,
        bot_id: str,
        project_id: str,
        chat_id: str,
        run_id: str,
        task_id: str,
        dispatch_id: str,
        gate_id: str,
        question: str,
        options: tuple[str, ...],
        reason: str,
        operation_id: str,
        reply_to: str | None = None,
        now: float | None = None,
    ) -> Escalation:
        """Create a blocked gate and enqueue a durable 'Needs you' escalation with linked receipt."""
        ts = time.time() if now is None else float(now)
        gate_res = self.mcp.call(
            "gate_create",
            {
                "project_id": project_id,
                "chat_id": chat_id,
                "run_id": run_id,
                "task_id": task_id,
                "dispatch_id": dispatch_id,
                "gate_id": gate_id,
                "question": question,
                "options": list(options),
                "operation_id": f"op:gate:{operation_id}",
                "reply_to": reply_to,
                "created_at": ts,
            },
            role="bot",
            actor_id=bot_id,
        )
        corr = CorrelationIds(
            project_id=project_id,
            chat_id=chat_id,
            run_id=run_id,
            operation_id=operation_id,
            task_id=task_id,
            dispatch_id=dispatch_id,
            agent_id=bot_id,
            reply_to=reply_to,
        )
        esc = Escalation(
            escalation_id=escalation_id,
            bot_id=bot_id,
            correlation=corr,
            reason=reason,
            created_at=ts,
            status=GateStatus.PENDING,
            gate_id=gate_id,
            receipt_id=gate_res["receipt_id"],
        )
        with self.store.connect(write=True) as c:
            c.execute(
                """INSERT OR IGNORE INTO orch_escalations(
                    escalation_id, bot_id, project_id, chat_id, run_id, task_id,
                    dispatch_id, agent_id, operation_id, reply_to, reason,
                    created_at, status, gate_id, receipt_id
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    esc.escalation_id, esc.bot_id, corr.project_id, corr.chat_id, corr.run_id,
                    corr.task_id, corr.dispatch_id, corr.agent_id, corr.operation_id, corr.reply_to,
                    esc.reason, esc.created_at, esc.status.value, esc.gate_id, esc.receipt_id,
                ),
            )
        return esc

    def list_escalations(self, *, project_id: str, pending_only: bool = True) -> list[dict[str, Any]]:
        clause = "project_id = ? AND status = 'pending'" if pending_only else "project_id = ?"
        with self.store.connect(write=False) as c:
            return [
                dict(r)
                for r in c.execute(f"SELECT * FROM orch_escalations WHERE {clause} ORDER BY created_at ASC LIMIT 50", (project_id,))
            ]
