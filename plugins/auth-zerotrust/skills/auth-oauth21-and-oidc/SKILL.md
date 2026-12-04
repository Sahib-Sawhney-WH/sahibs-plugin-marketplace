---
name: auth-oauth21-and-oidc
description: "Implement OAuth 2.1 Authorization Code + PKCE (S256), BFF HttpOnly cookie sessions, asymmetric JWKS JWT verification, and strict ID-token vs Access-token separation."
---

# OAuth 2.1, OIDC & Asymmetric JWT Verification

Eliminate `alg: none` bypasses, ID-token confusion, Implicit-flow leaks, and `localStorage` XSS token theft.

## Reference
- **Claims & `AUTH-JWT-*` / `AUTH-OAUTH-001` rules**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)

---

## Production Python JWKS Verification (`PyJWT` + `PyJWKClient`)

```python
import jwt
from jwt import PyJWKClient

TENANT_ID = "11111111-2222-3333-4444-555555555555"
ISSUER = f"https://login.microsoftonline.com/{TENANT_ID}/v2.0"
AUDIENCE = "api://orders-service"
JWKS_URI = f"https://login.microsoftonline.com/{TENANT_ID}/discovery/v2.0/keys"

# Singleton cached JWKS client (requires PyJWT[crypto]>=2.8.0; never recreate per request)
jwks_client = PyJWKClient(JWKS_URI, cache_jwk_set=True, lifespan=3600)


def verify_access_token(raw_token: str) -> dict:
    signing_key = jwks_client.get_signing_key_from_jwt(raw_token)
    claims = jwt.decode(
        raw_token,
        signing_key.key,
        algorithms=["RS256", "ES256"],
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": ["exp", "iss", "aud", "sub"]},
    )
    # Reject OIDC ID tokens presented to a Resource API (`scp` or `roles` must exist)
    if "scp" not in claims and "roles" not in claims:
        raise jwt.InvalidTokenError("Token lacks API delegated scopes (scp) or app roles (roles)")
    return claims
```
