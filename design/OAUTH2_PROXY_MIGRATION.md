# Design: Migration from Custom OIDC to oauth2-proxy Sidecar

**Feature Name**: oauth2-proxy Sidecar Authentication  
**Status**: DESIGN  
**Date**: 2026-12-06  
**Author**: Architecture Team  
**Priority**: HIGH  
**Repository**: recipes-manager-recommender  

---

## Executive Summary

This document proposes migrating from the custom in-app OIDC authentication module to **oauth2-proxy** as a sidecar container. This simplifies the Flask application code, reduces maintenance burden, and provides a unified authentication layer across all microservices (Go backend and Python recommender).

**Current State**: Custom OIDC middleware in `oidc/` directory (~400 lines of code)  
**Proposed State**: oauth2-proxy sidecar + minimal client for outgoing requests

---

## Decision: Use oauth2-proxy

### Why This Change?

| Criteria | Custom OIDC | oauth2-proxy |
|----------|-------------|--------------|
| Maintenance | High (own code) | Low (external, maintained) |
| Security | Good (but our responsibility) | Excellent (security experts) |
| Complexity | Medium (Flask middleware) | Low (sidecar pattern) |
| Reusability | Single service only | All services (Go + Python) |
| Client-Credentials Support | Yes (incoming + outgoing) | Yes (incoming via config, outgoing via client) |
| Vendor Lock-in | None | None (OSS) |
| License | MIT | MIT |

### Key Benefits

1. **Simpler Flask Code**: Remove ~400 lines of OIDC middleware
2. **Single Auth Layer**: One oauth2-proxy configuration protects all services
3. **Battle-Tested**: oauth2-proxy is used by major organizations (Google, etc.)
4. **Reduced Attack Surface**: Less custom auth code = fewer vulnerabilities
5. **Unified Deployment**: Same authentication pattern for Go and Python services
6. **Client-Credentials Support**: oauth2-proxy can validate incoming client-credentials tokens

---

## Architecture

### Before: Custom OIDC Middleware

```
┌─────────────────────────────────────────┐
│            Client / Browser             │
└──────────────────┬──────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────┐
│         Flask App (Recommender)         │
│  ┌─────────────────────────────────┐   │
│  │       Custom OIDC Middleware     │   │
│  │  - JWT validation                 │   │
│  │  - Token decoding                 │   │
│  │  - Signature verification         │   │
│  │  - Claim extraction               │   │
│  └─────────────────────────────────┘   │
│  ┌─────────────────────────────────┐   │
│  │         Flask Routes             │   │
│  │  - /health                       │   │
│  │  - /api/v1/recommendation/...     │   │
│  └─────────────────────────────────┘   │
└─────────────────────────────────────────┘
```

### After: oauth2-proxy Sidecar

```
┌─────────────────────────────────────────┐
│            Client / Browser             │
└──────────────────┬──────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────┐
│          oauth2-proxy Sidecar           │
│  ┌─────────────────────────────────┐   │
│  │  - OIDC/OAuth2 flow handling     │   │
│  │  - Token validation              │   │
│  │  - Session management            │   │
│  │  - JWT signature verification    │   │
│  └─────────────────────────────────┘   │
└──────────────────┬──────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────┐
│         Flask App (Recommender)         │
│  ┌─────────────────────────────────┐   │
│  │         Flask Routes             │   │
│  │  - /health                       │   │
│  │  - /api/v1/recommendation/...     │   │
│  └─────────────────────────────────┘   │
│  - Trusts X-Auth-Request-User header   │
│  - No OIDC middleware                │
└─────────────────────────────────────────┘
```

### Unified Architecture (All Services)

```
┌─────────────┐    ┌─────────────────────────┐
│   Client    │───▶│      Ingress           │
└─────────────┘    └──────────┬─────────────┘
                              │
              ┌───────────────┼───────────────┐
              │               │               │
              ▼               ▼               ▼
    ┌───────────────┐ ┌───────────────┐ ┌───────────────┐
    │  oauth2-proxy │ │  oauth2-proxy │ │  oauth2-proxy │
    │   (Sidecar)   │ │   (Sidecar)   │ │   (Sidecar)   │
    └───────┬───────┘ └───────┬───────┘ └───────┬───────┘
            │               │               │
            ▼               ▼               ▼
    ┌───────────────┐ ┌───────────────┐ ┌───────────────┐
    │   UI          │ │   Backend     │ │  Recommender  │
    │  (Next.js)    │ │  (Go)         │ │  (Flask)      │
    └───────────────┘ └───────────────┘ └───────────────┘
```

---

## Implementation Details

### 1. Incoming Authentication (Request Protection)

oauth2-proxy handles all incoming authentication:

```yaml
# oauth2-proxy configuration example
extras:
  - --provider=keycloak
  - --client-id=recipes-manager-recommender
  - --client-secret=$OAUTH2_PROXY_CLIENT_SECRET
  - --oidc-issuer-url=https://keycloak.example.com/realms/recipes
  - --email-domain=*
  - --upstream=http://localhost:5000
  - --http-address=0.0.0.0:4180
```

Flask app configuration becomes trivial:
```python
# No OIDC middleware needed!
# Just trust headers set by oauth2-proxy
from flask import Flask, request

app = Flask(__name__)

@app.route('/api/v1/recommendation/<recipe_id>/components')
def recommend(recipe_id):
    # User identity from oauth2-proxy header
    user_email = request.headers.get('X-Auth-Request-Email')
    user_id = request.headers.get('X-Auth-Request-Preferred-Username')
    
    # Your business logic here
    return {"recommendations": [...]}
```

### 2. Outgoing Client-Credentials Calls

For service-to-service communication (recommender → backend), use a minimal OAuth2 client:

**Option A: requests-oauthlib (Recommended)**
```python
from requests_oauthlib import OAuth2Session
from oauthlib.oauth2 import BackendApplicationClient
import requests

def get_client_credentials_token():
    client_id = os.environ['CLIENT_ID']
    client_secret = os.environ['CLIENT_SECRET']
    token_url = os.environ['OIDC_ISSUER_URL'] + '/protocol/openid-connect/token'
    
    client = BackendApplicationClient(client_id=client_id)
    oauth = OAuth2Session(client=client)
    token = oauth.fetch_token(
        token_url=token_url,
        client_id=client_id,
        client_secret=client_secret
    )
    return token['access_token']

def call_backend():
    token = get_client_credentials_token()
    response = requests.get(
        'https://backend/api/v1/recipes',
        headers={'Authorization': f'Bearer {token}'}
    )
    return response.json()
```

**Option B: Minimal Custom Client (No Extra Dependency)**
```python
import requests
import base64

def get_client_credentials_token():
    client_id = os.environ['CLIENT_ID']
    client_secret = os.environ['CLIENT_SECRET']
    token_url = os.environ['OIDC_ISSUER_URL'] + '/protocol/openid-connect/token'
    
    auth_string = f'{client_id}:{client_secret}'
    auth_base64 = base64.b64encode(auth_string.encode()).decode()
    
    response = requests.post(
        token_url,
        headers={'Authorization': f'Basic {auth_base64}'},
        data={'grant_type': 'client_credentials'}
    )
    return response.json()['access_token']
```

---

## Migration Steps

### Phase 1: Preparation

1. **Update Design Docs**
   - Add this document to `design/`
   - Update `FEATURE_OIDC_AUTHENTICATION.md` with migration notes

2. **Create oauth2-proxy Configuration**
   - Add Helm values for oauth2-proxy
   - Create Kubernetes deployment templates

3. **Update README**
   - Document oauth2-proxy usage
   - Add client-credentials examples

### Phase 2: Implementation

4. **Deploy oauth2-proxy Alongside Current Setup**
   - Run oauth2-proxy as sidecar in staging
   - Keep custom OIDC middleware active
   - Test both paths

5. **Update Flask App**
   - Remove OIDC middleware dependencies
   - Update routes to trust oauth2-proxy headers
   - Add minimal client for outgoing requests

6. **Update Helm Charts**
   - Add oauth2-proxy container to recommender deployment
   - Configure network policies
   - Set up ingress rules

### Phase 3: Deployment

7. **Deploy to Staging**
   - Test with oauth2-proxy only
   - Verify all authentication flows work
   - Test client-credentials outgoing calls

8. **Deploy to Production**
   - Blue-green deployment recommended
   - Monitor for authentication errors

### Phase 4: Cleanup (Optional)

9. **Remove Custom OIDC Code**
   - Archive `oidc/` directory
   - Remove OIDC dependencies from requirements
   - Update tests

---

## Helm Chart Changes

### Update `recommendations-deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: recipes-recommendation-app
spec:
  replicas: 1
  selector:
    matchLabels:
      app: recipes-recommendation-app
  template:
    metadata:
      labels:
        app: recipes-recommendation-app
    spec:
      containers:
      # Main Flask application
      - name: recipes-recommender
        image: "ottenwbe/recipes-manager-recommender:{{ .Values.recommender.image.tag }}"
        imagePullPolicy: {{ .Values.image.pullPolicy }}
        ports:
        - containerPort: {{ .Values.recommender.port | default "5000" }}
          name: recommend
        readinessProbe:
          httpGet:
            path: /health
            port: recommend
          initialDelaySeconds: 5
          periodSeconds: 10
        env:
        - name: FLASK_ENV
          value: "production"
        - name: RECOMMENDER_BACKEND_BEARER_TOKEN
          valueFrom:
            secretKeyRef:
              name: recommender-secrets
              key: backend-token
        volumeMounts:
        - name: config
          mountPath: "/etc/recipes-recommendations"
          readOnly: true
        resources:
          limits:
            cpu: {{ .Values.recommender.limits.cpu | default "1" }}
            memory: {{ .Values.recommender.limits.memory | default "1Gi" }}
          requests:
            cpu: {{ .Values.recommender.requests.cpu | default "200m" }}
            memory: {{ .Values.recommender.requests.memory | default "300Mi" }}
      
      # oauth2-proxy sidecar
      - name: oauth2-proxy
        image: quay.io/oauth2-proxy/oauth2-proxy:v7.5.1
        imagePullPolicy: IfNotPresent
        args:
        - --provider=oidc
        - --oidc-issuer-url={{ .Values.oauth2Proxy.issuerUrl }}
        - --client-id={{ .Values.oauth2Proxy.clientId }}
        - --client-secret={{ .Values.oauth2Proxy.clientSecret }}
        - --email-domain=*
        - --upstream=http://localhost:5000
        - --http-address=0.0.0.0:4180
        - --skip-provider-button=true
        - --set-xauthrequest=true
        ports:
        - containerPort: 4180
          name: oauth-proxy
        resources:
          limits:
            cpu: 100m
            memory: 128Mi
          requests:
            cpu: 50m
            memory: 64Mi
      
      volumes:
        - name: config
          configMap:
            name: recipes-recommendations-config
            items:
            - key: "config.yml"
              path: "config.yml"
```

### Add oauth2-proxy Configuration to `values.yaml`

```yaml
oauth2Proxy:
  enabled: true
  issuerUrl: "https://keycloak.example.com/realms/recipes"
  clientId: "recipes-manager-recommender"
  clientSecret: ""  # Set via secrets
  image:
    repository: quay.io/oauth2-proxy/oauth2-proxy
    tag: v7.5.1
```

### Update Service and Ingress

The service should point to the oauth2-proxy port (4180) instead of Flask port (5000):

```yaml
# recommendations-service.yml
apiVersion: v1
kind: Service
metadata:
  name: recommendations-service
spec:
  selector:
    app: recipes-recommendation-app
  ports:
  - name: http
    port: 80
    targetPort: 4180  # oauth2-proxy port, not Flask port
  type: ClusterIP
```

---

## Configuration Reference

### oauth2-proxy Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OAUTH2_PROXY_OIDC_ISSUER_URL` | Yes | OIDC provider issuer URL |
| `OAUTH2_PROXY_CLIENT_ID` | Yes | Client ID |
| `OAUTH2_PROXY_CLIENT_SECRET` | Yes | Client secret |
| `OAUTH2_PROXY_EMAIL_DOMAINS` | No | Allowed email domains (default: `*`) |
| `OAUTH2_PROXY_UPSTREAM` | Yes | Upstream service URL (e.g., `http://localhost:5000`) |
| `OAUTH2_PROXY_HTTP_ADDRESS` | Yes | oauth2-proxy listen address (e.g., `0.0.0.0:4180`) |

### Flask Application Headers

oauth2-proxy sets these headers on authenticated requests:

| Header | Description |
|--------|-------------|
| `X-Auth-Request-User` | Username/email |
| `X-Auth-Request-Email` | Email address |
| `X-Auth-Request-Preferred-Username` | Preferred username |
| `X-Auth-Request-Groups` | Groups/roles |
| `X-Forwarded-User` | User identifier |
| `X-Forwarded-Email` | Email address |

---

## Client-Credentials Flow Support

### Incoming Client-Credentials (Machine-to-Machine)

oauth2-proxy can validate incoming client-credentials tokens by configuring:

```yaml
args:
  - --provider=oidc
  - --oidc-issuer-url=https://keycloak.example.com/realms/recipes
  - --client-id=recipes-manager-recommender
  - --client-secret=$SECRET
  - --upstream=http://localhost:5000
  - --skip-provider-button=true
  # For client-credentials:
  - --allowed-roles=client-credentials
  - --set-xauthrequest=true
```

### Outgoing Client-Credentials (Recommender → Backend)

Use the minimal client examples shown above in the Implementation Details section.

---

## Security Considerations

### ✅ Security Benefits

1. **Reduced Attack Surface**: Less custom authentication code in Flask
2. **Proven Library**: oauth2-proxy is widely used and audited
3. **Automatic Updates**: oauth2-proxy container can be updated independently
4. **Centralized Config**: All auth configuration in one place

### ⚠️ Security Considerations

1. **Header Trust**: Flask must trust headers from oauth2-proxy
   - Ensure oauth2-proxy is the only entry point
   - Use network policies to prevent direct access to Flask

2. **Token Validation**: oauth2-proxy validates tokens by default
   - Ensure proper issuer URL and client ID configuration
   - Use HTTPS for all communications

3. **Secret Management**: Client secrets must be properly secured
   - Use Kubernetes secrets
   - Never commit to version control

4. **Rate Limiting**: Keep existing rate limiting in Flask
   - oauth2-proxy doesn't replace application-level rate limiting

### Network Policies (Recommended)

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: recommender-allow-oauth2-proxy
spec:
  podSelector:
    matchLabels:
      app: recipes-recommendation-app
  policyTypes:
  - Ingress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: recipes-recommendation-app
    ports:
    - protocol: TCP
      port: 5000  # Flask port (only accessible from oauth2-proxy)
```

---

## Testing Strategy

### Unit Tests

Update existing tests to:
1. Remove OIDC middleware tests (no longer applicable)
2. Add tests for header-based authentication
3. Test client-credentials outgoing calls

### Integration Tests

1. **Local Testing**
   ```bash
   # Run oauth2-proxy locally
   docker run -d \
     -p 4180:4180 \
     -e OAUTH2_PROXY_OIDC_ISSUER_URL=https://keycloak.example.com/realms/recipes \
     -e OAUTH2_PROXY_CLIENT_ID=recipes-manager-recommender \
     -e OAUTH2_PROXY_CLIENT_SECRET=secret \
     -e OAUTH2_PROXY_UPSTREAM=http://host.docker.internal:5000 \
     -e OAUTH2_PROXY_HTTP_ADDRESS=0.0.0.0:4180 \
     quay.io/oauth2-proxy/oauth2-proxy:v7.5.1
   
   # Test with curl
   curl -v http://localhost:4180/health
   ```

2. **Kubernetes Testing**
   - Deploy with oauth2-proxy sidecar
   - Verify health endpoints
   - Test authenticated and unauthenticated requests
   - Verify client-credentials flow

3. **Minikube Testing**
   - Update `minikube_update_with_make.sh` to include oauth2-proxy
   - Test end-to-end flows

---

## Rollback Plan

If issues arise with oauth2-proxy:

1. **Immediate Rollback**
   - Revert to previous deployment (without oauth2-proxy)
   - Re-enable custom OIDC middleware

2. **Partial Rollback**
   - Keep oauth2-proxy but re-enable custom middleware temporarily
   - This allows gradual debugging

3. **Monitoring**
   - Watch for 401/403 errors
   - Monitor authentication latency
   - Check oauth2-proxy logs

---

## File Changes Summary

| File | Change | Status |
|------|--------|--------|
| `design/OAUTH2_PROXY_MIGRATION.md` | New | ✅ Created |
| `design/FEATURE_OIDC_AUTHENTICATION.md` | Add migration notes | ⏳ Pending |
| `README.md` | Add oauth2-proxy docs | ⏳ Pending |
| `AGENTS.md` | Update auth approach | ⏳ Pending |
| `charts/recipe-manager/templates/recommendations-deployment.yaml` | Add oauth2-proxy sidecar | ⏳ Pending |
| `charts/recipe-manager/values.yaml` | Add oauth2-proxy config | ⏳ Pending |
| `charts/recipe-manager/templates/recommendations-service.yml` | Update targetPort | ⏳ Pending |
| `scripts/minikube_update_with_make.sh` | Add oauth2-proxy build | ⏳ Pending |
| `oidc/` | Archive (optional) | ⏳ Pending |

---

## Conclusion

Migrating to oauth2-proxy provides significant benefits:
- **Simpler code**: Remove ~400 lines of OIDC middleware
- **Better security**: Use battle-tested authentication library
- **Unified architecture**: Single auth layer for all services
- **Client-credentials support**: Works for both incoming and outgoing flows
- **Maintainability**: Less custom code to maintain

The migration is low-risk because:
1. oauth2-proxy can run alongside the current setup initially
2. Rollback is straightforward
3. Testing can be done incrementally
4. The Flask application changes are minimal

**Recommendation**: Proceed with migration to oauth2-proxy sidecar.
