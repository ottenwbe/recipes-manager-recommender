# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Authentication Client

Client for obtaining OAuth2/OIDC tokens using client-credentials flow.
"""

import base64
import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests


@dataclass
class TokenResponse:
    """Token response from OAuth2 token endpoint."""

    access_token: str
    token_type: str = "Bearer"
    expires_in: Optional[int] = None
    scope: Optional[str] = None

    def to_headers(self) -> Dict[str, str]:
        """Convert token to Authorization header."""
        return {"Authorization": f"{self.token_type} {self.access_token}"}


class ClientCredentialsClient:
    """
    OAuth2 client for obtaining tokens using client-credentials flow.

    This client is used for service-to-service authentication where the
    recommender service needs to call the backend API with authentication.
    """

    DEFAULT_TIMEOUT = 30  # seconds

    def __init__(
        self,
        token_url: Optional[str] = None,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        timeout: int = DEFAULT_TIMEOUT,
        verify_ssl: Optional[bool] = None,
    ):
        """
        Initialize the client-credentials client.

        Args:
            token_url: OIDC provider token endpoint URL.
            client_id: Client ID for authentication.
            client_secret: Client secret for authentication.
            timeout: Request timeout in seconds.
            verify_ssl: Whether to verify SSL certificates. If None, defaults to True
                or the value of RECOMMENDER_VERIFY_SSL environment variable.
        """
        # Get configuration from environment if not provided
        self.token_url = token_url or os.environ.get("OIDC_TOKEN_URL")
        self.client_id = client_id or os.environ.get("OIDC_CLIENT_ID")
        self.client_secret = client_secret or os.environ.get("OIDC_CLIENT_SECRET")
        self.timeout = timeout
        # Default to True (secure by default), but allow override via environment
        if verify_ssl is None:
            verify_ssl_str = os.environ.get("RECOMMENDER_VERIFY_SSL", "true").lower()
            self.verify_ssl = verify_ssl_str in ("true", "1", "yes")
        else:
            self.verify_ssl = verify_ssl
        self.logger = logging.getLogger(__name__)

        # Validate required configuration
        if not self.token_url:
            raise ValueError(
                "OIDC_TOKEN_URL is required. "
                "Set via environment variable or constructor parameter."
            )
        if not self.client_id:
            raise ValueError(
                "OIDC_CLIENT_ID is required. "
                "Set via environment variable or constructor parameter."
            )
        if not self.client_secret:
            raise ValueError(
                "OIDC_CLIENT_SECRET is required. "
                "Set via environment variable or constructor parameter."
            )

    def get_token(self) -> TokenResponse:
        """
        Obtain an access token using client-credentials flow.

        Returns:
            TokenResponse with access token and metadata.

        Raises:
            requests.exceptions.RequestException: If token request fails.
            ValueError: If required configuration is missing.
        """
        # Encode client credentials for Basic auth
        auth_string = f"{self.client_id}:{self.client_secret}"
        auth_bytes = auth_string.encode("utf-8")
        auth_base64 = base64.b64encode(auth_bytes).decode("utf-8")

        # Prepare request
        headers = {
            "Authorization": f"Basic {auth_base64}",
            "Content-Type": "application/x-www-form-urlencoded",
        }

        data = {"grant_type": "client_credentials"}

        token_url = self.token_url
        if not token_url:
            raise ValueError(
                "OIDC_TOKEN_URL is required. "
                "Set via environment variable or constructor parameter."
            )

        try:
            self.logger.debug(f"Requesting token from {token_url}")

            response = requests.post(
                url=token_url,
                headers=headers,
                data=data,
                timeout=self.timeout,
                verify=self.verify_ssl,
            )

            response.raise_for_status()

            token_data = response.json()

            # Validate response
            if "access_token" not in token_data:
                error = token_data.get("error", "unknown_error")
                error_description = token_data.get(
                    "error_description", "No access_token in response"
                )
                raise ValueError(f"Token request failed: {error} - {error_description}")

            # Create token response
            return TokenResponse(
                access_token=token_data["access_token"],
                token_type=token_data.get("token_type", "Bearer"),
                expires_in=token_data.get("expires_in"),
                scope=token_data.get("scope"),
            )

        except requests.exceptions.HTTPError as e:
            self.logger.error(f"HTTP error getting token: {e}")
            if e.response is not None:
                try:
                    error_data = e.response.json()
                    error_msg = json.dumps(error_data, indent=2)
                except ValueError:
                    error_msg = e.response.text
                self.logger.error(f"Response: {error_msg}")
            raise
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Request error getting token: {e}")
            raise

    def get_authorization_header(self) -> Dict[str, str]:
        """
        Get Authorization header with a fresh token.

        Returns:
            Dictionary with Authorization header.

        Raises:
            requests.exceptions.RequestException: If token request fails.
        """
        token = self.get_token()
        return token.to_headers()

    def make_authenticated_request(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> requests.Response:
        """
        Make an authenticated HTTP request with client-credentials token.

        Args:
            method: HTTP method (GET, POST, etc.).
            url: Target URL.
            **kwargs: Additional arguments passed to requests.request().

        Returns:
            requests.Response object.

        Raises:
            requests.exceptions.RequestException: If request fails.
        """
        # Get authorization header
        auth_header = self.get_authorization_header()

        # Merge with any existing headers
        headers = kwargs.get("headers", {})
        headers.update(auth_header)
        kwargs["headers"] = headers

        # Make request
        response = requests.request(
            method=method,
            url=url,
            timeout=self.timeout,
            verify=self.verify_ssl,
            **kwargs,
        )

        return response
