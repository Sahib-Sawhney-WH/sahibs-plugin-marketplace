# Auth Zero-Trust Plugin Compatibility (`v1.1.0`)

Targets **OAuth 2.1 (`draft-ietf-oauth-v2-1`)**, **RFC 9700 (OAuth Security BCP)**, **RFC 9449 (`DPoP`)**, **OIDC Core 1.0**, **Microsoft Entra ID v2.0**, **WebAuthn Level 2/3**, **OpenFGA (`schema 1.1`/`1.2`)**, **OPA Rego (`v1`)**, **Cedar (`v3`/`v4`)**, and **PostgreSQL 15-17 Row-Level Security (`RLS`)**.

| Domain | Recommended Libraries / Standards | Deprecated / Blocked |
| :--- | :--- | :--- |
| **OAuth / OIDC** | Authorization Code + PKCE (`S256`), RFC 9449 `DPoP`, BFF host-only `__Host-` `HttpOnly` cookies, refresh-token rotation + reuse family revocation | Implicit (`response_type=token`), ROPC (`grant_type=password`), PKCE `plain`, `localStorage` tokens |
| **JWT Verification** | `PyJWT[crypto]>=2.9` + `PyJWKClient`, `jose>=5.9` (`jwtVerify`), Go `golang-jwt/jwt/v5` + `jwt.WithValidMethods`, `.NET JwtBearer` | `alg: none`, `jwt.decode` / `jwt.ParseUnverified` without verify, `ignoreExpiration: true`, hardcoded HMAC secrets |
| **Entra ID & Workload** | Microsoft Graph manifest `api.requestedAccessTokenVersion: 2`, `Microsoft.Identity.Web`, cached `msal`, K8s projected SA tokens (`600 <= expirationSeconds <= 3600`) | Legacy AD Graph `accessTokenAcceptedVersion: null/1`, per-request `ConfidentialClientApplication` (`AUTH-ENTRA-001`), K8s `expirationSeconds < 600` |
| **Fine-Grained AuthZ & RLS** | OpenFGA `schema 1.1`/`1.2`, SpiceDB, OPA `1.0+` (Rego `v1`), Cedar, PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` with `SET LOCAL` | Rego without `default allow := false`, unconstrained Cedar `permit`, Postgres RLS without `FORCE` or session-wide `SET` on pooled connections |
