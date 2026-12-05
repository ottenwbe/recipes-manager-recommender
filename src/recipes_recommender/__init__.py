# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Recipes Recommender Service

A Flask-based microservice for recipe recommendations and similarity calculations.
"""

__version__ = "0.1.4"
__author__ = "Beate Ottenwälder"
__license__ = "MIT"

# Import for backwards compatibility
from recipes_recommender.app import create_app


def __getattr__(name: str):
    # Lazy attribute access (PEP 562) so that importing the package does not
    # construct the Flask app, while still allowing `from recipes_recommender import app`
    # and `flask --app recipes_recommender` to resolve to an instance.
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | {"app", "create_app"})
