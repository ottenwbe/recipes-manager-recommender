# recipes-recommender

[![Build and Deploy App](https://github.com/ottenwbe/recipes-manager-recommender/actions/workflows/python-package.yml/badge.svg?branch=main)](https://github.com/ottenwbe/recipes-manager-recommender/actions/workflows/python-package.yml)
[![GitHub license](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/ottenwbe/recipes-manager-recommender/blob/master/LICENSE)

Micro-Service that analyzes the recipes of [recipes-manager](https://github.com/ottenwbe/recipes-manager).

## Features

1. Recommend recipes based on similarities of components

    ```
    GET /api/v1/recommendation/<recipe_id>/components
    ```

2. Health endpoints (non-versioned, following Go conventions):
   - `/health` - Health check
   - `/health/ready` - Readiness check
   - `/health/live` - Liveness check

The recommender caches the recipe catalog in process for 60 seconds. Requests
within that period reuse the same catalog; each application worker or replica
maintains its own cache.

## Security

The HTTP layer applies the same hardening as the Go backend:

- Security headers on every response (`Content-Security-Policy: default-src 'none'`,
  `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy`, `Cache-Control: no-store`)
- Per-client-IP rate limiting on the public recommendation endpoint
  (429 + `Retry-After` when exceeded) — in-memory sliding window, single gunicorn worker
- `ProxyFix` so the real client IP is used behind the ingress
- Recipe-ID length cap (64 chars) and JSON error handlers for all HTTP errors
  and 500s (no stack traces, no HTML error pages)
- Catalog fetch is capped (`RECOMMENDER_MAX_RECIPES`) and individual upstream
    JSON responses are limited to 2 MiB to bound memory use
- Upstream calls to the backend use a 5s timeout and never follow redirects

Configuration via environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `RECOMMENDER_RATE_LIMIT_PER_MINUTE` | `30` | Max requests per client IP per minute |
| `RECOMMENDER_RATE_LIMIT_PEPPER` | *(random per process)* | Optional operator-supplied secret for hashing client IPs; if unset, an ephemeral random pepper is generated |
| `RECOMMENDER_MAX_TRACKED_CLIENTS` | `10000` | Hard cap on rate-limiter state entries |
| `RECOMMENDER_PROXY_X_FOR` | `1` | Trusted `X-Forwarded-For` hops. **Only > 0 when all traffic arrives via a trusted proxy (ingress)** — otherwise clients can spoof `X-Forwarded-For` and bypass the rate limiter. Set to `0` if the service is directly reachable |
| `RECOMMENDER_GUNICORN_WORKERS` | `1` | Gunicorn workers. **Must stay 1**: the in-memory rate limiter and cache assume a single worker/replica; a warning is logged otherwise |
| `RECOMMENDER_MAX_RECIPES` | `10000` | Cap for recipe IDs fetched from the backend |
| `RECOMMENDER_BACKEND_BEARER_TOKEN` | *(unset)* | Optional `Authorization: Bearer` token sent to the backend. Read from the environment only. Not needed while the backend exposes recipe reads publicly (GET `/api/v1/recipes*`); set it if reads ever require authentication |

Client IPs are never stored or logged in plaintext: the rate limiter keys on an
HMAC-SHA-256 hash of the IP. Expired state is swept at least once per rate-limit
window (and immediately when the state cap is hit), and new client keys are
rejected only while the cap is full of fresh entries.


## Run with Flask

1. Install Dependencies

    ```bash
    pip install -r requirements.txt
    ```

2. Start Application

    ```bash
    FLASK_DEBUG=1 FLASK_APP="recipes_recommender.app" flask run
    ```

Or use make commands (recommended):

    ```bash
    make install-deps
    make run
    ```

## Development

Use `make` commands for all development tasks (see Makefile for full list):

### Testing

```bash
make install-dev    # Install all dependencies
make test            # Run all tests
make test-cov        # Run tests with coverage
```

### Code Formatting & Linting

```bash
make format           # Format code with black and isort
make lint             # Run all linters (black, isort, flake8, mypy, bandit, safety)
```

This project uses **Black** and **isort** for code formatting. Run `make format` before committing.

## Release

GitHub Workflows are used for testing and also building releases of docker containers.

To create a version, simply tag the master branch.

````bash
git tag v<next release>
git push --tags
````

## Disclaimer

This is just a small hobby project to not get rusty in python and in the meanwhile to learn using AI agents like opencode in addition. Feel free to contribute.