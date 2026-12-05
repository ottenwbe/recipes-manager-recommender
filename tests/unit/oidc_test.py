# Copyright (c) 2021-2026 Beate Ottenwälder
# SPDX-License-Identifier: MIT

"""Unit tests for the OIDC module (config, middleware, validator)."""

import time
from unittest.mock import patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from flask import Flask, g

from oidc.config import OIDCConfig, reset_config, set_config
from oidc.exceptions import (
    OIDCConfigurationError,
    OIDCTokenClaimError,
    OIDCTokenExpiredError,
    OIDCTokenSignatureError,
)
from oidc.middleware import OIDCMiddleware, oidc_required
from oidc.validator import OIDCValidator, UserInfo

ISSUER = "https://issuer.test/realms/master"
AUDIENCE = "recipes-manager-recommender"


@pytest.fixture(autouse=True)
def reset_oidc_global():
    reset_config()
    yield
    reset_config()


# --- Configuration ---


def test_config_defaults_to_disabled():
    config = OIDCConfig()
    assert config.enabled is False
    config.validate()  # disabled config validates without issuer/audience


def test_config_from_environment_requires_issuer_when_enabled(monkeypatch):
    monkeypatch.setenv("OIDC_ENABLED", "true")
    monkeypatch.delenv("OIDC_ISSUER", raising=False)
    monkeypatch.delenv("OIDC_AUDIENCE", raising=False)
    with pytest.raises(OIDCConfigurationError):
        OIDCConfig.from_environment()


def test_config_from_environment(monkeypatch):
    monkeypatch.setenv("OIDC_ENABLED", "true")
    monkeypatch.setenv("OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("OIDC_AUDIENCE", AUDIENCE)
    config = OIDCConfig.from_environment()
    assert config.enabled is True
    assert config.issuer == ISSUER
    assert config.audience == AUDIENCE
    config.validate()


# --- Middleware ---


def test_is_health_check_requires_exact_match():
    middleware = OIDCMiddleware(config=OIDCConfig())
    for path in ["/health", "/health/", "/health/ready", "/health/live", "/healthz"]:
        assert middleware._is_health_check(path) is True
    # Regression: prefix matching used to bypass auth for paths like
    # "/healthcheck" or "/api/v1/health"
    for path in ["/healthcheck", "/api/v1/health", "/health-status", "/"]:
        assert middleware._is_health_check(path) is False


def _protected_app():
    app = Flask(__name__)

    @app.route("/protected")
    @oidc_required
    def protected():
        return "ok"

    return app


def test_oidc_required_disabled_allows_request():
    set_config(OIDCConfig(enabled=False))
    app = _protected_app()
    assert app.test_client().get("/protected").status_code == 200


def test_oidc_required_enabled_without_token_returns_401():
    set_config(OIDCConfig(enabled=True, issuer=ISSUER, audience=AUDIENCE))
    app = _protected_app()
    assert app.test_client().get("/protected").status_code == 401


def test_oidc_required_with_authenticated_user_passes():
    set_config(OIDCConfig(enabled=True, issuer=ISSUER, audience=AUDIENCE))
    app = _protected_app()

    @app.before_request
    def inject_user():
        g.oidc_user = UserInfo(user_id="user-1")

    assert app.test_client().get("/protected").status_code == 200


def test_oidc_required_groups_mismatch_returns_403():
    set_config(OIDCConfig(enabled=True, issuer=ISSUER, audience=AUDIENCE))
    app = _protected_app()

    @app.before_request
    def inject_user():
        g.oidc_user = UserInfo(user_id="user-1", groups=["viewer"])

    @app.route("/admin")
    @oidc_required(groups=["admin"])
    def admin():
        return "ok"

    assert app.test_client().get("/admin").status_code == 403


def test_oidc_required_groups_match_returns_200():
    set_config(OIDCConfig(enabled=True, issuer=ISSUER, audience=AUDIENCE))
    app = _protected_app()

    @app.before_request
    def inject_user():
        g.oidc_user = UserInfo(user_id="user-1", groups=["admin", "viewer"])

    @app.route("/admin")
    @oidc_required(groups=["admin"])
    def admin():
        return "ok"

    assert app.test_client().get("/admin").status_code == 200


# --- Validator (real RS256 signatures) ---


@pytest.fixture(scope="module")
def rsa_keys():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    from jwt.algorithms import RSAAlgorithm

    public_jwk = RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    return private_key, public_jwk


def make_token(
    private_key,
    *,
    kid="test-kid",
    issuer=ISSUER,
    audience=AUDIENCE,
    exp_offset=300,
):
    now = int(time.time())
    payload = {
        "sub": "user-1",
        "iss": issuer,
        "aud": audience,
        "iat": now,
        "exp": now + exp_offset,
    }
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture
def validator_setup(rsa_keys):
    from jwt import PyJWK

    private_key, public_jwk = rsa_keys
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    config = OIDCConfig(enabled=True, issuer=ISSUER, audience=AUDIENCE)
    validator = OIDCValidator(config)
    # get_pyjwt_key must return a key object PyJWT can verify with
    public_key = PyJWK.from_dict(public_jwk).key
    with patch.object(validator.jwks_client, "get_pyjwt_key", return_value=public_key):
        yield validator, private_key, other_key


def test_validate_and_verify_success(validator_setup):
    validator, private_key, _ = validator_setup
    user_info = validator.validate_and_verify(make_token(private_key))
    assert user_info.user_id == "user-1"


def test_validate_and_verify_expired_token(validator_setup):
    validator, private_key, _ = validator_setup
    token = make_token(private_key, exp_offset=-60)
    with pytest.raises(OIDCTokenExpiredError):
        validator.validate_and_verify(token)


def test_validate_and_verify_invalid_signature(validator_setup):
    validator, _, other_key = validator_setup
    token = make_token(other_key)
    with pytest.raises(OIDCTokenSignatureError):
        validator.validate_and_verify(token)


def test_validate_and_verify_wrong_issuer(validator_setup):
    validator, private_key, _ = validator_setup
    token = make_token(private_key, issuer="https://evil.test")
    with pytest.raises(OIDCTokenClaimError):
        validator.validate_and_verify(token)


def test_middleware_populates_request_context(validator_setup):
    """End-to-end: middleware validates a bearer token and stores user in g."""
    validator, private_key, _ = validator_setup
    app = Flask(__name__)
    middleware = OIDCMiddleware(
        config=OIDCConfig(enabled=True, issuer=ISSUER, audience=AUDIENCE), validator=validator
    )
    middleware.init_app(app)

    @app.route("/whoami")
    def whoami():
        user = getattr(g, "oidc_user", None)
        return {"user": user.user_id if user else None}

    token = make_token(private_key)
    response = app.test_client().get("/whoami", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.get_json() == {"user": "user-1"}
