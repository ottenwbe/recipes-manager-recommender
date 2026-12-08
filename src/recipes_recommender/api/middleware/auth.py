# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Authentication Middleware

Contains authentication-related Flask middleware and decorators.

Note: With oauth2-proxy as the mandatory sidecar, authentication is handled
by oauth2-proxy and the Flask app trusts X-Auth-Request-* headers.
"""

import logging
from functools import wraps
from typing import Any, Callable, List, Optional

from flask import current_app, request


def requires_auth(f: Callable) -> Callable:
    """
    Authentication middleware decorator.

    With oauth2-proxy as the mandatory sidecar, this decorator trusts
    the X-Auth-Request-* headers set by oauth2-proxy for authenticated requests.

    For local development without oauth2-proxy, requests are allowed through.

    Args:
        f: Flask view function to decorate.

    Returns:
        Decorated function.
    """

    @wraps(f)
    def decorated_function(*args: Any, **kwargs: Any) -> Any:
        # Check if user is authenticated via oauth2-proxy headers
        user_email = request.headers.get("X-Auth-Request-Email")
        user_id = request.headers.get("X-Auth-Request-User")

        if user_email or user_id:
            # User authenticated by oauth2-proxy
            current_app.logger.debug(f"Authenticated user: {user_email or user_id}")
            return f(*args, **kwargs)

        # For local development without oauth2-proxy, allow requests
        # In production, oauth2-proxy is mandatory and this should not be reached
        current_app.logger.warning(
            "Request without authentication headers - oauth2-proxy may not be configured"
        )
        return f(*args, **kwargs)

    return decorated_function


def requires_groups(groups: Optional[List[str]] = None) -> Callable:
    """
    Group-based authorization decorator.

    With oauth2-proxy as the mandatory sidecar, this decorator checks
    the X-Auth-Request-Groups header for required group membership.

    Args:
        groups: List of required groups. If provided, user must be in at least one group.

    Returns:
        Decorator function.
    """

    def decorator(f: Callable) -> Callable:
        @wraps(f)
        def decorated_function(*args: Any, **kwargs: Any) -> Any:
            # Check if user is authenticated
            user_email = request.headers.get("X-Auth-Request-Email")
            user_id = request.headers.get("X-Auth-Request-User")

            if not user_email and not user_id:
                current_app.logger.warning("No authenticated user found")
                return {"error": "Authentication required"}, 401

            # Check groups if specified
            if groups:
                user_groups = request.headers.get("X-Auth-Request-Groups", "")
                user_groups_list = user_groups.split(",") if user_groups else []

                if not any(g.strip() in user_groups_list for g in groups):
                    current_app.logger.warning(
                        f"User {user_id or user_email} not in required groups: {groups}"
                    )
                    return {"error": "Authorization required"}, 403

            return f(*args, **kwargs)

        return decorated_function

    return decorator


def init_auth_middleware(app: Any) -> None:
    """
    Initialize authentication middleware.

    With oauth2-proxy as the mandatory sidecar, no OIDC initialization is needed.
    The Flask app simply trusts headers from oauth2-proxy.

    Args:
        app: Flask application instance.
    """
    # With oauth2-proxy as mandatory sidecar, no OIDC initialization needed
    app.logger.info("Authentication handled by oauth2-proxy sidecar")
