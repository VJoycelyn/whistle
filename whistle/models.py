"""Normalised domain objects shared by the monitor, API and dashboard."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


def parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        text = str(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


class Verdict(str, enum.Enum):
    """The referee's call on an experiment."""

    COLLECTING = "collecting"          # not enough data to judge
    HEALTHY = "healthy"                # running, balanced, no winner yet
    AT_RISK = "at_risk"                # trending down, or guardrail close to breach
    SRM = "srm"                        # sample ratio mismatch: results invalid
    GUARDRAIL_BREACH = "guardrail_breach"
    READY_TO_SHIP = "ready_to_ship"    # conclusive winner, guardrails clean
    INCONCLUSIVE = "inconclusive"      # enough data, no winner
    PAUSED = "paused"
    SHIPPED = "shipped"
    STOPPED = "stopped"


SEVERITY = {
    Verdict.SRM: 90,
    Verdict.GUARDRAIL_BREACH: 85,
    Verdict.AT_RISK: 60,
    Verdict.READY_TO_SHIP: 50,
    Verdict.INCONCLUSIVE: 40,
    Verdict.PAUSED: 30,
    Verdict.HEALTHY: 20,
    Verdict.COLLECTING: 10,
    Verdict.SHIPPED: 5,
    Verdict.STOPPED: 5,
}


@dataclass
class VariantResult:
    variant: str
    exposures: int
    conversions: int
    rate: float
    ci_low: float | None = None
    ci_high: float | None = None
    chance_to_win: float | None = None
    is_control: bool = False

    def as_dict(self) -> dict:
        return {
            "variant": self.variant,
            "exposures": self.exposures,
            "conversions": self.conversions,
            "rate": self.rate,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
            "chance_to_win": self.chance_to_win,
            "is_control": self.is_control,
        }


@dataclass
class GuardrailStatus:
    metric: str
    direction: str
    control_rate: float | None
    treatment_rate: float | None
    relative_change: float | None
    limit: float
    breached: bool
    reason: str

    def as_dict(self) -> dict:
        return {
            "metric": self.metric,
            "direction": self.direction,
            "control_rate": self.control_rate,
            "treatment_rate": self.treatment_rate,
            "relative_change": self.relative_change,
            "limit": self.limit,
            "breached": self.breached,
            "reason": self.reason,
        }


@dataclass
class ExperimentSnapshot:
    experiment_id: int
    name: str
    hypothesis: str
    status: str
    feature_name: str
    feature_id: int | None
    control: str
    variants: list[VariantResult]
    chance_to_win: dict[str, float] = field(default_factory=dict)
    winner: str | None = None
    lift: float | None = None
    p_value: float | None = None
    significant: bool = False
    recommendation: str = ""
    sample_size_warning: str | None = None
    srm: dict | None = None
    guardrails: list[GuardrailStatus] = field(default_factory=list)
    exposures_per_hour: float | None = None
    required_per_variant: int | None = None
    hours_to_decision: float | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    fetched_at: datetime = field(default_factory=utcnow)
    verdict: Verdict = Verdict.COLLECTING
    reasons: list[str] = field(default_factory=list)
    rollout_percentage: float | None = None

    @property
    def total_exposures(self) -> int:
        return sum(v.exposures for v in self.variants)

    @property
    def min_exposures(self) -> int:
        return min((v.exposures for v in self.variants), default=0)

    @property
    def runtime_hours(self) -> float | None:
        if not self.started_at:
            return None
        end = self.ended_at or utcnow()
        return (end - self.started_at).total_seconds() / 3600

    def variant(self, name: str) -> VariantResult | None:
        return next((v for v in self.variants if v.variant == name), None)

    def as_dict(self) -> dict:
        return {
            "experiment_id": self.experiment_id,
            "name": self.name,
            "hypothesis": self.hypothesis,
            "status": self.status,
            "feature_name": self.feature_name,
            "feature_id": self.feature_id,
            "control": self.control,
            "variants": [v.as_dict() for v in self.variants],
            "chance_to_win": self.chance_to_win,
            "winner": self.winner,
            "lift": self.lift,
            "p_value": self.p_value,
            "significant": self.significant,
            "recommendation": self.recommendation,
            "sample_size_warning": self.sample_size_warning,
            "srm": self.srm,
            "guardrails": [g.as_dict() for g in self.guardrails],
            "exposures_per_hour": self.exposures_per_hour,
            "required_per_variant": self.required_per_variant,
            "hours_to_decision": self.hours_to_decision,
            "started_at": iso(self.started_at),
            "ended_at": iso(self.ended_at),
            "fetched_at": iso(self.fetched_at),
            "verdict": self.verdict.value,
            "reasons": self.reasons,
            "rollout_percentage": self.rollout_percentage,
            "total_exposures": self.total_exposures,
            "runtime_hours": self.runtime_hours,
        }
