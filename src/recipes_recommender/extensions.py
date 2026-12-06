# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Extensions Module

Initializes and manages Flask extensions.
"""

import logging
from typing import Optional

from flask import Flask


def init_extensions(app: Flask) -> None:
    """
    Initialize all Flask extensions.

    Args:
        app: Flask application instance.
    """
    app.logger.info("Initializing Flask extensions...")

    # Initialize rate limiting middleware
    init_rate_limiting(app)

    # Initialize OIDC authentication
    init_oidc(app)

    # Initialize external clients
    init_clients(app)

    # Initialize business logic services
    init_services(app)

    app.logger.info("Flask extensions initialized successfully")


def init_rate_limiting(app: Flask) -> None:
    """
    Initialize rate limiting middleware.

    Args:
        app: Flask application instance.
    """
    try:
        from recipes_recommender.api.middleware.rate_limit import RateLimitMiddleware

        # Get rate limit configuration from app config
        config = app.config
        rate_limit_config = config.get("rate_limit", {})
        proxy_config = config.get("proxy", {})

        # Create rate limiter middleware
        rate_limiter = RateLimitMiddleware(
            limit=rate_limit_config.get("limit_per_minute", 30),
            max_tracked_clients=rate_limit_config.get("max_tracked_clients", 10000),
            pepper=rate_limit_config.get("pepper", None),
            window_seconds=rate_limit_config.get("window_seconds", 60),
        )

        # Initialize the middleware with the app (this will add before_request handler)
        rate_limiter.init_app(app)

        # Warn about multi-worker implications
        gunicorn_workers = proxy_config.get("gunicorn_workers", 1)
        if gunicorn_workers > 1:
            app.logger.warning(
                f"Running with {gunicorn_workers} gunicorn workers - the in-memory "
                "rate limiter is per worker, so the effective limit is "
                f"limit x {gunicorn_workers} x replicas. "
                "Keep RECOMMENDER_GUNICORN_WORKERS=1 for accurate limiting."
            )

        app.logger.info("Rate limiting initialized")

    except Exception as e:
        app.logger.error(f"Failed to initialize rate limiting: {e}")
        # Don't raise - rate limiting is optional


def init_oidc(app: Flask) -> Optional[object]:
    """
    Initialize OIDC authentication.

    Args:
        app: Flask application instance.

    Returns:
        OIDC instance if initialized, None otherwise.
    """
    try:
        from oidc import init_oidc as oidc_init

        oidc = oidc_init(app)
        app.logger.info("OIDC authentication initialized")

        # Store OIDC middleware in app extensions
        if not hasattr(app, "extensions"):
            app.extensions = {}
        app.extensions["oidc"] = oidc

        return oidc

    except Exception as e:
        app.logger.warning(f"OIDC authentication not initialized: {e}")
        return None


def init_clients(app: Flask) -> None:
    """
    Initialize external API clients.

    Args:
        app: Flask application instance.
    """
    from recipes_recommender.clients.recipes import RecipesClient

    # Get server configuration
    config = app.config
    server_config = config.get("server", {})
    recipe_server = server_config.get("recipe_server", "localhost:8080")

    # Create recipes client
    recipes_client = RecipesClient(base_url=recipe_server)

    # Store in app context for use by services
    app.recipes_client = recipes_client  # type: ignore[attr-defined]

    app.logger.info(f"Recipes client initialized (server: {recipe_server})")


def init_services(app: Flask) -> None:
    """
    Initialize business logic services.

    Args:
        app: Flask application instance.
    """
    from recipes_recommender.services.recipes import RecipesService
    from recipes_recommender.services.similarity import SimilarityService

    # Get recipes client from app
    recipes_client = getattr(app, "recipes_client", None)

    if recipes_client is None:
        # Fallback to creating a new client
        from recipes_recommender.clients.recipes import RecipesClient

        recipes_client = RecipesClient()

    # Initialize similarity service
    similarity_service = SimilarityService(recipes_client)
    app.similarity_service = similarity_service  # type: ignore[attr-defined]

    # Initialize recipes service
    recipes_service = RecipesService(recipes_client)
    app.recipes_service = recipes_service  # type: ignore[attr-defined]

    app.logger.info("Services initialized")
