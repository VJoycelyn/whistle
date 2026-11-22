"""Statistics used to referee an experiment.

Deliberately dependency free (standard library only) so the whole tool can be
dropped into a container with nothing but Python. The maths mirrors what
Flagsmith's Bayesian engine reports, plus the frequentist checks Flagsmith does
not surface (sample ratio mismatch, required sample size, time to decision).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Mapping, Sequence

# --------------------------------------------------------------------------- #
# Incomplete gamma (needed for the chi-square survival function)
# --------------------------------------------------------------------------- #


def _gammainc_q(a: float, x: float) -> float:
    """Regularised upper incomplete gamma Q(a, x) via series + continued fraction."""
    if x < 0 or a <= 0:
        raise ValueError("invalid arguments for incomplete gamma")
    if x == 0:
        return 1.0
    if x < a + 1.0:
        # Series representation of P(a, x), then Q = 1 - P.
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(1000):
            ap += 1.0
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-15:
                break
        return max(0.0, 1.0 - total * math.exp(-x + a * math.log(x) - math.lgamma(a)))
    # Lentz's continued fraction for Q(a, x).
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return h * math.exp(-x + a * math.log(x) - math.lgamma(a))


def chi2_sf(statistic: float, df: int) -> float:
    """Survival function of the chi-square distribution."""
    if df <= 0:
        raise ValueError("df must be positive")
    if statistic <= 0:
        return 1.0
    return _gammainc_q(df / 2.0, statistic / 2.0)


# --------------------------------------------------------------------------- #
# Sample ratio mismatch
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class SrmResult:
    chi_square: float
    p_value: float
    df: int
    observed: dict[str, int]
    expected: dict[str, float]
    mismatched: bool

    def as_dict(self) -> dict:
        return {
            "chi_square": round(self.chi_square, 4),
            "p_value": self.p_value,
            "df": self.df,
            "observed": self.observed,
            "expected": {k: round(v, 2) for k, v in self.expected.items()},
            "mismatched": self.mismatched,
        }


def srm_check(
    observed: Mapping[str, int],
    weights: Mapping[str, float],
    threshold: float = 0.001,
) -> SrmResult:
    """Chi-square goodness of fit against the configured variation split.

    ``weights`` are the allocation percentages (they do not need to sum to 100).
    A p-value below ``threshold`` means the traffic did not split as configured
    and the results must not be trusted.
    """
    keys = [k for k in observed if observed[k] >= 0]
    total = sum(observed[k] for k in keys)
    total_weight = sum(weights.get(k, 0.0) for k in keys)
    if total == 0 or total_weight <= 0:
        empty = {k: 0.0 for k in keys}
        return SrmResult(0.0, 1.0, max(len(keys) - 1, 1), dict(observed), empty, False)

    expected = {k: total * weights.get(k, 0.0) / total_weight for k in keys}
    stat = 0.0
    for k in keys:
        e = expected[k]
        if e <= 0:
            continue
        stat += (observed[k] - e) ** 2 / e
    df = max(len(keys) - 1, 1)
    p = chi2_sf(stat, df)
    return SrmResult(stat, p, df, dict(observed), expected, p < threshold)


# --------------------------------------------------------------------------- #
# Bayesian comparison (beta-binomial, Jeffreys prior)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class VariantEstimate:
    variant: str
    successes: int
    trials: int
    rate: float
    ci_low: float
    ci_high: float

    def as_dict(self) -> dict:
        return {
            "variant": self.variant,
            "successes": self.successes,
            "trials": self.trials,
            "rate": self.rate,
            "ci_low": self.ci_low,
            "ci_high": self.ci_high,
        }


def _posterior_draws(successes: int, trials: int, draws: int, rng: random.Random) -> list[float]:
    a = successes + 0.5  # Jeffreys prior
    b = max(trials - successes, 0) + 0.5
    return [rng.betavariate(a, b) for _ in range(draws)]


def _quantile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(max(int(round(q * (len(sorted_values) - 1))), 0), len(sorted_values) - 1)
    return sorted_values[idx]


@dataclass(frozen=True)
class BayesianResult:
    estimates: dict[str, VariantEstimate]
    chance_to_win: dict[str, float]
    winner: str | None
    control: str
    lift: float | None

    def as_dict(self) -> dict:
        return {
            "estimates": {k: v.as_dict() for k, v in self.estimates.items()},
            "chance_to_win": {k: round(v, 4) for k, v in self.chance_to_win.items()},
            "winner": self.winner,
            "control": self.control,
            "lift": self.lift,
        }


def bayesian_compare(
    data: Mapping[str, tuple[int, int]],
    control: str,
    draws: int = 20000,
    seed: int = 7,
) -> BayesianResult:
    """Beta-binomial comparison of every variant against the control.

    ``data`` maps variant -> (successes, trials). Returns win probability per
    variant, a credible interval per rate, and the relative lift of the leading
    variant over control.
    """
    if not data:
        raise ValueError("no variants to compare")
    rng = random.Random(seed)
    samples = {v: _posterior_draws(s, t, draws, rng) for v, (s, t) in data.items()}

    variants = list(data)
    wins = {v: 0 for v in variants}
    for i in range(draws):
        best_v, best_x = variants[0], samples[variants[0]][i]
        for v in variants[1:]:
            x = samples[v][i]
            if x > best_x:
                best_v, best_x = v, x
        wins[best_v] += 1

    estimates: dict[str, VariantEstimate] = {}
    for v, (s, t) in data.items():
        ordered = sorted(samples[v])
        estimates[v] = VariantEstimate(
            variant=v,
            successes=s,
            trials=t,
            rate=(s / t) if t else 0.0,
            ci_low=_quantile(ordered, 0.025),
            ci_high=_quantile(ordered, 0.975),
        )

    chance = {v: wins[v] / draws for v in variants}
    winner = max(chance, key=chance.get) if chance else None
    lift = None
    ctrl = estimates.get(control)
    if winner and ctrl and ctrl.rate > 0:
        lift = (estimates[winner].rate - ctrl.rate) / ctrl.rate
    return BayesianResult(estimates, chance, winner, control, lift)


# --------------------------------------------------------------------------- #
# Planning: sample size and time to decision
# --------------------------------------------------------------------------- #


def _z(p: float) -> float:
    """Inverse standard normal CDF (Acklam's approximation)."""
    if not 0 < p < 1:
        raise ValueError("p must be in (0, 1)")
    a = [-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00]
    b = [-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00]
    plow, phigh = 0.02425, 1 - 0.02425
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1
        )
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1
        )
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (
        ((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1
    )


def required_sample_size(
    baseline_rate: float,
    relative_mde: float,
    alpha: float = 0.05,
    power: float = 0.8,
) -> int:
    """Per-variant exposures needed to detect ``relative_mde`` with the given power."""
    if not 0 < baseline_rate < 1:
        return 0
    p1 = baseline_rate
    p2 = min(max(baseline_rate * (1 + relative_mde), 1e-6), 1 - 1e-6)
    p_bar = (p1 + p2) / 2
    z_a = _z(1 - alpha / 2)
    z_b = _z(power)
    numerator = (z_a * math.sqrt(2 * p_bar * (1 - p_bar)) + z_b * math.sqrt(
        p1 * (1 - p1) + p2 * (1 - p2)
    )) ** 2
    denominator = (p2 - p1) ** 2
    if denominator == 0:
        return 0
    return int(math.ceil(numerator / denominator))


def time_to_decision(
    exposures_per_variant: int,
    required_per_variant: int,
    exposures_per_hour: float,
) -> float | None:
    """Hours until every variant reaches its required sample size."""
    if exposures_per_hour <= 0:
        return None
    remaining = max(required_per_variant - exposures_per_variant, 0)
    return remaining / exposures_per_hour


def relative_lift(treatment: float, control: float) -> float | None:
    if control == 0:
        return None
    return (treatment - control) / control
