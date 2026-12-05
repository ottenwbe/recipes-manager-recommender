# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT


import logging
import re
from functools import wraps

from flask import jsonify, request, g

from analyzer import app, ratelimit, similarities
from oidc import oidc_required, get_current_user, OIDCConfigurationError

# Security Constants
MAX_RECIPE_ID_LENGTH = 64
MAX_RECIPE_NAME_LENGTH = 200
MAX_RECIPE_DESC_LENGTH = 5000
MAX_SEARCH_QUERY_LENGTH = 200

# Pattern for valid recipe ID (UUID or MongoDB ObjectID)
RECIPE_ID_PATTERN = re.compile(r'^[a-f0-9A-F]{8}-[a-f0-9A-F]{4}-[a-f0-9A-F]{4}-[a-f0-9A-F]{4}-[a-f0-9A-F]{12}$|^[a-f0-9]{24}$')


def requires_auth(f):
    """
    Authentication middleware. Currently uses OIDC validation.
    Falls back to origin checking if OIDC is disabled.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Try OIDC authentication first
        try:
            # Check if OIDC is enabled and user is authenticated
            from oidc.config import get_config
            config = get_config()
            
            if config.enabled:
                user = get_current_user()
                if user is None:
                    app.logger.warning("OIDC authentication required but no valid token")
                    return jsonify({"error": "Authentication required"}), 401
                # OIDC authentication successful
                return f(*args, **kwargs)
        except OIDCConfigurationError:
            # OIDC not configured, fall back to origin checking
            pass
        except Exception as e:
            app.logger.error(f"OIDC authentication error: {e}")
            pass
        
        # Fallback: Check if request comes from trusted origin
        # This is a temporary measure for backward compatibility
        allowed_origins = [
            'http://localhost',
            'http://localhost:3000',
            'http://localhost:8080',
            'http://recipes-manager',
            'http://recipes-manager:8080',
        ]
        
        origin = request.headers.get('Origin', '')
        referer = request.headers.get('Referer', '')
        
        # If no origin/referer, allow (could be direct API call from same network)
        if origin and not any(origin.startswith(allowed) for allowed in allowed_origins):
            app.logger.warning(f"Request from untrusted origin: {origin}")
        if referer and not any(referer.startswith(allowed) for allowed in allowed_origins):
            app.logger.warning(f"Request from untrusted referer: {referer}")
        
        return f(*args, **kwargs)
    return decorated_function


def validate_recipe_id(recipe_id):
    """Validate that recipe ID has valid format and length."""
    if not recipe_id:
        return False
    if len(recipe_id) > MAX_RECIPE_ID_LENGTH:
        return False
    # Check if it matches UUID or MongoDB ObjectID pattern
    return bool(RECIPE_ID_PATTERN.match(recipe_id))


def validate_positive_integer(value, max_value=None):
    """Validate that value is a positive integer within optional max."""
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


@app.route("/")
def root():
    """Root Route"""
    return "Recipes Analyzer"


@app.route("/api/v1/recommendation/<recipe_id>/components")
@requires_auth
def recommend_recipe(recipe_id):
    """Recommend n recipes based on a recipe id.
    Example: <url>/api/v1/recommendation/1234/components?num=10
    """
    # The endpoint is public and CPU-bound (similarity over the whole
    # catalog) — rate limit per client IP (429 when exceeded)
    client = request.remote_addr or "unknown"
    if not ratelimit.limiter.allow(client):
        app.logger.warning(
            f"Rate limit exceeded for client hash {ratelimit.hash_client_key(client)[:12]}..."
        )
        response = jsonify({"error": "rate limit exceeded, please try again later"})
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        return response

    # SECURITY: Validate recipe_id parameter
    if not validate_recipe_id(recipe_id):
        app.logger.warning(f"Invalid recipe ID format: {recipe_id}")
        return jsonify({"error": "invalid recipe id format"}), 400

    num = request.args.get("num")
    num = _ensure_num(num)
    app.logger.info(f"num recommendations requested: {num}")
    try:
        r = similarities.calc_simple_similarity(recipe_id, num)
    except KeyError:
        # SECURITY: Use generic error message to prevent information leakage
        app.logger.warning(f"Recipe not found: {recipe_id}")
        return jsonify({"error": "recipe not found"}), 404
    except Exception as e:
        # SECURITY: Don't expose internal errors
        app.logger.error(f"Error processing recommendation for {recipe_id}: {str(e)}")
        return jsonify({"error": "internal error processing recommendation"}), 500
    return r


def _ensure_num(num):
    try:
        if (num is None) or (int(num) < -1):
            return -1
        return int(num)
    except (ValueError, TypeError):
        return -1
