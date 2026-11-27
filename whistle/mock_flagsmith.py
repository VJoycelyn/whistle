"""A small, stateful stand-in for a self-hosted Flagsmith API.

Purpose: let anyone (judges included) run ``whistle mock`` and see a live
dashboard with realistic experiments without deploying Flagsmith first. It
implements only the endpoints Whistle calls, with the same envelopes.

Scenarios are chosen to exercise every verdict the referee can produce:

* ``checkout_button``   a conclusive winner, ready to ship
* ``pricing_page``      sample ratio mismatch, results must not be trusted
* ``onboarding_email``  still collecting data
* ``search_ranking``    control is winning, guardrails tight
* ``legacy_banner``     already ended and shipped
"""

from __future__ import annotations

import math
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import stats

START = time.time()


# One simulated hour per real minute, so a demo shows movement in seconds
# while every timestamp stays internally consistent.
SIM_SECONDS_PER_HOUR = 60.0


def _hours() -> float:
    return (time.time() - START) / SIM_SECONDS_PER_HOUR


SCENARIOS: dict[int, dict[str, Any]] = {
    101: {
        "name": "PayPal button at checkout",
        "hypothesis": "Offering PayPal at checkout will increase checkout completion by at least 10% within 30 days.",
        "feature": {"id": 9001, "name": "checkout_button"},
        "status": "running",
        "control": "control",
        "variants": {"control": 0.049, "show-paypal": 0.061},
        "weights": {"control": 50, "show-paypal": 50},
        "rollout": 100,
        "exposures_per_hour": 900,
        "started_hours_ago": 52,
        "include_statistics": True,
    },
    102: {
        "name": "Pricing page layout",
        "hypothesis": "Moving the annual toggle above the plans will increase plan selection by 8%.",
        "feature": {"id": 9002, "name": "pricing_page"},
        "status": "running",
        "control": "control",
        "variants": {"control": 0.12, "toggle-first": 0.145},
        "weights": {"control": 50, "toggle-first": 50},
        "rollout": 100,
        "exposures_per_hour": 700,
        "started_hours_ago": 30,
        # A bucketing bug sends 62% of traffic to the treatment.
        "skew": {"control": 0.38, "toggle-first": 0.62},
        "include_statistics": True,
    },
    103: {
        "name": "Onboarding email copy",
        "hypothesis": "A shorter welcome email will increase day-1 activation by 5%.",
        "feature": {"id": 9003, "name": "onboarding_email"},
        "status": "running",
        "control": "control",
        "variants": {"control": 0.21, "short-copy": 0.225},
        "weights": {"control": 50, "short-copy": 50},
        "rollout": 50,
        "exposures_per_hour": 120,
        "started_hours_ago": 9,
        "include_statistics": False,
    },
    104: {
        "name": "Search ranking model v2",
        "hypothesis": "The new ranking model will increase add-to-cart by 3% without hurting latency.",
        "feature": {"id": 9004, "name": "search_ranking"},
        "status": "running",
        "control": "control",
        "variants": {"control": 0.088, "model-v2": 0.081},
        "weights": {"control": 50, "model-v2": 50},
        "rollout": 100,
        "exposures_per_hour": 1400,
        "started_hours_ago": 70,
        "include_statistics": True,
    },
    105: {
        "name": "Legacy promo banner",
        "hypothesis": "A dismissible banner will lift newsletter signups by 2%.",
        "feature": {"id": 9005, "name": "legacy_banner"},
        "status": "completed",
        "control": "control",
        "variants": {"control": 0.031, "dismissible": 0.035},
        "weights": {"control": 50, "dismissible": 50},
        "rollout": 100,
        "exposures_per_hour": 500,
        "started_hours_ago": 240,
        "ended_hours_ago": 12,
        "include_statistics": True,
    },
}

FEATURE_STATES = {
    9001: {"id": 5001, "mv": [{"id": 7001, "key": "control", "value": "control"},
                             {"id": 7002, "key": "show-paypal", "value": "show-paypal"}]},
    9002: {"id": 5002, "mv": [{"id": 7003, "key": "control", "value": "control"},
                             {"id": 7004, "key": "toggle-first", "value": "toggle-first"}]},
    9003: {"id": 5003, "mv": [{"id": 7005, "key": "control", "value": "control"},
                             {"id": 7006, "key": "short-copy", "value": "short-copy"}]},
    9004: {"id": 5004, "mv": [{"id": 7007, "key": "control", "value": "control"},
                             {"id": 7008, "key": "model-v2", "value": "model-v2"}]},
    9005: {"id": 5005, "mv": [{"id": 7009, "key": "control", "value": "control"},
                             {"id": 7010, "key": "dismissible", "value": "dismissible"}]},
}

_ACTIONS: list[dict] = []


def _counts(scenario: dict) -> dict[str, int]:
    # Traffic accumulates from the experiment's own start time, plus however
    # long the mock has been running, so the dashboard visibly moves.
    active = scenario["started_hours_ago"] + max(_hours(), 0.0)
    if scenario.get("ended_hours_ago"):
        active = scenario["started_hours_ago"] - scenario["ended_hours_ago"]
    total = scenario["exposures_per_hour"] * active * (scenario["rollout"] / 100.0)
    skew = scenario.get("skew") or scenario["weights"]
    weight_sum = sum(skew.values()) or 1
    return {
        variant: int(total * skew[variant] / weight_sum)
        for variant in scenario["variants"]
    }


def _noise(seed: int, variant: str) -> float:
    """Deterministic pseudo-noise so conversion counts wobble realistically."""
    h = abs(hash((seed, variant))) % 10_000
    return (h / 10_000.0 - 0.5) * 0.06  # +/- 3% relative


def _drift(seed: int, variant: str) -> float:
    """Slow, deterministic wobble so the trend lines actually move as data lands."""
    phase = (abs(hash((seed, variant, "phase"))) % 628) / 100.0
    return 0.03 * math.sin(_hours() * 1.9 + phase) + 0.015 * math.sin(_hours() * 0.7 + phase / 2)


def _variants(experiment_id: int) -> list[dict]:
    scenario = SCENARIOS[experiment_id]
    counts = _counts(scenario)
    rows = []
    for variant, rate in scenario["variants"].items():
        n = counts.get(variant, 0)
        adjusted = max(rate * (1 + _noise(experiment_id, variant) + _drift(experiment_id, variant)), 0.0)
        conversions = int(round(n * adjusted))
        rows.append(
            {
                "variant": variant,
                "evaluations": n,
                "conversions": conversions,
                "conversion_rate": round(conversions / n, 6) if n else 0.0,
            }
        )
    return rows


def _statistics(experiment_id: int) -> dict:
    scenario = SCENARIOS[experiment_id]
    if not scenario.get("include_statistics"):
        return {}
    rows = _variants(experiment_id)
    data = {r["variant"]: (r["conversions"], r["evaluations"]) for r in rows if r["evaluations"]}
    if len(data) < 2:
        return {}
    bayes = stats.bayesian_compare(data, scenario["control"])
    leader = bayes.winner or scenario["control"]
    return {
        "p_value": 0.01 if leader != scenario["control"] else 0.62,
        "significant": leader != scenario["control"] and bayes.chance_to_win[leader] > 0.95,
        "chance_to_win": {k: round(v, 4) for k, v in bayes.chance_to_win.items()},
        "lift": f"{bayes.lift * 100:+.1f}%" if bayes.lift is not None else "0%",
        "winner": leader,
        "recommendation": "Roll out the winner" if bayes.chance_to_win.get(leader, 0) > 0.95
        else "Keep collecting data",
        "sample_size_warning": None,
    }


def _experiment(experiment_id: int) -> dict:
    scenario = SCENARIOS[experiment_id]
    started = time.time() - scenario["started_hours_ago"] * SIM_SECONDS_PER_HOUR
    ended = (
        time.time() - scenario["ended_hours_ago"] * SIM_SECONDS_PER_HOUR
        if scenario.get("ended_hours_ago")
        else None
    )
    return {
        "id": experiment_id,
        "name": scenario["name"],
        "hypothesis": scenario["hypothesis"],
        "status": scenario["status"],
        "feature": scenario["feature"],
        "metrics": [],
        "experiment_rollout": {
            "enabled": True,
            "rollout_percentage": scenario["rollout"],
            "feature_state_value": {"type": "unicode", "value": scenario["control"]},
            "multivariate_feature_state_values": [
                {"multivariate_feature_option": i + 1, "percentage_allocation": w}
                for i, w in enumerate(scenario["weights"].values())
            ],
        },
        "created_at": _iso(started),
        "updated_at": _iso(started),
        "started_at": _iso(started),
        "ended_at": _iso(ended) if ended else None,
    }


def _iso(ts: float | None) -> str | None:
    if ts is None:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%S.000000Z", time.gmtime(ts))


def create_app() -> FastAPI:
    app = FastAPI(title="Mock Flagsmith API", version="0.1.0")

    @app.get("/api/v1/environments/{env}/warehouse-connections/")
    def warehouse(env: str) -> dict:
        return {
            "count": 1,
            "next": None,
            "previous": None,
            "results": [{"id": 1, "type": "flagsmith", "created_at": _iso(START)}],
        }

    @app.get("/api/v1/environments/{env}/experiments/")
    def list_experiments(env: str, request: Request) -> dict:
        results = [_experiment(eid) for eid in SCENARIOS]
        return {"count": len(results), "next": None, "previous": None, "results": results}

    @app.get("/api/v1/environments/{env}/experiments/{experiment_id}/")
    def get_experiment(env: str, experiment_id: int) -> JSONResponse:
        if experiment_id not in SCENARIOS:
            return JSONResponse({"detail": "Not found."}, status_code=404)
        return JSONResponse(_experiment(experiment_id))

    @app.post("/api/v1/environments/{env}/experiments/{experiment_id}/results/refresh/")
    def refresh_results(env: str, experiment_id: int) -> dict:
        return {"status": "ok"}

    @app.get("/api/v1/environments/{env}/experiments/{experiment_id}/results/")
    def results(env: str, experiment_id: int) -> JSONResponse:
        if experiment_id not in SCENARIOS:
            return JSONResponse({"detail": "Not found."}, status_code=404)
        scenario = SCENARIOS[experiment_id]
        return JSONResponse(
            {
                "feature": scenario["feature"]["name"],
                "variants": _variants(experiment_id),
                "statistics": _statistics(experiment_id),
            }
        )

    @app.post("/api/v1/environments/{env}/experiments/{experiment_id}/exposures/refresh/")
    def refresh_exposures(env: str, experiment_id: int) -> dict:
        return {"status": "ok"}

    @app.get("/api/v1/environments/{env}/experiments/{experiment_id}/exposures/")
    def exposures(env: str, experiment_id: int) -> JSONResponse:
        if experiment_id not in SCENARIOS:
            return JSONResponse({"detail": "Not found."}, status_code=404)
        scenario = SCENARIOS[experiment_id]
        counts = _counts(scenario)
        series = []
        for variant, total in counts.items():
            points = []
            steps = 24
            for i in range(steps):
                frac = (i + 1) / steps
                points.append(
                    {
                        "timestamp": _iso(
                            time.time()
                            - (scenario["started_hours_ago"] * (1 - frac)) * SIM_SECONDS_PER_HOUR
                        ),
                        "count": int(total * frac),
                    }
                )
            series.append({"variant": variant, "exposures": total, "series": points})
        return JSONResponse(
            {"feature": scenario["feature"]["name"], "variants": series, "quarantined": 3}
        )

    @app.post("/api/v1/environments/{env}/experiments/{experiment_id}/{action}/")
    def mutate(env: str, experiment_id: int, action: str) -> JSONResponse:
        if experiment_id not in SCENARIOS:
            return JSONResponse({"detail": "Not found."}, status_code=404)
        if action not in {"start", "pause", "complete"}:
            return JSONResponse({"detail": "Unsupported."}, status_code=400)
        mapping = {"start": "running", "pause": "paused", "complete": "completed"}
        SCENARIOS[experiment_id]["status"] = mapping[action]
        _ACTIONS.append({"experiment": experiment_id, "action": action, "at": _iso(time.time())})
        return JSONResponse(_experiment(experiment_id))

    @app.get("/api/v1/environments/{env}/features/{feature_id}/")
    def get_feature(env: str, feature_id: int) -> JSONResponse:
        for scenario in SCENARIOS.values():
            if scenario["feature"]["id"] == feature_id:
                return JSONResponse(
                    {
                        "id": feature_id,
                        "name": scenario["feature"]["name"],
                        "type": "MULTIVARIATE",
                        "project": 1,
                        "initial_value": "control",
                    }
                )
        return JSONResponse({"detail": "Not found."}, status_code=404)

    @app.get("/api/v1/environments/{env}/featurestates/")
    def feature_states(env: str, feature: int | None = None) -> dict:
        ids = [feature] if feature else list(FEATURE_STATES)
        rows = []
        for fid in ids:
            state = FEATURE_STATES.get(fid)
            if not state:
                continue
            rows.append(
                {
                    "id": state["id"],
                    "feature": fid,
                    "enabled": True,
                    "identity": None,
                    "feature_segment": None,
                    "feature_state_value": {"type": "unicode", "string_value": "control"},
                    "multivariate_feature_state_values": [
                        {
                            "id": option["id"],
                            "multivariate_feature_option": option["id"],
                            "percentage_allocation": 100 if i == 0 else 0,
                        }
                        for i, option in enumerate(state["mv"])
                    ],
                }
            )
        return {"count": len(rows), "next": None, "previous": None, "results": rows}

    @app.patch("/api/v1/environments/{env}/featurestates/{state_id}/")
    async def patch_feature_state(env: str, state_id: int, request: Request) -> JSONResponse:
        body = await request.json()
        _ACTIONS.append({"feature_state": state_id, "payload": body, "at": _iso(time.time())})
        return JSONResponse({"id": state_id, **body})

    @app.get("/api/v1/projects/{project}/features/{feature_id}/mv-options/")
    def mv_options(project: int, feature_id: int) -> dict:
        state = FEATURE_STATES.get(feature_id, {"mv": []})
        rows = [
            {"id": option["id"], "key": option["key"], "string_value": option["value"],
             "type": "unicode", "feature": feature_id}
            for option in state["mv"]
        ]
        return {"count": len(rows), "next": None, "previous": None, "results": rows}

    @app.get("/api/v1/environments/{env}/experiment-metrics/")
    def metrics(env: str) -> dict:
        rows = [
            {"id": 1, "name": "Checkout Completion", "aggregation": "occurrence", "direction": "up"},
            {"id": 2, "name": "Checkout Error", "aggregation": "occurrence", "direction": "down"},
        ]
        return {"count": len(rows), "next": None, "previous": None, "results": rows}

    @app.get("/api/v1/_mock/actions/")
    def actions() -> list[dict]:
        """Test hook: everything Whistle asked Flagsmith to change."""
        return _ACTIONS

    return app


app = create_app()
