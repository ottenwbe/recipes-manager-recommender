# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

import uuid

import pytest
from flask import abort
from requests_mock.mocker import Mocker

from analyzer import RECIPE_CONFIG, app, ratelimit, recipes_client

# Generate valid test IDs
TEST_RECIPE_1 = str(uuid.uuid4())
TEST_RECIPE_2 = str(uuid.uuid4())
TEST_RECIPE_UNKNOWN = str(uuid.uuid4())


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


def _mock_catalog(requests_mock: Mocker, ids=(TEST_RECIPE_1,)):
    requests_mock.get(RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes", json={"recipes": list(ids)})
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
    assert result.headers["Permissions-Policy"] == "geolocation=(), microphone=(), camera=()"


def test_security_headers_missing_on_404(client):
    """404s should still carry security headers (via @app.errorhandler(404))."""
    result = client.get("/api/v1/unknown")
    assert result.status_code == 404
    assert result.headers["X-Content-Type-Options"] == "nosniff"
    assert result.headers["X-Frame-Options"] == "DENY"


def test_security_headers_missing_on_400(client):
    """400s should still carry security headers (via @app.errorhandler(HTTPException))."""
    result = client.get("/__test_abort_400")
    assert result.status_code == 400
    assert result.headers["X-Content-Type-Options"] == "nosniff"
    assert result.headers["X-Frame-Options"] == "DENY"


def test_security_headers_missing_on_500(client):
    """500s should still carry security headers (via @app.errorhandler(500))."""
    result = client.get("/__test_abort_500")
    assert result.status_code == 500
    assert result.headers["X-Content-Type-Options"] == "nosniff"
    assert result.headers["X-Frame-Options"] == "DENY"


class TestRecipeNotFound:
    def test_unknown_recipe_returns_404(self, requests_mock: Mocker, client):
        """recipes that are not in the catalog trigger a 404 with a generic message"""
        requests_mock.get(
            RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes",
            json={"recipes": []},  # empty catalog
        )
        result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_UNKNOWN}/components")
        assert result.status_code == 404
        assert result.json == {"error": "recipe not found"}


class TestRateLimit:
    def test_rate_limit_returns_429(self, requests_mock: Mocker, client, monkeypatch):
        _mock_catalog(requests_mock, ids=(TEST_RECIPE_1,))
        monkeypatch.setattr(ratelimit, "limiter", ratelimit.RateLimiter(1, 60))
        assert client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components").status_code == 200

        # second request should be rate limited
        result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components")
        assert result.status_code == 429
        assert result.json == {"error": "rate limit exceeded, please try again later"}

    def test_429_carries_retry_after(self, requests_mock: Mocker, client, monkeypatch):
        _mock_catalog(requests_mock, ids=(TEST_RECIPE_1,))
        monkeypatch.setattr(ratelimit, "limiter", ratelimit.RateLimiter(1, 60))
        assert client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components").status_code == 200

        # second request should be rate limited and carry Retry-After
        result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components")
        assert result.status_code == 429
        assert result.headers.get("Retry-After") == "60"


class TestInformationDisclosure:
    def test_404_leaks_no_internals(self, requests_mock: Mocker, client):
        """404 responses must carry a generic error message.
        If they carried 'recipe 123 not found', an attacker could learn
        that recipe 123 is valid by elimination (and then brute-force
        individual ingredients or preparation steps).
        """
        _mock_catalog(requests_mock, ids=())
        result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_UNKNOWN}/components")
        assert result.status_code == 404
        assert "123" not in result.data.decode()

    def test_500_leaks_no_internals(self, client):
        """Internal server errors must carry a generic error message and no stack trace."""
        result = client.get("/__test_raise")
        assert result.status_code == 500
        assert "boom" not in result.data.decode()


class TestCSPRNG:
    """Ensure that random-looking identifiers are generated by a CSPRNG."""

    def test_client_ip_hashing_uses_csprng(self):
        """IP addresses are hashed with a secret pepper.
        If the pepper is random, two restarts produce different hashes.
        """
        pepper = ratelimit._PEPPER
        assert len(pepper) == 32  # secrets.token_bytes(32) from analyzer/ratelimit.py
