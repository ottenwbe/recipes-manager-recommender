# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Recipes Client

Client for accessing the recipes API.
Supports client-credentials authentication for service-to-service calls.
"""

import logging
import os
from typing import TYPE_CHECKING, Any, Dict, List, Optional

import requests

if TYPE_CHECKING:
    from recipes_recommender.clients.auth import ClientCredentialsClient


class RecipesClient:
    """
    HTTP client for interacting with the recipes API.
    """

    DEFAULT_TIMEOUT = 30  # seconds
    DEFAULT_BASE_URL = "localhost:8080"

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT,
        verify_ssl: Optional[bool] = None,
        use_client_credentials: bool = False,
        client_credentials_client: Optional["ClientCredentialsClient"] = None,
    ):
        """
        Initialize the recipes client.

        Args:
            base_url: Base URL of the recipes API.
            timeout: Request timeout in seconds.
            verify_ssl: Whether to verify SSL certificates. If None, defaults to True
                or the value of RECOMMENDER_VERIFY_SSL environment variable.
            use_client_credentials: Whether to use client-credentials authentication.
            client_credentials_client: Optional ClientCredentialsClient instance.
              If not provided and use_client_credentials=True, a new one will be created.
        """
        self.base_url = base_url or self.DEFAULT_BASE_URL
        self.timeout = timeout
        # Default to True (secure by default), but allow override via environment
        if verify_ssl is None:
            verify_ssl_str = os.environ.get("RECOMMENDER_VERIFY_SSL", "true").lower()
            self.verify_ssl = verify_ssl_str in ("true", "1", "yes")
        else:
            self.verify_ssl = verify_ssl
        self.logger = logging.getLogger(__name__)

        # Ensure base_url has protocol
        if not self.base_url.startswith(("http://", "https://")):
            self.base_url = f"http://{self.base_url}"

        # Initialize client-credentials authentication if requested
        self.use_client_credentials = use_client_credentials
        self.client_credentials_client: Optional["ClientCredentialsClient"] = None
        if use_client_credentials:
            if client_credentials_client:
                self.client_credentials_client = client_credentials_client
            else:
                # Import here to avoid circular dependency
                from recipes_recommender.clients.auth import ClientCredentialsClient

                # Get OIDC config from environment
                token_url = os.environ.get("OIDC_TOKEN_URL")
                client_id = os.environ.get("OIDC_CLIENT_ID")
                client_secret = os.environ.get("OIDC_CLIENT_SECRET")

                # Only create client if all required config is present
                if token_url and client_id and client_secret:
                    self.client_credentials_client = ClientCredentialsClient(
                        token_url=token_url,
                        client_id=client_id,
                        client_secret=client_secret,
                        timeout=timeout,
                        verify_ssl=None,  # Let ClientCredentialsClient read from env
                    )
                    self.logger.info("Client-credentials authentication enabled")
                else:
                    self.logger.warning(
                        "Client-credentials requested but OIDC_TOKEN_URL, "
                        "OIDC_CLIENT_ID, or OIDC_CLIENT_SECRET not set. "
                        "Falling back to unauthenticated requests."
                    )
                    self.use_client_credentials = False
                    self.client_credentials_client = None
        else:
            self.client_credentials_client = None

    def _make_url(self, path: str) -> str:
        """
        Create full URL from path.

        Args:
            path: API path (e.g., "/recipes/123").

        Returns:
            Full URL.
        """
        return f"{self.base_url}{path}"

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        json: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Make an HTTP request to the recipes API.

        Args:
            method: HTTP method (GET, POST, etc.).
            path: API path.
            params: Query parameters.
            data: Form data.
            json: JSON body.
            headers: HTTP headers.

        Returns:
            Response data as dictionary.

        Raises:
            requests.exceptions.RequestException: If the request fails.
        """
        url = self._make_url(path)

        # Default headers
        default_headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "recipes-recommender/0.1.4",
        }

        if headers:
            default_headers.update(headers)

        # Add client-credentials authentication if enabled
        if self.use_client_credentials and self.client_credentials_client:
            try:
                auth_header = self.client_credentials_client.get_authorization_header()
                default_headers.update(auth_header)
                self.logger.debug(f"Added client-credentials auth for {method} {url}")
            except Exception as e:
                self.logger.warning(f"Failed to get client-credentials token: {e}")
                # Continue without auth - request may fail if backend requires it

        # Also check for RECOMMENDER_BACKEND_BEARER_TOKEN (legacy support)
        backend_token = os.environ.get("RECOMMENDER_BACKEND_BEARER_TOKEN")
        if backend_token and "Authorization" not in default_headers:
            default_headers["Authorization"] = f"Bearer {backend_token}"

        try:
            response = requests.request(
                method=method,
                url=url,
                params=params,
                data=data,
                json=json,
                headers=default_headers,
                timeout=self.timeout,
                verify=self.verify_ssl,
            )

            response.raise_for_status()

            return response.json()

        except requests.exceptions.HTTPError as e:
            self.logger.error(f"HTTP error for {method} {url}: {e}")
            if e.response is not None:
                self.logger.error(f"Response: {e.response.text}")
            raise
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request error for {method} {url}: {e}")
            raise

    def get_recipe(self, recipe_id: str) -> Dict[str, Any]:
        """
        Get a single recipe by ID.

        Args:
            recipe_id: The ID of the recipe.

        Returns:
            Recipe data.

        Raises:
            KeyError: If the recipe is not found.
        """
        try:
            data = self._request("GET", f"/api/v1/recipes/{recipe_id}")
            return data
        except requests.exceptions.HTTPError as e:
            # NOTE: `if e.response` is not enough - Response defines __len__
            # and an empty body makes it falsy.
            if e.response is not None and e.response.status_code == 404:
                raise KeyError(f"Recipe {recipe_id} not found")
            raise

    def get_recipes(self, limit: int = 10, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Get multiple recipes.

        Args:
            limit: Maximum number of recipes to return.
            offset: Number of recipes to skip.

        Returns:
            List of recipe data.
        """
        params = {"limit": limit, "offset": offset}
        data = self._request("GET", "/api/v1/recipes", params=params)
        if isinstance(data, dict):
            return data.get("recipes", data)
        return data

    def search_recipes(self, query: str, limit: int = 10, offset: int = 0) -> List[Dict[str, Any]]:
        """
        Search for recipes matching a query.

        Args:
            query: Search query string.
            limit: Maximum number of results to return.
            offset: Number of results to skip.

        Returns:
            List of matching recipe data.
        """
        params = {"q": query, "limit": limit, "offset": offset}
        data = self._request("GET", "/api/v1/recipes/search", params=params)
        if isinstance(data, dict):
            return data.get("recipes", data)
        return data

    def get_recipe_count(self) -> int:
        """
        Get the total number of recipes.

        Returns:
            Total number of recipes.
        """
        data = self._request("GET", "/api/v1/recipes/count")
        if isinstance(data, dict):
            return data.get("count", 0)
        if isinstance(data, int):
            return data
        return 0

    def get_recipe_by_id(self, recipe_id: str) -> Dict[str, Any]:
        """
        Get a recipe by ID (alias for get_recipe).

        Args:
            recipe_id: The ID of the recipe.

        Returns:
            Recipe data.
        """
        return self.get_recipe(recipe_id)

    def get_all_recipes(self) -> List[Dict[str, Any]]:
        """
        Get all recipes.

        Note: This method may be slow for large datasets.

        Returns:
            List of all recipe data.
        """
        # Use a large limit to get all recipes
        return self.get_recipes(limit=10000)
