import json

import httpx
import pytest

from whistle.flagsmith_api import FlagsmithClient, FlagsmithError


def make_client(handler, api_url="http://flagsmith.local/api/v1/"):
    transport = httpx.MockTransport(handler)
    http = httpx.Client(transport=transport)
    return FlagsmithClient(api_url, "secret-key", "env-key", client=http)


def test_sends_api_key_header_and_builds_url():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"count": 0, "results": []})

    client = make_client(handler)
    assert client.list_experiments() == []
    assert seen["url"] == "http://flagsmith.local/api/v1/environments/env-key/experiments/?page_size=100"
    assert seen["auth"] == "Api-Key secret-key"


def test_pagination_follows_next_links():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "page=2" in str(request.url) or "cursor" in str(request.url):
            return httpx.Response(200, json={"count": 2, "next": None, "results": [{"id": 2}]})
        return httpx.Response(
            200,
            json={
                "count": 2,
                "next": "http://flagsmith.local/api/v1/environments/env-key/experiments/?page=2",
                "results": [{"id": 1}],
            },
        )

    client = make_client(handler)
    assert [e["id"] for e in client.list_experiments()] == [1, 2]
    assert len(calls) == 2


def test_errors_raise_with_status():
    client = make_client(lambda request: httpx.Response(401, json={"detail": "bad key"}))
    with pytest.raises(FlagsmithError) as excinfo:
        client.list_experiments()
    assert excinfo.value.status_code == 401


def test_results_refresh_ignores_rate_limit():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if request.method == "POST":
            return httpx.Response(429, json={"detail": "too soon"})
        return httpx.Response(200, json={"variants": [], "statistics": {}})

    client = make_client(handler)
    payload = client.get_results(5, refresh=True)
    assert payload["variants"] == []
    assert [c[0] for c in calls] == ["POST", "GET"]


def test_promote_variant_sets_winner_to_100_percent():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "GET" and url.endswith("/featurestates/?feature=42&page_size=100"):
            return httpx.Response(200, json={"results": [
                {"id": 900, "feature": 42, "identity": None, "feature_segment": None,
                 "multivariate_feature_state_values": [
                     {"id": 1, "multivariate_feature_option": 7001, "percentage_allocation": 50},
                     {"id": 2, "multivariate_feature_option": 7002, "percentage_allocation": 50},
                 ]},
            ]})
        if request.method == "PATCH":
            captured["body"] = json.loads(request.content)
            captured["url"] = url
            return httpx.Response(200, json={"id": 900})
        return httpx.Response(404, json={"detail": "unexpected"})

    client = make_client(handler)
    result = client.promote_variant(42, "show-paypal", "show-paypal", 7002)

    assert result["feature_state_id"] == 900
    allocations = {v["multivariate_feature_option"]: v["percentage_allocation"]
                   for v in captured["body"]["multivariate_feature_state_values"]}
    assert allocations == {7001: 0, 7002: 100}
    assert captured["body"]["feature_state_value"] == {"type": "unicode", "string_value": "show-paypal"}
    assert captured["body"]["enabled"] is True
    assert captured["url"].endswith("/environments/env-key/featurestates/900/")


def test_rollback_zeroes_all_allocations():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"results": [
                {"id": 900, "identity": None, "feature_segment": None,
                 "multivariate_feature_state_values": [
                     {"id": 2, "multivariate_feature_option": 7002, "percentage_allocation": 100}]},
            ]})
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={})

    client = make_client(handler)
    client.rollback_variant(42, "control")
    assert captured["body"]["feature_state_value"]["string_value"] == "control"
    assert captured["body"]["multivariate_feature_state_values"][0]["percentage_allocation"] == 0


def test_create_experiment_payload_matches_documented_shape():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(201, json={"id": 11})

    client = make_client(handler)
    client.create_experiment(
        feature_id=42,
        name="PayPal",
        hypothesis="lifts checkout",
        metric_ids=[3],
        rollout_percentage=50,
        control_value="control",
        variant_allocations={7002: 50},
    )
    body = captured["body"]
    assert body["feature"] == 42
    assert body["metrics"] == [{"metric": 3, "expected_direction": "increase"}]
    rollout = body["experiment_rollout"]
    assert rollout["rollout_percentage"] == 50
    assert rollout["feature_state_value"] == {"type": "string", "value": "control"}
    assert rollout["multivariate_feature_state_values"] == [
        {"multivariate_feature_option": 7002, "percentage_allocation": 50}
    ]


def test_metric_definition_event_name_is_passed_through():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(201, json={"id": 1})

    client = make_client(handler)
    client.create_metric("Checkout Completion", "checkout_completed")
    assert captured["body"]["definition"] == {"version": 1, "event": "checkout_completed"}
    assert captured["body"]["aggregation"] == "occurrence"


def test_ping_reports_warehouse_state():
    def handler(request: httpx.Request) -> httpx.Response:
        if "warehouse-connections" in str(request.url):
            return httpx.Response(200, json={"results": [{"id": 1}]})
        return httpx.Response(200, json={"results": [{"id": 1}, {"id": 2}]})

    client = make_client(handler)
    info = client.ping()
    assert info["experiments"] == 2
    assert info["warehouse_ok"] is True
