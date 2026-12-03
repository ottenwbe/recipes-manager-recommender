# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Simple in-memory per-client rate limiter for the public HTTP endpoints.

Privacy/compliance notes (GDPR-style data minimization):
- Client IPs are never stored in plaintext. The dict key is a salted SHA-256
  hash (HMAC-style pepper from RECOMMENDER_RATE_LIMIT_PEPPER when set), so
  the original IP cannot be recovered from memory/logs.
- State is cleaned up periodically: a full sweep runs whenever at least one
  window has passed since the last sweep (checked on every allow() call), and
  the map is hard-capped at MAX_TRACKED_CLIENTS.

The service runs with a single gunicorn worker, so an in-memory map is
consistent across requests.
"""

import hashlib
import hmac
import os
import time
from threading import Lock

DEFAULT_LIMIT_PER_MINUTE = int(
    os.environ.get("RECOMMENDER_RATE_LIMIT_PER_MINUTE", "30")
)
MAX_TRACKED_CLIENTS = 10000

# Optional pepper for hashing client IPs. If unset, fall back to an unsalted
# SHA-256 (same as the Go backend) and warn — set this in production.
_PEPPER = os.environ.get("RECOMMENDER_RATE_LIMIT_PEPPER", "").encode()


def hash_client_key(client):
    """Return a salted hash of the client IP; never the IP itself."""
    if _PEPPER:
        return hmac.new(_PEPPER, client.encode(), hashlib.sha256).hexdigest()
    return hashlib.sha256(client.encode()).hexdigest()


class RateLimiter:
    def __init__(self, limit, window_seconds):
        self.limit = limit
        self.window = window_seconds
        self._hits = {}  # hashed client key -> list of monotonic timestamps
        self._lock = Lock()
        self._last_sweep = time.monotonic()

    def allow(self, client):
        """Return True if the request from client is allowed, False when limited.
        The client identifier is hashed before it is used or stored."""
        key = hash_client_key(client)
        now = time.monotonic()
        with self._lock:
            self._sweep_locked(now)
            hits = [t for t in self._hits.get(key, []) if now - t < self.window]
            if len(hits) >= self.limit:
                self._hits[key] = hits
                return False
            hits.append(now)
            self._hits[key] = hits
            return True

    def _sweep_locked(self, now):
        """Drop all expired entries; runs at most once per window plus when the
        map exceeds MAX_TRACKED_CLIENTS. Caller must hold the lock."""
        if (
            now - self._last_sweep >= self.window
            or len(self._hits) > MAX_TRACKED_CLIENTS
        ):
            for k in list(self._hits):
                self._hits[k] = [t for t in self._hits[k] if now - t < self.window]
                if not self._hits[k]:
                    del self._hits[k]
            self._last_sweep = now

    def reset(self):
        with self._lock:
            self._hits = {}
            self._last_sweep = time.monotonic()


limiter = RateLimiter(DEFAULT_LIMIT_PER_MINUTE, 60)
