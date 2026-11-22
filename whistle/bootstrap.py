"""Create a flag, a metric and an experiment from a small YAML spec.

This covers rounds 1-3 of an experiment (flag, metric, traffic split) so the
referee has something to referee. It is intentionally explicit rather than
clever: every step is a documented Flagsmith API call, and it prints what it
created.
"""

from __future__ import annotations

import logging
from typing import Any

import yaml

from .config import Config
from .flagsmith_api import FlagsmithClient, FlagsmithError

log = logging.getLogger("whistle.bootstrap")


def _find_metric(client: FlagsmithClient, name: str) -> dict | None:
    for metric in client.list_metrics():
        if str(metric.get("name", "")).strip().lower() == name.strip().lower():
            return metric
    return None


def bootstrap(client: FlagsmithClient, cfg: Config, spec: dict[str, Any]) -> dict[str, Any]:
    project_id = int(spec.get("project_id") or cfg.project_id or 0)
    if not project_id:
        raise ValueError("spec needs a project_id (or set flagsmith.project_id in whistle.yaml)")

    flag_name = spec["flag"]
    control_value = str(spec.get("control_value", "control"))
    variants: list[str] = list(spec.get("variants") or [])
    split: dict[str, float] = {str(k): float(v) for k, v in (spec.get("split") or {}).items()}
    rollout = float(spec.get("rollout", 100))
    hypothesis = str(spec.get("hypothesis", ""))
    metric_spec = spec.get("metric") or {}
    report: dict[str, Any] = {"flag": flag_name, "steps": []}

    # 1. the flag
    feature: dict
    try:
        feature = client.post(
            f"projects/{project_id}/features/",
            {
                "name": flag_name,
                "type": "MULTIVARIATE",
                "initial_value": control_value,
                "project": project_id,
            },
        )
        report["steps"].append({"step": "feature_created", "id": feature.get("id")})
    except FlagsmithError as exc:
        if exc.status_code != 400:
            raise
        existing = [
            f for f in client.list_all(f"projects/{project_id}/features/")
            if f.get("name") == flag_name
        ]
        if not existing:
            raise
        feature = existing[0]
        report["steps"].append({"step": "feature_exists", "id": feature.get("id")})

    feature_id = int(feature["id"])

    # 2. variations (each needs a key: variations without one record no exposures)
    existing_options = {o.get("key"): o for o in client.mv_options(project_id, feature_id)}
    allocations: dict[int, float] = {}
    for variant in variants:
        option = existing_options.get(variant)
        if option is None:
            option = client.create_mv_option(project_id, feature_id, variant, variant)
            report["steps"].append({"step": "variation_created", "key": variant, "id": option.get("id")})
        allocations[int(option["id"])] = split.get(variant, 100.0 / max(len(variants), 1))

    # 3. the metric
    metric = _find_metric(client, str(metric_spec.get("name", "")))
    if metric is None:
        metric = client.create_metric(
            name=str(metric_spec["name"]),
            event=str(metric_spec["event"]),
            aggregation=str(metric_spec.get("aggregation", "occurrence")),
            direction=str(metric_spec.get("direction", "up")),
        )
        report["steps"].append({"step": "metric_created", "id": metric.get("id"), "event": metric_spec["event"]})
    else:
        report["steps"].append({"step": "metric_exists", "id": metric.get("id")})

    # 4. the experiment
    experiment = client.create_experiment(
        feature_id=feature_id,
        name=str(spec.get("name") or flag_name),
        hypothesis=hypothesis,
        metric_ids=[int(metric["id"])],
        rollout_percentage=rollout,
        control_value=control_value,
        variant_allocations=allocations,
    )
    report["steps"].append({"step": "experiment_created", "id": experiment.get("id")})

    if spec.get("start", True):
        client.start_experiment(int(experiment["id"]))
        report["steps"].append({"step": "experiment_started", "id": experiment.get("id")})

    report["experiment_id"] = experiment.get("id")
    report["feature_id"] = feature_id
    report["metric_id"] = metric.get("id")
    return report


def load_spec(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}
