# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Middleware Module

Contains Flask middleware components.
"""

from recipes_recommender.api.middleware.rate_limit import RateLimitMiddleware

__all__ = ["RateLimitMiddleware"]
