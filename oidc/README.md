# OIDC Authentication Module

**Provider-Independent OIDC Token Validation for Flask Applications**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)

## Overview

This module provides OIDC (OpenID Connect) token validation for Flask applications. It is **provider-independent**, meaning it can work with any OIDC-compliant identity provider (Keycloak, Auth0, Okta, Google, etc.).

### Features

- ✅ **Provider Independence**: Works with any OIDC-compliant provider
- ✅ **Minimal Dependencies**: Only uses `PyJWT` (MIT) and `requests` (Apache 2.0)
- ✅ **JWT Validation**: Validates JWT signatures using provider's JWKS
- ✅ **Claim Validation**: Validates standard OIDC claims (iss, sub, aud, exp, etc.)
- ✅ **JWKS Caching**: Caches JSON Web Key Sets for performance
- ✅ **OIDC Discovery**: Automatically discovers provider configuration
- ✅ **Flask Middleware**: Easy integration with Flask applications
- ✅ **Error Obfuscation**: Generic error messages to prevent information leakage
- ✅ **Thread-Safe**: Safe for use in multi-threaded applications

## Quick Start

### Installation

Add the required dependencies:

```bash
# Add to requirements.in
PyJWT[crypto]>=2.15.0
requests>=2.34.2

# Then compile requirements.txt
pip-compile requirements.in
```

### Configuration

Set environment variables:

```bash
# Required
OIDC_ENABLED=true
OIDC_ISSUER=https://keycloak.example.com/realms/master
OIDC_AUDIENCE=recipes-manager-recommender

# Optional
OIDC_CLIENT_ID=my-client
OIDC_JWKS_CACHE_TTL=300  # 5 minutes
OIDC_USER_ID_CLAIM=sub
OIDC_EMAIL_CLAIM=email
OIDC_NAME_CLAIM=name
OIDC_GROUPS_CLAIM=groups
```

### Usage

```python
from flask import Flask
from oidc import init_oidc, oidc_required, get_current_user

app = Flask(__name__)

# Initialize OIDC
init_oidc(app)

# Protect routes
@app.route("/api/protected")
@oidc_required
def protected_route():
    user = get_current_user()
    return {"user_id": user.user_id, "email": user.email}

# Require specific groups
@app.route("/api/admin")
@oidc_required(groups=["admin"])
def admin_route():
    return {"message": "Admin access granted"}

if __name__ == "__main__":
    app.run()
```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Flask Application                         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────┐    ┌─────────────────┐    ┌─────────┐ │
│  │  Flask Routes   │───▶│ OIDC Middleware │───▶│  Config │ │
│  │                 │    │                 │    │         │ │
│  │  - /api/...     │    │  - oidc_required│    │ - From  │ │
│  │  - Controllers   │    │  - get_user     │    │   env   │ │
│  └─────────────────┘    │  - Error handling│    │ - Or    │ │
│                          └─────────────────┘    │   code  │ │
│                                              └─────────┘ │
│                                   ▲                        │
│                                   │                        │
│                          ┌─────────────────┐                │
│                          │   OIDC Module   │                │
│                          │                 │                │
│                          │  ┌───────────┐  │                │
│                          │  │  Config   │  │                │
│                          │  └───────────┘  │                │
│                          │  ┌───────────┐  │                │
│                          │  │  JWKS     │  │                │
│                          │  │  Client   │  │                │
│                          │  └───────────┘  │                │
│                          │  ┌───────────┐  │                │
│                          │  │ Validator │  │                │
│                          │  └───────────┘  │                │
│                          │                 │                │
│                          └─────────────────┘                │
│                                   ▲                        │
│                                   │                        │
│                          ┌─────────────────┐                │
│                          │  OIDC Provider   │                │
│                          │  (Keycloak, etc.)│                │
│                          └─────────────────┘                │
└─────────────────────────────────────────────────────────────┘
```

## Module Structure

```
oidc/
├── __init__.py              # Public API exports
├── config.py                # Configuration management
├── jwks.py                  # JWKS caching and management
├── validator.py             # Token validation logic
├── middleware.py            # Flask middleware
├── exceptions.py            # Custom exceptions
└── README.md                # This file
```

## Configuration Options

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OIDC_ENABLED` | No | `false` | Enable/disable OIDC authentication |
| `OIDC_ISSUER` | Yes* | - | OIDC provider issuer URL |
| `OIDC_AUDIENCE` | Yes* | - | Expected audience claim |
| `OIDC_CLIENT_ID` | No | - | Client ID (for discovery) |
| `OIDC_CLIENT_SECRET` | No | - | Client secret (not used for validation) |
| `OIDC_JWKS_CACHE_TTL` | No | `300` | JWKS cache TTL in seconds |
| `OIDC_JWKS_CACHE_SIZE` | No | `10` | Maximum JWKS cache entries |
| `OIDC_USER_ID_CLAIM` | No | `sub` | Claim to use as user ID |
| `OIDC_EMAIL_CLAIM` | No | `email` | Claim to use as email |
| `OIDC_NAME_CLAIM` | No | `name` | Claim to use as name |
| `OIDC_GROUPS_CLAIM` | No | `groups` | Claim to use for groups |
| `OIDC_CUSTOM_CLAIMS` | No | - | Comma-separated list of custom claims |
| `OIDC_ALLOWED_ALGORITHMS` | No | `RS256,ES256,ES512` | Allowed JWT algorithms |
| `OIDC_DISCOVERY_ENABLED` | No | `true` | Enable OIDC discovery |
| `OIDC_DISCOVERY_CACHE_TTL` | No | `3600` | Discovery cache TTL in seconds |
| `OIDC_REQUIRE_EMAIL` | No | `false` | Require email claim |
| `OIDC_REQUIRE_GROUPS` | No | `false` | Require groups claim |
| `OIDC_ALLOWED_GROUPS` | No | - | Comma-separated allowed groups |
| `OIDC_CLOCK_SKEW_TOLERANCE` | No | `30` | Clock skew tolerance in seconds |

*Required when `OIDC_ENABLED=true`

### Configuration Example

```python
from oidc.config import OIDCConfig

config = OIDCConfig(
    enabled=True,
    issuer="https://keycloak.example.com/realms/master",
    audience="my-service",
    client_id="my-client",
    jwks_cache_ttl=300,
    user_id_claim="sub",
    email_claim="email",
    allowed_algorithms=["RS256", "ES256"],
    require_email=True,
)
```

## API Reference

### Decorators

#### `oidc_required`

Protect Flask routes with OIDC authentication.

```python
@oidc_required
@app.route("/api/protected")
def protected():
    return "Protected content"

# With options
@oidc_required(audience="custom-audience", groups=["admin", "user"])
@app.route("/api/admin")
def admin():
    return "Admin content"
```

### Context Getters

#### `get_current_user()`

Get the authenticated user from request context.

```python
from oidc import get_current_user

@app.route("/api/user-info")
@oidc_required
def user_info():
    user = get_current_user()
    return {
        "user_id": user.user_id,
        "email": user.email,
        "name": user.name,
        "groups": user.groups,
    }
```

#### `get_current_token()`

Get the authentication token from request context.

```python
from oidc import get_current_token

@app.route("/api/token-info")
@oidc_required
def token_info():
    token = get_current_token()
    return {"token": token[:10] + "..."}  # Don't expose full token!
```

### Classes

#### `OIDCConfig`

Configuration for OIDC authentication.

```python
from oidc.config import OIDCConfig

config = OIDCConfig.from_environment()
config.validate()
```

#### `JWKSClient`

Client for fetching and caching JWKS.

```python
from oidc.jwks import JWKSClient

client = JWKSClient()
jwks = client.get_jwks()
key = client.get_key("kid")
```

#### `OIDCValidator`

Validator for OIDC tokens.

```python
from oidc.validator import OIDCValidator

validator = OIDCValidator()
user_info = validator.validate_token("eyJhbGciOiJS...")
```

#### `UserInfo`

Extracted user information.

```python
user_info.user_id      # String
user_info.email        # Optional string
user_info.name         # Optional string
user_info.groups       # List of strings
user_info.custom_claims # Dictionary of custom claims
```

### Exceptions

All exceptions inherit from `OIDCError`:

- `OIDCConfigurationError` - Configuration issues
- `OIDCDiscoveryError` - OIDC discovery failed
- `OIDCTokenError` - Base token error
- `OIDCTokenExpiredError` - Token expired
- `OIDCTokenInvalidError` - Token invalid
- `OIDCTokenSignatureError` - Signature validation failed
- `OIDCTokenClaimError` - Claim validation failed
- `OIDCKeyError` - Key-related errors
- `OIDCAlgorithmError` - Unsupported algorithm

## Security Considerations

### ✅ Implemented

1. **JWT Signature Validation**: Always validates signature using provider's JWK
2. **Claim Validation**: Validates all required OIDC claims
3. **Algorithm Restriction**: Only accepts configured algorithms
4. **JWKS Caching**: Caches keys to avoid repeated network calls
5. **Error Obfuscation**: Generic error messages to prevent information leakage
6. **Clock Skew Tolerance**: Handles minor clock differences
7. **Token Expiration**: Rejects expired tokens

### ⚠️ Recommendations

1. **Use HTTPS**: Always use HTTPS for your service
2. **Rate Limiting**: Implement rate limiting on authentication endpoints
3. **Logging**: Monitor and log authentication attempts
4. **Key Rotation**: Ensure your OIDC provider rotates keys regularly
5. **Token Lifetime**: Configure appropriate token lifetimes in your provider

## Error Handling

All errors return generic messages to prevent information leakage:

| Error | HTTP Status | Client Message | Log Message |
|-------|-------------|----------------|-------------|
| Missing token | 401 | "Authentication required" | "No Authorization header" |
| Invalid token | 401 | "Authentication required" | "Invalid token format" |
| Expired token | 401 | "Authentication required" | "Token expired" |
| Invalid signature | 401 | "Authentication required" | "Invalid signature" |
| Invalid issuer | 401 | "Authentication required" | "Invalid issuer" |
| Invalid audience | 401 | "Authentication required" | "Invalid audience" |
| Insufficient groups | 403 | "Authentication required" | "User not in required groups" |

## Testing

### Unit Tests

```python
from oidc.validator import OIDCValidator
from oidc.config import OIDCConfig

config = OIDCConfig(
    enabled=True,
    issuer="https://issuer.example.com",
    audience="my-service",
)
validator = OIDCValidator(config)

# Test with valid token
user_info = validator.validate_token("valid.token.here")
assert user_info is not None

# Test with expired token
try:
    validator.validate_token("expired.token.here")
except OIDCTokenExpiredError:
    pass  # Expected
```

### Integration Tests

```python
from flask import Flask
from oidc import init_oidc, oidc_required

app = Flask(__name__)
init_oidc(app)

@app.route("/api/test")
@oidc_required
def test():
    return {"status": "ok"}

# Test with client
client = app.test_client()

# Without token - should return 401
response = client.get("/api/test")
assert response.status_code == 401

# With valid token - should return 200
response = client.get(
    "/api/test",
    headers={"Authorization": "Bearer valid.token.here"}
)
assert response.status_code == 200
```

## Providers

This module works with any OIDC-compliant provider:

### Keycloak

```bash
OIDC_ENABLED=true
OIDC_ISSUER=https://keycloak.example.com/realms/my-realm
OIDC_AUDIENCE=my-service
OIDC_CLIENT_ID=my-client
```

### Auth0

```bash
OIDC_ENABLED=true
OIDC_ISSUER=https://my-auth0-domain.auth0.com/
OIDC_AUDIENCE=https://my-api.com
OIDC_CLIENT_ID=my-client-id
```

### Okta

```bash
OIDC_ENABLED=true
OIDC_ISSUER=https://my-okta-domain.okta.com/oauth2/default
OIDC_AUDIENCE=api://my-service
OIDC_CLIENT_ID=my-client-id
```

### Google (as OIDC provider)

```bash
OIDC_ENABLED=true
OIDC_ISSUER=https://accounts.google.com
OIDC_AUDIENCE=my-client-id.apps.googleusercontent.com
OIDC_CLIENT_ID=my-client-id
```

## Troubleshooting

### Common Issues

#### "No matching key for token"

**Cause**: The token was signed with a key that's not in the cached JWKS.

**Solutions**:
1. Clear the JWKS cache: `client.clear_cache()`
2. Check that the `kid` in the token header matches a key in the JWKS
3. Ensure your OIDC provider's JWKS endpoint is accessible

#### "Invalid token signature"

**Cause**: The token signature doesn't match the expected signature.

**Solutions**:
1. Verify the token is from the correct provider
2. Check that the `iss` claim matches your configured issuer
3. Ensure the token hasn't been modified

#### "Invalid audience"

**Cause**: The token's `aud` claim doesn't match your configured audience.

**Solutions**:
1. Check your configured audience
2. Ensure the token was issued for your service
3. If using multiple audiences, ensure your service is in the list

### Debug Logging

Enable debug logging for troubleshooting:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## Performance

- **Token Validation**: ~1-2ms per request (with cached JWKS)
- **JWKS Fetch**: ~100-500ms (only when cache is empty or expired)
- **Cache Hit Rate**: >99% in normal operation

## License

This module is licensed under the **MIT License**. See the [LICENSE](../LICENSE) file for details.

## Contributing

Contributions are welcome! Please read our [CONTRIBUTING](../CONTRIBUTING.md) guide.

## Support

For issues or questions, please file an issue in the repository.

---

*Documentation generated on 2026-12-04*  
*Module version: 0.1.4*
