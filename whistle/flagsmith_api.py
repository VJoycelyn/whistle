"""Thin, typed client for the Flagsmith Management API.

Every call maps to a documented endpoint (verified against the published
OpenAPI schema at ``/api/v1/swagger.json``). Responses are normalised because
Flagsmith returns slightly different envelopes for list, detail, results and
exposures endpoints.
"""

from __future__ import annotations

import logging
from typing import Any, Iterable

import httpx

log = logging.getLogger("whistle.flagsmith")


class FlagsmithError(RuntimeError):
    """Raised when Flagsmith returns an error we cannot recover from."""

    def __init__(self, message: str, status_code: int | None = None, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class FlagsmithClient:
    def __init__(
        self,
        api_url: str,
        api_key: str,
        environment_key: str,
        timeout: float = 20.0,
        client: httpx.Client | None = None,
    ):
        self.api_url = api_url.rstrip("/") + "/"
        self.api_key = api_key
        self.environment_key = environment_key
        self._client = client or httpx.Client(timeout=timeout, follow_redirects=True)

    # ------------------------------------------------------------------ http
    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Api-Key {self.api_key}"
        return headers

    def _url(self, path: str) -> str:
        path = path.lstrip("/")
        if path.startswith("api/v1/"):
            base = self.api_url.split("/api/v1/")[0]
            return f"{base}/{path}"
        return f"{self.api_url}{path}"

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = self._url(path)
        try:
            response = self._client.request(method, url, headers=self._headers(), **kwargs)
        except httpx.HTTPError as exc:  # pragma: no cover - network failure path
            raise FlagsmithError(f"{method} {url} failed: {exc}") from exc
        if response.status_code >= 400:
            raise FlagsmithError(
                f"{method} {url} -> {response.status_code}: {response.text[:500]}",
                status_code=response.status_code,
                body=response.text[:2000],
            )
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError:
            return response.text

    def get(self, path: str, params: dict | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, json: Any | None = None) -> Any:
        return self.request("POST", path, json=json)

    def patch(self, path: str, json: Any) -> Any:
        return self.request("PATCH", path, json=json)

    def delete(self, path: str) -> Any:
        return self.request("DELETE", path)

    def close(self) -> None:
        self._client.close()

    # --------------------------------------------------------------- helpers
    def _env(self, suffix: str) -> str:
        return f"environments/{self.environment_key}/{suffix.lstrip('/')}"

    @staticmethod
    def _paginate(payload: Any) -> list[dict]:
        if payload is None:
            return []
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            for key in ("results", "data", "experiments", "items"):
                value = payload.get(key)
                if isinstance(value, list):
                    return value
        return []

    def list_all(self, path: str, params: dict | None = None, max_pages: int = 20) -> list[dict]:
        """Walk ``next`` links until exhausted."""
        items: list[dict] = []
        params = dict(params or {})
        params.setdefault("page_size", 100)
        url: str | None = path
        pages = 0
        while url and pages < max_pages:
            payload = self.get(url, params=params if pages == 0 else None)
            items.extend(self._paginate(payload))
            nxt = payload.get("next") if isinstance(payload, dict) else None
            if nxt:
                # ``next`` is absolute; strip the API prefix so _url handles it.
                url = nxt
                if "/api/v1/" in nxt:
                    url = nxt.split("/api/v1/", 1)[1]
            else:
                url = None
            pages += 1
        return items

    # ----------------------------------------------------------- experiments
    def list_experiments(self) -> list[dict]:
        return self.list_all(self._env("experiments/"))

    def get_experiment(self, experiment_id: int) -> dict:
        return self.get(self._env(f"experiments/{experiment_id}/"))

    def get_results(self, experiment_id: int, refresh: bool = False) -> dict:
        if refresh:
            try:
                self.post(self._env(f"experiments/{experiment_id}/results/refresh/"))
            except FlagsmithError as exc:
                # Refresh is rate limited to once every five minutes; a 429 is fine.
                if exc.status_code not in (409, 429, 400):
                    raise
                log.info("results refresh skipped for %s: %s", experiment_id, exc)
        return self.get(self._env(f"experiments/{experiment_id}/results/")) or {}

    def get_exposures(self, experiment_id: int, refresh: bool = False) -> dict:
        if refresh:
            try:
                self.post(self._env(f"experiments/{experiment_id}/exposures/refresh/"))
            except FlagsmithError as exc:
                if exc.status_code not in (409, 429, 400):
                    raise
                log.info("exposures refresh skipped for %s: %s", experiment_id, exc)
        return self.get(self._env(f"experiments/{experiment_id}/exposures/")) or {}

    def batch_results(self) -> Any:
        return self.get(self._env("experiments/results/"))

    def start_experiment(self, experiment_id: int) -> dict:
        return self.post(self._env(f"experiments/{experiment_id}/start/")) or {}

    def pause_experiment(self, experiment_id: int) -> dict:
        return self.post(self._env(f"experiments/{experiment_id}/pause/")) or {}

    def complete_experiment(self, experiment_id: int) -> dict:
        return self.post(self._env(f"experiments/{experiment_id}/complete/")) or {}

    def update_rollout(self, experiment_id: int, payload: dict) -> dict:
        return self.patch(self._env(f"experiments/{experiment_id}/rollout/"), payload) or {}

    def warehouse_connections(self) -> list[dict]:
        return self._paginate(self.get(self._env("warehouse-connections/")))

    # ---------------------------------------------------------------- metrics
    def list_metrics(self) -> list[dict]:
        return self.list_all(self._env("experiment-metrics/"))

    def create_metric(self, name: str, event: str, aggregation: str = "occurrence",
                      direction: str = "up") -> dict:
        return self.post(
            self._env("experiment-metrics/"),
            {
                "name": name,
                "aggregation": aggregation,
                "direction": direction,
                "definition": {"version": 1, "event": event},
            },
        )

    def create_experiment(
        self,
        feature_id: int,
        name: str,
        hypothesis: str,
        metric_ids: Iterable[int],
        rollout_percentage: float = 100,
        control_value: str = "control",
        variant_allocations: dict[int, float] | None = None,
    ) -> dict:
        return self.post(
            self._env("experiments/"),
            {
                "feature": feature_id,
                "name": name,
                "hypothesis": hypothesis,
                "metrics": [
                    {"metric": mid, "expected_direction": "increase"} for mid in metric_ids
                ],
                "experiment_rollout": {
                    "enabled": True,
                    "rollout_percentage": rollout_percentage,
                    "feature_state_value": {"type": "string", "value": control_value},
                    "multivariate_feature_state_values": [
                        {
                            "multivariate_feature_option": option,
                            "percentage_allocation": allocation,
                        }
                        for option, allocation in (variant_allocations or {}).items()
                    ],
                },
            },
        )

    # ---------------------------------------------------------------- features
    def get_feature(self, feature_id: int) -> dict:
        return self.get(f"environments/{self.environment_key}/features/{feature_id}/") or {}

    def list_feature_states(self, feature_id: int | None = None) -> list[dict]:
        params = {"feature": feature_id} if feature_id else None
        return self.list_all(self._env("featurestates/"), params=params)

    def patch_feature_state(self, state_id: int, payload: dict) -> dict:
        return self.patch(self._env(f"featurestates/{state_id}/"), payload) or {}

    def mv_options(self, project_id: int, feature_id: int) -> list[dict]:
        return self._paginate(
            self.get(f"projects/{project_id}/features/{feature_id}/mv-options/")
        )

    def create_mv_option(self, project_id: int, feature_id: int, key: str, value: str) -> dict:
        return self.post(
            f"projects/{project_id}/features/{feature_id}/mv-options/",
            {"type": "unicode", "string_value": value, "key": key,
             "default_percentage_allocation": 0, "feature": feature_id},
        )

    def delete_mv_option(self, project_id: int, feature_id: int, option_id: int) -> None:
        self.delete(f"projects/{project_id}/features/{feature_id}/mv-options/{option_id}/")

    def promote_variant(
        self,
        feature_id: int,
        variant_key: str,
        variant_value: str,
        option_id: int | None,
    ) -> dict:
        """Roll the winning variation out to 100% of identities, in place.

        Keeps the same flag (and therefore the same experiment history) and
        leaves the losing variations at zero allocation.
        """
        states = self.list_feature_states(feature_id)
        environment_states = [s for s in states if s.get("identity") is None and s.get("feature_segment") is None]
        if not environment_states:
            raise FlagsmithError(f"no environment feature state for feature {feature_id}")
        state = environment_states[0]

        mv_values = []
        for existing in state.get("multivariate_feature_state_values") or []:
            option = existing.get("multivariate_feature_option")
            mv_values.append(
                {
                    "id": existing.get("id"),
                    "multivariate_feature_option": option,
                    "percentage_allocation": 100 if option == option_id else 0,
                }
            )

        payload = {
            "enabled": True,
            "feature_state_value": {"type": "unicode", "string_value": variant_value},
            "multivariate_feature_state_values": mv_values,
        }
        updated = self.patch_feature_state(state["id"], payload)
        return {
            "feature_state_id": state["id"],
            "variant_key": variant_key,
            "variant_value": variant_value,
            "payload": payload,
            "response": updated if isinstance(updated, dict) else None,
        }

    def rollback_variant(self, feature_id: int, control_value: str) -> dict:
        states = self.list_feature_states(feature_id)
        environment_states = [s for s in states if s.get("identity") is None and s.get("feature_segment") is None]
        if not environment_states:
            raise FlagsmithError(f"no environment feature state for feature {feature_id}")
        state = environment_states[0]
        mv_values = [
            {
                "id": existing.get("id"),
                "multivariate_feature_option": existing.get("multivariate_feature_option"),
                "percentage_allocation": 0,
            }
            for existing in state.get("multivariate_feature_state_values") or []
        ]
        return self.patch_feature_state(
            state["id"],
            {
                "enabled": True,
                "feature_state_value": {"type": "unicode", "string_value": control_value},
                "multivariate_feature_state_values": mv_values,
            },
        ) or {}

    # ------------------------------------------------------------------ health
    def ping(self) -> dict:
        """Cheap authenticated call used by ``whistle doctor``."""
        info: dict[str, Any] = {"api_url": self.api_url}
        try:
            experiments = self.list_experiments()
            info["experiments"] = len(experiments)
        except FlagsmithError as exc:
            info["experiments_error"] = str(exc)
        try:
            connections = self.warehouse_connections()
            info["warehouse_connections"] = len(connections)
            info["warehouse_ok"] = bool(connections)
        except FlagsmithError as exc:
            info["warehouse_error"] = str(exc)
        return info
