# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT


import logging
import os

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from analyzer.config import RecipeStatsConfig
from analyzer.ratelimit import int_env

RECIPE_CONFIG = None

# RECOMMENDER_PROXY_X_FOR controls how many X-Forwarded-For entries are
# trusted (the service sits behind the ingress, so 1 = trust the ingress).
# SECURITY: only set this > 0 when the service is reachable exclusively through
# a trusted proxy (e.g. ingress-nginx) that appends the real client IP.
# If the pod can be reached directly, clients can spoof X-Forwarded-For and
# bypass the rate limiter — set it to 0 in that case.
PROXY_X_FOR = int_env("RECOMMENDER_PROXY_X_FOR", 1)
if PROXY_X_FOR > 0:
    logging.warning(
        "Trusting %d X-Forwarded-For hop(s) (RECOMMENDER_PROXY_X_FOR) — only "
        "safe when all traffic arrives via a trusted proxy; set to 0 if the "
        "service is directly reachable.",
        PROXY_X_FOR,
    )

# The in-memory rate limiter is only accurate with a single worker/replica.
GUNICORN_WORKERS = int_env("RECOMMENDER_GUNICORN_WORKERS", 1)
if GUNICORN_WORKERS > 1:
    logging.warning(
        "Running with %d gunicorn workers — the in-memory rate limiter is "
        "per worker, so the effective limit is limit x workers x replicas. "
        "Keep RECOMMENDER_GUNICORN_WORKERS=1 for accurate limiting.",
        GUNICORN_WORKERS,
    )


def configure_app():
    global RECIPE_CONFIG
    logging.info("Configuring Recipes Analyzer...")
    RECIPE_CONFIG = RecipeStatsConfig()
    RECIPE_CONFIG.make_config()
    logging.info("Configuration complete.")


app = Flask("recipes-analyzer")

# Resolve the real client IP behind the ingress so the rate limiter works
# per client instead of seeing only the ingress pod IP.
app.wsgi_app = ProxyFix(
    app.wsgi_app,
    x_for=PROXY_X_FOR,
    x_proto=PROXY_X_FOR,
    x_host=PROXY_X_FOR,
    x_port=PROXY_X_FOR,
)


@app.after_request
def add_security_headers(response):
    """Security headers, mirroring the Go backend's securityHeadersMiddleware."""
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@app.errorhandler(HTTPException)
def handle_http_exception(e):
    """All HTTP errors (404, 405, 400, ...) as JSON, so the API never returns
    HTML error pages and never leaks internals."""
    return jsonify({"error": e.description}), e.code


@app.errorhandler(500)
def handle_internal_error(e):
    # Never leak stack traces or internals to the client
    app.logger.exception("Unhandled error")
    return jsonify({"error": "internal server error"}), 500


@app.route("/api/v1/recommendation/health", methods=["GET"])
def health_check():
    """
    Health check endpoint to verify that the service is responding.
    """
    return jsonify({"status": "healthy"}), 200


# Run configuration
configure_app()

# import the controller
from analyzer import controller

# Add test routes (for security tests)
from flask import abort

@app.route("/__test_abort_400")
def _test_abort_400():
    """Test-only route to exercise the generic HTTP error handler."""
    abort(400)


@app.route("/__test_abort_500")
def _test_abort_500():
    """Test-only route to exercise the 500 error handler."""
    abort(500)


@app.route("/__test_raise")
def _test_raise():
    """Test-only route to exercise the 500 error handler with exception."""
    raise RuntimeError("boom")


# Initialize OIDC middleware
from oidc import init_oidc

# Initialize OIDC only if enabled
try:
    oidc = init_oidc(app)
    app.logger.info("OIDC authentication initialized")
except Exception as e:
    app.logger.warning(f"OIDC authentication not initialized: {e}")

app.logger.info("Recipes Analyzer started")
