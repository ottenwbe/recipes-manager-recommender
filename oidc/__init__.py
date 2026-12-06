# OIDC Authentication Module
# Provider-independent OIDC token validation for Flask applications
#
# SPDX-License-Identifier: MIT

"""
OIDC Authentication Module

This module provides provider-independent OIDC token validation for Flask applications.
It supports any OIDC-compliant identity provider (Keycloak, Auth0, Okta, etc.) and uses
minimal dependencies with permissive licenses.

Dependencies:
- PyJWT (MIT license) - JWT encoding/decoding with cryptography support
- requests (Apache 2.0 license) - HTTP requests for OIDC discovery
"""

from oidc.config import OIDCConfig
from oidc.jwks import JWKSClient
from oidc.validator import OIDCValidator, UserInfo, TokenClaims
from oidc.middleware import (
    init_oidc,
    oidc_required,
    get_current_user,
    get_current_token,
    OIDCMiddleware,
)
from oidc.exceptions import (
    OIDCError,
    OIDCConfigurationError,
    OIDCDiscoveryError,
    OIDCTokenError,
    OIDCTokenExpiredError,
    OIDCTokenInvalidError,
    OIDCTokenSignatureError,
    OIDCTokenClaimError,
    OIDCKeyError,
    OIDCAlgorithmError,
)

# Version is defined in pyproject.toml
__all__ = [
    "OIDCConfig",
    "JWKSClient",
    "OIDCValidator",
    "UserInfo",
    "TokenClaims",
    "init_oidc",
    "oidc_required",
    "get_current_user",
    "get_current_token",
    "OIDCMiddleware",
    "OIDCError",
    "OIDCConfigurationError",
    "OIDCDiscoveryError",
    "OIDCTokenError",
    "OIDCTokenExpiredError",
    "OIDCTokenInvalidError",
    "OIDCTokenSignatureError",
    "OIDCTokenClaimError",
    "OIDCKeyError",
    "OIDCAlgorithmError",
]
