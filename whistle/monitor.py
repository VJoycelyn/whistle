"""Turn raw Flagsmith experiment data into a verdict a human can act on."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Iterable, Mapping

from . import stats
from .config import Config, Guardrail
from .flagsmith_api import FlagsmithClient, FlagsmithError
from .models import (
    ExperimentSnapshot,
    GuardrailStatus,
    VariantResult,
    Verdict,
    parse_dt,
    utcnow,
)

log = logging.getLogger("whistle.monitor")

_NUMBER = re.compile(r"[-+]?\d*\.?\d+")


def _to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = _NUMBER.search(str(value))
    if not match:
        return None
    try:
        number = float(match.group(0))
    except ValueError:
        return None
    if "%" in str(value):
        return number / 100.0
    return number


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #


def parse_variants(results: Mapping[str, Any], control: str) -> list[VariantResult]:
    """Extract per-variant numbers from a results payload, defensively."""
    if isinstance(results, Mapping) and isinstance(results.get("payload"), Mapping):
        results = results["payload"]
    rows: list[dict] = []
    # The documented results payload nests per-variant totals under
    # ``metrics[0].variants``: {"control": {"n": 1103, "sum": 96.0}, ...}
    metrics = results.get("metrics") if isinstance(results, Mapping) else None
    if isinstance(metrics, list) and metrics and isinstance(metrics[0], Mapping):
        block = metrics[0].get("variants")
        if isinstance(block, Mapping):
            rows = [
                {
                    "variant": name,
                    "exposures": (values or {}).get("n"),
                    "conversions": (values or {}).get("sum"),
                }
                for name, values in block.items()
                if isinstance(values, Mapping)
            ]
    for key in ("variants", "results", "data"):
        value = results.get(key) if isinstance(results, Mapping) else None
        if isinstance(value, list) and value and isinstance(value[0], dict):
            rows = value
            break
    if not rows and isinstance(results, list):
        rows = [r for r in results if isinstance(r, dict)]

    variants: list[VariantResult] = []
    for row in rows:
        name = row.get("variant") or row.get("name") or row.get("key") or "unknown"
        exposures = int(
            row.get("evaluations")
            or row.get("exposures")
            or row.get("enrollments")
            or row.get("count")
            or 0
        )
        conversions = int(row.get("conversions") or row.get("successes") or 0)
        rate = row.get("conversion_rate")
        rate = float(rate) if rate is not None else (conversions / exposures if exposures else 0.0)
        variants.append(
            VariantResult(
                variant=str(name),
                exposures=exposures,
                conversions=conversions,
                rate=rate,
                is_control=str(name) == control,
            )
        )
    return variants


def parse_statistics(results: Mapping[str, Any]) -> dict:
    if isinstance(results, Mapping) and isinstance(results.get("payload"), Mapping):
        results = results["payload"]
    block = results.get("statistics") if isinstance(results, Mapping) else None
    if not isinstance(block, Mapping):
        # Documented shape: ``metrics[0].inference`` keyed by variant.
        metrics = results.get("metrics") if isinstance(results, Mapping) else None
        if isinstance(metrics, list) and metrics and isinstance(metrics[0], Mapping):
            inference = metrics[0].get("inference")
            if isinstance(inference, Mapping) and inference:
                chance = {
                    str(name): float(values["chance_to_win"])
                    for name, values in inference.items()
                    if isinstance(values, Mapping) and values.get("chance_to_win") is not None
                }
                winner = max(chance, key=chance.get) if chance else None
                lift = None
                if winner:
                    lift = _to_float((inference.get(winner) or {}).get("lift"))
                return {
                    "chance_to_win": chance,
                    "winner": winner,
                    "lift": lift,
                    "p_value": None,
                    "significant": bool(winner and chance.get(winner, 0.0) >= 0.95),
                    "recommendation": "",
                    "sample_size_warning": None,
                }
        return {}
    chance = block.get("chance_to_win") or {}
    return {
        "chance_to_win": {str(k): float(v) for k, v in chance.items() if v is not None},
        "winner": block.get("winner"),
        "lift": _to_float(block.get("lift")),
        "p_value": _to_float(block.get("p_value")),
        "significant": bool(block.get("significant")),
        "recommendation": block.get("recommendation") or "",
        "sample_size_warning": block.get("sample_size_warning"),
    }


def parse_exposures(payload: Any) -> tuple[dict[str, int], list[dict], int]:
    """Return (counts per variant, timeline points, quarantined identities)."""
    counts: dict[str, int] = {}
    timeline: list[dict] = []
    quarantined = 0
    if not isinstance(payload, Mapping):
        return counts, timeline, quarantined

    # The documented endpoint answers {"exposures": {"payload": {...}}}.
    envelope = payload.get("exposures")
    if isinstance(envelope, Mapping):
        payload = envelope.get("payload") if isinstance(envelope.get("payload"), Mapping) else envelope
    elif isinstance(payload.get("payload"), Mapping):
        payload = payload["payload"]

    quarantined = int(
        payload.get("quarantined")
        or payload.get("excluded")
        or payload.get("quarantined_identities")
        or payload.get("excluded_identities")
        or 0
    )

    timeseries = payload.get("timeseries")
    if isinstance(timeseries, Mapping) and isinstance(timeseries.get("points"), list):
        for point in timeseries["points"]:
            if not isinstance(point, Mapping):
                continue
            bucket = point.get("bucket") or point.get("timestamp") or point.get("date")
            for field in ("new_identities", "identities", "counts"):
                block = point.get(field)
                if not isinstance(block, Mapping):
                    continue
                for name, value in block.items():
                    try:
                        number = int(value)
                    except (TypeError, ValueError):
                        continue
                    counts[str(name)] = counts.get(str(name), 0) + number
                    timeline.append({"variant": str(name), "t": bucket, "count": number})

    variants = payload.get("variants")
    if isinstance(variants, list):
        for row in variants:
            if not isinstance(row, Mapping):
                continue
            name = str(row.get("variant") or row.get("name") or "unknown")
            total = row.get("exposures") or row.get("evaluations") or row.get("count") or 0
            counts[name] = int(total)
            points = row.get("series") or row.get("points") or row.get("timeline")
            if isinstance(points, list):
                for point in points:
                    if isinstance(point, Mapping):
                        timeline.append(
                            {
                                "variant": name,
                                "t": point.get("timestamp") or point.get("date") or point.get("t"),
                                "count": int(point.get("count") or point.get("exposures") or 0),
                            }
                        )

    series = payload.get("exposures") or payload.get("series") or payload.get("points")
    if isinstance(series, list) and not counts:
        for point in series:
            if not isinstance(point, Mapping):
                continue
            name = str(point.get("variant") or "unknown")
            value = int(point.get("count") or point.get("exposures") or 0)
            if "timestamp" in point or "date" in point:
                timeline.append(
                    {"variant": name, "t": point.get("timestamp") or point.get("date"), "count": value}
                )
            else:
                counts[name] = counts.get(name, 0) + value

    return counts, timeline, quarantined


def expected_weights(experiment: Mapping[str, Any], control: str,
                     policy_weights: Mapping[str, float]) -> dict[str, float]:
    """Configured split: explicit policy wins, else the experiment rollout."""
    if policy_weights:
        return dict(policy_weights)
    rollout = experiment.get("experiment_rollout") or {}
    if not isinstance(rollout, Mapping):
        rollout = {}
    weights: dict[str, float] = {}
    allocated = 0.0
    for item in rollout.get("multivariate_feature_state_values") or []:
        if not isinstance(item, Mapping):
            continue
        option = item.get("multivariate_feature_option")
        key = None
        if isinstance(option, Mapping):
            key = option.get("key") or option.get("string_value")
        elif isinstance(option, int):
            key = str(option)
        if key is None:
            continue
        allocation = float(item.get("percentage_allocation") or 0)
        weights[str(key)] = allocation
        allocated += allocation
    if weights:
        weights[control] = max(100.0 - allocated, 0.0)
    return weights


def _align_weights(weights: Mapping[str, float], observed: Mapping[str, int]) -> dict[str, float]:
    """Keep the configured split only if it describes the variations we saw.

    Flagsmith sometimes exposes allocations keyed by option id rather than by
    variation key. Comparing those against variation names would report a
    sample ratio mismatch on perfectly healthy traffic, so fall back to an even
    split when the keys do not line up.
    """
    if weights and set(observed).issubset(set(weights)) and sum(weights.values()) > 0:
        return {name: float(weights[name]) for name in observed}
    return {name: 1.0 for name in observed}


# --------------------------------------------------------------------------- #
# Guardrails
# --------------------------------------------------------------------------- #


def evaluate_guardrails(
    snapshot: ExperimentSnapshot,
    guardrails: Iterable[Guardrail],
    samples: Mapping[str, Mapping[str, tuple[int, int]]] | None = None,
) -> list[GuardrailStatus]:
    """Compare treatment rates against control for each guardrail metric.

    ``samples`` maps metric -> variant -> (successes, trials). Values can be
    pushed by ``whistle guardrail report`` or by any CI/APM job.
    """
    """Compare treatment rates against control for each guardrail metric.

    ``samples`` maps metric -> variant -> (successes, trials). Values can be
    pushed by ``whistle guardrail report`` or by any CI/APM job.
    """
    statuses: list[GuardrailStatus] = []
    control = snapshot.variant(snapshot.control)
    for guardrail in guardrails:
        per_variant = (samples or {}).get(guardrail.metric) or {}
        ctrl_counts = per_variant.get(snapshot.control)
        if not ctrl_counts or ctrl_counts[1] == 0:
            statuses.append(
                GuardrailStatus(
                    metric=guardrail.metric,
                    direction="unknown",
                    control_rate=None,
                    treatment_rate=None,
                    relative_change=None,
                    limit=guardrail.max_relative_increase,
                    breached=False,
                    reason="no guardrail data yet",
                )
            )
            continue
        ctrl_rate = ctrl_counts[0] / ctrl_counts[1]
        worst: GuardrailStatus | None = None
        for variant, (successes, trials) in per_variant.items():
            if variant == snapshot.control or trials == 0:
                continue
            rate = successes / trials
            change = stats.relative_lift(rate, ctrl_rate)
            breached = False
            reason = "within limit"
            if guardrail.max_absolute_value is not None and rate > guardrail.max_absolute_value:
                breached, reason = True, f"absolute value {rate:.4f} above {guardrail.max_absolute_value:.4f}"
            elif change is not None and change > guardrail.max_relative_increase:
                breached, reason = True, (
                    f"{change:+.1%} vs control, above the {guardrail.max_relative_increase:.1%} budget"
                )
            elif (
                guardrail.min_relative_decrease is not None
                and change is not None
                and change < -abs(guardrail.min_relative_decrease)
            ):
                breached, reason = True, (
                    f"{change:+.1%} vs control, below the -{abs(guardrail.min_relative_decrease):.1%} floor"
                )
            status = GuardrailStatus(
                metric=guardrail.metric,
                direction="increase_is_bad" if guardrail.max_relative_increase else "decrease_is_bad",
                control_rate=ctrl_rate,
                treatment_rate=rate,
                relative_change=change,
                limit=guardrail.max_relative_increase,
                breached=breached,
                reason=f"{variant}: {reason}",
            )
            if worst is None or (breached and not worst.breached) or (
                breached == worst.breached
                and (change or 0) > (worst.relative_change or -9)
            ):
                worst = status
        if worst:
            statuses.append(worst)
        elif ctrl_counts:
            statuses.append(
                GuardrailStatus(
                    metric=guardrail.metric,
                    direction="unknown",
                    control_rate=ctrl_rate,
                    treatment_rate=None,
                    relative_change=None,
                    limit=guardrail.max_relative_increase,
                    breached=False,
                    reason="only control data so far",
                )
            )
    return statuses


# --------------------------------------------------------------------------- #
# The verdict
# --------------------------------------------------------------------------- #


def decide(snapshot: ExperimentSnapshot, cfg: Config, max_runtime_hours: float,
           ship_threshold: float, min_exposures: int) -> ExperimentSnapshot:
    """Fill in ``verdict`` and ``reasons``. Pure function: easy to test."""
    reasons: list[str] = []
    status = (snapshot.status or "").lower()

    if status in {"completed", "ended", "complete"}:
        snapshot.verdict = Verdict.SHIPPED
        reasons.append("experiment has ended; results are final")
        snapshot.reasons = reasons
        return snapshot

    if snapshot.srm and snapshot.srm.get("mismatched"):
        snapshot.verdict = Verdict.SRM
        p_value = snapshot.srm["p_value"]
        # A chi-square tail can underflow to exactly 0.0; "p < 1e-300" is honest,
        # "p=0.00e+00" looks like a bug.
        p_text = "p < 1e-300" if p_value <= 0 else f"p={p_value:.2e}"
        reasons.append(
            "sample ratio mismatch: observed split differs from the configured split "
            f"({p_text}); do not act on these results"
        )

    breached = [g for g in snapshot.guardrails if g.breached]
    if breached:
        snapshot.verdict = Verdict.GUARDRAIL_BREACH
        for guardrail in breached:
            reasons.append(f"guardrail breached on {guardrail.metric}: {guardrail.reason}")

    if snapshot.verdict in (Verdict.SRM, Verdict.GUARDRAIL_BREACH):
        if status == "paused":
            reasons.append("experiment is paused in Flagsmith")
        snapshot.reasons = reasons
        return snapshot

    if status == "paused":
        snapshot.verdict = Verdict.PAUSED
        reasons.append("experiment is paused in Flagsmith")
        snapshot.reasons = reasons
        return snapshot

    enough_data = snapshot.min_exposures >= min_exposures and all(
        v.conversions >= cfg.min_conversions_per_variant or v.rate == 0
        for v in snapshot.variants
    )
    if not enough_data:
        snapshot.verdict = Verdict.COLLECTING
        reasons.append(
            f"collecting data: {snapshot.min_exposures:,} of {min_exposures:,} exposures "
            "on the smallest variation"
        )
        if snapshot.hours_to_decision is not None:
            reasons.append(f"about {snapshot.hours_to_decision:.1f}h to a decision at the current rate")
        snapshot.reasons = reasons
        return snapshot

    winner = snapshot.winner
    chance = snapshot.chance_to_win.get(winner or "", 0.0)
    control_chance = snapshot.chance_to_win.get(snapshot.control, 0.0)

    if winner and winner != snapshot.control and chance >= ship_threshold:
        snapshot.verdict = Verdict.READY_TO_SHIP
        reasons.append(
            f"{winner} is ahead with a {chance:.1%} chance to be best"
            + (f" ({snapshot.lift:+.1%} vs control)" if snapshot.lift is not None else "")
        )
        reasons.append("guardrails clean and minimum sample reached")
        if cfg.require_manual_approval:
            reasons.append("manual approval required before rollout")
    elif control_chance >= ship_threshold:
        snapshot.verdict = Verdict.AT_RISK
        reasons.append(
            f"control is winning with a {control_chance:.1%} chance to be best; "
            "the treatment is unlikely to pay off"
        )
    elif snapshot.runtime_hours is not None and snapshot.runtime_hours > max_runtime_hours:
        snapshot.verdict = Verdict.INCONCLUSIVE
        reasons.append(
            f"runtime {snapshot.runtime_hours:.0f}h exceeded the {max_runtime_hours:.0f}h limit "
            "without a conclusive winner"
        )
    else:
        snapshot.verdict = Verdict.HEALTHY
        reasons.append("running normally, no winner yet")
        if winner:
            reasons.append(f"current leader: {winner} at {chance:.1%}")

    if snapshot.sample_size_warning:
        reasons.append(str(snapshot.sample_size_warning))
    snapshot.reasons = reasons
    return snapshot


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #


def build_snapshot(
    experiment: Mapping[str, Any],
    results: Mapping[str, Any],
    exposures: Any,
    cfg: Config,
    guardrail_samples: Mapping[str, Mapping[str, tuple[int, int]]] | None = None,
    refresh_results: bool = False,
    client: FlagsmithClient | None = None,
) -> ExperimentSnapshot:
    experiment_id = int(experiment.get("id") or 0)
    feature = experiment.get("feature") or {}
    feature_name = str(feature.get("name") or experiment.get("feature_name") or "unknown")
    feature_id = feature.get("id") if isinstance(feature, Mapping) else None
    policy = cfg.policy_for(feature_name)
    control = policy.control or "control"

    # The documented endpoint wraps its body: {"results": {"payload": {...}}}.
    if isinstance(results, Mapping) and isinstance(results.get("results"), Mapping):
        results = results["results"]

    variants = parse_variants(results, control)
    if not variants:
        # Fall back to whatever the experiment detail already carries.
        variants = parse_variants({"variants": experiment.get("variants") or []}, control)

    statistics = parse_statistics(results)
    counts, timeline, quarantined = parse_exposures(exposures)
    if counts:
        for variant in variants:
            enrolled = counts.get(variant.variant, 0)
            if enrolled > 0:
                # The exposures endpoint is the source of truth for enrolment.
                variant.exposures = enrolled
                variant.conversions = min(variant.conversions, enrolled)
                variant.rate = variant.conversions / enrolled

    snapshot = ExperimentSnapshot(
        experiment_id=experiment_id,
        name=str(experiment.get("name") or f"Experiment {experiment_id}"),
        hypothesis=str(experiment.get("hypothesis") or ""),
        status=str(experiment.get("status") or "unknown"),
        feature_name=feature_name,
        feature_id=feature_id,
        control=control,
        variants=variants,
        chance_to_win=statistics.get("chance_to_win", {}),
        winner=statistics.get("winner"),
        lift=statistics.get("lift"),
        p_value=statistics.get("p_value"),
        significant=bool(statistics.get("significant")),
        recommendation=str(statistics.get("recommendation") or ""),
        sample_size_warning=statistics.get("sample_size_warning"),
        started_at=parse_dt(experiment.get("started_at")),
        ended_at=parse_dt(experiment.get("ended_at")),
        fetched_at=utcnow(),
    )

    rollout = experiment.get("experiment_rollout") or {}
    if isinstance(rollout, Mapping):
        snapshot.rollout_percentage = _to_float(rollout.get("rollout_percentage"))

    # Credible intervals + our own win probability, so the numbers are
    # explainable even if the API omits statistics.
    data = {v.variant: (v.conversions, v.exposures) for v in variants if v.exposures > 0}
    if len(data) >= 2:
        bayes = stats.bayesian_compare(data, control)
        for variant in variants:
            estimate = bayes.estimates.get(variant.variant)
            if estimate:
                variant.ci_low = estimate.ci_low
                variant.ci_high = estimate.ci_high
            if variant.variant in bayes.chance_to_win:
                variant.chance_to_win = bayes.chance_to_win[variant.variant]
        if not snapshot.chance_to_win:
            snapshot.chance_to_win = {k: round(v, 4) for k, v in bayes.chance_to_win.items()}
        if not snapshot.winner:
            snapshot.winner = bayes.winner
        if snapshot.lift is None:
            snapshot.lift = bayes.lift

    # Sample ratio mismatch.
    weights = expected_weights(experiment, control, policy.weights)
    observed = {v.variant: v.exposures for v in variants}
    if len(observed) >= 2 and sum(observed.values()) > 0:
        srm = stats.srm_check(observed, _align_weights(weights, observed),
                              threshold=cfg.srm_p_threshold)
        snapshot.srm = srm.as_dict()
        snapshot.srm["quarantined"] = quarantined

    # Guardrails.
    snapshot.guardrails = evaluate_guardrails(snapshot, policy.guardrails, guardrail_samples)

    # Planning numbers.
    required = stats.required_sample_size(
        cfg.resolved_baseline(feature_name), cfg.resolved_mde(feature_name)
    )
    snapshot.required_per_variant = required or None
    if snapshot.runtime_hours and snapshot.runtime_hours > 0.05:
        per_hour_total = snapshot.total_exposures / snapshot.runtime_hours
        snapshot.exposures_per_hour = per_hour_total
        per_variant_hour = per_hour_total / max(len(variants), 1)
        snapshot.hours_to_decision = stats.time_to_decision(
            snapshot.min_exposures, required, per_variant_hour
        )

    return decide(
        snapshot,
        cfg,
        max_runtime_hours=cfg.resolved_max_runtime(feature_name),
        ship_threshold=cfg.resolved_ship_threshold(feature_name),
        min_exposures=cfg.resolved_min_exposures(feature_name),
    )


def fetch_snapshot(
    client: FlagsmithClient,
    experiment: Mapping[str, Any],
    cfg: Config,
    guardrail_samples: Mapping[str, Mapping[str, tuple[int, int]]] | None = None,
    refresh_results: bool = False,
) -> ExperimentSnapshot:
    experiment_id = int(experiment.get("id") or 0)
    results: Mapping[str, Any] = {}
    exposures: Any = {}
    try:
        results = client.get_results(experiment_id, refresh=refresh_results) or {}
    except FlagsmithError as exc:
        log.warning("results unavailable for experiment %s: %s", experiment_id, exc)
    try:
        exposures = client.get_exposures(experiment_id, refresh=refresh_results)
    except FlagsmithError as exc:
        log.warning("exposures unavailable for experiment %s: %s", experiment_id, exc)
    return build_snapshot(experiment, results, exposures, cfg, guardrail_samples)
