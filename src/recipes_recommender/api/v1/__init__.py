# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
API Version 1 Module

Contains all v1 endpoints.
"""

from flask import Blueprint

# Create v1 blueprint
v1_bp = Blueprint("v1", __name__, url_prefix="/v1")

# Import and register v1 blueprints
from recipes_recommender.api.v1 import recommendation

v1_bp.register_blueprint(recommendation.bp)
