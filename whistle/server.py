"""HTTP API and dashboard for Whistle."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import Config, load_config
from .flagsmith_api import FlagsmithError
from .models import Verdict
from .referee import Referee, RefereeError

log = logging.getLogger("whistle.server")
WEB_DIR = Path(__file__).parent / "web"

DEMO_POLICY = {
    "checkout_button": {
        "control": "control",
        "weights": {"control": 50, "show-paypal": 50},
        "guardrails": [{"metric": "checkout_error", "max_relative_increase": 0.10}],
        "ship_chance_to_win": 0.95,
        "baseline_rate": 0.05,
        "target_relative_mde": 0.10,
    },
    "pricing_page": {"control": "control", "weights": {"control": 50, "toggle-first": 50}},
    "onboarding_email": {"control": "control", "weights": {"control": 50, "short-copy": 50}},
    "search_ranking": {
        "control": "control",
        "weights": {"control": 50, "model-v2": 50},
        "guardrails": [{"metric": "search_slow", "max_relative_increase": 0.10}],
        "auto_pause_on_guardrail_breach": True,
    },
    "legacy_banner": {"control": "control", "weights": {"control": 50, "dismissible": 50}},
}


def demo_config() -> Config:
    cfg = load_config(path="/nonexistent-whistle.yaml")
    cfg.demo_mode = True
    cfg.api_url = os.environ.get("WHISTLE_DEMO_API", "http://127.0.0.1:8010/api/v1/")
    cfg.environment_key = "demo-environment"
    cfg.api_key = "demo"
    cfg.database_path = os.environ.get("WHISTLE_DB", "whistle-demo.sqlite3")
    cfg.poll_seconds = int(os.environ.get("WHISTLE_POLL_SECONDS", 20))
    cfg.min_exposures_per_variant = 2000
    cfg.require_manual_approval = True
    from .config import ExperimentPolicy, Guardrail

    for name, raw in DEMO_POLICY.items():
        cfg.experiments[name] = ExperimentPolicy(
            control=raw["control"],
            weights=raw["weights"],
            guardrails=[
                Guardrail(metric=g["metric"], max_relative_increase=g["max_relative_increase"])
                for g in raw.get("guardrails", [])
            ],
            ship_chance_to_win=raw.get("ship_chance_to_win"),
            auto_pause_on_guardrail_breach=raw.get("auto_pause_on_guardrail_breach"),
            baseline_rate=raw.get("baseline_rate"),
            target_relative_mde=raw.get("target_relative_mde"),
        )
    return cfg


def seed_demo(referee: Referee) -> None:
    """Push guardrail samples so the demo shows a real breach."""
    samples = {
        104: ("search_slow", {"control": (820, 10_000), "model-v2": (1_540, 10_000)}),
        101: ("checkout_error", {"control": (310, 12_000), "show-paypal": (330, 12_000)}),
    }
    for experiment_id, (metric, values) in samples.items():
        for variant, (successes, trials) in values.items():
            referee.report_guardrail(experiment_id, metric, variant, successes, trials)


def create_app(cfg: Config | None = None, referee: Referee | None = None) -> FastAPI:
    cfg = cfg or load_config()
    referee = referee or Referee(cfg)
    token = os.environ.get("WHISTLE_TOKEN", "")

    app = FastAPI(title="Whistle", version="0.1.0", docs_url="/api/docs")
    app.state.cfg = cfg
    app.state.referee = referee

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    def require_token(request: Request) -> None:
        if not token:
            return
        supplied = request.headers.get("x-whistle-token") or request.query_params.get("token")
        if supplied != token:
            raise HTTPException(status_code=401, detail="invalid or missing Whistle token")

    @app.on_event("startup")
    def _startup() -> None:
        if cfg.demo_mode:
            try:
                seed_demo(referee)
            except Exception as exc:  # pragma: no cover
                log.warning("demo seed failed: %s", exc)
        try:
            referee.sync()
        except Exception as exc:  # pragma: no cover
            log.warning("initial sync failed: %s", exc)
        if os.environ.get("WHISTLE_NO_POLL") != "1":
            referee.start_polling()

    @app.on_event("shutdown")
    def _shutdown() -> None:
        referee.stop_polling()

    # ------------------------------------------------------------------ pages
    @app.get("/")
    def index() -> Any:
        index_file = WEB_DIR / "index.html"
        if not index_file.exists():
            return JSONResponse({"detail": "dashboard assets missing"}, status_code=500)
        return FileResponse(index_file)

    # -------------------------------------------------------------------- api
    @app.get("/api/health")
    def health() -> dict:
        return {
            "status": "ok",
            "demo_mode": cfg.demo_mode,
            "last_sync": referee.last_sync,
            "last_error": referee.last_error,
            "experiments": len(referee.store.latest_snapshots()),
        }

    @app.get("/api/config")
    def config() -> dict:
        data = cfg.redacted()
        data["policies"] = {
            name: {
                "control": p.control,
                "weights": p.weights,
                "auto_ship": p.auto_ship,
                "guardrails": [g.as_dict() for g in p.guardrails],
            }
            for name, p in cfg.experiments.items()
        }
        data["manual_approval"] = cfg.require_manual_approval
        return data

    @app.get("/api/summary")
    def summary() -> dict:
        rows = referee.store.latest_snapshots()
        counts: dict[str, int] = {}
        for row in rows:
            counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
        return {
            "experiments": len(rows),
            "by_verdict": counts,
            "ready_to_ship": counts.get(Verdict.READY_TO_SHIP.value, 0),
            "at_risk": counts.get(Verdict.AT_RISK.value, 0)
            + counts.get(Verdict.GUARDRAIL_BREACH.value, 0)
            + counts.get(Verdict.SRM.value, 0),
            "total_exposures": sum(r.get("total_exposures") or 0 for r in rows),
            "pending_approvals": len(referee.store.pending_approvals()),
            "last_sync": referee.last_sync,
        }

    @app.get("/api/experiments")
    def experiments() -> list[dict]:
        return referee.experiments()

    @app.post("/api/sync")
    def sync(request: Request) -> dict:
        require_token(request)
        try:
            rows = referee.sync(refresh_results=True)
        except RefereeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"synced": len(rows)}

    @app.get("/api/experiments/{experiment_id}")
    def experiment(experiment_id: int) -> dict:
        try:
            return referee.experiment(experiment_id)
        except FlagsmithError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/experiments/{experiment_id}/refresh")
    def refresh(experiment_id: int, request: Request) -> dict:
        require_token(request)
        try:
            return referee.refresh(experiment_id)
        except (FlagsmithError, RefereeError) as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.post("/api/experiments/{experiment_id}/actions/{action}")
    def action(experiment_id: int, action: str, request: Request,
               body: dict = Body(default={})) -> dict:
        require_token(request)
        try:
            return referee.act(
                experiment_id,
                action,
                actor=body.get("actor", "dashboard"),
                reason=body.get("reason"),
                force=bool(body.get("force")),
                dry_run=bool(body.get("dry_run")),
            )
        except RefereeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except FlagsmithError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @app.get("/api/approvals")
    def approvals() -> list[dict]:
        return referee.store.pending_approvals()

    @app.post("/api/approvals/{approval_id}/{decision}")
    def decide_approval(approval_id: int, decision: str, request: Request,
                        body: dict = Body(default={})) -> dict:
        require_token(request)
        if decision not in {"approve", "reject"}:
            raise HTTPException(status_code=400, detail="decision must be approve or reject")
        approval = referee.store.get_approval(approval_id)
        if not approval:
            raise HTTPException(status_code=404, detail="approval not found")
        actor = body.get("actor", "dashboard")
        if decision == "reject":
            referee.store.decide_approval(approval_id, "rejected", actor, body.get("note"))
            return {"status": "rejected"}
        try:
            result = referee.act(
                approval["experiment_id"], "ship", actor=actor,
                reason=body.get("note") or "approved via dashboard", force=True,
            )
        except (RefereeError, FlagsmithError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        referee.store.decide_approval(approval_id, "approved", actor, body.get("note"))
        return {"status": "approved", "result": result}

    @app.post("/api/guardrails")
    def guardrail(request: Request, body: dict = Body(...)) -> dict:
        require_token(request)
        try:
            return referee.report_guardrail(
                int(body["experiment_id"]), str(body["metric"]), str(body["variant"]),
                int(body["successes"]), int(body["trials"]),
            )
        except KeyError as exc:
            raise HTTPException(status_code=422, detail=f"missing field {exc}") from exc

    @app.get("/api/audit")
    def audit(limit: int = 100) -> list[dict]:
        return referee.store.decisions(limit=limit)

    @app.get("/api/alerts")
    def alerts(limit: int = 50) -> list[dict]:
        return referee.store.recent_alerts(limit=limit)

    return app
