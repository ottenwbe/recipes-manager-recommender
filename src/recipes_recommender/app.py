# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Application Factory Module

Creates and configures the Flask application.
"""

import logging
import os
from typing import Any, Dict, Optional, Union

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from recipes_recommender.config import Config, get_config_from_env
from recipes_recommender.extensions import init_extensions


def _load_dataclass_config(
    flask_config: Dict[str, Any], dataclass_obj: Any, prefix: str = ""
) -> None:
    """
    Load configuration from a dataclass into Flask config.

    Converts snake_case field names to UPPERCASE for Flask config.
    Handles nested dataclasses by flattening them with underscores.

    Args:
        flask_config: Flask application configuration dictionary
        dataclass_obj: Dataclass object with configuration
        prefix: Prefix for nested configuration (e.g., "RATE_LIMIT_")
    """
    from dataclasses import fields, is_dataclass

    for field in fields(dataclass_obj):
        field_name = field.name
        field_value = getattr(dataclass_obj, field_name)

        # Convert snake_case to UPPERCASE
        config_key = prefix + field_name.upper()

        if is_dataclass(field_value) and not isinstance(field_value, str):
            # Recursively handle nested dataclasses
            _load_dataclass_config(
                flask_config, field_value, prefix=prefix + field_name.upper() + "_"
            )
        else:
            # Set the value in Flask config
            flask_config[config_key] = field_value


def create_app(config: Optional[Union[dict, str, Config]] = None) -> Flask:
    """
    Application factory function.

    Creates and configures a Flask application instance.

    Args:
        config: Configuration object, dictionary, or path to config file.
                If None, configuration is loaded from environment variables.

    Returns:
        Configured Flask application instance.

    Example:
        >>> app = create_app()
        >>> app.run()
    """
    # Create Flask application
    app = Flask("recipes-manager-recommender")

    # Load configuration
    if config is None:
        # Try to load from environment variables
        config_obj = get_config_from_env()
        # Store config object in app for service access
        app.config["CONFIG_OBJ"] = config_obj
        # Load config into Flask config (convert snake_case to UPPERCASE)
        _load_dataclass_config(app.config, config_obj, prefix="")
    elif isinstance(config, dict):
        app.config.update(config)
        app.config["CONFIG_OBJ"] = None
    elif isinstance(config, str):
        app.config.from_pyfile(config)
        app.config["CONFIG_OBJ"] = None
    else:
        app.config["CONFIG_OBJ"] = config
        # Load config into Flask config (convert snake_case to UPPERCASE)
        _load_dataclass_config(app.config, config, prefix="")

    # Set Flask-specific config
    app.config["FLASK_ENV"] = os.environ.get("FLASK_ENV", "production")
    app.config["FLASK_DEBUG"] = app.config.get("DEBUG", app.config.get("debug", False))

    # Configure logging
    configure_logging(app)

    # Apply proxy fix for reverse proxy scenarios
    apply_proxy_fix(app)

    # Initialize extensions
    init_extensions(app)

    # Register blueprints
    register_blueprints(app)

    # Register error handlers
    register_error_handlers(app)

    # Add security headers middleware
    add_security_headers(app)

    app.logger.info("Recipes Manager Recommender application created successfully")

    return app


def configure_logging(app: Flask) -> None:
    """
    Configure logging for the application.

    Args:
        app: Flask application instance.
    """
    # Set up logging configuration
    log_level = app.config.get("LOG_LEVEL", "INFO")
    numeric_log_level = getattr(logging, log_level.upper(), logging.INFO)

    logging.basicConfig(
        level=numeric_log_level, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )

    # Configure Flask logger
    app.logger.setLevel(numeric_log_level)

    # Log startup information
    config_obj = app.config.get("CONFIG_OBJ")
    if config_obj:
        app.logger.info(f"Starting Recipes Manager Recommender (v{config_obj.version})")
    else:
        app.logger.info("Starting Recipes Manager Recommender")
    app.logger.info(f"Environment: {app.config.get('ENV', 'production')}")
    app.logger.info(f"Debug mode: {app.debug}")


def apply_proxy_fix(app: Flask) -> None:
    """
    Apply proxy fix middleware for reverse proxy scenarios.

    This ensures that the application correctly identifies client IPs
    when running behind a reverse proxy (e.g., ingress-nginx).

    Args:
        app: Flask application instance.
    """
    # Get proxy configuration from config
    config = app.config
    proxy_config = config.get("proxy", {})
    proxy_x_for = proxy_config.get("x_for", 1)

    if proxy_x_for > 0:
        app.logger.warning(
            f"Trusting {proxy_x_for} X-Forwarded-For hop(s) (RECOMMENDER_PROXY_X_FOR) - "
            "only safe when all traffic arrives via a trusted proxy; "
            "set to 0 if the service is directly reachable."
        )

    # Apply ProxyFix middleware
    app.wsgi_app = ProxyFix(  # type: ignore[method-assign]
        app.wsgi_app,
        x_for=proxy_x_for,
        x_proto=proxy_x_for,
        x_host=proxy_x_for,
        x_port=proxy_x_for,
        x_prefix=1 if proxy_x_for > 0 else 0,
    )


def register_blueprints(app: Flask) -> None:
    """
    Register all blueprints with the Flask application.

    Args:
        app: Flask application instance.
    """
    from recipes_recommender.api import api_bp
    from recipes_recommender.api.health import bp as health_bp

    # Register API blueprints (versioned)
    app.register_blueprint(api_bp)

    # Register health blueprint (not versioned - standardized across services)
    app.register_blueprint(health_bp)

    app.logger.debug("Registered API blueprints")


def register_error_handlers(app: Flask) -> None:
    """
    Register error handlers for the Flask application.

    Args:
        app: Flask application instance.
    """
    from werkzeug.exceptions import HTTPException

    @app.errorhandler(HTTPException)
    def handle_http_exception(e: HTTPException):
        """Handle HTTP exceptions and return JSON responses."""
        return {"error": e.description}, e.code

    @app.errorhandler(500)
    def handle_internal_error(e):
        """Handle internal server errors."""
        app.logger.exception("Unhandled error")
        return {"error": "internal server error"}, 500

    @app.errorhandler(404)
    def handle_not_found(e):
        """Handle 404 errors."""
        return {"error": "resource not found"}, 404

    app.logger.debug("Registered error handlers")


def add_security_headers(app: Flask) -> None:
    """
    Add security headers middleware to the Flask application.

    Args:
        app: Flask application instance.
    """

    @app.after_request
    def add_security_headers_middleware(response):
        """
        Add security headers to all responses.

        This mirrors the Go backend's securityHeadersMiddleware.
        """
        # Content Security Policy
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"

        # Other security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        # Cache control
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"

        return response

    app.logger.debug("Added security headers middleware")


def get_app() -> Flask:
    """
    Get a configured application instance.

    This is a convenience function for getting a pre-configured app.

    Returns:
        Configured Flask application instance.
    """
    return create_app()


def __getattr__(name: str):
    # Lazy attribute access (PEP 562) so that importing the module does not
    # construct the Flask app, while still allowing `recipes_recommender.app:app`
    # (gunicorn) and `FLASK_APP=recipes_recommender.app` to resolve to an instance.
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | {"app", "create_app"})


if __name__ == "__main__":
    # Create and run the application
    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=True)
