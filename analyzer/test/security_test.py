# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

import pytest
from requests_mock.mocker import Mocker

from analyzer import RECIPE_CONFIG, app, ratelimit, recipes_client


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
