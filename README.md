# recipes-recommender

[![Build and Deploy App](https://github.com/ottenwbe/recipes-manager-recommender/actions/workflows/python-package.yml/badge.svg?branch=main)](https://github.com/ottenwbe/recipes-manager-recommender/actions/workflows/python-package.yml)
[![GitHub license](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/ottenwbe/recipes-manager-recommender/blob/master/LICENSE)

Recipe recommendation microservice for [recipes-manager](https://github.com/ottenwbe/recipes-manager).

## Features

- Recommend similar recipes: `GET /api/v1/recommendation/<recipe_id>/components`
- Health endpoints (non-versioned): `/health`, `/health/ready`, `/health/live`
- In-process recipe catalog cache (60s TTL)

## Security

- Security headers on all responses
- Per-client-IP rate limiting (429 + Retry-After)
- Recipe-ID length cap (64 chars), JSON error handlers
- Catalog fetch capped at `RECOMMENDER_MAX_RECIPES` with 2 MiB response limit
- Upstream timeout: 5s, no redirects

### Configuration

| Variable | Default | Purpose |
|----------|---------|---------|
| `RECOMMENDER_RATE_LIMIT_PER_MINUTE` | 30 | Requests per client IP per minute |
| `RECOMMENDER_RATE_LIMIT_PEPPER` | random | Hashing secret for client IPs |
| `RECOMMENDER_MAX_TRACKED_CLIENTS` | 10000 | Rate limiter state cap |
| `RECOMMENDER_PROXY_X_FOR` | 1 | Trusted X-Forwarded-For hops |
| `RECOMMENDER_GUNICORN_WORKERS` | 1 | **Must stay 1** (in-memory limiter/cache) |
| `RECOMMENDER_MAX_RECIPES` | 10000 | Max recipe IDs from backend |

Client IPs are hashed (HMAC-SHA-256), never stored in plaintext.

## Authentication

Uses **oauth2-proxy** sidecar (mandatory) for incoming requests. Flask trusts `X-Auth-Request-*` headers.

### Local Development

In development mode (`FLASK_ENV=development`), mock auth headers are injected:
- Email: `dev@example.com`
- User: `dev-user`
- Groups: `developers,testers`

### Client-Credentials (Outgoing)

For service-to-service calls to the backend:

```bash
export OIDC_TOKEN_URL="https://keycloak.example.com/realms/recipes/protocol/openid-connect/token"
export OIDC_CLIENT_ID="client-id"
export OIDC_CLIENT_SECRET="client-secret"
```

Or programmatically:

```python
from recipes_recommender.clients import RecipesClient
client = RecipesClient(base_url="https://backend", use_client_credentials=True)
```

## Usage

```bash
# Install
pip install -r requirements.txt

# Run development
make install-deps
make run

# Test
make test
make lint
make format
```

## Deployment

Requires oauth2-proxy sidecar. See `design/OAUTH2_PROXY_MIGRATION.md` for details.

## Release

```bash
git tag v<version>
git push --tags
```

## Disclaimer

This is just a small hobby project to not get rusty in python and in the meanwhile to learn using AI agents like opencode in addition. Feel free to contribute.

**Project Status**: Alpha — by now this project exists only for learning purposes, not in productive use; it will not leave the alpha state.
