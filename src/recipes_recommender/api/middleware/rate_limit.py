# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Rate Limit Middleware

Contains rate limiting middleware for Flask applications.
"""

import hashlib
import hmac
import logging
import os
import secrets
import time
from threading import Lock
from typing import Dict, List, Optional

from flask import Flask, Request, Response, jsonify


class RateLimitMiddleware:
    """
    In-memory per-client rate limiter for Flask applications.

    Privacy/compliance notes (GDPR-style data minimization):
    - Client IPs are never stored in plaintext. The dict key is a salted SHA-256
      hash (HMAC-style pepper from RECOMMENDER_RATE_LIMIT_PEPPER when set), so
      the original IP cannot be recovered from memory/logs.
    - State is cleaned up periodically: a full sweep runs whenever at least one
      window has passed since the last sweep (checked on every request), and
      immediately when the MAX_TRACKED_CLIENTS cap is hit, so state does not
      linger indefinitely and the map stays bounded.
    """

    def __init__(
        self,
        app: Optional[Flask] = None,
        limit: Optional[int] = None,
        max_tracked_clients: Optional[int] = None,
        pepper: Optional[str] = None,
        window_seconds: int = 60,
    ):
        """
        Initialize the rate limiter.

        Args:
            app: Flask application instance (optional).
            limit: Maximum requests per window (default: 30).
            max_tracked_clients: Maximum number of clients to track (default: 10000).
            pepper: Secret pepper for IP hashing (optional).
            window_seconds: Time window in seconds (default: 60).
        """
        self.app = app
        self.limit = limit or 30
        self.max_tracked_clients = max_tracked_clients or 10000
        self.window_seconds = window_seconds

        # Use operator-supplied pepper when configured, otherwise use an ephemeral
        # process secret so hashes cannot be matched against an IP list offline.
        self._pepper = pepper.encode() if pepper else secrets.token_bytes(32)

        self._hits: Dict[str, List[float]] = {}  # hashed client key -> list of monotonic timestamps
        self._lock = Lock()
        self._last_sweep = time.monotonic()

        if app is not None:
            self.init_app(app)

    def init_app(self, app: Flask) -> None:
        """
        Initialize the middleware with a Flask application.

        Args:
            app: Flask application instance.
        """
        self.app = app
        app.before_request(self.check_rate_limit)

    @staticmethod
    def hash_client_key(client: str, pepper: bytes) -> str:
        """
        Return a salted hash of the client IP; never the IP itself.

        Args:
            client: Client IP address or identifier.
            pepper: Secret pepper for hashing.

        Returns:
            Salted hash of the client identifier.
        """
        return hmac.new(pepper, client.encode(), hashlib.sha256).hexdigest()

    def check_rate_limit(self) -> Optional[Response]:
        """
        Check if the current request should be rate limited.

        Returns:
            None if request is allowed, Response with 429 status if rate limited.
        """
        client_ip = self.get_client_ip()
        if client_ip is None:
            return None

        key = self.hash_client_key(client_ip, self._pepper)
        now = time.monotonic()

        with self._lock:
            self._sweep_locked(now)
            hits = [t for t in self._hits.get(key, []) if now - t < self.window_seconds]

            if len(hits) >= self.limit:
                self._hits[key] = hits
                app = self.app
                if app is not None:
                    app.logger.warning(f"Rate limit exceeded for client hash {key[:12]}...")
                return self.create_rate_limit_response()

            if key not in self._hits and len(self._hits) >= self.max_tracked_clients:
                # At the cap: force an immediate sweep so stale entries are
                # dropped before we reject a legitimate new client. Only if
                # the map is still full do we refuse to track the new client.
                self._sweep_locked(now, force=True)
                if len(self._hits) >= self.max_tracked_clients:
                    app = self.app
                    if app is not None:
                        app.logger.warning(
                            f"Rate limiter at capacity ({self.max_tracked_clients}), "
                            "rejecting new client"
                        )
                    return self.create_rate_limit_response()

            hits.append(now)
            self._hits[key] = hits
            return None

    def get_client_ip(self) -> Optional[str]:
        """
        Get the client IP address from the request.

        Returns:
            Client IP address, or None if not available.
        """
        # Try to get from Flask request context
        from flask import request

        # Check for X-Forwarded-For header (if behind proxy)
        x_forwarded_for = request.headers.get("X-Forwarded-For")
        if x_forwarded_for:
            # Get the first IP in the list (original client)
            return x_forwarded_for.split(",")[0].strip()

        # Check for X-Real-IP header
        x_real_ip = request.headers.get("X-Real-IP")
        if x_real_ip:
            return x_real_ip

        # Fall back to remote address
        return request.remote_addr

    def create_rate_limit_response(self) -> Response:
        """
        Create a rate limit exceeded response.

        Returns:
            Response with 429 status and rate limit information.
        """
        response = jsonify({"error": "rate limit exceeded, please try again later"})
        response.status_code = 429
        response.headers["Retry-After"] = str(self.window_seconds)
        return response

    def _sweep_locked(self, now: float, force: bool = False) -> None:
        """
        Drop all expired entries.

        Runs at most once per window unless forced.
        Caller must hold the lock.

        Args:
            now: Current monotonic time.
            force: Force sweep even if not enough time has passed.
        """
        if force or now - self._last_sweep >= self.window_seconds:
            for k in list(self._hits):
                self._hits[k] = [t for t in self._hits[k] if now - t < self.window_seconds]
                if not self._hits[k]:
                    del self._hits[k]
            self._last_sweep = now

    def reset(self) -> None:
        """Reset the rate limiter state."""
        with self._lock:
            self._hits = {}
            self._last_sweep = time.monotonic()

    def __call__(self, app: Flask) -> "RateLimitMiddleware":
        """
        Make the middleware callable for use with app.wsgi_app.

        Args:
            app: Flask application instance.

        Returns:
            Self.
        """
        self.init_app(app)
        return self
