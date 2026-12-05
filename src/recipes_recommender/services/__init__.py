# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Services Module

Contains business logic services.
"""

from recipes_recommender.services.similarity import SimilarityService
from recipes_recommender.services.recipes import RecipesService

__all__ = ["SimilarityService", "RecipesService"]
