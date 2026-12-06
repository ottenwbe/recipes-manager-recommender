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

## Endpoints

- Health: `/health`, `/health/ready`, `/health/live` (non-versioned)
- API: `/api/v1/...` (versioned)

## OIDC Alternative

Consider oauth2-proxy sidecar for authentication (see design docs for details).
