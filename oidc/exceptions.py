# OIDC Exceptions
#
# SPDX-License-Identifier: MIT

"""
Custom exceptions for OIDC authentication module.
"""


class OIDCError(Exception):
    """Base OIDC exception."""

    def __init__(self, message: str = "OIDC error", details: dict = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class OIDCConfigurationError(OIDCError):
    """OIDC configuration error."""

    def __init__(self, message: str = "OIDC configuration error", details: dict = None):
        super().__init__(message, details)


class OIDCDiscoveryError(OIDCError):
    """OIDC discovery error."""

    def __init__(self, message: str = "OIDC discovery failed", details: dict = None):
        super().__init__(message, details)


class OIDCTokenError(OIDCError):
    """Base token validation error."""

    def __init__(self, message: str = "Token validation error", details: dict = None):
        super().__init__(message, details)


class OIDCTokenExpiredError(OIDCTokenError):
    """Token has expired."""

    def __init__(self, message: str = "Token has expired", details: dict = None):
        super().__init__(message, details)


class OIDCTokenInvalidError(OIDCTokenError):
    """Token is invalid (malformed, etc.)."""

    def __init__(self, message: str = "Invalid token", details: dict = None):
        super().__init__(message, details)


class OIDCTokenSignatureError(OIDCTokenError):
    """Token signature is invalid."""

    def __init__(self, message: str = "Invalid token signature", details: dict = None):
        super().__init__(message, details)


class OIDCTokenClaimError(OIDCTokenError):
    """Token claim validation failed."""

    def __init__(
        self,
        message: str = "Token claim validation failed",
        claim: str = None,
        expected: str = None,
        actual: str = None,
    ):
        details = {"claim": claim, "expected": expected, "actual": actual}
        super().__init__(message, details)


class OIDCKeyError(OIDCError):
    """JWKS or key-related error."""

    def __init__(self, message: str = "Key error", details: dict = None):
        super().__init__(message, details)


class OIDCAlgorithmError(OIDCError):
    """Unsupported algorithm error."""

    def __init__(self, message: str = "Unsupported algorithm", algorithm: str = None):
        super().__init__(message, {"algorithm": algorithm})
