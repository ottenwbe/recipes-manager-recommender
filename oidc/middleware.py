# OIDC Middleware for Flask
#
# SPDX-License-Identifier: MIT

"""
Flask middleware for OIDC authentication.

Provides decorators and middleware for protecting Flask routes
with OIDC token validation.
"""

import functools
import logging
from typing import Optional, Callable, Any, Dict
from flask import Flask, request, g, jsonify

from oidc.config import OIDCConfig, get_config
from oidc.validator import OIDCValidator, UserInfo, get_validator
from oidc.exceptions import OIDCTokenError, OIDCConfigurationError

logger = logging.getLogger(__name__)


# Request context keys
OIDC_USER_CONTEXT_KEY = "oidc_user"
OIDC_TOKEN_CONTEXT_KEY = "oidc_token"
OIDC_CLAIMS_CONTEXT_KEY = "oidc_claims"


class OIDCMiddleware:
    """
    OIDC authentication middleware for Flask.

    This middleware validates OIDC tokens from the Authorization header
    and makes user information available in the Flask request context.
    """

    def __init__(
        self,
        app: Optional[Flask] = None,
        config: Optional[OIDCConfig] = None,
        validator: Optional[OIDCValidator] = None,
    ):
        """
        Initialize middleware.

        Args:
            app: Flask application (optional, can be set later with init_app)
            config: OIDC configuration (uses global config if not provided)
            validator: OIDC validator (uses global validator if not provided)
        """
        self.app = app
        self.config = config or get_config()
        self.validator = validator or get_validator()

        if app is not None:
            self.init_app(app)

    def init_app(self, app: Flask) -> None:
        """
        Initialize middleware with Flask app.

        Args:
            app: Flask application
        """
        self.app = app

        # Configure app
        if not hasattr(app, "extensions"):
            app.extensions = {}
        app.extensions["oidc"] = self

        # Add before_request handler for automatic token validation
        @app.before_request
        def before_request():
            """Validate OIDC token before each request."""
            if not self.config.enabled:
                return

            # Skip OIDC validation for health check endpoints
            if self._is_health_check(request.path):
                return

            # Extract token from Authorization header
            token = self._extract_token()
            if not token:
                # No token provided - this will be handled by oidc_required
                return

            # Validate and verify token (includes signature verification)
            try:
                user_info = self.validator.validate_and_verify(token)

                # Store in request context
                g.oidc_user = user_info
                g.oidc_token = token

                logger.debug(f"OIDC authentication successful for user: {user_info.user_id}")

            except OIDCTokenError as e:
                logger.warning(f"OIDC token validation failed: {e}")
                # Don't set user info, oidc_required will handle this
            except Exception as e:
                logger.error(f"Unexpected OIDC error: {e}")
                # Don't set user info, oidc_required will handle this

    def _is_health_check(self, path: str) -> bool:
        """Check if request is a health check."""
        health_check_paths = [
            "/health",
            "/health/",
            "/health/ready",
            "/health/live",
            "/healthz",
            "/status",
            "/ping",
        ]
        return path in health_check_paths

    def _extract_token(self) -> Optional[str]:
        """Extract token from Authorization header."""
        auth_header = request.headers.get("Authorization")
        if not auth_header:
            return None

        # Check for Bearer token
        if auth_header.lower().startswith("bearer "):
            return auth_header[7:].strip()

        # Check for Basic auth (not supported)
        if auth_header.lower().startswith("basic "):
            logger.warning("Basic authentication not supported, only Bearer")
            return None

        # Could be just the token
        return auth_header.strip()


def oidc_required(
    func: Optional[Callable] = None, audience: Optional[str] = None, groups: Optional[list] = None
) -> Callable:
    """
    Decorator to require OIDC authentication for a route.

    If OIDC is disabled, the decorator allows requests through.

    Args:
        func: Flask route function (optional if used as @oidc_required without parens)
        audience: Expected audience (uses configured audience if not provided)
        groups: Required groups (user must have at least one of these)

    Returns:
        Decorated function

    Example:
        @app.route("/api/protected")
        @oidc_required
        def protected_route():
            return "Protected content"

        @app.route("/api/admin")
        @oidc_required(groups=["admin"])
        def admin_route():
            return "Admin content"
    """

    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        def wrapped(*args, **kwargs):
            # Check if OIDC is enabled
            config = get_config()
            if not config.enabled:
                # OIDC disabled, allow access
                return f(*args, **kwargs)

            # Check if user is authenticated
            user_info = getattr(g, OIDC_USER_CONTEXT_KEY, None)
            token = getattr(g, OIDC_TOKEN_CONTEXT_KEY, None)

            if user_info is None:
                logger.warning("OIDC authentication required but no valid token provided")
                return jsonify({"error": "Authentication required"}), 401

            # Check audience if specified
            if audience and user_info.raw_claims and user_info.raw_claims.aud != audience:
                logger.warning(f"OIDC authentication failed: invalid audience")
                return jsonify({"error": "Authentication required"}), 401

            # Check groups if specified
            if groups and user_info.groups:
                if not any(g in user_info.groups for g in groups):
                    logger.warning(f"OIDC authentication failed: user not in required groups")
                    return jsonify({"error": "Authentication required"}), 403

            # All checks passed
            return f(*args, **kwargs)

        return wrapped

    # Handle both @oidc_required and @oidc_required()
    if func is not None:
        return decorator(func)
    return decorator


def get_current_user() -> Optional[UserInfo]:
    """
    Get the current authenticated user from Flask request context.

    Returns:
        UserInfo object if authenticated, None otherwise

    Example:
        @app.route("/api/user-info")
        @oidc_required
        def user_info():
            user = get_current_user()
            return jsonify({"user_id": user.user_id, "email": user.email})
    """
    return getattr(g, OIDC_USER_CONTEXT_KEY, None)


def get_current_token() -> Optional[str]:
    """
    Get the current authentication token from Flask request context.

    Returns:
        Token string if authenticated, None otherwise
    """
    return getattr(g, OIDC_TOKEN_CONTEXT_KEY, None)


def get_current_claims() -> Optional[Any]:
    """
    Get the current token claims from Flask request context.

    Returns:
        Token claims if authenticated, None otherwise
    """
    return getattr(g, OIDC_CLAIMS_CONTEXT_KEY, None)


def init_oidc(app: Flask, config: Optional[OIDCConfig] = None) -> OIDCMiddleware:
    """
    Initialize OIDC middleware for a Flask application.

    Args:
        app: Flask application
        config: OIDC configuration (uses global config if not provided)

    Returns:
        OIDCMiddleware instance

    Example:
        from flask import Flask
        from oidc import init_oidc

        app = Flask(__name__)
        oidc = init_oidc(app)
    """
    middleware = OIDCMiddleware(app=app, config=config)
    return middleware
