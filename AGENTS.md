# Agent Instructions for recipes-manager-recommender

## Version Management

**The version in `pyproject.toml` must always be aligned with the Git tag.**

When creating or updating the version:
1. Update `version` in `pyproject.toml`
2. Create a corresponding Git tag: `git tag vX.Y.Z`
3. Push the tag: `git push origin vX.Y.Z`

This ensures consistency between the package version and the Git repository state.

## Project Structure

- Primary application code: `src/recipes_recommender/`
- Legacy compatibility: `analyzer/`
- Tests: `tests/`
- OIDC module: `oidc/`
- Design documents: `design/`

## Standardized Endpoints

**Health endpoints are NOT versioned** - they follow the Go repo convention:
- `/health` - Health check
- `/health/ready` - Readiness check  
- `/health/live` - Liveness check

All other API endpoints are versioned under `/api/v1/...`

## Testing

Run all tests with:
```bash
pytest tests/ -v
```

Or from the project root:
```bash
make test
```

## Dependencies

Compile dependencies:
```bash
pip-compile --upgrade requirements.in
pip-compile --upgrade requirements-test.in
```

## Key Constraints

1. **Version alignment**: pyproject.toml version == Git tag
2. **License**: MIT license must be maintained
3. **Dependencies**: Use only actively maintained libraries with MIT/Apache 2.0 compatible licenses
4. **Backwards compatibility**: Maintain support for legacy `analyzer` imports during transition
5. **Health endpoints**: Must remain at root level (`/health`, `/health/ready`, `/health/live`) - NOT versioned

## Build & Run

Install in development mode:
```bash
pip install -e ".[dev]"
```

Run the application:
```bash
flask --app recipes_recommender run
```

Or with the CLI:
```bash
recipes-recommender run
```

**Note on build and quality commands**: Use the provided `make` commands for build and quality checks. If these commands are not natively executable in your environment, it is acceptable to run them in a container with the appropriate Python toolchain and dependencies installed.

## OIDC Configuration

The OIDC module is provider-independent. Configure via environment variables:
- `OIDC_ENABLED=true`
- `OIDC_ISSUER=https://your-issuer.com/realms/your-realm`
- `OIDC_AUDIENCE=your-service-name`

See `.env.example` for all configuration options.
