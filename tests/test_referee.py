from datetime import datetime, timedelta, timezone

import pytest

from whistle.config import Config, ExperimentPolicy
from whistle.models import Verdict
from whistle.referee import Referee, RefereeError
from whistle.store import Store


class StubClient:
    """In-memory stand-in for FlagsmithClient."""

    def __init__(self, status="running", control=(400, 8000), treatment=(520, 8000)):
        self.status = status
        self.control = control
        self.treatment = treatment
        self.calls = []
        self.promoted = None
        self.completed = False

    def list_experiments(self):
        return [self._experiment()]

    def _experiment(self):
        started = datetime.now(timezone.utc) - timedelta(hours=48)
        return {
            "id": 7,
            "name": "PayPal button",
            "hypothesis": "PayPal lifts checkout",
            "status": self.status,
            "feature": {"id": 42, "name": "checkout_button"},
            "started_at": started.isoformat(),
            "experiment_rollout": {"rollout_percentage": 100,
                                   "multivariate_feature_state_values": [
                                       {"multivariate_feature_option": 1, "percentage_allocation": 50}]},
        }

    def get_experiment(self, experiment_id):
        return self._experiment()

    def get_results(self, experiment_id, refresh=False):
        self.calls.append(("get_results", experiment_id, refresh))
        control_rate = self.control[0] / self.control[1]
        treatment_rate = self.treatment[0] / self.treatment[1]
        leader = "show-paypal" if treatment_rate > control_rate else "control"
        edge = abs(treatment_rate - control_rate) / control_rate
        chance = min(0.5 + edge * 2, 0.999)
        chance_map = {"control": 1 - chance, "show-paypal": chance}
        if leader == "control":
            chance_map = {"control": chance, "show-paypal": 1 - chance}
        return {
            "feature": "checkout_button",
            "variants": [
                {"variant": "control", "evaluations": self.control[1],
                 "conversions": self.control[0], "conversion_rate": self.control[0] / self.control[1]},
                {"variant": "show-paypal", "evaluations": self.treatment[1],
                 "conversions": self.treatment[0], "conversion_rate": self.treatment[0] / self.treatment[1]},
            ],
            "statistics": {
                "chance_to_win": chance_map,
                "winner": leader,
                "lift": f"{edge * 100:+.1f}%",
                "p_value": 0.001 if chance > 0.95 else 0.4,
                "significant": chance > 0.95,
                "recommendation": "ship it" if chance > 0.95 else "keep collecting",
                "sample_size_warning": None,
            },
        }

    def get_exposures(self, experiment_id, refresh=False):
        return {"variants": [
            {"variant": "control", "exposures": self.control[1]},
            {"variant": "show-paypal", "exposures": self.treatment[1]},
        ]}

    def pause_experiment(self, experiment_id):
        self.calls.append(("pause", experiment_id))
        self.status = "paused"
        return {}

    def complete_experiment(self, experiment_id):
        self.calls.append(("complete", experiment_id))
        self.completed = True
        self.status = "completed"
        return {}

    def start_experiment(self, experiment_id):
        self.calls.append(("start", experiment_id))
        return {}

    def get_feature(self, feature_id):
        return {"id": feature_id, "project": 1, "name": "checkout_button"}

    def mv_options(self, project_id, feature_id):
        return [{"id": 7001, "key": "control", "string_value": "control"},
                {"id": 7002, "key": "show-paypal", "string_value": "show-paypal"}]

    def promote_variant(self, feature_id, variant_key, variant_value, option_id):
        self.promoted = (feature_id, variant_key, variant_value, option_id)
        self.calls.append(("promote", feature_id))
        return {"feature_state_id": 900}

    def rollback_variant(self, feature_id, control_value):
        self.calls.append(("rollback", feature_id))
        return {"ok": True}


def make_referee(tmp_path, **cfg_kwargs):
    cfg = Config()
    cfg.database_path = str(tmp_path / "test.sqlite3")
    cfg.min_exposures_per_variant = 200
    cfg.min_conversions_per_variant = 5
    cfg.require_manual_approval = True
    for key, value in cfg_kwargs.items():
        setattr(cfg, key, value)
    cfg.experiments["checkout_button"] = ExperimentPolicy()
    store = Store(cfg.database_path)
    client = StubClient()
    return Referee(cfg, store=store, client=client), client, store


def test_sync_stores_a_snapshot(tmp_path):
    referee, client, store = make_referee(tmp_path)
    rows = referee.sync()
    assert len(rows) == 1
    assert rows[0]["verdict"] == Verdict.READY_TO_SHIP.value
    assert store.latest_snapshot(7) is not None


def test_ship_refuses_when_not_ready(tmp_path):
    referee, client, store = make_referee(tmp_path)
    client.treatment = (410, 8000)  # no real winner
    referee.sync()
    with pytest.raises(RefereeError) as excinfo:
        referee.act(7, "ship", actor="tester")
    assert "refusing to ship" in str(excinfo.value)
    assert client.promoted is None


def test_ship_completes_then_promotes_winner(tmp_path):
    referee, client, store = make_referee(tmp_path)
    referee.sync()
    result = referee.act(7, "ship", actor="tester", reason="looks good")
    assert result["status"] == "done"
    assert client.completed is True
    assert client.promoted == (42, "show-paypal", "show-paypal", 7002)
    # complete must happen before promote so the flag is unlocked
    names = [call[0] for call in client.calls]
    assert names.index("complete") < names.index("promote")
    decisions = store.decisions(7)
    assert decisions[0]["action"] == "ship"
    assert decisions[0]["reason"] == "looks good"


def test_force_bypasses_the_statistical_gate(tmp_path):
    referee, client, store = make_referee(tmp_path)
    client.treatment = (405, 8000)
    referee.sync()
    result = referee.act(7, "ship", actor="tester", force=True)
    assert result["status"] == "done"
    assert client.promoted is not None


def test_auto_ship_requests_approval_instead_of_shipping(tmp_path):
    referee, client, store = make_referee(tmp_path)
    referee.sync()
    result = referee.act(7, "ship", actor="auto")
    assert result["status"] == "pending_approval"
    assert client.promoted is None
    pending = store.pending_approvals()
    assert len(pending) == 1
    assert pending[0]["action"] == "ship"


def test_dry_run_touches_nothing(tmp_path):
    referee, client, store = make_referee(tmp_path)
    referee.sync()
    result = referee.act(7, "ship", actor="tester", dry_run=True)
    assert result["status"] == "dry_run"
    assert client.promoted is None


def test_pause_is_recorded(tmp_path):
    referee, client, store = make_referee(tmp_path)
    referee.sync()
    referee.act(7, "pause", actor="tester", reason="latency spike")
    assert ("pause", 7) in client.calls
    assert store.decisions(7)[0]["action"] == "pause"


def test_guardrail_breach_triggers_auto_pause(tmp_path):
    referee, client, store = make_referee(tmp_path, auto_pause_on_guardrail_breach=True)
    referee.cfg.experiments["checkout_button"] = ExperimentPolicy(
        guardrails=[__import__("whistle.config", fromlist=["Guardrail"]).Guardrail(
            metric="checkout_error", max_relative_increase=0.1)],
        auto_pause_on_guardrail_breach=True,
    )
    store.add_guardrail_sample(7, "checkout_error", "control", 300, 10000)
    store.add_guardrail_sample(7, "checkout_error", "show-paypal", 900, 10000)
    rows = referee.sync()
    assert rows[0]["verdict"] == Verdict.GUARDRAIL_BREACH.value
    assert ("pause", 7) in client.calls
    assert any(d["action"] == "auto_pause" for d in store.decisions(7))


def test_history_accumulates(tmp_path):
    referee, client, store = make_referee(tmp_path)
    referee.sync()
    referee.sync()
    referee.sync()
    assert len(store.history(7)) == 3
    detail = referee.experiment(7)
    assert len(detail["history"]) == 3
    assert "decisions" in detail


def test_store_prunes_old_snapshots(tmp_path):
    referee, client, store = make_referee(tmp_path)
    referee.sync()
    assert store.prune_snapshots(keep_days=0) == 1
    assert store.latest_snapshot(7) is None


def test_store_approval_lifecycle(tmp_path):
    store = Store(str(tmp_path / "s.sqlite3"))
    approval_id = store.create_approval(7, "ship", {"snapshot": {"winner": "x"}})
    assert store.get_approval(approval_id)["status"] == "pending"
    store.decide_approval(approval_id, "approved", "venetta", "go")
    assert store.get_approval(approval_id)["status"] == "approved"
    assert store.pending_approvals() == []


def test_store_alerts_are_deduplicated_within_window(tmp_path):
    store = Store(str(tmp_path / "s.sqlite3"))
    assert store.has_recent_alert(7, "srm") is False
    store.record_alert(7, "srm", "mismatch")
    assert store.has_recent_alert(7, "srm") is True
    assert store.has_recent_alert(8, "srm") is False
