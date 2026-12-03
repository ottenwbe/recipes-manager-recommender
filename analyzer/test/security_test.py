# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

import pytest
from flask import abort
from requests_mock.mocker import Mocker

from analyzer import RECIPE_CONFIG, app, ratelimit, recipes_client


@app.route("/__test_abort_400")
def _abort_400():
    """Test-only route to exercise the generic HTTP error handler."""
    abort(400)


@pytest.fixture
def client():
    with app.test_client() as client:
        yield client


@pytest.fixture(autouse=True)
def reset_state():
    ratelimit.limiter.reset()
    recipes_client.DEFAULT_CLIENT.clear_cache()
    yield
    ratelimit.limiter.reset()
    recipes_client.DEFAULT_CLIENT.clear_cache()


def _mock_catalog(requests_mock: Mocker, ids=("1",)):
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes", json={"recipes": list(ids)}
    )
    for i in ids:
        requests_mock.get(
            RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{i}",
            json={"id": i, "components": [{"name": "a"}]},
        )


def test_security_headers_present(client):
    result = client.get("/api/v1/recommendation/health")
    assert result.headers["X-Content-Type-Options"] == "nosniff"
    assert result.headers["X-Frame-Options"] == "DENY"
    assert result.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "no-store" in result.headers["Cache-Control"]
    assert (
        result.headers["Permissions-Policy"]
        == "geolocation=(), microphone=(), camera=()"
    )


def test_unknown_route_returns_json_404(client):
    result = client.get("/does/not/exist")
    assert result.status_code == 404
    assert result.is_json
    assert "error" in result.json


def test_unknown_recipe_returns_404(requests_mock: Mocker, client):
    _mock_catalog(requests_mock, ids=("1",))
    result = client.get("/api/v1/recommendation/999/components")
    assert result.status_code == 404
    assert result.json == {"error": "recipe not found"}


def test_overlong_recipe_id_returns_400(client):
    result = client.get("/api/v1/recommendation/" + "x" * 65 + "/components")
    assert result.status_code == 400
    assert result.is_json


def test_rate_limit_returns_429(requests_mock: Mocker, client, monkeypatch):
    _mock_catalog(requests_mock, ids=("1",))
    monkeypatch.setattr(ratelimit, "limiter", ratelimit.RateLimiter(2, 60))

    assert client.get("/api/v1/recommendation/1/components").status_code == 200
    assert client.get("/api/v1/recommendation/1/components").status_code == 200
    result = client.get("/api/v1/recommendation/1/components")
    assert result.status_code == 429
    assert result.json == {"error": "rate limit exceeded, please try again later"}


def test_rate_limiter_sliding_window(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    rl = ratelimit.RateLimiter(2, 60)
    assert rl.allow("a") is True
    assert rl.allow("a") is True
    assert rl.allow("a") is False
    assert rl.allow("b") is True  # other clients unaffected
    now[0] += 61  # window slides
    assert rl.allow("a") is True


def test_ips_are_hashed_not_stored(monkeypatch):
    monkeypatch.setattr(ratelimit, "_PEPPER", b"test-pepper")
    rl = ratelimit.RateLimiter(5, 60)
    rl.allow("192.0.2.1")
    assert "192.0.2.1" not in rl._hits
    assert all("192.0.2.1" not in k for k in rl._hits)
    # deterministic: same IP -> same key, so limiting still works per client
    assert ratelimit.hash_client_key("192.0.2.1") == ratelimit.hash_client_key(
        "192.0.2.1"
    )
    assert ratelimit.hash_client_key("192.0.2.1") != ratelimit.hash_client_key(
        "192.0.2.2"
    )


def test_state_is_swept_after_window(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    rl = ratelimit.RateLimiter(5, 60)
    rl.allow("192.0.2.1")
    assert len(rl._hits) == 1
    now[0] += 61  # one full window later, next allow() triggers a sweep
    rl.allow("192.0.2.2")
    assert (
        "192.0.2.2" in {ratelimit.hash_client_key(k) for k in rl._hits}
        or len(rl._hits) == 1
    )
    # the expired entry for 192.0.2.1 must be gone after the sweep
    assert ratelimit.hash_client_key("192.0.2.1") not in rl._hits


def test_rate_limiter_never_exceeds_client_state_cap(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ratelimit, "MAX_TRACKED_CLIENTS", 2)
    rl = ratelimit.RateLimiter(5, 60)

    assert rl.allow("client-a") is True
    assert rl.allow("client-b") is True
    assert rl.allow("client-c") is False
    assert len(rl._hits) == 2
    assert rl.allow("client-a") is True

    now[0] += 61
    assert rl.allow("client-c") is True
    assert len(rl._hits) == 1


def test_429_carries_retry_after(requests_mock: Mocker, client, monkeypatch):
    _mock_catalog(requests_mock, ids=("1",))
    monkeypatch.setattr(ratelimit, "limiter", ratelimit.RateLimiter(1, 60))
    assert client.get("/api/v1/recommendation/1/components").status_code == 200
    result = client.get("/api/v1/recommendation/1/components")
    assert result.status_code == 429
    assert result.headers.get("Retry-After") == "60"


def test_backend_response_body_is_size_limited(requests_mock: Mocker, monkeypatch):
    monkeypatch.setattr("analyzer.recipes_client.MAX_RESPONSE_BYTES", 16)
    url = RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes"
    requests_mock.get(
        url,
        text='{"recipes":["oversized"]}',
        headers={"Content-Length": "0"},
    )

    result, ok = recipes_client.Client()._get_json(url)

    assert result is None
    assert ok is False


def test_csp_header_present(client):
    result = client.get("/api/v1/recommendation/health")
    assert (
        result.headers["Content-Security-Policy"]
        == "default-src 'none'; frame-ancestors 'none'"
    )


def test_http_errors_are_json_not_html(client):
    # 405 on a known path
    result = client.post("/api/v1/recommendation/health")
    assert result.status_code == 405
    assert result.is_json
    assert "error" in result.json
    # any other HTTP error (here: 400 via a test-only route) is JSON too
    result = client.get("/__test_abort_400")
    assert result.status_code == 400
    assert result.is_json
    assert "error" in result.json


def test_int_env_falls_back_on_garbage(monkeypatch):
    monkeypatch.setenv("RECOMMENDER_TEST_INT", "not-a-number")
    assert ratelimit.int_env("RECOMMENDER_TEST_INT", 42) == 42
    monkeypatch.setenv("RECOMMENDER_TEST_INT", "7")
    assert ratelimit.int_env("RECOMMENDER_TEST_INT", 42) == 7
    monkeypatch.delenv("RECOMMENDER_TEST_INT")
    assert ratelimit.int_env("RECOMMENDER_TEST_INT", 42) == 42


def test_bearer_token_sent_only_when_configured(requests_mock: Mocker, monkeypatch):
    url = RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes"
    requests_mock.get(url, json={"recipes": []})

    monkeypatch.delenv("RECOMMENDER_BACKEND_BEARER_TOKEN", raising=False)
    assert recipes_client._auth_headers() == {}
    recipes_client.Client()._get_json(url)
    assert "Authorization" not in requests_mock.last_request.headers

    monkeypatch.setenv("RECOMMENDER_BACKEND_BEARER_TOKEN", "secret-token-123")
    assert recipes_client._auth_headers() == {
        "Authorization": "Bearer secret-token-123"
    }
    recipes_client.Client()._get_json(url)
    assert (
        requests_mock.last_request.headers["Authorization"] == "Bearer secret-token-123"
    )


def test_new_client_rejected_only_when_cap_full_of_fresh_entries(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ratelimit, "MAX_TRACKED_CLIENTS", 1)
    rl = ratelimit.RateLimiter(5, 60)

    assert rl.allow("client-a") is True
    # cap reached with a fresh entry -> new client is rejected (fail closed)
    assert rl.allow("client-b") is False
    assert rl.allow("client-a") is True  # known client still allowed
    # after the window, the stale entry is swept and new clients pass again
    now[0] += 61
    assert rl.allow("client-b") is True
