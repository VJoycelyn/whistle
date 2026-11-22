import math

import pytest

from whistle import stats


def test_chi_square_survival_matches_reference_values():
    # Standard table values.
    assert stats.chi2_sf(3.841, 1) == pytest.approx(0.05, abs=0.001)
    assert stats.chi2_sf(5.991, 2) == pytest.approx(0.05, abs=0.001)
    assert stats.chi2_sf(11.070, 5) == pytest.approx(0.05, abs=0.001)
    assert stats.chi2_sf(0.0, 3) == 1.0
    assert stats.chi2_sf(100.0, 1) < 1e-10


def test_srm_balanced_traffic_is_not_flagged():
    result = stats.srm_check({"control": 5000, "treatment": 5010}, {"control": 50, "treatment": 50})
    assert result.mismatched is False
    assert result.p_value > 0.5


def test_srm_detects_skewed_bucketing():
    result = stats.srm_check({"control": 3800, "treatment": 6200}, {"control": 50, "treatment": 50})
    assert result.mismatched is True
    assert result.p_value < 1e-50
    assert result.expected["control"] == pytest.approx(5000, rel=0.01)


def test_srm_respects_uneven_configured_split():
    observed = {"control": 8000, "treatment": 2000}
    weights = {"control": 80, "treatment": 20}
    assert stats.srm_check(observed, weights).mismatched is False
    assert stats.srm_check(observed, {"control": 50, "treatment": 50}).mismatched is True


def test_srm_handles_empty_traffic():
    result = stats.srm_check({}, {})
    assert result.p_value == 1.0
    assert result.mismatched is False


def test_bayesian_compare_finds_clear_winner():
    result = stats.bayesian_compare({"control": (400, 8000), "treatment": (520, 8000)}, "control")
    assert result.winner == "treatment"
    assert result.chance_to_win["treatment"] > 0.99
    assert result.lift == pytest.approx(0.30, rel=0.05)
    assert result.estimates["treatment"].ci_low < result.estimates["treatment"].rate
    assert result.estimates["treatment"].ci_high > result.estimates["treatment"].rate


def test_bayesian_compare_is_indifferent_with_identical_rates():
    result = stats.bayesian_compare({"control": (100, 4000), "treatment": (100, 4000)}, "control")
    assert 0.4 < result.chance_to_win["control"] < 0.6


def test_required_sample_size_shrinks_as_effect_grows():
    small_effect = stats.required_sample_size(0.05, 0.05)
    large_effect = stats.required_sample_size(0.05, 0.50)
    assert small_effect > large_effect > 0
    # 5% baseline, +10% relative (5% -> 5.5%) needs roughly 30k per arm at 80% power.
    assert 20_000 < stats.required_sample_size(0.05, 0.10) < 45_000


def test_required_sample_size_guards_against_zero_baseline():
    assert stats.required_sample_size(0.0, 0.1) == 0
    assert stats.required_sample_size(1.0, 0.1) == 0


def test_time_to_decision():
    assert stats.time_to_decision(100, 1100, 50) == pytest.approx(20)
    assert stats.time_to_decision(2000, 1100, 50) == 0
    assert stats.time_to_decision(0, 100, 0) is None


def test_inverse_normal_is_accurate():
    assert stats._z(0.975) == pytest.approx(1.959964, abs=1e-4)
    assert stats._z(0.5) == pytest.approx(0.0, abs=1e-6)
    assert stats._z(0.8) == pytest.approx(0.841621, abs=1e-4)
    assert math.isfinite(stats._z(0.9999))
