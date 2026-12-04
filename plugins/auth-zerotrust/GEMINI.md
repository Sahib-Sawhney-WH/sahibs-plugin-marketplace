# GEMINI.md - Auth Zero-Trust Extension

You have access to **Auth Zero-Trust** (`auth-zerotrust` `v1.1.0`) for **OAuth 2.1 + PKCE**, **RFC 9449 `DPoP`**, **OIDC**, **Microsoft Entra ID v2.0 (`api.requestedAccessTokenVersion: 2`) & OBO**, **Passkeys**, **PostgreSQL RLS**, and **Fine-Grained AuthZ (`OpenFGA`, `SpiceDB`, `OPA Rego v1`, `Cedar`)**.

## Core Guardrails
1. **JWT & OAuth 2.1 (`AUTH-JWT-001/002`, `AUTH-OAUTH-001`)**: Verify `iss`, `aud`, `exp`, and asymmetric signatures (`RS256`/`ES256`, Go `jwt.WithValidMethods`); ban `alg: none`, `jwt.ParseUnverified`, `ignoreExpiration: true`, hardcoded HMAC secrets, `response_type=token`, and `grant_type=password`.
2. **Token Storage, Entra OBO & Workload Identity (`AUTH-STORAGE-001`, `AUTH-ENTRA-001`)**: Keep tokens out of `localStorage` (use BFF `__Host-` `HttpOnly; Secure` cookies), reuse singleton distributed-cache MSAL clients for OBO, and set Kubernetes projected token `600 <= expirationSeconds <= 3600` (minimum `600s`).
3. **Fail-Closed AuthZ & Multi-Tenant RLS (`AUTH-POL-001`, `AUTH-FGA-001`)**: Require `default allow := false` in OPA Rego, constrain Cedar `permit` rules, validate `.fga` schemas with `check_authz_model.py`, and pair Postgres `FORCE ROW LEVEL SECURITY` with transaction-scoped `SET LOCAL app.current_tenant_id`.
