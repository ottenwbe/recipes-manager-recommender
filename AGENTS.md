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
- Tests: `tests/`
- OIDC module: `oidc/`
- Design documents: `design/`

## Design Process

**Always design first, implement second.**

Before writing any code for new features or significant changes:
1. Create a design document in the `design/` directory (e.g., `FEATURE_<name>.md`)
2. Document the purpose, requirements, architecture, and implementation plan
3. Review and finalize the design with stakeholders
4. Only then proceed with implementation

This ensures thoughtful, well-planned changes and maintains consistency across the codebase.

## Standardized Endpoints

**Health endpoints are NOT versioned** - they follow the Go repo convention:
- `/health` - Health check
- `/health/ready` - Readiness check  
- `/health/live` - Liveness check

All other API endpoints are versioned under `/api/v1/...`

## Docker Multi-Stage Build

The Dockerfile uses a multi-stage build for smaller, more secure final images:
- **Builder stage**: Installs build dependencies (gcc, musl-dev, etc.) needed only to compile Python packages
- **Final stage**: Only copies the compiled Python packages, without build tools
- **Benefits**: 
  - Final image is ~50-70% smaller
  - No unnecessary build tools in production (smaller attack surface)
  - Only runtime dependencies are included

## Testing

Run tests:
```bash
make test
```

## Dependencies

Compile dependencies:
```bash
make compile-requirements
```

## Key Constraints

1. **Version alignment**: pyproject.toml version == Git tag
2. **License**: MIT license must be maintained
3. **Dependencies**: Use only actively maintained libraries that are compatible with our MIT license
4. **No legacy analyzer**: The old analyzer module has been removed. Use `src/recipes_recommender/` for all new code.
5. **Health endpoints**: Must remain at root level (`/health`, `/health/ready`, `/health/live`) - NOT versioned
6. **Packaging**: Use pyproject.toml only (no setup.py)

## Build & Run

Run the application:
```bash
make run
```

**Note on build and quality commands**: Use the provided `make` commands for build and quality checks. If these commands are not natively executable in your environment, it is acceptable to run them in a container with the appropriate Python toolchain and dependencies installed.

## OIDC Configuration

The OIDC module is provider-independent. Configure via environment variables:
- `OIDC_ENABLED=true`
- `OIDC_ISSUER=https://your-issuer.com/realms/your-realm`
- `OIDC_AUDIENCE=your-service-name`

See `.env.example` for all configuration options.

## OIDC Alternative: oauth2-proxy

Consider using [oauth2-proxy](https://oauth2-proxy.github.io/oauth2-proxy/) as a sidecar container:
- **Pros**: Offloads authentication to a dedicated, battle-tested proxy
- **Pros**: Simplifies Python code (no OIDC logic needed)
- **Pros**: Single authentication pattern across all services
- **Cons**: Additional container to deploy
- **Cons**: Less granular control over auth in application code

To use oauth2-proxy:
1. Deploy oauth2-proxy as a sidecar or separate pod
2. Configure it with your OIDC provider
3. Route traffic through oauth2-proxy before reaching the Flask app
4. Flask app can trust headers set by oauth2-proxy (X-Auth-Request-User, etc.)
5. Remove or disable in-app OIDC middleware
