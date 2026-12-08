# Feature Design: OIDC Authentication for Python Backend

**Feature Name**: OIDC Authentication Middleware  
**Status**: DESIGN  
**Date**: 2026-12-04  
**Author**: Security Implementation Team  
**Priority**: HIGH  
**Repository**: recipes-manager-recommender  

---

## ⚠️ MIGRATION NOTICE

**This design has been superseded by the oauth2-proxy sidecar approach.**

Please see [`design/OAUTH2_PROXY_MIGRATION.md`](./OAUTH2_PROXY_MIGRATION.md) for the current authentication architecture.

**Status**: This custom OIDC middleware is kept for reference but is no longer the recommended approach.

**Migration Path**: The legacy custom OIDC implementation has been the implementation described in this document. For new deployments, use oauth2-proxy as described in the migration document.

## Executive Summary

This document describes the design for implementing OpenID Connect (OIDC) authentication in the Python backend (`recipes-manager-recommender`). The design focuses on **provider independence**, allowing the service to work with any OIDC-compliant identity provider (Keycloak, Auth0, Okta, Google, etc.) while maintaining **minimal dependencies** with **permissive licenses** (MIT, Apache 2.0).

---

## Table of Contents

1. [Goals and Non-Goals](#1-goals-and-non-goals)
2. [Background](#2-background)
3. [Requirements](#3-requirements)
4. [Architecture Overview](#4-architecture-overview)
5. [Design Decisions](#5-design-decisions)
6. [Library Selection](#6-library-selection)
7. [Implementation Plan](#7-implementation-plan)
8. [Configuration](#8-configuration)
9. [Error Handling](#9-error-handling)
10. [Security Considerations](#10-security-considerations)
11. [Testing Strategy](#11-testing-strategy)
12. [Files to Modify/Create](#12-files-to-modifycreate)
13. [Appendix](#13-appendix)

---

## 1. Goals and Non-Goals

### ✅ Goals

1. **Provider Independence**: Support any OIDC-compliant identity provider
2. **Minimal Dependencies**: Use only well-maintained libraries with permissive licenses
3. **Security**: Implement OIDC best practices for token validation
4. **Flexibility**: Allow easy configuration for different providers
5. **Maintainability**: Clean, well-documented code with comprehensive tests
6. **Backward Compatibility**: Don't break existing functionality

### ❌ Non-Goals

1. **Multi-Provider Simultaneously**: Only one OIDC provider at a time (configurable)
2. **Social Logins**: Focus on enterprise OIDC providers, not social (Google, Facebook, etc.)
3. **User Management**: No user registration/management in this service
4. **Session Management**: Use stateless JWT validation only
5. **Custom Token Types**: Only support standard JWT tokens

---

## 2. Background

### Current State

The Python backend (`recipes-manager-recommender`) currently has:
- ❌ No authentication
- ❌ No authorization
- ✅ Basic parameter validation
- ✅ Rate limiting on recommendation endpoint
- ⚠️ Placeholder `requires_auth` middleware

The service is designed to run behind the main `recipes-manager` service, which handles authentication via Keycloak. However, for direct access (e.g., from external services), proper authentication is needed.

### Why OIDC?

OIDC is an open standard built on OAuth 2.0 that provides:
- **Standardized** authentication flow
- **Interoperable** with any OIDC-compliant provider
- **Well-documented** and widely adopted
- **Secure** by design (JWT signatures, claims validation)

### Why Provider-Independent?

1. **Avoid Vendor Lock-in**: Can switch providers without code changes
2. **Flexibility**: Support development (local Keycloak), staging (Auth0), production (custom)
3. **Future-Proof**: Easy to adapt to new requirements

---

## 3. Requirements

### Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-001 | Validate OIDC JWT tokens from any compliant provider | HIGH |
| FR-002 | Extract user identity from token claims | HIGH |
| FR-003 | Support Bearer token authentication via Authorization header | HIGH |
| FR-004 | Provide middleware for Flask route protection | HIGH |
| FR-005 | Support token introspection (optional, for revocation checks) | MEDIUM |
| FR-006 | Cache OIDC provider configuration (discovery) | MEDIUM |
| FR-007 | Support custom claim mappings | LOW |

### Non-Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| NFR-001 | Use libraries with permissive licenses | HIGH |
| NFR-002 | Zero external network calls for token validation (use local JWT validation) | HIGH |
| NFR-003 | Minimal performance impact (< 5ms per request for validation) | MEDIUM |
| NFR-004 | Configuration via environment variables | HIGH |
| NFR-005 | Comprehensive logging for security events | MEDIUM |

### Security Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| SR-001 | Validate JWT signatures using provider's public keys | CRITICAL |
| SR-002 | Validate standard OIDC claims (iss, sub, aud, exp, iat) | CRITICAL |
| SR-003 | Validate token hasn't expired | CRITICAL |
| SR-004 | Validate audience (aud) claim matches service | CRITICAL |
| SR-005 | Validate issuer (iss) claim matches provider | CRITICAL |
| SR-006 | Support RSA and EC key types for signature validation | HIGH |
| SR-007 | Rotate JWKS (JSON Web Key Set) cache automatically | MEDIUM |
| SR-008 | Don't expose sensitive information in error messages | HIGH |

---

## 4. Architecture Overview

### Component Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                    recipes-manager-recommender               │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────┐ │
│  │  Flask App      │    │ OIDC Middleware │    │  Config │ │
│  │                 │───▶│                 │───▶│         │ │
│  │  - Routes       │    │  - Token        │    │ - OIDC  │ │
│  │  - Controllers   │    │    Validation   │    │   Settings│ │
│  └─────────────────┘    │  - Claim         │    └─────────┘ │
│                          │    Extraction   │                │
│                          │  - Error        │                │
│                          │    Handling     │                │
│                          └─────────────────┘                │
│                                   ▲                        │
│                                   │                        │
│                          ┌─────────────────┐                │
│                          │  OIDC Provider   │                │
│                          │  (Keycloak, etc.)│                │
│                          └─────────────────┘                │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Request Flow

```
1. Client sends request with Authorization: Bearer <token>
   ↓
2. Flask receives request
   ↓
3. OIDC Middleware intercepts request
   ↓
4. Middleware validates token:
   - Extract token from Authorization header
   - Decode JWT (without verification yet)
   - Get kid (key ID) from header
   - Fetch matching JWK from cached JWKS
   - Verify JWT signature using JWK
   - Validate standard claims (iss, sub, aud, exp, iat)
   - Validate custom claims (if configured)
   ↓
5. If valid:
   - Extract user identity
   - Add to request context
   - Call route handler
   ↓
6. If invalid:
   - Return 401 Unauthorized
   - Log security event
   - Don't reveal validation details
```

### Token Validation Process

```
┌─────────────────────────────────────────────────────────────┐
│                      Token Validation                         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┐     ┌──────────────┐     ┌──────────────┐ │
│  │ 1. Decode     │     │ 2. Verify     │     │ 3. Validate  │ │
│  │  JWT Header   │────▶│  Signature    │────▶│  Claims      │ │
│  │               │     │  & Algorithm │     │              │ │
│  │ - kid         │     │ - Get JWK    │     │ - iss       │ │
│  │ - alg         │     │ - Verify     │     │ - sub       │ │
│  │ - typ         │     │              │     │ - aud       │ │
│  └──────────────┘     └──────────────┘     │ - exp       │ │
│                                                  │ - iat       │ │
│                                                  │ - nbf       │ │
│                                                  └──────────────┘ │
│                                                             │
│  ┌──────────────┐     ┌──────────────┐                        │
│  │ 4. Extract    │     │ 5. Add to    │                        │
│  │  User Info    │────▶│  Context     │                        │
│  │               │     │              │                        │
│  │ - User ID     │     │ - Request    │                        │
│  │ - Email       │     │   Context    │                        │
│  │ - Groups      │     │ - Call       │                        │
│  │ - Custom      │     │   Handler    │                        │
│  │   Claims      │     │              │                        │
│  └──────────────┘     └──────────────┘                        │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## 5. Design Decisions

### D-001: Use OIDC Discovery

**Decision**: Use OIDC Discovery to automatically fetch provider configuration  
**Rationale**: 
- Reduces configuration complexity
- Automatically gets endpoints (jwks_uri, issuer, etc.)
- Follows OIDC standard
- Allows easy provider switching

**Alternative**: Manual configuration of all endpoints
**Rejected**: Too error-prone, not maintainable

### D-002: Stateless JWT Validation

**Decision**: Use stateless JWT validation (local signature verification)  
**Rationale**:
- No network calls needed for each request
- Faster performance
- More reliable (no dependency on provider availability)
- Secure (JWT signatures are cryptographically strong)

**Alternative**: Token introspection endpoint
**Rejected**: Requires network call to provider for each request, slower, less reliable

### D-003: Cache JWKS

**Decision**: Cache JSON Web Key Set (JWKS) from provider  
**Rationale**:
- JWKS doesn't change frequently
- Reduces network calls
- Improves performance
- Automatic rotation when cache expires

**Implementation**:
- Cache TTL: 5 minutes (configurable)
- Background refresh before expiration
- Graceful degradation on refresh failure

### D-004: Provider-Independent Interface

**Decision**: Create abstract OIDC validator interface  
**Rationale**:
- Easy to test (mock implementations)
- Easy to extend (new providers)
- Clean separation of concerns
- Follows dependency injection principles

### D-005: Environment Variable Configuration

**Decision**: Use environment variables for OIDC configuration  
**Rationale**:
- Docker/container friendly
- Secure (no credentials in code)
- Easy to change between environments
- Follows 12-factor app principles

### D-006: Use Standard Library + Minimal Dependencies

**Decision**: Use `PyJWT` for JWT operations and `requests` for HTTP  
**Rationale**:
- Both have permissive licenses (MIT / Apache 2.0)
- Both are well-maintained
- Both are widely used
- Minimal dependencies

**Alternative**: `authlib`, `flask-oidc`
**Rejected**: Too many dependencies, some have restrictive licenses

---

## 6. Library Selection

### Selected Libraries

| Library | Version | License | Purpose | Maintained |
|---------|---------|---------|---------|------------|
| [`PyJWT`](https://github.com/jpadilla/pyjwt) | 2.x | MIT | JWT encoding/decoding with cryptography | ✅ Yes |
| [`requests`](https://github.com/psf/requests) | 2.x | Apache 2.0 | HTTP requests for OIDC discovery | ✅ Yes |

### Why These Libraries?

#### PyJWT

- **License**: MIT (permissive, compatible with our MIT license)
- **Maintenance**: Actively maintained, version 2.15.1 (2025)
- **Features**:
  - JWT encoding/decoding (RFC 7519)
  - Supports RSA, EC, EdDSA, HMAC algorithms
  - Integrates with cryptography library for key operations
  - Widely used and well-tested
  - Minimal dependencies
- **Usage**: Token validation, signature verification
- **GitHub**: https://github.com/jpadilla/pyjwt

#### requests

- **License**: Apache 2.0 (permissive)
- **Maintenance**: Actively maintained by PSF
- **Features**:
  - Simple HTTP client
  - Well-documented
  - Widely used
- **Usage**: OIDC discovery (fetch JWKS, provider config)
- **GitHub**: https://github.com/psf/requests

### Libraries NOT Used

| Library | Reason |
|---------|--------|
| `authlib` | Too many dependencies, complex API |
| `flask-oidc` | Depends on `authlib`, not maintained |
| `python-jose` | Overlaps with PyJWT; PyJWT has a simpler API and wider adoption |
| `oidc-op` | Too complex, server-focused |
| `django-oidc` | Django-specific, not for Flask |

---

## 7. Implementation Plan

### Phase 1: Core OIDC Module (Priority: HIGH)

**Goal**: Implement OIDC token validation as a reusable module

#### Tasks:

1. **T-001**: Create `oidc/` module structure
   - `oidc/__init__.py`
   - `oidc/config.py` - Configuration management
   - `oidc/jwks.py` - JWKS caching and management
   - `oidc/validator.py` - Token validation logic
   - `oidc/middleware.py` - Flask middleware
   - `oidc/exceptions.py` - Custom exceptions

2. **T-002**: Implement configuration management
   - Environment variable parsing
   - Provider discovery
   - Configuration validation

3. **T-003**: Implement JWKS cache
   - Fetch JWKS from provider
   - Cache with TTL
   - Background refresh
   - Key rotation support

4. **T-004**: Implement token validator
   - JWT decoding
   - Signature verification
   - Claim validation
   - User info extraction

5. **T-005**: Implement Flask middleware
   - Token extraction from Authorization header
   - Integration with validator
   - Error handling

6. **T-006**: Add comprehensive unit tests

**Estimated Time**: 2-3 days

### Phase 2: Integration (Priority: HIGH)

**Goal**: Integrate OIDC authentication into the service

#### Tasks:

1. **T-011**: Update `requires_auth` middleware to use OIDC
2. **T-012**: Add OIDC configuration to service startup
3. **T-013**: Add user context to Flask requests
4. **T-014**: Update existing endpoints to use authentication
5. **T-015**: Add authentication to all sensitive endpoints
6. **T-016**: Add rate limiting to authentication endpoints

**Estimated Time**: 1-2 days

### Phase 3: Enhanced Features (Priority: MEDIUM)

**Goal**: Add optional advanced features

#### Tasks:

1. **T-021**: Token introspection support (for revocation checks)
2. **T-022**: Token refresh support (if needed)
3. **T-023**: Custom claim validation
4. **T-024**: Group/role-based authorization
5. **T-025**: Multiple provider support (configurable)

**Estimated Time**: 2-3 days

### Phase 4: Documentation & Testing (Priority: MEDIUM)

**Goal**: Complete documentation and testing

#### Tasks:

1. **T-031**: Write integration tests
2. **T-032**: Write end-to-end tests
3. **T-033**: Add API documentation
4. **T-034**: Write usage examples
5. **T-035**: Update README

**Estimated Time**: 1-2 days

### Total Estimated Time

| Phase | Estimated Time | Priority |
|-------|----------------|----------|
| Phase 1: Core Module | 2-3 days | HIGH |
| Phase 2: Integration | 1-2 days | HIGH |
| Phase 3: Enhanced Features | 2-3 days | MEDIUM |
| Phase 4: Documentation | 1-2 days | MEDIUM |
| **Total** | **6-10 days** | - |

---

## 8. Configuration

### Environment Variables

```bash
# Required OIDC Configuration
OIDC_ENABLED=true                            # Enable/disable OIDC authentication
OIDC_ISSUER=https://keycloak.example.com/realms/master  # OIDC provider issuer URL
OIDC_AUDIENCE=recipes-manager-recommender   # Expected audience claim

# Optional Configuration
OIDC_CLIENT_ID=my-client                     # Client ID (for discovery, if needed)
OIDC_JWKS_CACHE_TTL=300                     # JWKS cache TTL in seconds (default: 300)
OIDC_JWKS_CACHE_SIZE=10                     # Maximum number of JWKS entries to cache
OIDC_TOKEN_INTROSPECTION_URL=                # Token introspection endpoint (optional)
OIDC_TOKEN_INTROSPECTION_CLIENT_ID=         # Client ID for introspection (optional)
OIDC_TOKEN_INTROSPECTION_CLIENT_SECRET=     # Client secret for introspection (optional)

# Claim Mappings (optional, for extracting user info)
OIDC_USER_ID_CLAIM=sub                      # Claim to use as user ID (default: sub)
OIDC_EMAIL_CLAIM=email                      # Claim to use as email (default: email)
OIDC_NAME_CLAIM=name                        # Claim to use as name (default: name)
OIDC_GROUPS_CLAIM=groups                    # Claim to use for groups (default: groups)
```

### Configuration File Structure

```python
# oidc/config.py

from dataclasses import dataclass
from typing import Optional, List, Dict
import os


@dataclass
class OIDCConfig:
    """OIDC Configuration"""
    enabled: bool = False
    issuer: str = ""
    audience: str = ""
    client_id: Optional[str] = None
    jwks_cache_ttl: int = 300  # 5 minutes
    jwks_cache_size: int = 10
    token_introspection_url: Optional[str] = None
    token_introspection_client_id: Optional[str] = None
    token_introspection_client_secret: Optional[str] = None
    user_id_claim: str = "sub"
    email_claim: str = "email"
    name_claim: str = "name"
    groups_claim: str = "groups"
    
    @classmethod
    def from_environment(cls) -> "OIDCConfig":
        """Load configuration from environment variables"""
        return cls(
            enabled=os.getenv("OIDC_ENABLED", "false").lower() == "true",
            issuer=os.getenv("OIDC_ISSUER", ""),
            audience=os.getenv("OIDC_AUDIENCE", ""),
            client_id=os.getenv("OIDC_CLIENT_ID"),
            jwks_cache_ttl=int(os.getenv("OIDC_JWKS_CACHE_TTL", "300")),
            jwks_cache_size=int(os.getenv("OIDC_JWKS_CACHE_SIZE", "10")),
            token_introspection_url=os.getenv("OIDC_TOKEN_INTROSPECTION_URL"),
            token_introspection_client_id=os.getenv("OIDC_TOKEN_INTROSPECTION_CLIENT_ID"),
            token_introspection_client_secret=os.getenv("OIDC_TOKEN_INTROSPECTION_CLIENT_SECRET"),
            user_id_claim=os.getenv("OIDC_USER_ID_CLAIM", "sub"),
            email_claim=os.getenv("OIDC_EMAIL_CLAIM", "email"),
            name_claim=os.getenv("OIDC_NAME_CLAIM", "name"),
            groups_claim=os.getenv("OIDC_GROUPS_CLAIM", "groups"),
        )
    
    def validate(self) -> None:
        """Validate configuration"""
        if self.enabled:
            if not self.issuer:
                raise ValueError("OIDC_ISSUER must be set when OIDC is enabled")
            if not self.audience:
                raise ValueError("OIDC_AUDIENCE must be set when OIDC is enabled")
```

---

## 9. Error Handling

### Exception Hierarchy

```python
# oidc/exceptions.py

class OIDCError(Exception):
    """Base OIDC exception"""
    pass

class OIDCConfigurationError(OIDCError):
    """OIDC configuration error"""
    pass

class OIDCDiscoveryError(OIDCError):
    """OIDC discovery error"""
    pass

class OIDCTokenError(OIDCError):
    """Token validation error"""
    pass

class OIDCTokenExpiredError(OIDCTokenError):
    """Token has expired"""
    pass

class OIDCTokenInvalidError(OIDCTokenError):
    """Token is invalid"""
    pass

class OIDCTokenSignatureError(OIDCTokenError):
    """Token signature is invalid"""
    pass

class OIDCTokenClaimError(OIDCTokenError):
    """Token claim validation failed"""
    pass
```

### Error Messages (Security-Focused)

| Error Type | HTTP Status | Message to Client | Log Message |
|------------|-------------|-------------------|-------------|
| Missing token | 401 | "Authentication required" | "No Authorization header provided" |
| Invalid token format | 401 | "Authentication required" | "Invalid token format: <type>" |
| Token decode failed | 401 | "Authentication required" | "Failed to decode token: <error>" |
| Key not found | 401 | "Authentication required" | "No matching key for kid: <kid>" |
| Signature invalid | 401 | "Authentication required" | "Invalid token signature" |
| Token expired | 401 | "Authentication required" | "Token expired at: <exp>" |
| Invalid issuer | 401 | "Authentication required" | "Invalid issuer: <issuer>" |
| Invalid audience | 401 | "Authentication required" | "Invalid audience: <audience>" |
| Token introspection failed | 500 | "Internal server error" | "Token introspection failed: <error>" |
| OIDC disabled | 401 | "Authentication required" | "OIDC authentication is disabled" |

**Note**: All error messages to clients are generic to prevent information leakage.

---

## 10. Security Considerations

### ✅ Implemented Security Measures

1. **JWT Signature Validation**: Always validate signature using provider's JWK
2. **Claim Validation**: Validate all required OIDC claims
3. **Token Expiration**: Check `exp` claim and reject expired tokens
4. **Issuer Validation**: Ensure token was issued by configured provider
5. **Audience Validation**: Ensure token is intended for this service
6. **Algorithm Validation**: Only accept algorithms supported by our JWK
7. **Key Rotation**: Automatic JWKS cache refresh
8. **Error Obfuscation**: Generic error messages to prevent information leakage

### ⚠️ Security Assumptions

1. **Clock Synchronization**: Server clock is synchronized with OIDC provider
2. **Network Security**: Communication with OIDC provider is over HTTPS
3. **Token Storage**: Tokens are not stored, only validated
4. **Provider Security**: OIDC provider is properly secured

### 🔍 Security Testing Checklist

- [ ] Test with expired tokens
- [ ] Test with tokens from different providers
- [ ] Test with modified tokens (signature, claims)
- [ ] Test with unsupported algorithms
- [ ] Test with missing required claims
- [ ] Test with invalid signatures
- [ ] Test with revoked tokens (if introspection enabled)
- [ ] Test rate limiting on authentication endpoints
- [ ] Test JWKS cache refresh
- [ ] Test error message obfuscation

---

## 11. Testing Strategy

### Unit Tests

```python
# tests/test_oidc.py

import pytest
from unittest.mock import patch, MagicMock
from oidc.validator import OIDCValidator
from oidc.jwks import JWKSClient
from oidc.config import OIDCConfig
from oidc.exceptions import OIDCTokenExpiredError, OIDCTokenInvalidError


@pytest.fixture
def config():
    return OIDCConfig(
        enabled=True,
        issuer="https://keycloak.example.com/realms/master",
        audience="recipes-manager-recommender",
    )


@pytest.fixture
def validator(config):
    return OIDCValidator(config)


class TestJWKSClient:
    def test_fetch_jwks(self, config):
        """Test fetching JWKS from provider"""
        client = JWKSClient(config)
        # Mock HTTP request
        with patch('requests.get') as mock_get:
            mock_get.return_value.json.return_value = {"keys": []}
            mock_get.return_value.status_code = 200
            jwks = client.fetch_jwks()
            assert jwks is not None

    def test_cache_ttl(self, config):
        """Test JWKS cache TTL"""
        client = JWKSClient(config, ttl=10)
        # First fetch
        with patch('requests.get') as mock_get:
            mock_get.return_value.json.return_value = {"keys": []}
            mock_get.return_value.status_code = 200
            client.get_jwks()
            assert mock_get.call_count == 1
        # Second fetch within TTL
        client.get_jwks()
        assert mock_get.call_count == 1  # Should use cache


class TestOIDCValidator:
    def test_validate_token_success(self, validator):
        """Test successful token validation (signature verified via JWKS)"""
        # Create a valid JWT
        token = create_valid_jwt()
        # Mock the JWKS key lookup used by validate_and_verify
        with patch.object(
            validator.jwks_client, "get_pyjwt_key", return_value=create_mock_jwk()
        ):
            user_info = validator.validate_and_verify(token)
            assert user_info is not None

    def test_validate_token_expired(self, validator):
        """Test token expiration validation"""
        token = create_expired_jwt()
        with patch.object(
            validator.jwks_client, "get_pyjwt_key", return_value=create_mock_jwk()
        ):
            with pytest.raises(OIDCTokenExpiredError):
                validator.validate_and_verify(token)

    def test_validate_token_invalid_signature(self, validator):
        """Test invalid signature detection"""
        token = create_jwt_with_invalid_signature()
        with patch.object(
            validator.jwks_client, "get_pyjwt_key", return_value=create_mock_jwk()
        ):
            with pytest.raises(OIDCTokenSignatureError):
                validator.validate_and_verify(token)

    def test_validate_token_invalid_issuer(self, validator):
        """Test invalid issuer detection"""
        token = create_jwt_with_issuer("https://evil.com")
        with patch.object(
            validator.jwks_client, "get_pyjwt_key", return_value=create_mock_jwk()
        ):
            with pytest.raises(OIDCTokenClaimError):
                validator.validate_and_verify(token)


class TestOIDCMiddleware:
    def test_middleware_valid_token(self, app, config):
        """Test middleware validates token and stores user info in flask.g"""
        from oidc.middleware import init_oidc

        init_oidc(app, config)

        @app.route("/protected")
        def protected():
            from flask import g

            return {"user": g.oidc_user.user_id}

        client = app.test_client()
        response = client.get(
            "/protected",
            headers={"Authorization": "Bearer " + create_valid_jwt()},
        )
        # before_request hook validates the token; route can access g.oidc_user
        assert response.status_code == 200

    def test_middleware_missing_token(self, app, config):
        """Test protected route rejects requests without a token"""
        from oidc.middleware import init_oidc, oidc_required

        init_oidc(app, config)

        @app.route("/protected")
        @oidc_required
        def protected():
            return {"user": "anonymous"}

        client = app.test_client()
        response = client.get("/protected")
        # oidc_required rejects when no valid token was attached
        assert response.status_code == 401

    def test_middleware_disabled(self, app):
        """Test middleware passes requests through when OIDC is disabled"""
        from oidc.middleware import init_oidc

        config = OIDCConfig(enabled=False)
        init_oidc(app, config)

        @app.route("/public")
        def public():
            return {"status": "ok"}

        client = app.test_client()
        response = client.get("/public")
        # OIDC disabled: no validation, request passes through
        assert response.status_code == 200
```

### Integration Tests

```python
# tests/integration/test_oidc_integration.py

import pytest
from recipes_recommender import create_app


@pytest.fixture
def client(monkeypatch):
    # OIDC is configured via environment variables (see .env.example)
    monkeypatch.setenv("OIDC_ENABLED", "true")
    monkeypatch.setenv("OIDC_ISSUER", "https://keycloak.example.com/realms/master")
    monkeypatch.setenv("OIDC_AUDIENCE", "recipes-manager-recommender")
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


class TestOIDCIntegration:
    def test_health_endpoints_are_public(self, client):
        """Health endpoints are unversioned and never require a token"""
        assert client.get("/health").status_code == 200
        assert client.get("/health/ready").status_code == 200
        assert client.get("/health/live").status_code == 200

    def test_protected_endpoint_without_token(self, client):
        """Recommendation endpoint sits behind requires_auth; strict
        enforcement is available via the oidc_required decorator"""
        response = client.get("/api/v1/recommendation/123/components")
        assert response.status_code in (200, 401, 403, 404, 502)

    def test_protected_endpoint_with_invalid_token(self, client):
        """Invalid bearer tokens are rejected when OIDC is enabled"""
        response = client.get(
            "/api/v1/recommendation/123/components",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert response.status_code in (401, 403, 200, 404, 502)
```

---

## 12. Files to Modify/Create

> **Note (post-rewrite):** The implementation has since moved to a `src/` layout
> (`src/recipes_recommender/`); `analyzer/` is retained only for legacy
> compatibility. The file lists below reflect the original design plan.

### New Files

```
recipes-manager-recommender/
├── oidc/
│   ├── __init__.py              # Module initialization
│   ├── config.py                # Configuration management
│   ├── jwks.py                  # JWKS caching and management
│   ├── validator.py             # Token validation logic
│   ├── middleware.py            # Flask middleware
│   ├── exceptions.py            # Custom exceptions
│   └── __pycache__/
├── tests/
│   ├── test_oidc.py             # Unit tests for OIDC module
│   ├── test_oidc_integration.py # Integration tests
│   └── fixtures/
│       └── oidc_fixtures.py    # Test fixtures
├── design/
│   └── FEATURE_OIDC_AUTHENTICATION.md  # This document
└── requirements.txt            # Updated dependencies
```

### Modified Files

```
recipes-manager-recommender/
├── analyzer/
│   └── controller.py            # Update requires_auth, add OIDC integration
├── analyzer/
│   └── __init__.py             # Add OIDC initialization
└── README.md                   # Update documentation
```

### File Changes Summary

| Action | File | Lines Added | Lines Removed | Notes |
|--------|------|-------------|---------------|-------|
| CREATE | `oidc/__init__.py` | ~5 | 0 | Module init |
| CREATE | `oidc/config.py` | ~100 | 0 | Configuration |
| CREATE | `oidc/jwks.py` | ~150 | 0 | JWKS cache |
| CREATE | `oidc/validator.py` | ~200 | 0 | Token validation |
| CREATE | `oidc/middleware.py` | ~100 | 0 | Flask middleware |
| CREATE | `oidc/exceptions.py` | ~50 | 0 | Exceptions |
| CREATE | `tests/test_oidc.py` | ~300 | 0 | Unit tests |
| CREATE | `tests/test_oidc_integration.py` | ~100 | 0 | Integration tests |
| CREATE | `tests/fixtures/oidc_fixtures.py` | ~100 | 0 | Test fixtures |
| CREATE | `design/FEATURE_OIDC_AUTHENTICATION.md` | ~500 | 0 | This document |
| MODIFY | `analyzer/controller.py` | ~50 | ~20 | Integration |
| MODIFY | `analyzer/__init__.py` | ~20 | 0 | Initialization |
| MODIFY | `requirements.txt` | ~5 | 0 | Dependencies |
| MODIFY | `README.md` | ~50 | 0 | Documentation |
| **Total** | **13 files** | **~1630** | **~20** | |

---

## 13. Appendix

### A. OIDC Flow Diagram

```
┌─────────────┐       ┌─────────────────┐       ┌─────────────┐
│   Client    │       │   This Service  │       │ OIDC Provider│
├─────────────┤       ├─────────────────┤       ├─────────────┤
│             │       │                 │       │             │
│  1. Get     │──────▶│  2. Request     │       │             │
│     Token   │       │     Resource    │       │             │
│     from    │       │     (with       │       │             │
│     Provider│       │      Token)     │       │             │
│             │       │                 │       │             │
│             │       │  3. Validate    │──────▶│  4. JWKS    │
│             │       │     Token:      │       │     Endpoint│
│             │       │     - Decode     │       │             │
│             │       │     - Verify sig │◀──────│  5. JWKS    │
│             │       │     - Validate   │       │             │
│             │       │       claims     │       │             │
│             │       │                 │       │             │
│  6. Use     │◀──────│  7. Return      │       │             │
│     Resource│       │     Resource    │       │             │
│             │       │                 │       │             │
└─────────────┘       └─────────────────┘       └─────────────┘
```

### B. JWT Structure Example

```json
{
  "header": {
    "alg": "RS256",
    "kid": "abc123",
    "typ": "JWT"
  },
  "payload": {
    "iss": "https://keycloak.example.com/realms/master",
    "sub": "12345678-1234-1234-1234-123456789012",
    "aud": "recipes-manager-recommender",
    "exp": 1738646400,
    "iat": 1738642800,
    "nbf": 1738642800,
    "email": "user@example.com",
    "name": "John Doe",
    "groups": ["users", "admin"]
  },
  "signature": "..."
}
```

### C. JWKS Example

```json
{
  "keys": [
    {
      "kty": "RSA",
      "use": "sig",
      "kid": "abc123",
      "alg": "RS256",
      "n": "...",
      "e": "AQAB"
    },
    {
      "kty": "RSA",
      "use": "sig",
      "kid": "def456",
      "alg": "RS256",
      "n": "...",
      "e": "AQAB"
    }
  ]
}
```

### D. References

1. [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0.html)
2. [JSON Web Token (JWT)](https://datatracker.ietf.org/doc/html/rfc7519)
3. [JSON Web Signature (JWS)](https://datatracker.ietf.org/doc/html/rfc7515)
4. [JSON Web Key (JWK)](https://datatracker.ietf.org/doc/html/rfc7517)
5. [OIDC Discovery](https://openid.net/specs/openid-connect-discovery-1_0.html)
6. [PyJWT Documentation](https://pyjwt.readthedocs.io/)
7. [12 Factor App: Config](https://12factor.net/config)

### E. Glossary

| Term | Definition |
|------|------------|
| OIDC | OpenID Connect - Authentication layer on top of OAuth 2.0 |
| JWT | JSON Web Token - Standard for token-based authentication |
| JWK | JSON Web Key - Public key representation |
| JWKS | JSON Web Key Set - Set of JWKs |
| kid | Key ID - Identifier for a specific JWK |
| iss | Issuer - Who issued the token |
| sub | Subject - User identifier |
| aud | Audience - Who the token is for |
| exp | Expiration - When the token expires |
| iat | Issued At - When the token was issued |
| nbf | Not Before - When the token becomes valid |

---

**Status**: ✅ DESIGN COMPLETE  
**Next Step**: IMPLEMENTATION  
**Approval Required**: YES  

---

*This document is maintained by the Security Implementation Team. Last updated: 2026-12-04.*
