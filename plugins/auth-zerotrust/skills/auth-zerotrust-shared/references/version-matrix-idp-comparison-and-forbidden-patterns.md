# Standards Matrix, Multi-IdP Claim Comparison, DPoP, Refresh Rotation & Forbidden Patterns

## 1. Standards & Polyglot SDK Baseline (`v1.1.0`)

| Specification / Runtime | Target Version / RFC | Mandatory Zero-Trust Profile |
| :--- | :--- | :--- |
| **OAuth 2.1** | `draft-ietf-oauth-v2-1` | Authorization Code + PKCE (`S256`) for all clients, exact redirect URI match, no Implicit (`response_type=token`), no ROPC (`grant_type=password`), no bearer tokens in query strings |
| **OAuth 2.0 Security BCP** | **RFC 9700** (Jan 2025) | Prohibits Implicit/ROPC, mandates PKCE `S256` downgrade resistance, audience-restricted tokens (`RFC 8707`), and `iss` authorization response validation (`RFC 9207`) against IdP mix-up |
| **Sender-Constrained Tokens** | **RFC 9449 (`DPoP`)** / **RFC 8705 (mTLS)** | Binds access and refresh tokens to client proof-of-possession keys (`cnf.jkt` or `cnf.x5t#S256`) so stolen bearer strings cannot be replayed |
| **OIDC & JWT Access Tokens** | **OIDC Core 1.0** / **RFC 9068** | Separate `id_token` (client authentication assertion) from API `access_token` (`typ: "at+jwt"` or API `aud` + `scp`/`roles`/`scope`) |
| **WebAuthn / Passkeys** | **W3C WebAuthn Level 2 / Level 3** | Single-use `>= 32`-byte challenges (`<= 300s` TTL), server-pinned `rpId` + `origin`, `userVerification`, and `signCount` clone detection |
| **Python Auth Stack** | `PyJWT[crypto]>=2.9`, `msal>=1.31`, `py_webauthn>=2.2` | Cached `PyJWKClient`, explicit `algorithms=["RS256", "ES256"]`, singleton `ConfidentialClientApplication` + distributed cache |
| **TypeScript / Node.js** | `jose>=5.9`, `@simplewebauthn/server>=10.0` | `createRemoteJWKSet` + `jwtVerify(token, JWKS, { issuer, audience, algorithms })`; avoid unverified `jwt.decode` |
| **Go Auth Stack** | `github.com/golang-jwt/jwt/v5`, `MicahParks/keyfunc/v3` | `jwt.ParseWithClaims(..., jwt.WithValidMethods([]string{"RS256", "ES256"}), jwt.WithIssuer(...), jwt.WithAudience(...))` |
| **.NET Auth Stack** | `Microsoft.Identity.Web>=3.0`, `JwtBearer` | `ValidateIssuer = true`, `ValidateAudience = true`, `ValidateLifetime = true`, `ValidateIssuerSigningKey = true`, `AddDistributedTokenCaches()` |
| **Policy & Data Isolation** | `OPA>=1.0` (Rego `v1`), `OpenFGA 1.1/1.2`, `Cedar 3.4/4.x`, `PostgreSQL 15-17` | Rego `default allow := false`, constrained Cedar `permit`/`forbid`, validated `.fga` types, Postgres `FORCE ROW LEVEL SECURITY` + `SET LOCAL` |

---

## 2. Multi-IdP Token & Discovery Comparison Matrix

Resource APIs must never assume all OIDC providers emit identical claim names for audience, permissions, or tenant boundaries:

| Dimension | Microsoft Entra ID (v2.0) | Auth0 | Okta (Custom Auth Server) | Keycloak | AWS Cognito User Pools |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`iss` (Issuer)** | `https://login.microsoftonline.com/{tid}/v2.0` | `https://{tenant}.{region}.auth0.com/` (note trailing `/`) | `https://{domain}/oauth2/{authServerId}` (e.g. `/oauth2/default`) | `https://{host}/realms/{realm}` | `https://cognito-idp.{region}.amazonaws.com/{userPoolId}` |
| **`jwks_uri`** | `https://login.microsoftonline.com/{tid}/discovery/v2.0/keys` | `https://{tenant}.auth0.com/.well-known/jwks.json` | `https://{domain}/oauth2/{authServerId}/v1/keys` | `https://{host}/realms/{realm}/protocol/openid-connect/certs` | `https://cognito-idp.{region}.amazonaws.com/{userPoolId}/.well-known/jwks.json` |
| **`aud` (Access Token)** | `api://{app-client-id}` or custom App ID URI (requires `api.requestedAccessTokenVersion: 2`) | API Identifier URI passed in `audience=` request param (omitting `audience=` returns an opaque token!) | `api://default` or configured Custom Auth Server Audience (Org AS `/oauth2/v1` cannot mint custom API JWTs) | Resource client ID (requires an `Audience` protocol mapper or `roles` scope mapper; check `azp` too) | **Default access tokens omit `aud`** and set `client_id` + `token_use: "access"` (ID tokens set `aud` + `token_use: "id"`) |
| **Delegated Scopes** | `scp` (space-delimited string, e.g. `"Orders.Read Orders.Write"`) | `scope` (space-delimited string) | `scp` (JSON array of strings, e.g. `["orders:read"]`) | `scope` (space-delimited string) | `scope` (space-delimited resource server scopes, e.g. `"api/orders.read"`) |
| **Roles / RBAC Claim** | `roles` (JSON string array from App Roles) | `permissions` array (when RBAC enabled) or namespaced custom claim | `groups` array or custom claim expression on Custom AS | `realm_access.roles` and `resource_access.{client}.roles` | `cognito:groups` (JSON string array) |
| **Tenant / Org Claim** | `tid` (GUID of home/resource tenant) | `org_id` (e.g. `org_abc123` via Auth0 Organizations) | Custom `tenant_id` claim or dedicated authorization server per org | Realm segment in `iss` or Keycloak Organizations `organization` claim | `iss` `userPoolId` per tenant or immutable `custom:tenant_id` / Pre-Token-Generation V2 claim |
| **M2M / App-Only Signal** | `idtyp == "app"` (optional claim) or `roles` present without `scp`, `azp` identifies caller app | `gty == "client-credentials"`, `sub == "{clientId}@clients"` | `cid == sub` (client credentials grant) | `azp` + `preferred_username == "service-account-{client}"` | `token_use == "access"` with `sub == client_id` (client credentials grant) |

### Critical Provider-Specific Gotchas
1. **Microsoft Entra ID**:
   - Set `"api": { "requestedAccessTokenVersion": 2 }` in the Microsoft Graph app manifest (`accessTokenAcceptedVersion: 2` was the retired Azure AD Graph manifest property). Without it, Entra issues v1.0 tokens (`iss: https://sts.windows.net/{tid}/`).
   - **Never validate Microsoft Graph access tokens** (`aud == "00000003-0000-0000-c000-000000000000"` or `"https://graph.microsoft.com"`) inside your own API; Graph tokens use a proprietary header (`nonce`) meant only for Microsoft Graph. Always expose your own scope (`api://<your-api-id>/access_as_user`).
2. **AWS Cognito**:
   - Always check `claims["token_use"] == "access"` on resource APIs (`"id"` is an OIDC ID token) AND verify `client_id` against an allowlist alongside resource-server `scope` values because standard Cognito access tokens omit `aud`.

---

## 3. RFC 9449 Demonstrating Proof of Possession (`DPoP`)

Bearer tokens stolen via XSS, SSRF proxy logs, or compromised reverse proxies can be replayed from any host unless sender-constrained. **RFC 9449 (`DPoP`)** binds tokens to an ephemeral non-extractable client keypair (`CryptoKey` in IndexedDB with `extractable: false`, or service keypair):

1. **Client Proof Header (`DPoP: <proof-jwt>`)**:
   - Protected header: `{ "typ": "dpop+jwt", "alg": "ES256", "jwk": { "kty": "EC", "crv": "P-256", "x": "...", "y": "..." } }` (never include private key parameters).
   - Payload claims: `jti` (unique UUID), `htm` (exact HTTP method, e.g. `"POST"`), `htu` (target HTTP URI stripped of `?query` and `#fragment`), `iat` (current epoch seconds), `ath` (`BASE64URL(SHA256(ASCII(access_token)))` required on resource server calls), and `nonce` (if server issued `DPoP-Nonce`).
2. **Resource Server Verification (`TypeScript` + `jose`)**:

```typescript
import { createHash } from 'node:crypto';
import { calculateJwkThumbprint, createRemoteJWKSet, embeddedJWK, jwtVerify } from 'jose';

const JWKS = createRemoteJWKSet(new URL('https://idp.example.com/.well-known/jwks.json'));

function base64UrlSha256(input: string): string {
  return createHash('sha256').update(input, 'ascii').digest('base64url');
}

export async function verifyDpopProtectedRequest(params: {
  authHeader: string;
  dpopHeader: string;
  method: string;
  rawUrl: string;
  seenJtiCache: { setIfAbsent(jti: string, ttlSeconds: number): Promise<boolean> };
}) {
  const match = params.authHeader.match(/^DPoP\s+(\S+)$/i);
  if (!match || !params.dpopHeader) throw new Error('Missing DPoP token or DPoP proof header');
  const accessToken = match[1];

  // 1. Verify asymmetric access token + extract cnf.jkt thumbprint binding
  const { payload: atClaims } = await jwtVerify(accessToken, JWKS, {
    issuer: 'https://idp.example.com',
    audience: 'https://api.example.com',
    algorithms: ['RS256', 'ES256'],
  });
  const expectedJkt = (atClaims.cnf as { jkt?: string } | undefined)?.jkt;
  if (!expectedJkt) throw new Error('Access token lacks cnf.jkt DPoP binding');

  // 2. Verify DPoP proof signature against embedded public JWK
  const { payload: proof, protectedHeader } = await jwtVerify(params.dpopHeader, embeddedJWK, {
    typ: 'dpop+jwt',
    algorithms: ['ES256', 'RS256'],
    maxTokenAge: '60s',
  });
  if (!protectedHeader.jwk) throw new Error('Missing public JWK in DPoP header');

  // 3. Match JWK RFC 7638 thumbprint, HTTP method, query-stripped URI, ath hash & jti replay
  const actualJkt = await calculateJwkThumbprint(protectedHeader.jwk, 'sha256');
  const cleanUrl = new URL(params.rawUrl);
  cleanUrl.search = '';
  cleanUrl.hash = '';

  if (actualJkt !== expectedJkt) throw new Error('DPoP JWK thumbprint mismatch');
  if (proof.htm !== params.method.toUpperCase()) throw new Error('DPoP htm mismatch');
  if (proof.htu !== cleanUrl.toString()) throw new Error('DPoP htu mismatch');
  if (proof.ath !== base64UrlSha256(accessToken)) throw new Error('DPoP ath access-token hash mismatch');
  if (!proof.jti || !(await params.seenJtiCache.setIfAbsent(proof.jti, 120))) {
    throw new Error('DPoP proof replay detected');
  }
  return atClaims;
}
```

---

## 4. Refresh-Token Rotation & Reuse-Detection Family Revocation

Per **OAuth 2.1** and **RFC 9700 Section 4.14.2**, if refresh tokens are not cryptographic sender-constrained, the authorization server / BFF **MUST** implement **one-time refresh-token rotation** with **automatic token-family revocation on replay**:

```sql
CREATE TABLE refresh_token_families (
    family_id     UUID PRIMARY KEY,
    user_id       UUID NOT NULL,
    tenant_id     UUID NOT NULL,
    session_id    TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    abs_expires_at TIMESTAMPTZ NOT NULL,
    revoked_at    TIMESTAMPTZ,
    revoke_reason TEXT
);

CREATE TABLE refresh_tokens (
    token_id      UUID PRIMARY KEY,
    family_id     UUID NOT NULL REFERENCES refresh_token_families(family_id) ON DELETE CASCADE,
    token_sha256  BYTEA NOT NULL UNIQUE, -- Never store plaintext refresh tokens
    parent_id     UUID REFERENCES refresh_tokens(token_id),
    consumed_at   TIMESTAMPTZ,
    expires_at    TIMESTAMPTZ NOT NULL
);
```

### Atomic Rotation & Replay Compromise Handler (Python + PostgreSQL)

```python
import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone


class RefreshGrantError(Exception):
    pass


async def rotate_refresh_token(conn, raw_refresh_token: str) -> tuple[str, dict]:
    token_hash = hashlib.sha256(raw_refresh_token.encode("ascii")).digest()
    now = datetime.now(timezone.utc)

    async with conn.transaction():
        row = await conn.fetchrow(
            """
            SELECT rt.token_id, rt.family_id, rt.consumed_at, rt.expires_at,
                   f.user_id, f.tenant_id, f.session_id, f.abs_expires_at, f.revoked_at
            FROM refresh_tokens rt
            JOIN refresh_token_families f ON f.family_id = rt.family_id
            WHERE rt.token_sha256 = $1
            FOR UPDATE OF rt, f
            """,
            token_hash,
        )
        if row is None:
            raise RefreshGrantError("invalid_grant")

        # REUSE DETECTION: If already consumed or family revoked, nuke the ENTIRE family!
        if row["consumed_at"] is not None or row["revoked_at"] is not None:
            await conn.execute(
                """
                UPDATE refresh_token_families
                SET revoked_at = $2, revoke_reason = 'refresh_token_reuse_detected'
                WHERE family_id = $1 AND revoked_at IS NULL
                """,
                row["family_id"],
                now,
            )
            raise RefreshGrantError("refresh_token_reused_family_revoked")

        if now >= row["expires_at"] or now >= row["abs_expires_at"]:
            raise RefreshGrantError("expired_refresh_token")

        new_raw = secrets.token_urlsafe(48)
        new_hash = hashlib.sha256(new_raw.encode("ascii")).digest()
        new_expires = min(now + timedelta(hours=24), row["abs_expires_at"])

        await conn.execute(
            "UPDATE refresh_tokens SET consumed_at = $2 WHERE token_id = $1",
            row["token_id"],
            now,
        )
        await conn.execute(
            """
            INSERT INTO refresh_tokens (token_id, family_id, token_sha256, parent_id, expires_at)
            VALUES ($1, $2, $3, $4, $5)
            """,
            uuid.uuid4(),
            row["family_id"],
            new_hash,
            row["token_id"],
            new_expires,
        )
        return new_raw, {
            "user_id": str(row["user_id"]),
            "tenant_id": str(row["tenant_id"]),
            "session_id": row["session_id"],
        }
```

---

## 5. Forbidden Auth Anti-Patterns (`NEVER Ship`)

| # | Forbidden Anti-Pattern | Security Failure Mode | Mandatory Replacement |
| :--- | :--- | :--- | :--- |
| 1 | `algorithms=["none"]`, `jwt.SigningMethodNone`, `UnsecuredJWT` | Unsigned payload forgery (`AUTH-JWT-001`) | Pin asymmetric `["RS256", "ES256"]` (`jwt.WithValidMethods` in Go) |
| 2 | JS `jwt.decode(tok)` or Go `jwt.ParseUnverified(tok, ...)` for auth | Base64 decode without signature check (`AUTH-JWT-001`) | `jose.jwtVerify(...)` or `jwt.ParseWithClaims(..., WithValidMethods(...))` |
| 3 | `verify_aud=False`, `ValidateAudience = false`, `ignoreExpiration: true` | Cross-service token replay & immortal stolen tokens (`AUTH-JWT-001`) | Keep `iss`, `aud`, `exp`, and `nbf` verification enabled |
| 4 | Hardcoded `jwt.sign(p, "secret")`, `TextEncoder().encode("secret")`, `[]byte("secret")` | Offline HMAC brute-force & source-control key leak (`AUTH-JWT-002`) | Asymmetric JWKS discovery or >=32-byte KMS-managed secret |
| 5 | Fetching JWT header `jku` / `x5u` URLs dynamically | Server-Side Request Forgery (SSRF) + attacker-controlled signing key | Pin `jwks_uri` in server config from trusted OIDC metadata |
| 6 | Accepting OIDC `id_token` or MS Graph token on a custom Resource API | Confused-deputy bypass using any client login token | Require custom API `aud` (`api://<app-id>`) + `scp`/`roles` |
| 7 | Entra multi-tenant `/common` with `ValidateIssuer = false` and no `tid` check | Any external Azure AD tenant can authenticate into your SaaS | Validate `tid` against an explicit onboarded tenant allowlist |
| 8 | Implicit Flow (`response_type=token`), ROPC (`grant_type=password`), PKCE `plain` | Token leak in browser history/Referrer or raw password exposure (`AUTH-OAUTH-001`) | Authorization Code + PKCE (`code_challenge_method=S256`) |
| 9 | `localStorage.setItem("access_token", ...)` / `sessionStorage` | Single XSS payload steals active bearer & refresh tokens (`AUTH-STORAGE-001`) | BFF `__Host-` `HttpOnly; Secure; SameSite=Lax; Path=/` cookie |
| 10 | Per-request `ConfidentialClientApplication(...)` instantiation | Wipes MSAL cache per call; triggers Entra `429` throttling (`AUTH-ENTRA-001`) | Singleton client + distributed Redis/SQL cache keyed by assertion hash |
| 11 | K8s projected SA token `expirationSeconds < 600` or legacy Secret SA tokens | Rejected by kube-apiserver (`< 600s` invalid) or non-expiring token leak | Projected `serviceAccountToken` with `audience` + `600 <= expirationSeconds <= 3600` |
| 12 | WebAuthn challenge reused or `expectedOrigin` read from `req.headers.origin` | Assertion replay or cross-origin phishing bypass | Atomic `GETDEL` challenge (`<= 300s` TTL) + pinned config `origin`/`rpId` + `signCount` check |
| 13 | OPA Rego without `default allow := false` or Cedar `permit(principal, action, resource);` | Undefined/fail-open authorization grant (`AUTH-POL-001`) | Top-level `default allow := false` and scoped Cedar `permit` + `forbid` |
| 14 | Postgres RLS without `FORCE ROW LEVEL SECURITY` or using session `SET` on pools | Table owner bypasses RLS or PgBouncer leaks Tenant A into Tenant B | `ENABLE` + `FORCE ROW LEVEL SECURITY`, `NOBYPASSRLS` role, transaction `SET LOCAL` |
