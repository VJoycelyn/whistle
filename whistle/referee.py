"""The referee: polls Flagsmith, stores snapshots, enforces policy, ships winners."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from . import monitor, notify
from .config import Config
from .flagsmith_api import FlagsmithClient, FlagsmithError
from .models import ExperimentSnapshot, Verdict
from .store import Store

log = logging.getLogger("whistle.referee")


class RefereeError(RuntimeError):
    pass


class Referee:
    def __init__(self, cfg: Config, store: Store | None = None,
                 client: FlagsmithClient | None = None):
        self.cfg = cfg
        self.store = store or Store(cfg.database_path)
        self.client = client or FlagsmithClient(
            cfg.api_url, cfg.api_key, cfg.environment_key, timeout=cfg.timeout_seconds
        )
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_sync: float | None = None
        self.last_error: str | None = None

    # ------------------------------------------------------------------ sync
    def sync(self, refresh_results: bool = False) -> list[dict]:
        try:
            experiments = self.client.list_experiments()
        except FlagsmithError as exc:
            self.last_error = str(exc)
            log.error("cannot list experiments: %s", exc)
            raise RefereeError(str(exc)) from exc

        results: list[dict] = []
        for experiment in experiments:
            try:
                snapshot = self._snapshot_for(experiment, refresh_results)
            except Exception as exc:  # keep the loop alive for other experiments
                log.exception("failed to evaluate experiment %s: %s", experiment.get("id"), exc)
                self.last_error = str(exc)
                continue
            self.store.save_snapshot(snapshot)
            self._auto_guard(snapshot)
            results.append(snapshot.as_dict())
        self.last_sync = time.time()
        self.last_error = None
        return results

    def _snapshot_for(self, experiment: dict, refresh_results: bool) -> ExperimentSnapshot:
        experiment_id = int(experiment.get("id") or 0)
        samples = self.store.guardrail_samples(experiment_id)
        return monitor.fetch_snapshot(
            self.client, experiment, self.cfg,
            guardrail_samples=samples, refresh_results=refresh_results,
        )

    # -------------------------------------------------------------- read API
    def experiments(self) -> list[dict]:
        rows = self.store.latest_snapshots()
        if not rows:
            try:
                return self.sync()
            except RefereeError:
                return []
        return rows

    def experiment(self, experiment_id: int) -> dict:
        latest = self.store.latest_snapshot(experiment_id)
        if latest is None:
            experiment = self.client.get_experiment(experiment_id)
            latest = self._snapshot_for(experiment, False).as_dict()
        latest = dict(latest)
        latest["history"] = self.store.history(experiment_id)
        latest["decisions"] = self.store.decisions(experiment_id, limit=25)
        return latest

    def refresh(self, experiment_id: int) -> dict:
        experiment = self.client.get_experiment(experiment_id)
        snapshot = self._snapshot_for(experiment, refresh_results=True)
        self.store.save_snapshot(snapshot)
        self._auto_guard(snapshot)
        data = snapshot.as_dict()
        data["history"] = self.store.history(experiment_id)
        data["decisions"] = self.store.decisions(experiment_id, limit=25)
        return data

    # ------------------------------------------------------------- actions
    def act(self, experiment_id: int, action: str, actor: str = "human",
            reason: str | None = None, force: bool = False,
            dry_run: bool = False) -> dict:
        snapshot = self.store.latest_snapshot(experiment_id)
        if snapshot is None:
            experiment = self.client.get_experiment(experiment_id)
            snapshot = self._snapshot_for(experiment, False).as_dict()

        verdict = snapshot.get("verdict")
        if action == "ship" and not force and verdict != Verdict.READY_TO_SHIP.value:
            raise RefereeError(
                f"refusing to ship: verdict is '{verdict}'. "
                "A winner is only shipped when the referee calls it ready (or with --force)."
            )
        if action == "ship" and self.cfg.require_manual_approval and actor == "auto":
            approval_id = self.store.create_approval(experiment_id, "ship", {"snapshot": snapshot})
            self.store.record_decision(
                experiment_id, "approval_requested", "auto",
                "ship suggested by policy, waiting for a human", {"approval_id": approval_id},
            )
            return {"status": "pending_approval", "approval_id": approval_id}

        if dry_run:
            return {"status": "dry_run", "action": action, "would_use": snapshot}

        if action == "pause":
            self.client.pause_experiment(experiment_id)
            detail = {"paused": True}
        elif action == "resume":
            self.client.start_experiment(experiment_id)
            detail = {"resumed": True}
        elif action == "ship":
            detail = self._ship(snapshot)
        elif action == "rollback":
            detail = self._rollback(snapshot)
        elif action == "end":
            self.client.complete_experiment(experiment_id)
            detail = {"ended": True}
        else:
            raise RefereeError(f"unknown action '{action}'")

        self.store.record_decision(experiment_id, action, actor, reason, detail)
        self.store.record_alert(
            experiment_id, f"action:{action}",
            f"{action} performed by {actor}" + (f": {reason}" if reason else ""),
            delivered=False,
        )
        # Re-read the experiment straight away so the dashboard shows the new
        # state (shipped, paused, rolled back) without waiting for the next poll.
        try:
            fresh = self._snapshot_for(self.client.get_experiment(experiment_id), False)
            self.store.save_snapshot(fresh)
        except Exception as exc:  # never fail an action because of a read-back
            log.warning("could not refresh snapshot after %s: %s", action, exc)
        return {"status": "done", "action": action, "detail": detail}

    def _ship(self, snapshot: dict) -> dict:
        experiment_id = int(snapshot["experiment_id"])
        winner = snapshot.get("winner")
        control = snapshot.get("control") or "control"
        if not winner or winner == control:
            raise RefereeError("no winning variation to ship")

        feature_id = snapshot.get("feature_id")
        if not feature_id:
            raise RefereeError("experiment payload has no feature id")

        option_id = None
        project_id = self.cfg.project_id
        try:
            feature = self.client.get_feature(int(feature_id))
            project_id = project_id or feature.get("project")
        except FlagsmithError:
            feature = {}

        if project_id:
            try:
                for option in self.client.mv_options(int(project_id), int(feature_id)):
                    if option.get("key") == winner:
                        option_id = option.get("id")
                        break
            except FlagsmithError as exc:
                log.warning("could not list mv-options: %s", exc)

        variant_value = winner
        if option_id is not None:
            for option in self.client.mv_options(int(project_id), int(feature_id)):
                if option.get("id") == option_id:
                    variant_value = option.get("string_value") or winner
                    break

        # Ending the experiment unlocks the flag; then roll the winner out.
        ended = False
        try:
            self.client.complete_experiment(experiment_id)
            ended = True
        except FlagsmithError as exc:
            log.warning("could not complete experiment %s: %s", experiment_id, exc)

        promoted = self.client.promote_variant(
            int(feature_id), str(winner), str(variant_value), option_id
        )
        return {
            "experiment_ended": ended,
            "winner": winner,
            "variant_value": variant_value,
            "option_id": option_id,
            "feature_state_id": promoted.get("feature_state_id"),
            "note": "winning variation set to 100% allocation; losing variations set to 0%",
        }

    def _rollback(self, snapshot: dict) -> dict:
        feature_id = snapshot.get("feature_id")
        if not feature_id:
            raise RefereeError("experiment payload has no feature id")
        control = snapshot.get("control") or "control"
        result = self.client.rollback_variant(int(feature_id), str(control))
        return {"rolled_back_to": control, "feature_state": result}

    # ----------------------------------------------------------- guardrails
    def report_guardrail(self, experiment_id: int, metric: str, variant: str,
                         successes: int, trials: int) -> dict:
        self.store.add_guardrail_sample(experiment_id, metric, variant, successes, trials)
        snapshot = self.store.latest_snapshot(experiment_id)
        if snapshot:
            samples = self.store.guardrail_samples(experiment_id)
            refreshed = monitor.evaluate_guardrails(
                ExperimentSnapshot(
                    experiment_id=experiment_id,
                    name=snapshot.get("name", ""),
                    hypothesis=snapshot.get("hypothesis", ""),
                    status=snapshot.get("status", ""),
                    feature_name=snapshot.get("feature_name", ""),
                    feature_id=snapshot.get("feature_id"),
                    control=snapshot.get("control", "control"),
                    variants=[],
                ),
                self.cfg.policy_for(snapshot.get("feature_name", "")).guardrails,
                samples,
            )
            return {"recorded": True, "guardrails": [g.as_dict() for g in refreshed]}
        return {"recorded": True}

    # ---------------------------------------------------------------- policy
    def _auto_guard(self, snapshot: ExperimentSnapshot) -> None:
        policy = self.cfg.policy_for(snapshot.feature_name)
        if snapshot.verdict == Verdict.GUARDRAIL_BREACH:
            self._alert_once(
                snapshot,
                "guardrail_breach",
                f"Guardrail breached on {snapshot.feature_name}: " + "; ".join(snapshot.reasons),
            )
            if self.cfg.resolved_auto_pause_guardrail(snapshot.feature_name) and \
                    snapshot.status.lower() == "running":
                try:
                    self.client.pause_experiment(snapshot.experiment_id)
                    self.store.record_decision(
                        snapshot.experiment_id, "auto_pause", "auto",
                        "guardrail breach", {"reasons": snapshot.reasons},
                    )
                except FlagsmithError as exc:
                    log.warning("auto pause failed: %s", exc)
        elif snapshot.verdict == Verdict.SRM:
            self._alert_once(snapshot, "srm", f"SRM on {snapshot.feature_name}: " + "; ".join(snapshot.reasons))
            if self.cfg.auto_pause_on_srm and snapshot.status.lower() == "running":
                try:
                    self.client.pause_experiment(snapshot.experiment_id)
                    self.store.record_decision(
                        snapshot.experiment_id, "auto_pause", "auto", "sample ratio mismatch",
                        {"reasons": snapshot.reasons},
                    )
                except FlagsmithError as exc:
                    log.warning("auto pause failed: %s", exc)
        elif snapshot.verdict == Verdict.READY_TO_SHIP:
            self._alert_once(
                snapshot, "ready_to_ship",
                f"{snapshot.feature_name}: {snapshot.winner} is ready to ship "
                f"({snapshot.chance_to_win.get(snapshot.winner or '', 0):.1%} chance to be best)",
            )
            if policy.auto_ship:
                try:
                    self.act(snapshot.experiment_id, "ship", actor="auto",
                             reason="auto_ship policy satisfied")
                except (RefereeError, FlagsmithError) as exc:
                    log.warning("auto ship failed: %s", exc)

    def _alert_once(self, snapshot: ExperimentSnapshot, kind: str, message: str) -> None:
        if self.store.has_recent_alert(snapshot.experiment_id, kind, within_minutes=60):
            return
        delivered = notify.send(
            self.cfg.notifications,
            title=f"Whistle: {snapshot.verdict.value.replace('_', ' ')}",
            message=message,
            fields=[
                ("Experiment", snapshot.name),
                ("Flag", snapshot.feature_name),
                ("Verdict", snapshot.verdict.value),
                ("Exposures", f"{snapshot.total_exposures:,}"),
            ],
            payload=snapshot.as_dict(),
        )
        self.store.record_alert(snapshot.experiment_id, kind, message, delivered=delivered)

    # -------------------------------------------------------------- polling
    def start_polling(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        def loop() -> None:
            while not self._stop.is_set():
                try:
                    self.sync()
                except Exception as exc:  # pragma: no cover - defensive
                    log.warning("poll failed: %s", exc)
                self._stop.wait(self.cfg.poll_seconds)

        self._thread = threading.Thread(target=loop, name="whistle-poll", daemon=True)
        self._thread.start()

    def stop_polling(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
