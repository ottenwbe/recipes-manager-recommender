import os
import tempfile
import uuid

import pytest

from requests_mock.mocker import Mocker

from analyzer import RECIPE_CONFIG, app, recipes_client

# Generate valid test IDs
TEST_RECIPE_1 = str(uuid.uuid4())
TEST_RECIPE_2 = str(uuid.uuid4())
TEST_RECIPE_3 = str(uuid.uuid4())
TEST_RECIPE_4 = str(uuid.uuid4())
TEST_RECIPE_5 = str(uuid.uuid4())


@pytest.fixture
def client():
    with app.test_client() as client:
        yield client


@pytest.fixture(autouse=True)
def clear_recipe_cache():
    recipes_client.DEFAULT_CLIENT.clear_cache()
    yield
    recipes_client.DEFAULT_CLIENT.clear_cache()


def test_root(client):
    """Test /"""

    result = client.get("/")
    assert b"Recipes Analyzer" in result.data


def test_similarity_simple(requests_mock: Mocker, client):
    """Test recommendation"""
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes",
        json={"recipes": [TEST_RECIPE_1, TEST_RECIPE_2]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_1}",
        json={"id": TEST_RECIPE_1, "components": [{"name": "a"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_2}",
        json={"id": TEST_RECIPE_2, "components": [{"name": "a"}, {"name": "b"}]},
    )

    result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components")

    assert {"recipes": [TEST_RECIPE_2]} == result.json


def test_similarity_num(requests_mock: Mocker, client):
    """Test recommendation with num parameter"""
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes",
        json={
            "recipes": [TEST_RECIPE_1, TEST_RECIPE_2, TEST_RECIPE_3, TEST_RECIPE_4, TEST_RECIPE_5]
        },
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_1}",
        json={"id": TEST_RECIPE_1, "components": [{"name": "a"}, {"name": "b"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_2}",
        json={"id": TEST_RECIPE_2, "components": [{"name": "a"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_3}",
        json={"id": TEST_RECIPE_3, "components": [{"name": "a"}, {"name": "d"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_4}",
        json={"id": TEST_RECIPE_4, "components": [{"name": "e"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_5}",
        json={"id": TEST_RECIPE_5, "components": [{"name": "a"}, {"name": "b"}, {"name": "c"}]},
    )

    result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components?num=2")

    assert {"recipes": [TEST_RECIPE_5, TEST_RECIPE_2]} == result.json


def test_similarity_empty_component(requests_mock: Mocker, client):
    """Test recommendation with empty components"""
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes",
        json={"recipes": [TEST_RECIPE_1, TEST_RECIPE_2]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_1}",
        json={"id": TEST_RECIPE_1, "components": [{"name": "a"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_2}",
        json={"id": TEST_RECIPE_2, "components": []},
    )

    result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components")

    assert {"recipes": [TEST_RECIPE_2]} == result.json


def test_similarity_reuses_recipe_catalog_between_requests(requests_mock: Mocker, client):
    """Test that recipe catalog is reused between requests"""
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + "/api/v1/recipes",
        json={"recipes": [TEST_RECIPE_1, TEST_RECIPE_2]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_1}",
        json={"id": TEST_RECIPE_1, "components": [{"name": "a"}]},
    )
    requests_mock.get(
        RECIPE_CONFIG.RECIPE_SERVER + f"/api/v1/recipes/{TEST_RECIPE_2}",
        json={"id": TEST_RECIPE_2, "components": [{"name": "a"}, {"name": "b"}]},
    )

    first_result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components")
    second_result = client.get(f"/api/v1/recommendation/{TEST_RECIPE_1}/components")

    assert {"recipes": [TEST_RECIPE_2]} == first_result.json
    assert {"recipes": [TEST_RECIPE_2]} == second_result.json
    assert requests_mock.call_count == 3
