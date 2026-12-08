# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""
Configuration Module

Handles application configuration using dataclasses and environment variables.
"""

import os
from typing import Optional

try:
    from importlib.metadata import version as get_package_version

    PACKAGE_VERSION: Optional[str] = get_package_version("recipes-manager-recommender")
except Exception:
    PACKAGE_VERSION = None
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import yaml


@dataclass
class RateLimitConfig:
    """Rate limiting configuration."""

    # Maximum requests per minute per client
    limit_per_minute: int = 30

    # Maximum number of clients to track
    max_tracked_clients: int = 10000

    # Pepper for hashing client IPs (optional, for security)
    pepper: Optional[str] = None

    # Window size in seconds
    window_seconds: int = 60


@dataclass
class ProxyConfig:
    """Proxy configuration."""

    # Number of X-Forwarded-For hops to trust
    x_for: int = 1

    # Number of gunicorn workers
    gunicorn_workers: int = 1


@dataclass
class ServerConfig:
    """Server configuration."""

    # Recipe server URL
    recipe_server: str = "localhost:8080"

    # Default recipe server (fallback)
    default_recipe_server: str = "localhost:8080"

    # Whether to verify SSL certificates for backend connections
    # For production: True (secure, default)
    # For local development: Can be set to False via RECOMMENDER_VERIFY_SSL=false
    verify_ssl: bool = True


@dataclass
class Config:
    """
    Main application configuration.

    All configuration values can be set via environment variables.
    Environment variable names are the uppercase version of the field name
    with the module prefix (e.g., RECOMMENDER_LIMIT_PER_MINUTE).
    """

    # Environment name
    env: str = os.environ.get("FLASK_ENV", "production")

    # Debug mode
    debug: bool = os.environ.get("FLASK_DEBUG", "false").lower() == "true"

    # Application version (from package metadata)
    version: str = PACKAGE_VERSION or "0.1.4"

    # Log level
    log_level: str = os.environ.get("LOG_LEVEL", "INFO")

    # Rate limiting
    rate_limit: RateLimitConfig = field(default_factory=RateLimitConfig)

    # Proxy configuration
    proxy: ProxyConfig = field(default_factory=ProxyConfig)

    # Server configuration
    server: ServerConfig = field(default_factory=ServerConfig)

    # Whether to enable test mode (for testing only)
    testing: bool = False

    def __post_init__(self):
        """Post-initialization processing."""
        # Load from environment variables
        self._load_from_env()

        # Validate configuration
        self._validate()

    def _load_from_env(self) -> None:
        """Load configuration from environment variables."""
        # Load rate limit config
        if "RECOMMENDER_RATE_LIMIT_PER_MINUTE" in os.environ:
            self.rate_limit.limit_per_minute = int(os.environ["RECOMMENDER_RATE_LIMIT_PER_MINUTE"])
        if "RECOMMENDER_MAX_TRACKED_CLIENTS" in os.environ:
            self.rate_limit.max_tracked_clients = int(os.environ["RECOMMENDER_MAX_TRACKED_CLIENTS"])
        if "RECOMMENDER_RATE_LIMIT_PEPPER" in os.environ:
            self.rate_limit.pepper = os.environ["RECOMMENDER_RATE_LIMIT_PEPPER"]

        # Load proxy config
        if "RECOMMENDER_PROXY_X_FOR" in os.environ:
            self.proxy.x_for = int(os.environ["RECOMMENDER_PROXY_X_FOR"])
        if "RECOMMENDER_GUNICORN_WORKERS" in os.environ:
            self.proxy.gunicorn_workers = int(os.environ["RECOMMENDER_GUNICORN_WORKERS"])

        # Load server config
        if "RECIPE_SERVER" in os.environ:
            self.server.recipe_server = os.environ["RECIPE_SERVER"]
        if "RECOMMENDER_VERIFY_SSL" in os.environ:
            self.server.verify_ssl = os.environ["RECOMMENDER_VERIFY_SSL"].lower() in (
                "true",
                "1",
                "yes",
            )

    def _validate(self) -> None:
        """Validate configuration values."""
        if self.rate_limit.limit_per_minute < 0:
            raise ValueError("RECOMMENDER_RATE_LIMIT_PER_MINUTE must be non-negative")
        if self.rate_limit.max_tracked_clients < 0:
            raise ValueError("RECOMMENDER_MAX_TRACKED_CLIENTS must be non-negative")
        if self.proxy.x_for < 0:
            raise ValueError("RECOMMENDER_PROXY_X_FOR must be non-negative")
        if self.proxy.gunicorn_workers < 1:
            raise ValueError("RECOMMENDER_GUNICORN_WORKERS must be at least 1")

    @classmethod
    def from_yaml(cls, file_path: str) -> "Config":
        """
        Create configuration from YAML file.

        Args:
            file_path: Path to YAML configuration file.

        Returns:
            Config instance.
        """
        try:
            with open(file_path, "r") as f:
                data = yaml.safe_load(f) or {}
        except FileNotFoundError:
            data = {}

        # Convert nested dicts to appropriate types
        config_data = cls._convert_data(data)

        # Create config instance
        config = cls(**config_data)

        # Override with environment variables
        config._load_from_env()
        config._validate()

        return config

    @staticmethod
    def _convert_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """Convert configuration data to appropriate types."""
        result: Dict[str, Any] = {}

        for key, value in data.items():
            # Convert keys to snake_case
            snake_key = key.replace("-", "_").replace(" ", "_").lower()

            if isinstance(value, dict):
                # Handle nested configuration
                if "rate_limit" in snake_key:
                    result["rate_limit"] = RateLimitConfig(**value)
                elif "proxy" in snake_key:
                    result["proxy"] = ProxyConfig(**value)
                elif "server" in snake_key:
                    result["server"] = ServerConfig(**value)
                else:
                    result[snake_key] = value
            else:
                result[snake_key] = value

        return result

    def to_dict(self) -> Dict[str, Any]:
        """
        Convert configuration to dictionary.

        Returns:
            Dictionary representation of the configuration.
        """
        return {
            "env": self.env,
            "debug": self.debug,
            "version": self.version,
            "log_level": self.log_level,
            "testing": self.testing,
            "rate_limit": {
                "limit_per_minute": self.rate_limit.limit_per_minute,
                "max_tracked_clients": self.rate_limit.max_tracked_clients,
                "pepper": self.rate_limit.pepper,
                "window_seconds": self.rate_limit.window_seconds,
            },
            "proxy": {
                "x_for": self.proxy.x_for,
                "gunicorn_workers": self.proxy.gunicorn_workers,
            },
            "server": {
                "recipe_server": self.server.recipe_server,
                "default_recipe_server": self.server.default_recipe_server,
            },
        }


def get_config_from_env() -> Config:
    """
    Create configuration from environment variables.

    This function attempts to load configuration from:
    1. Environment variables
    2. YAML configuration files (config.yml, /etc/recipes-recommendations/config.yml)

    Returns:
        Config instance.
    """
    # Try to load from YAML files first
    config_files = [
        "config.yml",
        "/etc/recipes-recommendations/config.yml",
    ]

    for config_file in config_files:
        if os.path.isfile(config_file):
            try:
                return Config.from_yaml(config_file)
            except Exception as e:
                print(f"Warning: Could not load config from {config_file}: {e}")

    # Fall back to default configuration with environment variables
    return Config()


# Default configuration instance (can be used for backwards compatibility)
_default_config: Optional[Config] = None


def get_default_config() -> Config:
    """
    Get the default configuration instance.

    Returns:
        Config instance.
    """
    global _default_config
    if _default_config is None:
        _default_config = get_config_from_env()
    return _default_config


def reset_default_config() -> None:
    """Reset the default configuration instance."""
    global _default_config
    _default_config = None


# For backwards compatibility with the old RecipeStatsConfig
class RecipeStatsConfig:
    """
    Legacy configuration class for backwards compatibility.

    This class is kept for compatibility with existing code.
    New code should use the Config class instead.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            config = get_default_config()
            cls._instance = cls.__RecipeStatsConfig(config)
        return cls._instance

    class __RecipeStatsConfig:
        def __init__(self, config: Config):
            self.RECIPE_SERVER = config.server.recipe_server

        def make_config(self) -> None:
            """Create configuration (no-op for backwards compatibility)."""
            pass
