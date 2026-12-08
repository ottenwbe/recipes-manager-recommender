# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Unit tests for the SimilarityService (new src/ architecture)."""

import pytest

from recipes_recommender.services.similarity import SimilarityService


class StubRecipesClient:
    """Minimal stand-in for RecipesClient backed by an in-memory catalog."""

    def __init__(self, recipes):
        self._recipes = recipes
        self.calls = []

    def get_all_recipes(self):
        self.calls.append("get_all_recipes")
        return self._recipes

    def get_recipe(self, recipe_id):
        for recipe in self._recipes:
            if str(recipe.get("id")) == str(recipe_id):
                return recipe
        raise KeyError(recipe_id)


@pytest.fixture
def catalog():
    return [
        {"id": "r1", "components": [{"name": "egg"}, {"name": "milk"}, {"name": "flour"}]},
        {"id": "r2", "components": [{"name": "egg"}, {"name": "milk"}]},
        {"id": "r3", "components": [{"name": "salt"}, {"name": "pepper"}]},
    ]


@pytest.fixture
def service(catalog):
    return SimilarityService(recipes_client=StubRecipesClient(catalog))


def test_calc_simple_similarity_returns_ids_excluding_self(service):
    result = service.calc_simple_similarity("r1", num=-1)
    assert set(result["recipes"]) == {"r2", "r3"}
    assert "r1" not in result["recipes"]


def test_similarity_orders_by_score(service):
    result = service.calc_simple_similarity("r1", num=-1)
    # r2 shares egg+milk with r1 -> higher score than r3 (no overlap)
    assert result["recipes"][0] == "r2"
    assert result["recipes"][1] == "r3"


def test_recommend_returns_plain_id_list(service):
    # Regression: recommend() used to iterate/slice the dict returned by
    # calc_simple_similarity and raised TypeError
    result = service.recommend("r1", num=-1)
    assert isinstance(result, list)
    assert set(result) == {"r2", "r3"}


def test_recommend_num_minus_one_returns_all(service):
    assert len(service.recommend("r1", num=-1)) == 2


def test_recommend_num_limits_results(service):
    result = service.recommend("r1", num=1)
    assert len(result) == 1
    assert result[0] == "r2"


def test_recommend_min_similarity_filters(service):
    # r2 score: 2/3 (egg, milk shared; flour only in r1) -> above threshold
    # r3 score: 0 -> below threshold
    result = service.recommend("r1", num=-1, min_similarity=0.5)
    assert result == ["r2"]


def test_recommend_unknown_recipe_raises(service):
    with pytest.raises(KeyError):
        service.recommend("does-not-exist")


def test_calc_simple_similarity_unknown_recipe_raises(service):
    with pytest.raises(KeyError):
        service.calc_simple_similarity("does-not-exist")


def test_malformed_recipes_are_skipped(catalog):
    catalog.append({"id": "broken"})  # no "components" key
    service = SimilarityService(recipes_client=StubRecipesClient(catalog))
    result = service.calc_simple_similarity("r1", num=-1)
    assert "broken" not in result["recipes"]


def test_get_recipe_vector_uses_client_fields(catalog):
    catalog[0]["calories"] = 350
    catalog[0]["prepTime"] = 10
    catalog[0]["cookTime"] = 20
    service = SimilarityService(recipes_client=StubRecipesClient(catalog))
    assert service.get_recipe_vector("r1") == [350.0, 10.0, 20.0]
