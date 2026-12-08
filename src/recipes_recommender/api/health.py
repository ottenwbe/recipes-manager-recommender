# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Health Check Endpoints

Provides health check endpoints for monitoring.
These endpoints are not versioned for standardization across services.
"""

from flask import Blueprint, jsonify

# Create health blueprint without version prefix
bp = Blueprint("health", __name__)


@bp.route("/health", methods=["GET"])
@bp.route("/health/", methods=["GET"])
def health_check():
    """
    Health check endpoint.

    Returns a simple health status to verify the service is running.

    Returns:
        JSON response with health status.
    """
    return jsonify({"status": "healthy"}), 200


@bp.route("/health/ready", methods=["GET"])
@bp.route("/health/ready/", methods=["GET"])
def readiness_check():
    """
    Readiness check endpoint.

    Returns a readiness status to verify the service is ready to accept traffic.

    Returns:
        JSON response with readiness status.
    """
    return jsonify({"status": "ready"}), 200


@bp.route("/health/live", methods=["GET"])
@bp.route("/health/live/", methods=["GET"])
def liveness_check():
    """
    Liveness check endpoint.

    Returns a liveness status to verify the service is alive.

    Returns:
        JSON response with liveness status.
    """
    return jsonify({"status": "alive"}), 200
