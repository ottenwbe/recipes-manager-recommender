# OIDC Configuration
#
# SPDX-License-Identifier: MIT

"""
OIDC configuration management.

Loads OIDC settings from environment variables and provides
configuration validation.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
import logging

from oidc.exceptions import OIDCConfigurationError

logger = logging.getLogger(__name__)


@dataclass
class OIDCConfig:
    """
    OIDC Configuration.

    All settings can be loaded from environment variables or set directly.
    """

    # Core settings
    enabled: bool = False
    issuer: str = ""
    audience: str = ""

    # Optional settings
    client_id: Optional[str] = None
    client_secret: Optional[str] = None

    # JWKS cache settings
    jwks_cache_ttl: int = 300  # 5 minutes in seconds
    jwks_cache_size: int = 10

    # Token introspection (optional)
    token_introspection_url: Optional[str] = None
    token_introspection_client_id: Optional[str] = None
    token_introspection_client_secret: Optional[str] = None

    # Claim mappings
    user_id_claim: str = "sub"
    email_claim: str = "email"
    name_claim: str = "name"
    groups_claim: str = "groups"

    # Custom claims to extract
    custom_claims: List[str] = field(default_factory=list)

    # Allowed algorithms (for security)
    allowed_algorithms: List[str] = field(default_factory=lambda: ["RS256", "ES256", "ES512"])

    # Discovery configuration
    discovery_enabled: bool = True
    discovery_cache_ttl: int = 3600  # 1 hour in seconds

    # Token validation settings
    require_email: bool = False
    require_groups: bool = False
    allowed_groups: List[str] = field(default_factory=list)

    # Clock skew tolerance (seconds)
    clock_skew_tolerance: int = 30

    @classmethod
    def from_environment(cls, prefix: str = "OIDC_") -> "OIDCConfig":
        """
        Load configuration from environment variables.

        Args:
            prefix: Prefix for environment variables (default: "OIDC_")

        Returns:
            OIDCConfig instance with values from environment
        """

        def get_env(key: str, default: Any = None, required: bool = False) -> Any:
            """Helper to get environment variable."""
            full_key = prefix + key
            value = os.getenv(full_key, default)
            if required and value is None:
                raise OIDCConfigurationError(f"Required environment variable not set: {full_key}")
            return value

        # Core settings
        enabled = get_env("ENABLED", "false").lower() == "true"
        issuer = get_env("ISSUER", "")
        audience = get_env("AUDIENCE", "")

        # If enabled, issuer and audience are required
        if enabled:
            if not issuer:
                raise OIDCConfigurationError(f"{prefix}ISSUER must be set when OIDC is enabled")
            if not audience:
                raise OIDCConfigurationError(f"{prefix}AUDIENCE must be set when OIDC is enabled")

        # Optional settings
        client_id = get_env("CLIENT_ID")
        client_secret = get_env("CLIENT_SECRET")

        # Cache settings
        jwks_cache_ttl = int(get_env("JWKS_CACHE_TTL", "300"))
        jwks_cache_size = int(get_env("JWKS_CACHE_SIZE", "10"))

        # Token introspection
        token_introspection_url = get_env("TOKEN_INTROSPECTION_URL")
        token_introspection_client_id = get_env("TOKEN_INTROSPECTION_CLIENT_ID")
        token_introspection_client_secret = get_env("TOKEN_INTROSPECTION_CLIENT_SECRET")

        # Claim mappings
        user_id_claim = get_env("USER_ID_CLAIM", "sub")
        email_claim = get_env("EMAIL_CLAIM", "email")
        name_claim = get_env("NAME_CLAIM", "name")
        groups_claim = get_env("GROUPS_CLAIM", "groups")

        # Custom claims
        custom_claims_str = get_env("CUSTOM_CLAIMS", "")
        custom_claims = [c.strip() for c in custom_claims_str.split(",") if c.strip()]

        # Allowed algorithms
        allowed_algorithms_str = get_env("ALLOWED_ALGORITHMS", "RS256,ES256,ES512")
        allowed_algorithms = [a.strip() for a in allowed_algorithms_str.split(",") if a.strip()]

        # Discovery settings
        discovery_enabled = get_env("DISCOVERY_ENABLED", "true").lower() == "true"
        discovery_cache_ttl = int(get_env("DISCOVERY_CACHE_TTL", "3600"))

        # Token validation settings
        require_email = get_env("REQUIRE_EMAIL", "false").lower() == "true"
        require_groups = get_env("REQUIRE_GROUPS", "false").lower() == "true"
        allowed_groups_str = get_env("ALLOWED_GROUPS", "")
        allowed_groups = [g.strip() for g in allowed_groups_str.split(",") if g.strip()]

        # Clock skew tolerance
        clock_skew_tolerance = int(get_env("CLOCK_SKEW_TOLERANCE", "30"))

        return cls(
            enabled=enabled,
            issuer=issuer,
            audience=audience,
            client_id=client_id,
            client_secret=client_secret,
            jwks_cache_ttl=jwks_cache_ttl,
            jwks_cache_size=jwks_cache_size,
            token_introspection_url=token_introspection_url,
            token_introspection_client_id=token_introspection_client_id,
            token_introspection_client_secret=token_introspection_client_secret,
            user_id_claim=user_id_claim,
            email_claim=email_claim,
            name_claim=name_claim,
            groups_claim=groups_claim,
            custom_claims=custom_claims,
            allowed_algorithms=allowed_algorithms,
            discovery_enabled=discovery_enabled,
            discovery_cache_ttl=discovery_cache_ttl,
            require_email=require_email,
            require_groups=require_groups,
            allowed_groups=allowed_groups,
            clock_skew_tolerance=clock_skew_tolerance,
        )

    def validate(self) -> None:
        """
        Validate configuration.

        Raises:
            OIDCConfigurationError: If configuration is invalid
        """
        if not self.enabled:
            return

        if not self.issuer:
            raise OIDCConfigurationError("issuer must be set when OIDC is enabled")

        if not self.audience:
            raise OIDCConfigurationError("audience must be set when OIDC is enabled")

        if self.jwks_cache_ttl < 0:
            raise OIDCConfigurationError("jwks_cache_ttl must be non-negative")

        if self.jwks_cache_size < 1:
            raise OIDCConfigurationError("jwks_cache_size must be at least 1")

        if self.clock_skew_tolerance < 0:
            raise OIDCConfigurationError("clock_skew_tolerance must be non-negative")

        if not self.allowed_algorithms:
            raise OIDCConfigurationError("allowed_algorithms must contain at least one algorithm")

    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary (for logging, etc.)."""
        return {
            "enabled": self.enabled,
            "issuer": self.issuer,
            "audience": self.audience,
            "client_id": self.client_id,
            "jwks_cache_ttl": self.jwks_cache_ttl,
            "jwks_cache_size": self.jwks_cache_size,
            "user_id_claim": self.user_id_claim,
            "email_claim": self.email_claim,
            "name_claim": self.name_claim,
            "groups_claim": self.groups_claim,
            "custom_claims": self.custom_claims,
            "allowed_algorithms": self.allowed_algorithms,
            "discovery_enabled": self.discovery_enabled,
            "require_email": self.require_email,
            "require_groups": self.require_groups,
            "allowed_groups": self.allowed_groups,
            "clock_skew_tolerance": self.clock_skew_tolerance,
        }

    @property
    def jwks_url(self) -> str:
        """Get the JWKS URL from issuer."""
        if not self.issuer:
            raise OIDCConfigurationError("issuer must be set to get JWKS URL")
        return f"{self.issuer}/.well-known/openid-configuration/jwks"

    @property
    def discovery_url(self) -> str:
        """Get the OIDC discovery URL from issuer."""
        if not self.issuer:
            raise OIDCConfigurationError("issuer must be set to get discovery URL")
        return f"{self.issuer}/.well-known/openid-configuration"


# Default configuration (can be overridden)
def get_default_config() -> OIDCConfig:
    """Get default OIDC configuration from environment."""
    return OIDCConfig.from_environment()


# Global configuration instance (initialized on first use)
_config: Optional[OIDCConfig] = None


def get_config() -> OIDCConfig:
    """Get the global OIDC configuration."""
    global _config
    if _config is None:
        _config = get_default_config()
        _config.validate()
    return _config


def set_config(config: OIDCConfig) -> None:
    """Set the global OIDC configuration."""
    global _config
    config.validate()
    _config = config


def reset_config() -> None:
    """Reset the global OIDC configuration."""
    global _config
    _config = None
