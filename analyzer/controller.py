# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT


import logging

from flask import jsonify, request

from analyzer import app, ratelimit, similarities

# Recipe IDs are UUIDs/Drive file IDs — anything longer is invalid input
MAX_RECIPE_ID_LENGTH = 64


@app.route("/")
def root():
    """Root Route"""
    return "Recipes Analyzer"


@app.route("/api/v1/recommendation/<recipe_id>/components")
def recommend_recipe(recipe_id):
    """Recommend n recipes based on a recipe id.
    Example: <url>/api/v1/recommendation/1234/components?num=10
    """
    # The endpoint is public and CPU-bound (similarity over the whole
    # catalog) — rate limit per client IP (429 when exceeded)
    client = request.remote_addr or "unknown"
    if not ratelimit.limiter.allow(client):
        app.logger.warning(
            f"Rate limit exceeded for client hash {ratelimit.hash_client_key(client)[:12]}..."
        )
        response = jsonify({"error": "rate limit exceeded, please try again later"})
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        return response

    if len(recipe_id) > MAX_RECIPE_ID_LENGTH:
        return jsonify({"error": "invalid recipe id"}), 400

    num = request.args.get("num")
    num = _ensure_num(num)
    app.logger.info(f"num recommendations requested: {num}")
    try:
        r = similarities.calc_simple_similarity(recipe_id, num)
    except KeyError:
        return jsonify({"error": "recipe not found"}), 404
    return r


def _ensure_num(num):
    try:
        if (num is None) or (int(num) < -1):
            return -1
        return int(num)
    except (ValueError, TypeError):
        return -1
