# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Clients Module

Contains external API clients.
"""

from recipes_recommender.clients.auth import ClientCredentialsClient, TokenResponse
from recipes_recommender.clients.recipes import RecipesClient

__all__ = ["RecipesClient", "ClientCredentialsClient", "TokenResponse"]
