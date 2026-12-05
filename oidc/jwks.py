# JWKS Client
#
# SPDX-License-Identifier: MIT

"""
JWKS (JSON Web Key Set) client for fetching and caching public keys
from OIDC providers.
"""

import time
import json
import threading
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field

import requests
import jwt

from oidc.config import OIDCConfig, get_config
from oidc.exceptions import OIDCError, OIDCDiscoveryError, OIDCKeyError

logger = logging.getLogger(__name__)


@dataclass
class JWK:
    """JSON Web Key representation."""

    kty: str  # Key type (RSA, EC, etc.)
    use: str  # Use (sig, enc)
    kid: str  # Key ID
    alg: Optional[str] = None  # Algorithm
    n: Optional[str] = None  # Modulus (for RSA)
    e: Optional[str] = None  # Exponent (for RSA)
    x: Optional[str] = None  # X coordinate (for EC)
    y: Optional[str] = None  # Y coordinate (for EC)
    crv: Optional[str] = None  # Curve name (for EC)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JWK":
        """Create JWK from dictionary."""
        return cls(
            kty=data.get("kty", ""),
            use=data.get("use", ""),
            kid=data.get("kid", ""),
            alg=data.get("alg"),
            n=data.get("n"),
            e=data.get("e"),
            x=data.get("x"),
            y=data.get("y"),
            crv=data.get("crv"),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert JWK to dictionary."""
        result = {
            "kty": self.kty,
            "use": self.use,
            "kid": self.kid,
        }
        if self.alg:
            result["alg"] = self.alg
        if self.n:
            result["n"] = self.n
        if self.e:
            result["e"] = self.e
        if self.x:
            result["x"] = self.x
        if self.y:
            result["y"] = self.y
        if self.crv:
            result["crv"] = self.crv
        return result

    def get_key_dict(self) -> Dict[str, Any]:
        """Get JWK as dictionary for PyJWT library."""
        result = {
            "kty": self.kty,
            "kid": self.kid,
        }
        if self.use:
            result["use"] = self.use
        if self.alg:
            result["alg"] = self.alg
        if self.n:
            result["n"] = self.n
        if self.e:
            result["e"] = self.e
        if self.x:
            result["x"] = self.x
        if self.y:
            result["y"] = self.y
        if self.crv:
            result["crv"] = self.crv
        return result

    def get_pyjwt_key(self) -> Any:
        """
        Get the key in a format suitable for PyJWT.

        PyJWT can accept keys in several formats:
        - PEM-encoded bytes
        - JWK dictionary (with cryptography backend)
        - Public key objects from cryptography

        We'll use the JWK dictionary format which works with PyJWT's
        cryptography backend.
        """
        # Return the JWK dictionary - PyJWT can use this with cryptography backend
        return self.get_key_dict()


@dataclass
class JWKS:
    """JSON Web Key Set representation."""

    keys: List[JWK] = field(default_factory=list)
    fetched_at: float = 0.0
    expires_at: float = 0.0
    url: str = ""

    def get_key_by_kid(self, kid: str) -> Optional[JWK]:
        """Get JWK by key ID."""
        for key in self.keys:
            if key.kid == kid:
                return key
        return None

    def get_key_dict_by_kid(self, kid: str) -> Optional[Dict[str, Any]]:
        """Get JWK as dictionary by key ID."""
        jwk = self.get_key_by_kid(kid)
        if jwk:
            return jwk.get_key_dict()
        return None

    def get_pyjwt_key_by_kid(self, kid: str) -> Optional[Any]:
        """Get key in PyJWT format by key ID."""
        jwk = self.get_key_by_kid(kid)
        if jwk:
            return jwk.get_pyjwt_key()
        return None

    def is_expired(self) -> bool:
        """Check if JWKS cache has expired."""
        return time.time() > self.expires_at

    def age(self) -> float:
        """Get age of cache in seconds."""
        return time.time() - self.fetched_at


class JWKSClient:
    """
    Client for fetching and caching JWKS from OIDC providers.

    Features:
    - Caches JWKS to avoid repeated network calls
    - Thread-safe cache management
    - Automatic cache refresh
    - Graceful degradation on errors
    """

    def __init__(self, config: Optional[OIDCConfig] = None):
        """
        Initialize JWKS client.

        Args:
            config: OIDC configuration (uses global config if not provided)
        """
        self.config = config or get_config()
        self._cache: Dict[str, JWKS] = {}
        self._lock = threading.RLock()
        self._refresh_lock = threading.Lock()
        self._refreshing = set()

    def get_jwks(self, issuer: Optional[str] = None) -> JWKS:
        """
        Get JWKS for a given issuer (or configured issuer).

        Args:
            issuer: Issuer URL (uses configured issuer if not provided)

        Returns:
            JWKS object (cached or freshly fetched)
        """
        issuer = issuer or self.config.issuer
        if not issuer:
            raise OIDCKeyError("No issuer provided and no default issuer configured")

        with self._lock:
            jwks = self._cache.get(issuer)
            if jwks and not jwks.is_expired():
                logger.debug(f"Returning cached JWKS for issuer: {issuer}")
                return jwks

        # Need to fetch - use refresh lock to prevent thundering herd
        with self._refresh_lock:
            if issuer in self._refreshing:
                # Someone else is already refreshing, wait and return cache
                time.sleep(0.1)
                with self._lock:
                    return self._cache.get(issuer) or self._fetch_jwks(issuer)

            self._refreshing.add(issuer)
            try:
                jwks = self._fetch_jwks(issuer)
                with self._lock:
                    self._cache[issuer] = jwks
                return jwks
            except Exception as e:
                logger.error(f"Failed to fetch JWKS for issuer {issuer}: {e}")
                # Return expired cache if available
                with self._lock:
                    return self._cache.get(issuer) or JWKS()
            finally:
                self._refreshing.discard(issuer)

    def _fetch_jwks(self, issuer: str) -> JWKS:
        """
        Fetch JWKS from issuer.

        Args:
            issuer: Issuer URL

        Returns:
            JWKS object
        """
        # Try discovery first
        jwks_url = self._get_jwks_url(issuer)

        logger.debug(f"Fetching JWKS from: {jwks_url}")

        try:
            response = requests.get(jwks_url, timeout=10, headers={"Accept": "application/json"})
            response.raise_for_status()

            jwks_data = response.json()
            keys = [JWK.from_dict(k) for k in jwks_data.get("keys", [])]

            jwks = JWKS(
                keys=keys,
                fetched_at=time.time(),
                expires_at=time.time() + self.config.jwks_cache_ttl,
                url=jwks_url,
            )

            logger.info(f"Fetched {len(keys)} JWKs from {issuer}")
            return jwks

        except requests.RequestException as e:
            logger.error(f"HTTP error fetching JWKS from {jwks_url}: {e}")
            raise OIDCDiscoveryError(f"Failed to fetch JWKS from {jwks_url}", {"error": str(e)})
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in JWKS response from {jwks_url}: {e}")
            raise OIDCDiscoveryError(
                f"Invalid JSON in JWKS response from {jwks_url}", {"error": str(e)}
            )
        except Exception as e:
            logger.error(f"Unexpected error fetching JWKS from {jwks_url}: {e}")
            raise OIDCDiscoveryError(
                f"Unexpected error fetching JWKS from {jwks_url}", {"error": str(e)}
            )

    def _get_jwks_url(self, issuer: str) -> str:
        """Get JWKS URL for issuer."""
        # Try OIDC discovery first if enabled
        if self.config.discovery_enabled:
            try:
                discovery_data = self._fetch_discovery(issuer)
                return discovery_data.get("jwks_uri", f"{issuer}/.well-known/jwks.json")
            except Exception as e:
                logger.warning(f"OIDC discovery failed, using default JWKS URL: {e}")

        # Use standard JWKS URL
        return f"{issuer}/.well-known/jwks.json"

    def _fetch_discovery(self, issuer: str) -> Dict[str, Any]:
        """Fetch OIDC discovery document."""
        discovery_url = f"{issuer}/.well-known/openid-configuration"

        logger.debug(f"Fetching OIDC discovery from: {discovery_url}")

        try:
            response = requests.get(
                discovery_url, timeout=10, headers={"Accept": "application/json"}
            )
            response.raise_for_status()

            return response.json()

        except requests.RequestException as e:
            logger.error(f"HTTP error fetching discovery from {discovery_url}: {e}")
            raise OIDCDiscoveryError(
                f"Failed to fetch discovery from {discovery_url}", {"error": str(e)}
            )
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in discovery response from {discovery_url}: {e}")
            raise OIDCDiscoveryError(
                f"Invalid JSON in discovery response from {discovery_url}", {"error": str(e)}
            )

    def get_key(self, kid: str, issuer: Optional[str] = None) -> Optional[JWK]:
        """
        Get JWK by key ID.

        Args:
            kid: Key ID
            issuer: Issuer URL (uses configured issuer if not provided)

        Returns:
            JWK object or None if not found
        """
        jwks = self.get_jwks(issuer)
        return jwks.get_key_by_kid(kid)

    def get_key_dict(self, kid: str, issuer: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Get JWK as dictionary by key ID.

        Args:
            kid: Key ID
            issuer: Issuer URL (uses configured issuer if not provided)

        Returns:
            JWK dictionary or None if not found
        """
        jwks = self.get_jwks(issuer)
        return jwks.get_key_dict_by_kid(kid)

    def get_pyjwt_key(self, kid: str, issuer: Optional[str] = None) -> Optional[Any]:
        """
        Get key in PyJWT format by key ID.

        Args:
            kid: Key ID
            issuer: Issuer URL (uses configured issuer if not provided)

        Returns:
            Key in PyJWT format or None if not found
        """
        jwks = self.get_jwks(issuer)
        return jwks.get_pyjwt_key_by_kid(kid)

    def clear_cache(self, issuer: Optional[str] = None) -> None:
        """
        Clear JWKS cache.

        Args:
            issuer: Issuer to clear (clears all if not provided)
        """
        with self._lock:
            if issuer:
                self._cache.pop(issuer, None)
            else:
                self._cache.clear()

    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        with self._lock:
            return {
                "cache_size": len(self._cache),
                "issuers": list(self._cache.keys()),
                "total_keys": sum(len(jwks.keys) for jwks in self._cache.values()),
            }


# Global JWKS client instance
_jwks_client: Optional[JWKSClient] = None


def get_jwks_client() -> JWKSClient:
    """Get the global JWKS client."""
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = JWKSClient()
    return _jwks_client


def set_jwks_client(client: JWKSClient) -> None:
    """Set the global JWKS client."""
    global _jwks_client
    _jwks_client = client


def reset_jwks_client() -> None:
    """Reset the global JWKS client."""
    global _jwks_client
    _jwks_client = None
