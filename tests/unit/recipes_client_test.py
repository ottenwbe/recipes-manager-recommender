# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Unit tests for the new recipes_recommender RecipesClient."""

import pytest
import requests

from recipes_recommender.clients.recipes import RecipesClient

BASE = "http://backend.test:8080"


@pytest.fixture
def client():
    return RecipesClient(base_url=BASE)


def test_base_url_gets_protocol_prefix():
    c = RecipesClient(base_url="backend.test:8080")
    assert c.base_url == "http://backend.test:8080"


def test_get_recipe_uses_versioned_api_path(client, requests_mock):
    # Regression: the client must call the versioned /api/v1 endpoints
    requests_mock.get(f"{BASE}/api/v1/recipes/abc-123", json={"id": "abc-123"})
    data = client.get_recipe("abc-123")
    assert data == {"id": "abc-123"}
    assert requests_mock.last_request.path == "/api/v1/recipes/abc-123"


def test_get_recipe_not_found_raises_key_error(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes/missing", status_code=404)
    with pytest.raises(KeyError):
        client.get_recipe("missing")


def test_get_recipe_http_error_propagates(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes/boom", status_code=500)
    with pytest.raises(requests.exceptions.HTTPError):
        client.get_recipe("boom")


def test_get_recipes_sends_params_and_unwraps_payload(client, requests_mock):
    requests_mock.get(
        f"{BASE}/api/v1/recipes",
        json={"recipes": [{"id": "1"}, {"id": "2"}], "count": 2},
    )
    result = client.get_recipes(limit=2, offset=5)
    assert result == [{"id": "1"}, {"id": "2"}]
    assert requests_mock.last_request.qs == {"limit": ["2"], "offset": ["5"]}


def test_get_recipes_falls_back_to_raw_payload(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes", json=[{"id": "1"}])
    result = client.get_recipes()
    assert result == [{"id": "1"}]


def test_search_recipes_uses_versioned_path(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes/search", json={"recipes": [{"id": "1"}]})
    result = client.search_recipes("pasta", limit=3, offset=1)
    assert result == [{"id": "1"}]
    assert requests_mock.last_request.qs == {"q": ["pasta"], "limit": ["3"], "offset": ["1"]}


def test_get_recipe_count(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes/count", json={"count": 42})
    assert client.get_recipe_count() == 42


def test_get_recipe_count_defaults_to_zero(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes/count", json={})
    assert client.get_recipe_count() == 0


def test_get_all_recipes_uses_large_limit(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes", json={"recipes": []})
    client.get_all_recipes()
    assert requests_mock.last_request.qs["limit"] == ["10000"]


def test_get_recipe_by_id_is_alias(client, requests_mock):
    requests_mock.get(f"{BASE}/api/v1/recipes/alias", json={"id": "alias"})
    assert client.get_recipe_by_id("alias") == {"id": "alias"}
