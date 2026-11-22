from datetime import datetime, timedelta, timezone

import pytest

from whistle import monitor
from whistle.config import Config, ExperimentPolicy, Guardrail
from whistle.models import ExperimentSnapshot, VariantResult, Verdict


def make_config(**policy) -> Config:
    cfg = Config()
    cfg.min_exposures_per_variant = 200
    cfg.min_conversions_per_variant = 5
    cfg.ship_chance_to_win = 0.95
    cfg.require_manual_approval = True
    cfg.experiments["checkout_button"] = ExperimentPolicy(**policy) if policy else ExperimentPolicy()
    return cfg


def experiment_payload(status="running", weights=(50, 50), started_hours_ago=48):
    started = datetime.now(timezone.utc) - timedelta(hours=started_hours_ago)
    return {
        "id": 7,
        "name": "PayPal button",
        "hypothesis": "PayPal lifts checkout completion",
        "status": status,
        "feature": {"id": 42, "name": "checkout_button"},
        "started_at": started.isoformat(),
        "experiment_rollout": {
            "rollout_percentage": 100,
            "multivariate_feature_state_values": [
                {"multivariate_feature_option": 1, "percentage_allocation": weights[1]}
            ],
        },
    }


def results_payload(control=(400, 8000), treatment=(520, 8000), with_stats=True):
    stats_block = {}
    if with_stats:
        stats_block = {
            "chance_to_win": {"control": 0.01, "show-paypal": 0.99},
            "winner": "show-paypal",
            "lift": "+30.0%",
            "p_value": 0.001,
            "significant": True,
            "recommendation": "Roll out the winner",
            "sample_size_warning": None,
        }
    return {
        "feature": "checkout_button",
        "variants": [
            {"variant": "control", "evaluations": control[1], "conversions": control[0],
             "conversion_rate": control[0] / control[1]},
            {"variant": "show-paypal", "evaluations": treatment[1], "conversions": treatment[0],
             "conversion_rate": treatment[0] / treatment[1]},
        ],
        "statistics": stats_block,
    }


def exposures_payload(control=8000, treatment=8000):
    return {
        "variants": [
            {"variant": "control", "exposures": control,
             "series": [{"timestamp": "2026-01-01T00:00:00Z", "count": control // 2},
                        {"timestamp": "2026-01-02T00:00:00Z", "count": control}]},
            {"variant": "show-paypal", "exposures": treatment,
             "series": [{"timestamp": "2026-01-01T00:00:00Z", "count": treatment // 2},
                        {"timestamp": "2026-01-02T00:00:00Z", "count": treatment}]},
        ],
        "quarantined": 2,
    }


def build(**kwargs):
    cfg = kwargs.pop("cfg", make_config())
    return monitor.build_snapshot(
        kwargs.pop("experiment", experiment_payload()),
        kwargs.pop("results", results_payload()),
        kwargs.pop("exposures", exposures_payload()),
        cfg,
        kwargs.pop("guardrail_samples", None),
    )


def test_parses_variants_and_marks_control():
    variants = monitor.parse_variants(results_payload(), "control")
    assert [v.variant for v in variants] == ["control", "show-paypal"]
    assert variants[0].is_control is True
    assert variants[1].rate == pytest.approx(0.065)


def test_lift_string_is_normalised():
    assert monitor.parse_statistics({"statistics": {"lift": "+12.5%"}})["lift"] == pytest.approx(0.125)
    assert monitor.parse_statistics({"statistics": {"lift": "-3%"}})["lift"] == pytest.approx(-0.03)
    assert monitor.parse_statistics({"statistics": {"lift": 4.2}})["lift"] == pytest.approx(4.2)
    assert monitor.parse_statistics({}) == {}


def test_exposures_parser_handles_timeline_shape():
    counts, timeline, quarantined = monitor.parse_exposures(exposures_payload())
    assert counts == {"control": 8000, "show-paypal": 8000}
    assert len(timeline) == 4
    assert quarantined == 2


def test_exposures_parser_handles_flat_points():
    counts, timeline, _ = monitor.parse_exposures(
        {"exposures": [{"variant": "control", "count": 10}, {"variant": "b", "count": 5}]}
    )
    assert counts == {"control": 10, "b": 5}
    assert timeline == []


def test_weights_come_from_rollout_when_policy_is_silent():
    weights = monitor.expected_weights(experiment_payload(weights=(50, 25)), "control", {})
    assert weights == {"1": 25.0, "control": 75.0}


def test_policy_weights_win():
    weights = monitor.expected_weights(experiment_payload(), "control", {"control": 80, "show-paypal": 20})
    assert weights == {"control": 80, "show-paypal": 20}


def test_ready_to_ship_when_winner_and_enough_data():
    snapshot = build()
    assert snapshot.verdict == Verdict.READY_TO_SHIP
    assert snapshot.winner == "show-paypal"
    assert any("manual approval" in reason for reason in snapshot.reasons)


def test_collecting_when_sample_is_small():
    snapshot = build(results=results_payload(control=(4, 80), treatment=(6, 80)),
                     exposures=exposures_payload(80, 80))
    assert snapshot.verdict == Verdict.COLLECTING


def test_srm_beats_everything_else():
    snapshot = build(
        results=results_payload(control=(200, 4000), treatment=(520, 8000)),
        exposures=exposures_payload(4000, 8000),
    )
    assert snapshot.verdict == Verdict.SRM
    assert snapshot.srm["mismatched"] is True


def test_guardrail_breach_detected():
    cfg = make_config(guardrails=[Guardrail(metric="checkout_error", max_relative_increase=0.10)])
    snapshot = build(cfg=cfg, guardrail_samples={
        "checkout_error": {"control": (300, 10000), "show-paypal": (600, 10000)}
    })
    assert snapshot.verdict == Verdict.GUARDRAIL_BREACH
    assert snapshot.guardrails[0].breached is True
    assert "checkout_error" in snapshot.reasons[0]


def test_guardrail_within_budget_is_clean():
    cfg = make_config(guardrails=[Guardrail(metric="checkout_error", max_relative_increase=0.10)])
    snapshot = build(cfg=cfg, guardrail_samples={
        "checkout_error": {"control": (300, 10000), "show-paypal": (320, 10000)}
    })
    assert snapshot.guardrails[0].breached is False
    assert snapshot.verdict == Verdict.READY_TO_SHIP


def test_missing_guardrail_data_is_not_a_breach():
    cfg = make_config(guardrails=[Guardrail(metric="latency", max_relative_increase=0.10)])
    snapshot = build(cfg=cfg, guardrail_samples={})
    assert snapshot.guardrails[0].breached is False
    assert "no guardrail data" in snapshot.guardrails[0].reason


def test_control_winning_is_at_risk():
    snapshot = build(results=results_payload(control=(520, 8000), treatment=(400, 8000), with_stats=False))
    assert snapshot.verdict == Verdict.AT_RISK


def test_inconclusive_after_max_runtime():
    cfg = make_config()
    cfg.max_runtime_hours = 10
    snapshot = build(
        cfg=cfg,
        experiment=experiment_payload(started_hours_ago=200),
        results=results_payload(control=(400, 8000), treatment=(402, 8000), with_stats=False),
    )
    assert snapshot.verdict == Verdict.INCONCLUSIVE


def test_paused_status():
    snapshot = build(experiment=experiment_payload(status="paused"))
    assert snapshot.verdict == Verdict.PAUSED


def test_completed_status():
    snapshot = build(experiment=experiment_payload(status="completed"))
    assert snapshot.verdict == Verdict.SHIPPED


def test_missing_statistics_fall_back_to_local_bayes():
    snapshot = build(results=results_payload(with_stats=False))
    assert snapshot.winner == "show-paypal"
    assert snapshot.chance_to_win["show-paypal"] > 0.9
    assert snapshot.verdict == Verdict.READY_TO_SHIP


def test_hours_to_decision_is_estimated():
    snapshot = build()
    assert snapshot.hours_to_decision is not None
    assert snapshot.hours_to_decision >= 0


def test_empty_results_do_not_crash():
    snapshot = build(results={"variants": [], "statistics": {}},
                     exposures={"variants": []})
    assert snapshot.verdict == Verdict.COLLECTING
    assert snapshot.variants == []
