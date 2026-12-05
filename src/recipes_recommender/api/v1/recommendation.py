# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Recommendation Endpoints

Provides recipe recommendation endpoints.
"""

import logging
import re
from functools import wraps
from typing import Optional, Any, Dict

from flask import Blueprint, jsonify, request, current_app

# Security Constants
MAX_RECIPE_ID_LENGTH = 64
MAX_RECIPE_NAME_LENGTH = 200
MAX_RECIPE_DESC_LENGTH = 5000
MAX_SEARCH_QUERY_LENGTH = 200

# Pattern for valid recipe ID (UUID or MongoDB ObjectID)
RECIPE_ID_PATTERN = re.compile(
    r"^[a-f0-9A-F]{8}-[a-f0-9A-F]{4}-[a-f0-9A-F]{4}-[a-f0-9A-F]{4}-[a-f0-9A-F]{12}$|^[a-f0-9]{24}$"
)

# Create blueprint
bp = Blueprint("recommendation", __name__, url_prefix="/recommendation")


def validate_recipe_id(recipe_id: Optional[str]) -> bool:
    """
    Validate that recipe ID has valid format and length.

    Args:
        recipe_id: Recipe ID to validate.

    Returns:
        True if valid, False otherwise.
    """
    if not recipe_id:
        return False
    if len(recipe_id) > MAX_RECIPE_ID_LENGTH:
        return False
    # Check if it matches UUID or MongoDB ObjectID pattern
    return bool(RECIPE_ID_PATTERN.match(recipe_id))


def validate_positive_integer(value: Any, max_value: Optional[int] = None) -> tuple[bool, str]:
    """
    Validate that value is a positive integer within optional max.

    Args:
        value: Value to validate.
        max_value: Optional maximum value.

    Returns:
        Tuple of (is_valid, error_message).
    """
    if value is None:
        return False, "value is required"
    try:
        val = int(value)
        if val <= 0:
            return False, "value must be positive"
        if max_value is not None and val > max_value:
            return False, f"value must be at most {max_value}"
        return True, ""
    except (ValueError, TypeError):
        return False, "value must be an integer"


def _ensure_num(num: Optional[str]) -> int:
    """
    Ensure num is a valid integer, return -1 if invalid.

    Args:
        num: String to convert to int.

    Returns:
        Integer value, or -1 if invalid.
    """
    try:
        if num is None or int(num) < -1:
            return -1
        return int(num)
    except (ValueError, TypeError):
        return -1


# Import the legacy requires_auth for backwards compatibility
try:
    from recipes_recommender.api.middleware.auth import requires_auth
except ImportError:
    # Fallback if auth middleware not available
    from functools import wraps

    def requires_auth(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            return f(*args, **kwargs)

        return decorated


@bp.route("/<recipe_id>/components", methods=["GET"])
@requires_auth
def recommend_recipe(recipe_id: str):
    """
    Recommend recipes based on a recipe ID.

    This endpoint calculates similarity scores for a given recipe and returns
    recommendations based on the most similar recipes.

    Args:
        recipe_id: The ID of the recipe to get recommendations for.

    Query Parameters:
        num: Number of recommendations to return (default: -1, which uses service default).

    Returns:
        JSON response with recipe recommendations.

    Status Codes:
        200: Success
        400: Invalid recipe ID format
        404: Recipe not found
        429: Rate limit exceeded
    """
    # Validate recipe_id parameter
    if not validate_recipe_id(recipe_id):
        current_app.logger.warning(f"Invalid recipe ID format: {recipe_id}")
        return jsonify({"error": "invalid recipe id format"}), 400

    # Get num parameter
    num = request.args.get("num")
    num = _ensure_num(num)
    current_app.logger.info(f"num recommendations requested: {num}")

    try:
        # Use service layer
        similarity_service = getattr(current_app, "similarity_service", None)
        if similarity_service is None:
            current_app.logger.error("Similarity service not initialized")
            return jsonify({"error": "service not available"}), 500

        r = similarity_service.calc_simple_similarity(recipe_id, num)

        return r

    except KeyError:
        # SECURITY: Use generic error message to prevent information leakage
        current_app.logger.warning(f"Recipe not found: {recipe_id}")
        return jsonify({"error": "recipe not found"}), 404
    except Exception as e:
        # SECURITY: Don't expose internal errors
        current_app.logger.error(f"Error processing recommendation for {recipe_id}: {str(e)}")
        return jsonify({"error": "internal error processing recommendation"}), 500
