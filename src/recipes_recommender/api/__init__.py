# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
API Blueprints Module

Contains all Flask blueprints for the application.
"""

from flask import Blueprint

# Create API blueprint
api_bp = Blueprint("api", __name__, url_prefix="/api")

# Import and register versioned blueprints
from recipes_recommender.api.v1 import v1_bp

api_bp.register_blueprint(v1_bp)
