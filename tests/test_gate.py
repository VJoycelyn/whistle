"""Tests for `whistle gate`, the command the GitHub Action runs."""

from __future__ import annotations

import argparse
import json

import pytest

from whistle import cli


class FakeReferee:
    rows: list[dict] = []

    def __init__(self, cfg) -> None:
        self.cfg = cfg

    def experiments(self) -> list[dict]:
        return list(self.rows)

    def sync(self, refresh_results: bool = False) -> list[dict]:
        return list(self.rows)


def _args(**kwargs) -> argparse.Namespace:
    base = {"config": None, "fail_on": "at_risk,srm,guardrail_breach", "no_sync": False,
            "refresh": False, "json": False}
    base.update(kwargs)
    return argparse.Namespace(**base)


@pytest.fixture(autouse=True)
def stub(monkeypatch):
    monkeypatch.setattr(cli, "Referee", FakeReferee)
    monkeypatch.setattr(cli, "load_config", lambda _path=None: object())


def test_gate_passes_when_nothing_is_blocking(capsys):
    FakeReferee.rows = [
        {"experiment_id": 1, "name": "Checkout", "feature_name": "checkout", "verdict": "ready_to_ship", "total_exposures": 1000, "winner": "b", "chance_to_win": {"b": 0.99}, "reasons": []},
        {"experiment_id": 2, "name": "Banner", "feature_name": "banner", "verdict": "collecting", "total_exposures": 200, "winner": "b", "chance_to_win": {"b": 0.5}, "reasons": []},
    ]
    assert cli.cmd_gate(_args()) == 0
    assert "gate passed" in capsys.readouterr().out


def test_gate_fails_on_srm(capsys):
    FakeReferee.rows = [
        {"experiment_id": 2, "name": "Pricing", "feature_name": "pricing", "verdict": "srm", "total_exposures": 500, "winner": "b", "chance_to_win": {"b": 0.9},
         "reasons": ["sample ratio mismatch"]},
    ]
    assert cli.cmd_gate(_args()) == 1
    out = capsys.readouterr().out
    assert "gate failed" in out and "Pricing" in out


def test_gate_honours_fail_on_list():
    FakeReferee.rows = [{"experiment_id": 3, "name": "Slow", "feature_name": "slow", "verdict": "at_risk", "total_exposures": 300, "winner": "b", "chance_to_win": {"b": 0.8}, "reasons": []}]
    assert cli.cmd_gate(_args(fail_on="srm")) == 0
    assert cli.cmd_gate(_args(fail_on="at_risk")) == 1


def test_gate_json_output_is_machine_readable(capsys):
    FakeReferee.rows = [
        {"experiment_id": 4, "name": "Rank", "feature_name": "rank", "verdict": "guardrail_breach", "total_exposures": 400, "winner": "b", "chance_to_win": {"b": 0.9},
         "reasons": ["guardrail breached on latency"]},
    ]
    assert cli.cmd_gate(_args(json=True)) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["blocking"][0]["feature_name"] == "rank"
    assert len(payload["experiments"]) == 1
