# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Integration tests for the HTTP API (new src/ architecture)."""

import uuid

import pytest
import requests

from recipes_recommender import create_app

RECIPE_A = str(uuid.uuid4())
RECIPE_B = str(uuid.uuid4())
RECIPE_C = str(uuid.uuid4())

CATALOG = {
    "recipes": [
        {"id": RECIPE_A, "components": [{"name": "egg"}, {"name": "milk"}]},
        {"id": RECIPE_B, "components": [{"name": "egg"}, {"name": "flour"}]},
        {"id": RECIPE_C, "components": [{"name": "salt"}]},
    ]
}


@pytest.fixture
def app(monkeypatch):
    # Deterministic config: OIDC off, backend at the default localhost:8080
    monkeypatch.delenv("OIDC_ENABLED", raising=False)
    monkeypatch.delenv("RECIPE_SERVER", raising=False)
    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def test_health_endpoints(client):
    assert client.get("/health").get_json() == {"status": "healthy"}
    assert client.get("/health/ready").get_json() == {"status": "ready"}
    assert client.get("/health/live").get_json() == {"status": "alive"}


def test_recommendation_returns_similar_recipes(client, requests_mock):
    requests_mock.get("http://localhost:8080/api/v1/recipes", json=CATALOG)
    response = client.get(f"/api/v1/recommendation/{RECIPE_A}/components")
    assert response.status_code == 200
    data = response.get_json()
    assert RECIPE_A not in data["recipes"]
    assert set(data["recipes"]) == {RECIPE_B, RECIPE_C}


def test_recommendation_calls_versioned_backend_path(client, requests_mock):
    adapter = requests_mock.get("http://localhost:8080/api/v1/recipes", json=CATALOG)
    client.get(f"/api/v1/recommendation/{RECIPE_A}/components")
    assert adapter.last_request.path == "/api/v1/recipes"


def test_recommendation_respects_num(client, requests_mock):
    requests_mock.get("http://localhost:8080/api/v1/recipes", json=CATALOG)
    response = client.get(f"/api/v1/recommendation/{RECIPE_A}/components?num=1")
    assert response.status_code == 200
    assert len(response.get_json()["recipes"]) == 1


def test_recommendation_invalid_id_returns_400(client):
    response = client.get("/api/v1/recommendation/not-a-valid-id/components")
    assert response.status_code == 400


def test_recommendation_unknown_recipe_returns_404(client, requests_mock):
    requests_mock.get("http://localhost:8080/api/v1/recipes", json=CATALOG)
    missing = str(uuid.uuid4())
    response = client.get(f"/api/v1/recommendation/{missing}/components")
    assert response.status_code == 404


def test_recommendation_backend_failure_returns_500(client, requests_mock):
    requests_mock.get(
        "http://localhost:8080/api/v1/recipes",
        exc=requests.exceptions.ConnectionError("backend down"),
    )
    response = client.get(f"/api/v1/recommendation/{RECIPE_A}/components")
    assert response.status_code == 500
