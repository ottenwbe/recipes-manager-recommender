# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Recipes Service

Provides recipe-related services and data access.
"""

import logging
from typing import Any, Dict, List, Optional

from recipes_recommender.clients.recipes import RecipesClient


class RecipesService:
    """
    Service for accessing and managing recipe data.
    """

    def __init__(self, recipes_client: Optional[RecipesClient] = None):
        """
        Initialize the recipes service.

        Args:
            recipes_client: RecipesClient instance for fetching recipe data.
        """
        self.recipes_client = recipes_client or RecipesClient()
        self.logger = logging.getLogger(__name__)

    def get_recipe(self, recipe_id: str) -> Dict[str, Any]:
        """
        Get a single recipe by ID.

        Args:
            recipe_id: The ID of the recipe.

        Returns:
            Recipe data as a dictionary.

        Raises:
            KeyError: If the recipe is not found.
            requests.exceptions.RequestException: If there's an error fetching the recipe.
        """
        return self.recipes_client.get_recipe(recipe_id)

    def get_recipes(self, limit: int = 10, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Get multiple recipes.

        Args:
            limit: Maximum number of recipes to return.
            offset: Number of recipes to skip.

        Returns:
            List of recipe dictionaries.
        """
        return self.recipes_client.get_recipes(limit=limit, offset=offset)

    def search_recipes(self, query: str, limit: int = 10, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Search for recipes matching a query.

        Args:
            query: Search query string.
            limit: Maximum number of results to return.
            offset: Number of results to skip.

        Returns:
            List of matching recipe dictionaries.
        """
        return self.recipes_client.search_recipes(query=query, limit=limit, offset=offset)

    def get_recipe_count(self) -> int:
        """
        Get the total number of recipes.

        Returns:
            Total number of recipes.
        """
        return self.recipes_client.get_recipe_count()

    def get_my_recipes(self, user_id: str) -> List[Dict[str, Any]]:
        """
        Get recipes belonging to a specific user.

        Args:
            user_id: The ID of the user.

        Returns:
            List of recipe dictionaries belonging to the user.
        """
        return self.recipes_client.get_my_recipes(user_id)
