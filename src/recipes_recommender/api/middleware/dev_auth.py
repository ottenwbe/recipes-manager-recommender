# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Development Authentication Middleware

Provides mock authentication headers for local development when oauth2-proxy
is not running. This simulates the headers that oauth2-proxy would set, allowing
developers to test authentication-requiring endpoints locally.
"""

import logging
from functools import wraps
from typing import Any, Callable, Optional

from flask import request

# Default mock user for development
DEV_USER_EMAIL = "dev@example.com"
DEV_USER_ID = "dev-user"
DEV_USER_GROUPS = "developers,testers"


def mock_oauth2_proxy_headers(f: Callable) -> Callable:
    """
    Middleware that adds mock oauth2-proxy headers for local development.

    This middleware is automatically enabled in development mode (FLASK_ENV=development)
    to simulate the headers that oauth2-proxy would set in production.

    Args:
        f: Flask view function to decorate.

    Returns:
        Decorated function with mock auth headers.
    """

    @wraps(f)
    def decorated_function(*args: Any, **kwargs: Any) -> Any:
        # Only add mock headers if they're not already present
        # (allows real oauth2-proxy headers to take precedence)
        if "X-Auth-Request-Email" not in request.headers:
            request.headers["X-Auth-Request-Email"] = DEV_USER_EMAIL
        if "X-Auth-Request-User" not in request.headers:
            request.headers["X-Auth-Request-User"] = DEV_USER_ID
        if "X-Auth-Request-Groups" not in request.headers:
            request.headers["X-Auth-Request-Groups"] = DEV_USER_GROUPS
        if "X-Forwarded-User" not in request.headers:
            request.headers["X-Forwarded-User"] = DEV_USER_ID
        if "X-Forwarded-Email" not in request.headers:
            request.headers["X-Forwarded-Email"] = DEV_USER_EMAIL

        return f(*args, **kwargs)

    return decorated_function


def init_dev_auth_middleware(app: Any) -> None:
    """
    Initialize development authentication middleware.

    This adds mock oauth2-proxy headers for local development when
    FLASK_ENV=development and oauth2-proxy is not running.

    Args:
        app: Flask application instance.
    """
    from flask import Flask

    # Only enable in development mode
    if app.config.get("ENV") == "development":
        # Check if oauth2-proxy headers are already present
        # (they would be if running behind oauth2-proxy)
        from flask import has_request_context, request

        # Add before_request handler to inject mock headers
        @app.before_request
        def inject_dev_auth_headers() -> None:
            # Only inject if not already present
            if "X-Auth-Request-Email" not in request.headers:
                request.headers["X-Auth-Request-Email"] = DEV_USER_EMAIL
            if "X-Auth-Request-User" not in request.headers:
                request.headers["X-Auth-Request-User"] = DEV_USER_ID
            if "X-Auth-Request-Groups" not in request.headers:
                request.headers["X-Auth-Request-Groups"] = DEV_USER_GROUPS

        app.logger.info(f"Development auth middleware enabled - mock user: {DEV_USER_EMAIL}")
    else:
        app.logger.debug("Development auth middleware not enabled (not in development mode)")
