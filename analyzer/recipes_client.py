# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

import json
import os
from threading import Lock
from time import monotonic

import requests

from analyzer import RECIPE_CONFIG, app
from analyzer.ratelimit import int_env

RECIPE_CACHE_TTL_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 5
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
# Cap the catalog size so a misbehaving backend cannot exhaust memory/CPU
MAX_RECIPES = int_env("RECOMMENDER_MAX_RECIPES", 10000)


def _auth_headers():
    """Optional Authorization header for the backend.

    The backend exposes recipe reads publicly (GET /api/v1/recipes*), so no
    token is needed by default. Set RECOMMENDER_BACKEND_BEARER_TOKEN (e.g. a
    service-account token) when the backend requires authentication for reads.
    The value is read from the environment only — never from config files or
    logs.
    """
    token = os.environ.get("RECOMMENDER_BACKEND_BEARER_TOKEN", "").strip()
    if token:
        return {"Authorization": f"Bearer {token}"}
    return {}


class Client:
    def __init__(self, cache_ttl=RECIPE_CACHE_TTL_SECONDS):
        self._cache_ttl = cache_ttl
        self._recipes_cache = None
        self._cache_expires_at = 0
        self._cache_lock = Lock()

    def get_recipes(self):
        """Get a list (of ids) containing all recipes"""
        url = f"{RECIPE_CONFIG.RECIPE_SERVER}/api/v1/recipes"
        recipes, ok = self._get_json(url)
        if not ok:
            return {"recipes": []}
        return recipes

    def get_recipe(self, recipe_id):
        """Get a recipe by id"""
        url = f"{RECIPE_CONFIG.RECIPE_SERVER}/api/v1/recipes/{recipe_id}"
        recipe, ok = self._get_json(url)
        if not ok:
            return None
        return recipe

    def get_full_recipes(self):
        with self._cache_lock:
            if self._has_fresh_cache():
                return list(self._recipes_cache)

        recipes, ok = self._fetch_full_recipes()

        with self._cache_lock:
            if ok:
                self._recipes_cache = recipes
                self._cache_expires_at = monotonic() + self._cache_ttl
        return recipes

    def _has_fresh_cache(self):
        return self._recipes_cache is not None and monotonic() < self._cache_expires_at

    def clear_cache(self):
        with self._cache_lock:
            self._recipes_cache = None
            self._cache_expires_at = 0

    def _fetch_full_recipes(self):
        recipes = []

        url = f"{RECIPE_CONFIG.RECIPE_SERVER}/api/v1/recipes"
        recipe_ids, ok = self._get_json(url)
        if not ok:
            return recipes, False

        all_ids = recipe_ids["recipes"]
        if len(all_ids) > MAX_RECIPES:
            app.logger.warning(
                f"Backend returned {len(all_ids)} recipe ids, capping at {MAX_RECIPES}"
            )
            all_ids = all_ids[:MAX_RECIPES]

        for recipe_id in all_ids:
            url = f"{RECIPE_CONFIG.RECIPE_SERVER}/api/v1/recipes/{recipe_id}"
            recipe, ok = self._get_json(url)
            if not ok:
                return recipes, False
            if recipe is not None:
                recipes.append(recipe)

        return recipes, True

    def _get_json(self, url):
        response = None
        try:
            response = requests.get(
                url,
                headers=_auth_headers(),
                timeout=REQUEST_TIMEOUT_SECONDS,
                stream=True,
                allow_redirects=False,
            )
            if not 200 <= response.status_code < 300:
                app.logger.error(
                    "Backend request failed with status %s", response.status_code
                )
                return None, False

            content_length = response.headers.get("Content-Length")
            if content_length is not None:
                try:
                    if int(content_length) > MAX_RESPONSE_BYTES:
                        app.logger.error("Backend response exceeded the size limit")
                        return None, False
                except ValueError:
                    pass

            body = bytearray()
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                    app.logger.error("Backend response exceeded the size limit")
                    return None, False
                body.extend(chunk)

            try:
                return json.loads(body), True
            except (json.JSONDecodeError, UnicodeDecodeError):
                app.logger.error("Backend returned invalid JSON")
                return None, False
        except requests.exceptions.RequestException as e:
            app.logger.error("Backend request failed (%s)", type(e).__name__)
            return None, False
        finally:
            if response is not None:
                response.close()


DEFAULT_CLIENT = Client()
