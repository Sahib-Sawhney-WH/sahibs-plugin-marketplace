---
name: auth-oauth21-and-oidc
description: "Implement OAuth 2.1 Authorization Code + PKCE (S256), RFC 9449 DPoP, BFF HttpOnly cookies, refresh rotation, and asymmetric JWKS JWT verification across Python, TS, Go, and .NET."
---

# OAuth 2.1, OIDC, DPoP & Asymmetric JWT Verification

Eliminate `alg: none` bypasses, ID-token confusion, Implicit/ROPC leaks, `localStorage` XSS token theft, and unverified `jwt.decode` / `jwt.ParseUnverified` bugs.

## References
- **Multi-IdP matrix (Entra/Auth0/Okta/Keycloak/Cognito), RFC 9449 DPoP & Refresh Rotation**: [version-matrix-idp-comparison-and-forbidden-patterns.md](../auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md)
- **Claims & `AUTH-JWT-*` / `AUTH-OAUTH-001` catalog**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)

---

## 1. Python JWKS Verification (`PyJWT` + `PyJWKClient`)

```python
import jwt
from jwt import PyJWKClient

TENANT_ID = "11111111-2222-3333-4444-555555555555"
ISSUER = f"https://login.microsoftonline.com/{TENANT_ID}/v2.0"
AUDIENCE = "api://orders-service"
JWKS_URI = f"https://login.microsoftonline.com/{TENANT_ID}/discovery/v2.0/keys"

jwks_client = PyJWKClient(JWKS_URI, cache_jwk_set=True, lifespan=3600)


def verify_access_token(raw_token: str) -> dict:
    signing_key = jwks_client.get_signing_key_from_jwt(raw_token)
    claims = jwt.decode(
        raw_token,
        signing_key.key,
        algorithms=["RS256", "ES256"],
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": ["exp", "nbf", "iss", "aud", "sub"]},
    )
    if "scp" not in claims and "roles" not in claims:
        raise jwt.InvalidTokenError("Rejecting OIDC id_token: missing API scp or roles claim")
    return claims
```

## 2. TypeScript (`jose`) & Go (`golang-jwt/jwt/v5`) Verification

- **TypeScript (`jose`)**: Use `const JWKS = createRemoteJWKSet(new URL(jwksUri))` and `await jwtVerify(token, JWKS, { issuer, audience, algorithms: ['RS256', 'ES256'] })`. Never call `jwt.decode(token)`, pass `ignoreExpiration: true`, or embed secrets via `new TextEncoder().encode("...")` (`AUTH-JWT-001`/`002`).
- **Go (`golang-jwt/jwt/v5`)**: Always pass `jwt.WithValidMethods([]string{"RS256", "ES256"})`, `jwt.WithIssuer(issuer)`, `jwt.WithAudience(audience)`, and `jwt.WithExpirationRequired()` to `jwt.ParseWithClaims`; never call `ParseUnverified`, accept `jwt.SigningMethodNone`, or hardcode `[]byte("secret")` HMAC keys.

## 3. OAuth 2.1, Refresh Reuse Detection & Sender-Constrained `DPoP`

1. **Authorization Code + PKCE (`S256`) Only**: Enforce exact redirect URI matching, `state`, OIDC `nonce`, and `iss` response validation (`RFC 9207`); reject `response_type=token`, `grant_type=password`, and PKCE `plain`.
2. **BFF Sessions & Refresh Family Revocation**: Keep tokens out of `localStorage`; store `SHA-256` refresh hashes server-side, rotate on each refresh grant, and revoke the entire `family_id` on replay.
3. **RFC 9449 `DPoP`**: For high-sensitivity APIs, verify `DPoP` proof headers (`typ: "dpop+jwt"`, `htm`, `htu`, `ath`, `jti` replay cache) against the access token's `cnf.jkt` JWK thumbprint.
