# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Extensions Module

Initializes and manages Flask extensions.
"""

import logging
import os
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

    # OIDC authentication is handled by oauth2-proxy sidecar (mandatory)
    # No in-app OIDC middleware needed

    # Initialize development auth middleware (mock oauth2-proxy headers for local dev)
    init_dev_auth_middleware(app)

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


def init_dev_auth_middleware(app: Flask) -> None:
    """
    Initialize development authentication middleware.

    Args:
        app: Flask application instance.
    """
    try:
        from recipes_recommender.api.middleware.dev_auth import init_dev_auth_middleware as dev_init

        dev_init(app)
    except Exception as e:
        app.logger.debug(f"Development auth middleware not initialized: {e}")


def init_clients(app: Flask) -> None:
    """
    Initialize external API clients.

    Args:
        app: Flask application instance.
    """
    from recipes_recommender.clients.auth import ClientCredentialsClient
    from recipes_recommender.clients.recipes import RecipesClient

    # Get server configuration
    config = app.config
    server_config = config.get("server", {})
    recipe_server = server_config.get("recipe_server", "localhost:8080")

    # Check if client-credentials should be used
    # Enable if OIDC_TOKEN_URL is set (indicates client-credentials config)
    use_client_credentials = "OIDC_TOKEN_URL" in os.environ

    # Create recipes client with client-credentials support if configured
    # verify_ssl defaults to True (secure) but can be overridden via RECOMMENDER_VERIFY_SSL env var
    recipes_client = RecipesClient(
        base_url=recipe_server,
        use_client_credentials=use_client_credentials,
    )

    # Store in app context for use by services
    app.recipes_client = recipes_client  # type: ignore[attr-defined]

    if use_client_credentials:
        app.logger.info(
            f"Recipes client initialized with client-credentials (server: {recipe_server})"
        )
    else:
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

        # verify_ssl defaults to True but can be overridden via RECOMMENDER_VERIFY_SSL env var
        recipes_client = RecipesClient()

    # Initialize similarity service
    similarity_service = SimilarityService(recipes_client)
    app.similarity_service = similarity_service  # type: ignore[attr-defined]

    # Initialize recipes service
    recipes_service = RecipesService(recipes_client)
    app.recipes_service = recipes_service  # type: ignore[attr-defined]

    app.logger.info("Services initialized")
