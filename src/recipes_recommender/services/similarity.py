# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Similarity Service

Provides recipe similarity calculation and recommendation services.
"""

import logging
from typing import Any, Dict, List, Optional

from recipes_recommender.clients.recipes import RecipesClient


class SimilarityService:
    """
    Service for calculating recipe similarities and providing recommendations.
    """

    def __init__(self, recipes_client: Optional[RecipesClient] = None):
        """
        Initialize the similarity service.

        Args:
            recipes_client: RecipesClient instance for fetching recipe data.
        """
        # verify_ssl defaults to True but can be overridden via RECOMMENDER_VERIFY_SSL env var
        self.recipes_client = recipes_client or RecipesClient()
        self.logger = logging.getLogger(__name__)

    def calc_simple_similarity(self, recipe_id: str, num: int = -1) -> Dict[str, List[str]]:
        """
        Calculate simple similarity scores for a recipe.

        This method implements a basic similarity calculation based on
        recipe ingredients (Jaccard similarity).

        Args:
            recipe_id: The ID of the recipe to calculate similarity for.
            num: Number of similar recipes to return (-1 for all).

        Returns:
            Dictionary with "recipes" key containing list of similar recipe IDs.

        Raises:
            KeyError: If the recipe is not found.
            Exception: If there's an error processing the recipe.
        """
        try:
            # Get all recipes
            all_recipes = self.recipes_client.get_all_recipes()

            # Extract components for each recipe
            component_per_recipe = self._extract_recipe_components(all_recipes)

            # Get reference recipe components
            if recipe_id not in component_per_recipe:
                raise KeyError(f"Recipe {recipe_id} not found")

            reference_recipe = component_per_recipe[recipe_id]

            # Calculate Jaccard similarities
            recipe_similarities = self._calc_jaccard_similarities(
                reference_recipe, component_per_recipe
            )

            # Sort and crop
            recipe_similarities = self._sort_and_crop(recipe_similarities, num)

            # Return in the expected format
            return {"recipes": self._make_result(recipe_similarities)}

        except KeyError as e:
            self.logger.warning(f"Recipe not found: {recipe_id}")
            raise
        except Exception as e:
            self.logger.error(f"Error calculating similarity for {recipe_id}: {e}")
            raise

    def _make_result(self, similarities: List[Dict[str, Any]]) -> List[str]:
        """Extract recipe IDs from similarity results."""
        result = []
        for s in similarities:
            result.append(s["id"])
        return result

    def _jaccard_similarity_set(self, set1: set, set2: set) -> float:
        """Calculate Jaccard similarity between two sets."""
        intersection = len(set1 & set2)
        union = (len(set1) + len(set2)) - intersection
        if union > 0:
            return intersection / union
        else:
            return 0.0

    def _take_score(self, element: Dict[str, Any]) -> float:
        """Extract score from similarity element."""
        return element["score"]

    def _sort_and_crop(self, scores: List[Dict[str, Any]], num: int) -> List[Dict[str, Any]]:
        """Sort scores by similarity and crop to num results."""
        scores.sort(key=self._take_score, reverse=True)
        if num >= 0:
            return scores[:num]
        return scores

    def _calc_jaccard_similarities(
        self, reference_recipe: Dict[str, Any], component_per_recipe: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Calculate Jaccard similarities for all recipes."""
        recipe_similarities: List[Dict[str, Any]] = []
        for val in component_per_recipe.values():
            recipe_similarities = self._append_recipe_similarity(
                reference_recipe, recipe_similarities, val
            )
        self.logger.debug(f"Calculated similarities: {recipe_similarities}")
        return recipe_similarities

    def _append_recipe_similarity(
        self,
        reference_recipe: Dict[str, Any],
        recipe_similarities: List[Dict[str, Any]],
        val: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Append a recipe similarity to the list."""
        if reference_recipe["id"] != val["id"]:
            score = self._jaccard_similarity_set(reference_recipe["components"], val["components"])
            recipe_similarities.append({"id": val["id"], "score": score})
        return recipe_similarities

    def _extract_recipe_components(self, recipes: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract components from recipes."""
        component_per_recipe = dict()

        for r in recipes:
            components = set()
            try:
                for component in r["components"]:
                    components.add(component["name"])

                recipe_id = str(r["id"])
                component_per_recipe[recipe_id] = {
                    "id": recipe_id,
                    "components": components,
                }
            except (KeyError, TypeError) as e:
                self.logger.error(f"Could not add valid recipe due to missing data: {e}")

        self.logger.debug(f"Extracted components: {component_per_recipe}")
        return component_per_recipe

    def recommend(self, recipe_id: str, num: int = 10, min_similarity: float = 0.0) -> List[str]:
        """
        Get recommendations for a recipe.

        Args:
            recipe_id: The ID of the recipe to get recommendations for.
            num: Number of recommendations to return (-1 for all).
            min_similarity: Minimum similarity score threshold.

        Returns:
            List of recommended recipe IDs, ordered by descending similarity.

        Raises:
            KeyError: If the recipe is not found.
        """
        all_recipes = self.recipes_client.get_all_recipes()
        component_per_recipe = self._extract_recipe_components(all_recipes)

        if recipe_id not in component_per_recipe:
            raise KeyError(f"Recipe {recipe_id} not found")

        reference_recipe = component_per_recipe[recipe_id]
        similarities = self._calc_jaccard_similarities(reference_recipe, component_per_recipe)

        # Filter by minimum similarity (based on actual Jaccard scores)
        if min_similarity > 0:
            similarities = [s for s in similarities if s["score"] >= min_similarity]

        # Sort and crop (num=-1 keeps all results)
        similarities = self._sort_and_crop(similarities, num)

        return self._make_result(similarities)

    def get_recipe_vector(self, recipe_id: str) -> List[float]:
        """
        Get the feature vector for a recipe.

        This method extracts features from a recipe for similarity calculation.

        Args:
            recipe_id: The ID of the recipe.

        Returns:
            Feature vector as a list of floats.
        """
        # TODO: Implement proper vectorization
        # For now, return a placeholder
        recipe = self.recipes_client.get_recipe(recipe_id)

        # Simple vector: [calories, prep_time, cook_time, ...]
        # This is a placeholder - actual implementation would be more sophisticated
        return [
            float(recipe.get("calories", 0)),
            float(recipe.get("prepTime", 0)),
            float(recipe.get("cookTime", 0)),
        ]
