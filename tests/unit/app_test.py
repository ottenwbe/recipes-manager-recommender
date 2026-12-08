# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Unit tests for the application factory and lazy app resolution."""

from flask import Flask

import recipes_recommender
from recipes_recommender import create_app


def test_create_app_returns_flask_instance():
    app = create_app()
    assert isinstance(app, Flask)


def test_health_endpoints_respond():
    app = create_app()
    client = app.test_client()
    assert client.get("/health").status_code == 200
    assert client.get("/health/ready").status_code == 200
    assert client.get("/health/live").status_code == 200


def test_recommendation_route_is_registered():
    app = create_app()
    rules = {rule.rule for rule in app.url_map.iter_rules()}
    assert "/api/v1/recommendation/<recipe_id>/components" in rules


def test_module_import_does_not_construct_app():
    # Importing recipes_recommender.app must not create a Flask instance at
    # module level; `app` is resolved lazily via PEP 562 __getattr__.
    import recipes_recommender.app as app_module

    module_values = list(vars(app_module).values())
    assert not any(isinstance(value, Flask) for value in module_values)


def test_module_app_attribute_resolves_lazily():
    # The gunicorn entry point `recipes_recommender.app:app` relies on this
    import recipes_recommender.app as app_module

    assert isinstance(app_module.app, Flask)


def test_package_namespace_exposes_submodule_not_instance():
    # After `import recipes_recommender`, the package namespace exposes the
    # submodule (not a pre-built Flask instance)
    assert not isinstance(getattr(recipes_recommender, "app", None), Flask)
