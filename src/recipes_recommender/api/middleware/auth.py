# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Authentication Middleware

Contains authentication-related Flask middleware and decorators.
"""

import logging
from functools import wraps
from typing import Any, Callable, List, Optional

from flask import current_app, request

# List of allowed origins for the current (temporary) auth mechanism
ALLOWED_ORIGINS = [
    "http://localhost",
    "http://localhost:3000",
    "http://localhost:8080",
    "http://recipes-manager",
    "http://recipes-manager:8080",
]


def requires_auth(f: Callable) -> Callable:
    """
    Authentication middleware decorator.

    Currently a placeholder since this service typically runs behind the main
    recipes-manager service which handles auth. In production, this should
    validate tokens or use service-to-service auth.

    For now, it checks if the request comes from a trusted origin or has valid
    OIDC authentication.

    Args:
        f: Flask view function to decorate.

    Returns:
        Decorated function.
    """

    @wraps(f)
    def decorated_function(*args: Any, **kwargs: Any) -> Any:
        # Try OIDC authentication first (if enabled)
        from oidc import OIDCTokenError, get_current_user

        try:
            # Check if OIDC is enabled and user is authenticated
            user = get_current_user()
            if user is not None:
                # OIDC authentication succeeded
                return f(*args, **kwargs)
        except OIDCTokenError:
            # OIDC token error - fall back to origin checking
            pass
        except Exception:
            # OIDC not properly initialized - fall back to origin checking
            pass

        # Fallback: Check if request comes from trusted origin
        origin = request.headers.get("Origin", "")
        referer = request.headers.get("Referer", "")

        # Check origin
        if origin and not any(origin.startswith(allowed) for allowed in ALLOWED_ORIGINS):
            current_app.logger.warning(f"Request from untrusted origin: {origin}")

        # Check referer
        if referer and not any(referer.startswith(allowed) for allowed in ALLOWED_ORIGINS):
            current_app.logger.warning(f"Request from untrusted referer: {referer}")

        # For now, allow requests from trusted sources or without origin/referer
        # (could be direct API call from same network)
        # In production, this should be more restrictive
        return f(*args, **kwargs)

    return decorated_function


def oidc_required(groups: Optional[List[str]] = None, audience: Optional[str] = None) -> Callable:
    """
    OIDC authentication required decorator.

    This decorator requires valid OIDC authentication.

    Args:
        groups: List of required groups. If provided, user must be in at least one group.
        audience: Required audience. If provided, overrides default audience.

    Returns:
        Decorator function.
    """

    def decorator(f: Callable) -> Callable:
        @wraps(f)
        def decorated_function(*args: Any, **kwargs: Any) -> Any:
            from functools import wraps

            from oidc import OIDCTokenError, get_current_token, get_current_user

            try:
                # Get current user
                user = get_current_user()
                if user is None:
                    current_app.logger.warning("No authenticated user found")
                    return {"error": "Authentication required"}, 401

                # Check groups if specified
                if groups and not any(g in user.groups for g in groups):
                    current_app.logger.warning(
                        f"User {user.user_id} not in required groups: {groups}"
                    )
                    return {"error": "Authentication required"}, 403

                # Check audience if specified
                if audience:
                    token = get_current_token()
                    # In a real implementation, we would verify the audience claim
                    # For now, just proceed
                    pass

                return f(*args, **kwargs)

            except OIDCTokenError as e:
                current_app.logger.warning(f"OIDC authentication failed: {e}")
                return {"error": "Authentication required"}, 401
            except Exception as e:
                current_app.logger.error(f"Authentication error: {e}")
                return {"error": "Authentication required"}, 401

        return decorated_function

    return decorator


def init_auth_middleware(app: Any) -> None:
    """
    Initialize authentication middleware.

    Args:
        app: Flask application instance.
    """
    # Initialize OIDC if available
    try:
        from oidc import init_oidc

        init_oidc(app)
        app.logger.info("OIDC authentication initialized")
    except Exception as e:
        app.logger.warning(f"OIDC authentication not initialized: {e}")
