"""Latency benchmark events and deterministic p50/p95 fixture reporting.

Separately timestamps all 8 coordination stages:
1. ui_echo
2. durable_acceptance
3. recipient_pickup
4. first_provider_token
5. saved_reply
6. visible_reply
7. verification
8. completion
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import math
from typing import Any, Sequence

from .contracts import CorrelationIds


class BenchmarkStage(str, Enum):
    UI_ECHO = "ui_echo"
    DURABLE_ACCEPTANCE = "durable_acceptance"
    RECIPIENT_PICKUP = "recipient_pickup"
    FIRST_PROVIDER_TOKEN = "first_provider_token"
    SAVED_REPLY = "saved_reply"
    VISIBLE_REPLY = "visible_reply"
    VERIFICATION = "verification"
    COMPLETION = "completion"


BENCHMARK_STAGES: tuple[BenchmarkStage, ...] = (
    BenchmarkStage.UI_ECHO,
    BenchmarkStage.DURABLE_ACCEPTANCE,
    BenchmarkStage.RECIPIENT_PICKUP,
    BenchmarkStage.FIRST_PROVIDER_TOKEN,
    BenchmarkStage.SAVED_REPLY,
    BenchmarkStage.VISIBLE_REPLY,
    BenchmarkStage.VERIFICATION,
    BenchmarkStage.COMPLETION,
)


@dataclass(frozen=True)
class BenchmarkEvent:
    event_id: str
    stage: BenchmarkStage
    timestamp_ms: float
    correlation: CorrelationIds
    mode: str = "warm"
    source: str = "fixture"
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("Invalid event_id.")
        if not isinstance(self.stage, BenchmarkStage):
            raise ValueError("stage must be a BenchmarkStage.")
        if isinstance(self.timestamp_ms, bool) or not isinstance(self.timestamp_ms, (int, float)) or self.timestamp_ms < 0:
            raise ValueError("timestamp_ms must be >= 0.")
        if not isinstance(self.correlation, CorrelationIds):
            raise ValueError("correlation must be a CorrelationIds instance.")
        if not self.correlation.task_id or not self.correlation.dispatch_id:
            raise ValueError("BenchmarkEvent correlation requires task_id and dispatch_id.")
        if self.mode not in ("warm", "cold"):
            raise ValueError("mode must be 'warm' or 'cold'.")
        if self.source not in ("fixture", "live"):
            raise ValueError("source must be 'fixture' or 'live'.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "stage": self.stage.value,
            "timestamp_ms": self.timestamp_ms,
            "correlation": self.correlation.to_dict(),
            "mode": self.mode,
            "source": self.source,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class StageLatencyStats:
    metric: str
    sample_count: int
    min_ms: float
    p50_ms: float
    p95_ms: float
    max_ms: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BenchmarkReport:
    mode: str
    source: str
    trace_count: int
    event_count: int
    metrics: dict[str, StageLatencyStats]

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "source": self.source,
            "trace_count": self.trace_count,
            "event_count": self.event_count,
            "metrics": {k: v.to_dict() for k, v in self.metrics.items()},
        }


def percentile(values: Sequence[float], pct: float) -> float:
    """Linear-interpolated percentile over a non-empty sequence."""
    if not values:
        raise ValueError("Cannot compute percentile of an empty sequence.")
    if not 0.0 <= pct <= 100.0:
        raise ValueError("pct must be in [0, 100].")
    ordered = sorted(float(v) for v in values)
    if len(ordered) == 1:
        return round(ordered[0], 3)
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return round(ordered[lo], 3)
    frac = rank - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 3)


def _trace_key(event: BenchmarkEvent) -> tuple[str, str, str, str, str, str]:
    c = event.correlation
    assert c.task_id is not None and c.dispatch_id is not None
    return (c.project_id, c.chat_id, c.run_id, c.task_id, c.dispatch_id, c.operation_id)


def compute_benchmark_report(events: Sequence[BenchmarkEvent]) -> BenchmarkReport:
    """Aggregate correlated benchmark events into per-stage p50/p95 stats with sample counts."""
    if not events:
        raise ValueError("At least one BenchmarkEvent is required.")
    modes = {e.mode for e in events}
    sources = {e.source for e in events}
    if len(modes) != 1 or len(sources) != 1:
        raise ValueError("All events in a single report must share one mode and one source.")

    traces: dict[tuple[str, str, str, str, str, str], dict[BenchmarkStage, float]] = {}
    for event in events:
        key = _trace_key(event)
        stage_map = traces.setdefault(key, {})
        if event.stage in stage_map:
            raise ValueError(f"Duplicate stage {event.stage.value!r} for trace {key!r}.")
        stage_map[event.stage] = float(event.timestamp_ms)

    series: dict[str, list[float]] = {}
    pairs = list(zip(BENCHMARK_STAGES[:-1], BENCHMARK_STAGES[1:]))
    for stage_map in traces.values():
        for prev_stage, next_stage in pairs:
            if prev_stage in stage_map and next_stage in stage_map:
                delta = stage_map[next_stage] - stage_map[prev_stage]
                if delta < 0:
                    raise ValueError(f"Negative latency {prev_stage.value} -> {next_stage.value}: {delta}")
                series.setdefault(f"{prev_stage.value}_to_{next_stage.value}", []).append(delta)
        if BenchmarkStage.UI_ECHO in stage_map and BenchmarkStage.COMPLETION in stage_map:
            total = stage_map[BenchmarkStage.COMPLETION] - stage_map[BenchmarkStage.UI_ECHO]
            if total < 0:
                raise ValueError(f"Negative end-to-end latency: {total}")
            series.setdefault("end_to_end", []).append(total)

    metrics = {
        name: StageLatencyStats(
            metric=name,
            sample_count=len(vals),
            min_ms=round(min(vals), 3),
            p50_ms=percentile(vals, 50.0),
            p95_ms=percentile(vals, 95.0),
            max_ms=round(max(vals), 3),
        )
        for name, vals in series.items()
    }
    return BenchmarkReport(
        mode=next(iter(modes)),
        source=next(iter(sources)),
        trace_count=len(traces),
        event_count=len(events),
        metrics=metrics,
    )


def run_benchmark_fixture(
    *,
    samples: int = 25,
    mode: str = "warm",
    source: str = "fixture",
) -> BenchmarkReport:
    """Generate deterministic test-data traces across all 8 stages and emit p50/p95 stats."""
    if samples < 1:
        raise ValueError("samples must be >= 1.")
    # Deterministic step latencies (ms) for test fixtures; cold mode adds startup overhead.
    cold_mult = 2.5 if mode == "cold" else 1.0
    base_deltas = (
        (BenchmarkStage.DURABLE_ACCEPTANCE, 12.0),
        (BenchmarkStage.RECIPIENT_PICKUP, 35.0),
        (BenchmarkStage.FIRST_PROVIDER_TOKEN, 180.0),
        (BenchmarkStage.SAVED_REPLY, 420.0),
        (BenchmarkStage.VISIBLE_REPLY, 18.0),
        (BenchmarkStage.VERIFICATION, 260.0),
        (BenchmarkStage.COMPLETION, 15.0),
    )

    events: list[BenchmarkEvent] = []
    for idx in range(samples):
        corr = CorrelationIds(
            project_id="proj-fixture-01",
            chat_id="chat-fixture-01",
            run_id="run-fixture-01",
            task_id=f"task-{idx:03d}",
            dispatch_id=f"disp-{idx:03d}",
            operation_id=f"op-{idx:03d}",
            agent_id="codex",
        )
        t_ms = 1_700_000_000_000.0 + idx * 10_000.0
        events.append(
            BenchmarkEvent(
                event_id=f"ev-{idx:03d}-0",
                stage=BenchmarkStage.UI_ECHO,
                timestamp_ms=t_ms,
                correlation=corr,
                mode=mode,
                source=source,
            )
        )
        # Deterministic tail spike on every 10th sample to exercise p95 > p50.
        jitter = 1.0 + ((idx % 5) * 0.08) + (0.65 if idx % 10 == 9 else 0.0)
        for step_idx, (stage, base_ms) in enumerate(base_deltas, start=1):
            t_ms += round(base_ms * cold_mult * jitter, 3)
            events.append(
                BenchmarkEvent(
                    event_id=f"ev-{idx:03d}-{step_idx}",
                    stage=stage,
                    timestamp_ms=t_ms,
                    correlation=corr,
                    mode=mode,
                    source=source,
                )
            )
    return compute_benchmark_report(events)
