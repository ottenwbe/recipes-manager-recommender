# Agent Instructions for recipes-manager-recommender

## Design First

**Always create a design document in `design/` before implementation.**

For any new feature or significant change:
1. Create `design/FEATURE_<name>.md`
2. Document purpose, requirements, architecture, and implementation plan
3. Review and finalize with stakeholders
4. Only then implement

## Use Make Commands

All build, test, and quality operations use `make`:

```bash
make test              # Run tests
make run               # Run development server
make lint              # Run all linters
make format            # Format code
make build-docker      # Build Docker image
make compile-requirements  # Compile dependency files
```

If make commands cannot run natively, use a container with the Python toolchain installed.

## Key Constraints

- **Version**: pyproject.toml version must match Git tag
- **License**: MIT licensed; dependencies must be MIT-compatible (MIT, Apache 2.0, BSD, etc.)
- **Health endpoints**: NOT versioned (`/health`, `/health/ready`, `/health/live`)
- **Packaging**: pyproject.toml only (no setup.py)
- **No legacy analyzer**: Use `src/recipes_recommender/` for all new code
- **Python**: Requires Python >= 3.11
- **Tests**: All PRs must pass existing tests; add tests for new functionality

## Project Structure
- `src/recipes_recommender/` - Main application
- `tests/` - Test suite
- `design/` - Design documents (required before implementation)

## Authentication

**Use oauth2-proxy sidecar for authentication** (see `design/OAUTH2_PROXY_MIGRATION.md`).

The former custom OIDC implementation (`oidc/`) has been removed; authentication is handled by the oauth2-proxy sidecar.

## Endpoints

- Health: `/health`, `/health/ready`, `/health/live` (non-versioned)
- API: `/api/v1/...` (versioned)
- When oauth2-proxy is enabled: `/` routes through oauth2-proxy on port 4180
