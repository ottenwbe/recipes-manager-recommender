# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT


import logging
import os

from flask import Flask, jsonify
from werkzeug.middleware.proxy_fix import ProxyFix

from analyzer.config import RecipeStatsConfig

RECIPE_CONFIG = None

# RECOMMENDER_PROXY_X_FOR controls how many X-Forwarded-For entries are
# trusted (the service sits behind the ingress, so 1 = trust the ingress).
PROXY_X_FOR = int(os.environ.get("RECOMMENDER_PROXY_X_FOR", "1"))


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
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response


@app.errorhandler(404)
def handle_not_found(e):
    return jsonify({"error": "not found"}), 404


@app.errorhandler(405)
def handle_method_not_allowed(e):
    return jsonify({"error": "method not allowed"}), 405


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

app.logger.info("Recipes Analyzer started")
