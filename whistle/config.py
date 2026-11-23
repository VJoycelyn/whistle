"""Configuration: environment variables plus an optional ``whistle.yaml`` policy file."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def _expand(value: Any) -> Any:
    if isinstance(value, str):
        def repl(match: re.Match[str]) -> str:
            name, default = match.group(1), match.group(2)
            return os.environ.get(name, default or "")

        return _ENV_PATTERN.sub(repl, value)
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    return value


@dataclass
class Guardrail:
    metric: str
    max_relative_increase: float = 0.05
    min_relative_decrease: float | None = None
    max_absolute_value: float | None = None

    def as_dict(self) -> dict:
        return {
            "metric": self.metric,
            "max_relative_increase": self.max_relative_increase,
            "min_relative_decrease": self.min_relative_decrease,
            "max_absolute_value": self.max_absolute_value,
        }


@dataclass
class ExperimentPolicy:
    control: str = "control"
    weights: dict[str, float] = field(default_factory=dict)
    guardrails: list[Guardrail] = field(default_factory=list)
    min_exposures_per_variant: int | None = None
    ship_chance_to_win: float | None = None
    auto_ship: bool = False
    auto_pause_on_guardrail_breach: bool | None = None
    max_runtime_hours: float | None = None
    baseline_rate: float | None = None
    target_relative_mde: float | None = None


@dataclass
class Notifications:
    slack_webhook: str = ""
    generic_webhook: str = ""


@dataclass
class Config:
    api_url: str = "http://localhost:8000/api/v1/"
    environment_key: str = ""
    api_key: str = ""
    project_id: int | None = None
    timeout_seconds: float = 20.0

    poll_seconds: int = 60
    refresh_results_seconds: int = 300
    min_exposures_per_variant: int = 200
    min_conversions_per_variant: int = 20
    srm_p_threshold: float = 0.001
    ship_chance_to_win: float = 0.95
    require_manual_approval: bool = True
    auto_pause_on_srm: bool = False
    auto_pause_on_guardrail_breach: bool = True
    max_runtime_hours: float = 336.0
    baseline_rate: float = 0.05
    target_relative_mde: float = 0.10
    demo_mode: bool = False
    database_path: str = "whistle.sqlite3"
    notifications: Notifications = field(default_factory=Notifications)
    experiments: dict[str, ExperimentPolicy] = field(default_factory=dict)

    # ---------------------------------------------------------------- helpers
    @property
    def sdk_api_url(self) -> str:
        return self.api_url

    def policy_for(self, feature_name: str) -> ExperimentPolicy:
        return self.experiments.get(feature_name, ExperimentPolicy())

    def resolved_min_exposures(self, feature_name: str) -> int:
        policy = self.policy_for(feature_name)
        return policy.min_exposures_per_variant or self.min_exposures_per_variant

    def resolved_ship_threshold(self, feature_name: str) -> float:
        policy = self.policy_for(feature_name)
        return policy.ship_chance_to_win or self.ship_chance_to_win

    def resolved_max_runtime(self, feature_name: str) -> float:
        policy = self.policy_for(feature_name)
        return policy.max_runtime_hours or self.max_runtime_hours

    def resolved_auto_pause_guardrail(self, feature_name: str) -> bool:
        policy = self.policy_for(feature_name)
        if policy.auto_pause_on_guardrail_breach is None:
            return self.auto_pause_on_guardrail_breach
        return policy.auto_pause_on_guardrail_breach

    def resolved_baseline(self, feature_name: str) -> float:
        policy = self.policy_for(feature_name)
        return policy.baseline_rate or self.baseline_rate

    def resolved_mde(self, feature_name: str) -> float:
        policy = self.policy_for(feature_name)
        return policy.target_relative_mde or self.target_relative_mde

    def redacted(self) -> dict:
        key = self.api_key or ""
        return {
            "api_url": self.api_url,
            "environment_key": self.environment_key,
            "api_key": (key[:4] + "…" + key[-4:]) if len(key) > 10 else ("set" if key else "unset"),
            "demo_mode": self.demo_mode,
            "poll_seconds": self.poll_seconds,
            "min_exposures_per_variant": self.min_exposures_per_variant,
            "ship_chance_to_win": self.ship_chance_to_win,
            "require_manual_approval": self.require_manual_approval,
            "auto_pause_on_guardrail_breach": self.auto_pause_on_guardrail_breach,
            "experiments": sorted(self.experiments),
        }


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def load_config(path: str | Path | None = None) -> Config:
    """Load policy from ``path`` (default ``whistle.yaml``) and overlay environment variables."""
    cfg = Config()

    candidates = [Path(path)] if path else [Path("whistle.yaml"), Path("whistle.yml")]
    data: dict[str, Any] = {}
    for candidate in candidates:
        if candidate.exists():
            data = _expand(yaml.safe_load(candidate.read_text()) or {})
            break

    fs = data.get("flagsmith", {}) or {}
    cfg.api_url = fs.get("api_url", cfg.api_url)
    cfg.environment_key = fs.get("environment_key", cfg.environment_key)
    cfg.api_key = fs.get("api_key", cfg.api_key)
    cfg.project_id = fs.get("project_id", cfg.project_id)
    cfg.timeout_seconds = float(fs.get("timeout_seconds", cfg.timeout_seconds))

    ref = data.get("referee", {}) or {}
    for key in (
        "poll_seconds",
        "refresh_results_seconds",
        "min_exposures_per_variant",
        "min_conversions_per_variant",
        "srm_p_threshold",
        "ship_chance_to_win",
        "auto_pause_on_srm",
        "auto_pause_on_guardrail_breach",
        "max_runtime_hours",
        "baseline_rate",
        "target_relative_mde",
        "database_path",
    ):
        if key in ref:
            setattr(cfg, key, ref[key])
    cfg.require_manual_approval = _as_bool(ref.get("require_manual_approval"), cfg.require_manual_approval)
    cfg.demo_mode = _as_bool(ref.get("demo_mode"), cfg.demo_mode)

    notes = ref.get("notifications", {}) or {}
    cfg.notifications = Notifications(
        slack_webhook=notes.get("slack_webhook", ""),
        generic_webhook=notes.get("generic_webhook", ""),
    )

    for name, raw in (data.get("experiments", {}) or {}).items():
        raw = raw or {}
        cfg.experiments[name] = ExperimentPolicy(
            control=raw.get("control", "control"),
            weights={k: float(v) for k, v in (raw.get("weights") or {}).items()},
            guardrails=[
                Guardrail(
                    metric=g["metric"],
                    max_relative_increase=float(g.get("max_relative_increase", 0.05)),
                    min_relative_decrease=g.get("min_relative_decrease"),
                    max_absolute_value=g.get("max_absolute_value"),
                )
                for g in (raw.get("guardrails") or [])
            ],
            min_exposures_per_variant=raw.get("min_exposures_per_variant"),
            ship_chance_to_win=raw.get("ship_chance_to_win"),
            auto_ship=_as_bool(raw.get("auto_ship"), False),
            auto_pause_on_guardrail_breach=raw.get("auto_pause_on_guardrail_breach"),
            max_runtime_hours=raw.get("max_runtime_hours"),
            baseline_rate=raw.get("baseline_rate"),
            target_relative_mde=raw.get("target_relative_mde"),
        )

    # Environment overrides win, so containers can be configured without a file.
    cfg.api_url = os.environ.get("FLAGSMITH_API_URL", cfg.api_url)
    cfg.environment_key = os.environ.get("FLAGSMITH_ENVIRONMENT_KEY", cfg.environment_key)
    cfg.api_key = os.environ.get("FLAGSMITH_API_KEY", cfg.api_key)
    cfg.demo_mode = _as_bool(os.environ.get("WHISTLE_DEMO"), cfg.demo_mode)
    cfg.database_path = os.environ.get("WHISTLE_DB", cfg.database_path)
    cfg.poll_seconds = int(os.environ.get("WHISTLE_POLL_SECONDS", cfg.poll_seconds))
    cfg.require_manual_approval = _as_bool(
        os.environ.get("WHISTLE_REQUIRE_APPROVAL"), cfg.require_manual_approval
    )
    if os.environ.get("WHISTLE_SLACK_WEBHOOK"):
        cfg.notifications.slack_webhook = os.environ["WHISTLE_SLACK_WEBHOOK"]
    if os.environ.get("WHISTLE_WEBHOOK"):
        cfg.notifications.generic_webhook = os.environ["WHISTLE_WEBHOOK"]
    if os.environ.get("WHISTLE_PROJECT_ID"):
        cfg.project_id = int(os.environ["WHISTLE_PROJECT_ID"])
    return cfg
