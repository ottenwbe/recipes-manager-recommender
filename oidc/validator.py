# OIDC Token Validator
#
# SPDX-License-Identifier: MIT

"""
OIDC token validation module.

Validates JWT tokens from OIDC providers, extracts user information,
and ensures all security requirements are met.
"""

import time
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

import jwt
from jwt.exceptions import (
    InvalidTokenError,
    ExpiredSignatureError,
    InvalidSignatureError,
    DecodeError,
    InvalidAudienceError,
    InvalidIssuerError,
    ImmatureSignatureError,
)

from oidc.config import OIDCConfig, get_config
from oidc.jwks import get_jwks_client, JWKSClient
from oidc.exceptions import (
    OIDCTokenError,
    OIDCTokenExpiredError,
    OIDCTokenInvalidError,
    OIDCTokenSignatureError,
    OIDCTokenClaimError,
    OIDCKeyError,
    OIDCAlgorithmError,
)

logger = logging.getLogger(__name__)


@dataclass
class TokenClaims:
    """Validated token claims."""

    # Standard OIDC claims
    iss: str  # Issuer
    sub: str  # Subject (user ID)
    aud: str  # Audience
    exp: float  # Expiration time
    iat: float  # Issued at time
    nbf: Optional[float] = None  # Not before time

    # Optional claims
    email: Optional[str] = None
    name: Optional[str] = None
    groups: List[str] = field(default_factory=list)

    # Custom claims
    custom: Dict[str, Any] = field(default_factory=dict)

    # Raw token (for reference)
    raw_token: Optional[str] = None

    def is_expired(self, leeway: int = 0) -> bool:
        """Check if token has expired."""
        return time.time() > (self.exp + leeway)

    def is_valid_now(self, leeway: int = 0) -> bool:
        """Check if token is valid at current time."""
        now = time.time()
        if self.nbf is not None and now < (self.nbf - leeway):
            return False
        if now > (self.exp + leeway):
            return False
        return True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result = {
            "iss": self.iss,
            "sub": self.sub,
            "aud": self.aud,
            "exp": self.exp,
            "iat": self.iat,
        }
        if self.nbf:
            result["nbf"] = self.nbf
        if self.email:
            result["email"] = self.email
        if self.name:
            result["name"] = self.name
        if self.groups:
            result["groups"] = self.groups
        if self.custom:
            result["custom"] = self.custom
        return result


@dataclass
class UserInfo:
    """Extracted user information from token."""

    user_id: str
    email: Optional[str] = None
    name: Optional[str] = None
    groups: List[str] = field(default_factory=list)
    custom_claims: Dict[str, Any] = field(default_factory=dict)

    # Raw claims (for debugging)
    raw_claims: Optional[TokenClaims] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        result: Dict[str, Any] = {
            "user_id": self.user_id,
        }
        if self.email:
            result["email"] = self.email
        if self.name:
            result["name"] = self.name
        if self.groups:
            result["groups"] = self.groups
        if self.custom_claims:
            result["custom_claims"] = self.custom_claims
        return result


class OIDCValidator:
    """
    OIDC token validator.

    Validates JWT tokens from OIDC providers, extracts user information,
    and ensures all security requirements are met.
    """

    def __init__(
        self, config: Optional[OIDCConfig] = None, jwks_client: Optional[JWKSClient] = None
    ):
        """
        Initialize validator.

        Args:
            config: OIDC configuration (uses global config if not provided)
            jwks_client: JWKS client (uses global client if not provided)
        """
        self.config = config or get_config()
        self.jwks_client = jwks_client or get_jwks_client()

    def validate_token(self, token: str, audience: Optional[str] = None) -> UserInfo:
        """
        Validate OIDC token and extract user information.

        Args:
            token: JWT token string
            audience: Expected audience (uses configured audience if not provided)

        Returns:
            UserInfo object with extracted user information

        Raises:
            OIDCTokenInvalidError: If token is malformed or cannot be decoded
            OIDCTokenSignatureError: If token signature is invalid
            OIDCTokenExpiredError: If token has expired
            OIDCTokenClaimError: If required claims are missing or invalid
        """
        audience = audience or self.config.audience

        # Step 1: Decode token (without verification)
        try:
            decoded = self._decode_token(token)
            header = decoded["header"]
            claims = decoded["payload"]
        except OIDCTokenInvalidError:
            raise
        except Exception as e:
            logger.warning(f"Failed to decode token: {e}")
            raise OIDCTokenInvalidError(f"Invalid token format")

        # Step 2: Get JWK for signature verification
        kid = header.get("kid")
        if not kid:
            logger.warning("Token has no kid header")
            raise OIDCTokenInvalidError("Token has no key ID")

        # Get PyJWT-compatible key
        pyjwt_key = self.jwks_client.get_pyjwt_key(kid)
        if not pyjwt_key:
            logger.warning(f"No JWK found for kid: {kid}")
            # Try to refresh JWKS
            self.jwks_client.clear_cache()
            pyjwt_key = self.jwks_client.get_pyjwt_key(kid)
            if not pyjwt_key:
                logger.error(f"No JWK found for kid: {kid} after refresh")
                raise OIDCKeyError(f"No matching key for token", {"kid": kid})

        # Step 4: Validate claims
        validated_claims = self._validate_claims(claims, audience, header)

        # Step 5: Extract user information
        user_info = self._extract_user_info(validated_claims, claims)
        user_info.raw_claims = validated_claims

        return user_info

    def _decode_token(self, token: str) -> Dict[str, Any]:
        """
        Decode JWT token (without verification).

        Args:
            token: JWT token string

        Returns:
            Dictionary with token claims (and header if available)
        """
        # Use jwt.decode with verify=False to get claims
        try:
            payload = jwt.decode(token, options={"verify_signature": False, "verify_exp": False})

            # Get header separately
            header = jwt.get_unverified_header(token)

            return {
                "header": header,
                "payload": payload,
            }
        except DecodeError as e:
            logger.warning(f"Failed to decode token: {e}")
            raise OIDCTokenInvalidError(f"Invalid token format")

    def _validate_claims(
        self, claims: Dict[str, Any], audience: str, header: Dict[str, Any]
    ) -> TokenClaims:
        """
        Validate all required OIDC claims.

        Args:
            claims: Token claims dictionary
            audience: Expected audience
            header: Token header

        Returns:
            TokenClaims object with validated claims

        Raises:
            OIDCTokenClaimError: If any required claim is missing or invalid
        """
        # Extract standard claims
        iss = claims.get("iss")
        sub = claims.get("sub")
        aud = claims.get("aud")
        exp = claims.get("exp")
        iat = claims.get("iat")
        nbf = claims.get("nbf")

        # Validate required claims
        if not iss:
            raise OIDCTokenClaimError("Missing issuer claim", claim="iss")

        if not sub:
            raise OIDCTokenClaimError("Missing subject claim", claim="sub")

        if not exp:
            raise OIDCTokenClaimError("Missing expiration claim", claim="exp")

        if not iat:
            raise OIDCTokenClaimError("Missing issued at claim", claim="iat")

        # Validate issuer
        if iss != self.config.issuer:
            raise OIDCTokenClaimError(
                f"Invalid issuer", claim="iss", expected=self.config.issuer, actual=iss
            )

        # Validate audience
        if isinstance(aud, list):
            if audience not in aud:
                raise OIDCTokenClaimError(
                    f"Invalid audience", claim="aud", expected=audience, actual=str(aud)
                )
        elif isinstance(aud, str):
            if aud != audience:
                raise OIDCTokenClaimError(
                    f"Invalid audience", claim="aud", expected=audience, actual=aud
                )
        else:
            raise OIDCTokenClaimError(
                f"Invalid audience type",
                claim="aud",
                expected="string or list",
                actual=type(aud).__name__,
            )

        # Validate expiration
        if not self._is_valid_timestamp(exp, "exp"):
            raise OIDCTokenExpiredError("Token has expired")

        # Validate issued at
        if not self._is_valid_timestamp(iat, "iat"):
            raise OIDCTokenClaimError("Invalid issued at time", claim="iat")

        # Validate not before
        if nbf and not self._is_valid_timestamp(nbf, "nbf", before=True):
            raise OIDCTokenClaimError("Token is not yet valid", claim="nbf")

        # Validate algorithm
        alg = header.get("alg")
        if alg not in self.config.allowed_algorithms:
            raise OIDCTokenClaimError(
                f"Unsupported algorithm",
                claim="alg",
                expected=str(self.config.allowed_algorithms),
                actual=alg,
            )

        # Return validated claims
        return TokenClaims(
            iss=iss,
            sub=sub,
            aud=aud if isinstance(aud, str) else aud[0],
            exp=exp,
            iat=iat,
            nbf=nbf,
            email=claims.get(self.config.email_claim),
            name=claims.get(self.config.name_claim),
            groups=self._extract_groups(claims),
            raw_token=None,
        )

    def _is_valid_timestamp(self, timestamp: float, claim_name: str, before: bool = False) -> bool:
        """
        Check if timestamp is valid (within clock skew tolerance).

        Args:
            timestamp: Unix timestamp
            claim_name: Name of the claim (for error messages)
            before: If True, check if timestamp is before now (for nbf)

        Returns:
            True if timestamp is valid
        """
        now = time.time()
        tolerance = self.config.clock_skew_tolerance

        if before:
            # For nbf: now >= timestamp - tolerance
            return now >= (timestamp - tolerance)
        else:
            # For exp: now <= timestamp + tolerance
            return now <= (timestamp + tolerance)

    def _extract_groups(self, claims: Dict[str, Any]) -> List[str]:
        """
        Extract groups from token claims.

        Args:
            claims: Token claims dictionary

        Returns:
            List of group names
        """
        groups_claim = self.config.groups_claim
        groups = claims.get(groups_claim)

        if not groups:
            return []

        if isinstance(groups, list):
            return [str(g) for g in groups if g]
        elif isinstance(groups, str):
            return [groups] if groups else []
        else:
            return []

    def _extract_user_info(
        self, validated_claims: TokenClaims, raw_claims: Dict[str, Any]
    ) -> UserInfo:
        """
        Extract user information from validated claims.

        Args:
            validated_claims: Validated token claims
            raw_claims: Raw token claims

        Returns:
            UserInfo object
        """
        user_id = raw_claims.get(self.config.user_id_claim)
        if not user_id:
            user_id = validated_claims.sub

        email = raw_claims.get(self.config.email_claim)
        name = raw_claims.get(self.config.name_claim)
        groups = self._extract_groups(raw_claims)

        # Extract custom claims
        custom_claims = {}
        for claim_name in self.config.custom_claims:
            if claim_name in raw_claims:
                custom_claims[claim_name] = raw_claims[claim_name]

        # Validate required claims
        if self.config.require_email and not email:
            raise OIDCTokenClaimError(f"Required claim missing", claim=self.config.email_claim)

        if self.config.require_groups:
            if not groups:
                raise OIDCTokenClaimError(f"Required claim missing", claim=self.config.groups_claim)

            # Check if user has at least one allowed group
            if self.config.allowed_groups:
                if not any(g in self.config.allowed_groups for g in groups):
                    raise OIDCTokenClaimError(
                        f"User not in allowed groups", claim=self.config.groups_claim
                    )

        return UserInfo(
            user_id=str(user_id), email=email, name=name, groups=groups, custom_claims=custom_claims
        )

    def validate_and_verify(self, token: str, audience: Optional[str] = None) -> UserInfo:
        """
        Validate token and verify signature.

        This is the main entry point for token validation.

        Args:
            token: JWT token string
            audience: Expected audience (uses configured audience if not provided)

        Returns:
            UserInfo object with extracted user information
        """
        # Get JWKS and find matching key
        decoded = self._decode_token(token)
        header = decoded["header"]

        kid = header.get("kid")
        pyjwt_key = self.jwks_client.get_pyjwt_key(kid)
        if not pyjwt_key:
            raise OIDCKeyError(f"No JWK found for kid: {kid}")

        # Verify and decode token using PyJWT
        try:
            claims = jwt.decode(
                token,
                pyjwt_key,
                algorithms=self.config.allowed_algorithms,
                audience=audience or self.config.audience,
                issuer=self.config.issuer,
                options={
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_nbf": True,
                    "verify_aud": True,
                    "verify_iss": True,
                    "require": ["exp", "iat", "sub", "iss", "aud"],
                },
            )

            # Get header from verified token
            header = jwt.get_unverified_header(token)

        except ExpiredSignatureError:
            raise OIDCTokenExpiredError("Token has expired")
        except InvalidSignatureError:
            raise OIDCTokenSignatureError("Invalid token signature")
        except InvalidAudienceError:
            raise OIDCTokenClaimError("Invalid audience claim")
        except InvalidIssuerError:
            raise OIDCTokenClaimError("Invalid issuer claim")
        except ImmatureSignatureError:
            raise OIDCTokenClaimError("Token is not yet valid (nbf claim)")
        except DecodeError as e:
            raise OIDCTokenInvalidError(f"Failed to decode token: {str(e)}")
        except InvalidTokenError as e:
            raise OIDCTokenError(f"Invalid token: {str(e)}")
        except Exception as e:
            raise OIDCTokenError(f"Token validation failed: {str(e)}")

        # Extract user information
        user_info = self._extract_user_info(
            self._validate_claims(claims, audience or self.config.audience, header), claims
        )

        return user_info


# Global validator instance
_validator: Optional[OIDCValidator] = None


def get_validator() -> OIDCValidator:
    """Get the global OIDC validator."""
    global _validator
    if _validator is None:
        _validator = OIDCValidator()
    return _validator


def set_validator(validator: OIDCValidator) -> None:
    """Set the global OIDC validator."""
    global _validator
    _validator = validator


def reset_validator() -> None:
    """Reset the global OIDC validator."""
    global _validator
    _validator = None
