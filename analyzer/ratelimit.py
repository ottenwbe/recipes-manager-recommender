# Copyright (c) 2021 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Simple in-memory per-client rate limiter for the public HTTP endpoints.

The service runs with a single gunicorn worker, so an in-memory map is
consistent across requests. The window slides and old entries are evicted
opportunistically to bound memory.
"""

import os
import time
from threading import Lock

DEFAULT_LIMIT_PER_MINUTE = int(
    os.environ.get("RECOMMENDER_RATE_LIMIT_PER_MINUTE", "30")
)
MAX_TRACKED_CLIENTS = 10000


class RateLimiter:
    def __init__(self, limit, window_seconds):
        self.limit = limit
        self.window = window_seconds
        self._hits = {}
        self._lock = Lock()

    def allow(self, key):
        """Return True if the request for key is allowed, False when limited."""
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._hits.get(key, []) if now - t < self.window]
            if len(hits) >= self.limit:
                self._hits[key] = hits
                return False
            hits.append(now)
            self._hits[key] = hits
            if len(self._hits) > MAX_TRACKED_CLIENTS:
                for k in list(self._hits):
                    self._hits[k] = [t for t in self._hits[k] if now - t < self.window]
                    if not self._hits[k]:
                        del self._hits[k]
            return True

    def reset(self):
        with self._lock:
            self._hits = {}


limiter = RateLimiter(DEFAULT_LIMIT_PER_MINUTE, 60)
