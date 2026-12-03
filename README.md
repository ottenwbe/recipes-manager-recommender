# recipes-recommender

[![Build and Deploy App](https://github.com/ottenwbe/recipes-manager-recommender/actions/workflows/python-package.yml/badge.svg?branch=main)](https://github.com/ottenwbe/recipes-manager-recommender/actions/workflows/python-package.yml)
[![GitHub license](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/ottenwbe/recipes-manager-recommender/blob/master/LICENSE)

Micro-Service that analyzes the recipes of [recipes-manager](https://github.com/ottenwbe/recipes-manager).

## Features

1. Recommend recipes based on similarities of components

    ````
    <url>/api/v1/recommendation/<recipe_id>/components
    ````

The recommender caches the recipe catalog in process for 60 seconds. Requests
within that period reuse the same catalog; each application worker or replica
maintains its own cache.

## Security

The HTTP layer applies the same hardening as the Go backend:

- Security headers on every response (`X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`)
- Per-client-IP rate limiting on the public recommendation endpoint
  (429 when exceeded) — in-memory sliding window, single gunicorn worker
- `ProxyFix` so the real client IP is used behind the ingress
- Recipe-ID length cap (400) and JSON 404/405/500 error handlers (no stack traces)
- Catalog fetch is capped (`RECOMMENDER_MAX_RECIPES`) so a misbehaving backend
  cannot exhaust memory

Configuration via environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `RECOMMENDER_RATE_LIMIT_PER_MINUTE` | `30` | Max requests per client IP per minute |
| `RECOMMENDER_RATE_LIMIT_PEPPER` | *(unset)* | Salt for hashing client IPs before storing them (set in production; without it an unsalted SHA-256 is used, same as the Go backend) |
| `RECOMMENDER_PROXY_X_FOR` | `1` | Trusted `X-Forwarded-For` hops (ingress) |
| `RECOMMENDER_MAX_RECIPES` | `10000` | Cap for recipe IDs fetched from the backend |

Client IPs are never stored or logged in plaintext: the rate limiter keys on a
(salted) SHA-256 hash of the IP, and expired state is swept at least once per
rate-limit window (plus a hard cap of 10k tracked clients).


## Run with Flask

1. Install Dependencies

    ````bash
    pip install -r requirements.txt
    ````

2. Start Application

    ````bash
    FLASK_DEBUG=1 FLASK_APP="analyzer" flask run
    ````

## Development

### Testing

1. Install Test Dependencies (includes production requirements):
    ````bash
    pip install -r requirements-test.txt
    ````

2. Run the test suite:
    ````bash
    pytest -v
    ````

### Code Formatting

This project uses **Black** for code formatting. To format your code before committing, run:

````bash
black .
````

## Release

GitHub Workflows are used for testing and also building releases of docker containers.

To create a version, simply tag the master branch.

````bash
git tag v<next release>
git push --tags
````

## Disclaimer

This is just a small hobby project to not get rusty in python and in the meanwhile to learn using AI agents like opencode in addition. Feel free to contribute.