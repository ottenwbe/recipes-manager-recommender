# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Simple in-memory per-client rate limiter for the public HTTP endpoints.

Privacy/compliance notes (GDPR-style data minimization):
- Client IPs are never stored in plaintext. The dict key is a salted SHA-256
  hash (HMAC-style pepper from RECOMMENDER_RATE_LIMIT_PEPPER when set), so
  the original IP cannot be recovered from memory/logs.
- State is cleaned up periodically: a full sweep runs whenever at least one
  window has passed since the last sweep (checked on every allow() call),
  and immediately when the MAX_TRACKED_CLIENTS cap is hit, so state does not
  linger indefinitely and the map stays bounded.

The service runs with a single gunicorn worker (see Dockerfile,
RECOMMENDER_GUNICORN_WORKERS), so an in-memory map is consistent across
requests. If the service is ever scaled to more workers or replicas, the
effective limit becomes limit x workers x replicas — keep it at 1.
"""

import hashlib
import hmac
import logging
import os
import secrets
import time
from threading import Lock


def int_env(name, default):
    """Read an integer environment variable; fall back to default on
    missing or malformed values (never crash at import time)."""
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        logging.warning("Invalid %s=%r, using default %s", name, raw, default)
        return default


DEFAULT_LIMIT_PER_MINUTE = int_env("RECOMMENDER_RATE_LIMIT_PER_MINUTE", 30)
MAX_TRACKED_CLIENTS = int_env("RECOMMENDER_MAX_TRACKED_CLIENTS", 10000)

# Use an operator-supplied pepper when configured, otherwise use an ephemeral
# process secret so hashes cannot be matched against an IP list offline.
_PEPPER = os.environ.get(
    "RECOMMENDER_RATE_LIMIT_PEPPER", ""
).encode() or secrets.token_bytes(32)


def hash_client_key(client):
    """Return a salted hash of the client IP; never the IP itself."""
    return hmac.new(_PEPPER, client.encode(), hashlib.sha256).hexdigest()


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
            if key not in self._hits and len(self._hits) >= MAX_TRACKED_CLIENTS:
                # At the cap: force an immediate sweep so stale entries are
                # dropped before we reject a legitimate new client. Only if
                # the map is still full do we refuse to track the new client.
                self._sweep_locked(now, force=True)
                if len(self._hits) >= MAX_TRACKED_CLIENTS:
                    return False
            hits.append(now)
            self._hits[key] = hits
            return True

    def _sweep_locked(self, now, force=False):
        """Drop all expired entries. Runs at most once per window unless forced.
        Caller must hold the lock."""
        if force or now - self._last_sweep >= self.window:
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
