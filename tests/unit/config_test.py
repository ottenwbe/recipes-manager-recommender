# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Unit tests for the new src/ config module (dataclass + env wiring)."""

import pytest

from recipes_recommender.config import Config

ENV_VARS = [
    "RECOMMENDER_RATE_LIMIT_PER_MINUTE",
    "RECOMMENDER_MAX_TRACKED_CLIENTS",
    "RECOMMENDER_RATE_LIMIT_PEPPER",
    "RECOMMENDER_PROXY_X_FOR",
    "RECOMMENDER_GUNICORN_WORKERS",
    "RECIPE_SERVER",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)


def test_defaults():
    config = Config()
    assert config.server.recipe_server == "localhost:8080"
    assert config.rate_limit.limit_per_minute == 30
    assert config.proxy.x_for == 1
    assert config.version == "0.1.4"


def test_env_overrides_rate_limit_and_server(monkeypatch):
    monkeypatch.setenv("RECOMMENDER_RATE_LIMIT_PER_MINUTE", "99")
    monkeypatch.setenv("RECIPE_SERVER", "recipes.test:9090")
    config = Config()
    assert config.rate_limit.limit_per_minute == 99
    assert config.server.recipe_server == "recipes.test:9090"


def test_env_overrides_proxy(monkeypatch):
    monkeypatch.setenv("RECOMMENDER_PROXY_X_FOR", "2")
    config = Config()
    assert config.proxy.x_for == 2


def test_negative_rate_limit_rejected(monkeypatch):
    monkeypatch.setenv("RECOMMENDER_RATE_LIMIT_PER_MINUTE", "-1")
    with pytest.raises(ValueError):
        Config()


def test_zero_gunicorn_workers_rejected(monkeypatch):
    monkeypatch.setenv("RECOMMENDER_GUNICORN_WORKERS", "0")
    with pytest.raises(ValueError):
        Config()


def test_to_dict_structure():
    config = Config()
    data = config.to_dict()
    assert data["server"]["recipe_server"] == "localhost:8080"
    assert data["rate_limit"]["limit_per_minute"] == 30
    assert data["proxy"]["x_for"] == 1


def test_from_yaml(tmp_path):
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        "server:\n" "  recipe_server: yaml.test:1234\n" "rate_limit:\n" "  limit_per_minute: 7\n"
    )
    config = Config.from_yaml(str(config_file))
    assert config.server.recipe_server == "yaml.test:1234"
    assert config.rate_limit.limit_per_minute == 7
