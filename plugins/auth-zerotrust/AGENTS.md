# AGENTS.md - Auth Zero-Trust (OAuth 2.1, Entra ID, OBO & Fine-Grained AuthZ)

This plugin equips AI coding agents to design, implement, and audit **OAuth 2.1 + PKCE (`S256`)**, **OIDC**, **Microsoft Entra ID v2.0 & On-Behalf-Of (`OBO`)**, **Workload Identity / SPIFFE**, **Passkeys / WebAuthn**, and **Fine-Grained ReBAC / ABAC (`OpenFGA`, `SpiceDB`, `OPA Rego v1`, `Cedar`)** across **Python, .NET, TypeScript/Node.js, and Go**.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/auth-oauth21-and-oidc`](./skills/auth-oauth21-and-oidc/SKILL.md) | Implementing OAuth 2.1 Authorization Code + PKCE (`S256`), BFF `HttpOnly` cookie sessions, JWKS asymmetric JWT verification (`RS256`/`ES256`), and ID-token vs Access-token separation. |
| [`skills/auth-entra-id-and-obo`](./skills/auth-entra-id-and-obo/SKILL.md) | Integrating Microsoft Entra ID v2.0 (`accessTokenAcceptedVersion: 2`), `scp` vs `roles` claims, On-Behalf-Of (`OBO`) microservice token exchange with distributed MSAL caching, and multi-tenant `tid` allowlists. |
| [`skills/auth-workload-and-mtls`](./skills/auth-workload-and-mtls/SKILL.md) | Eliminating static service-to-service client secrets via Kubernetes projected `TokenRequest` audiences, cloud Workload Identity, and SPIFFE/SPIRE SVIDs. |
| [`skills/auth-rebac-openfga-and-spicedb`](./skills/auth-rebac-openfga-and-spicedb/SKILL.md) | Modeling Zanzibar-style Relationship-Based Access Control (`OpenFGA` `.fga` & `SpiceDB`), hierarchy inheritance, transactional tuple writes, and `ListObjects`. |
| [`skills/auth-abac-opa-and-cedar`](./skills/auth-abac-opa-and-cedar/SKILL.md) | Authoring fail-closed OPA Rego `v1` (`import rego.v1`, `default allow := false`) and Cedar (`permit`/`forbid`) authorization policies (`scripts/check_authz_model.py`). |
| [`skills/auth-passkeys-and-session-hygiene`](./skills/auth-passkeys-and-session-hygiene/SKILL.md) | Implementing WebAuthn / Passkey registration & ceremonies (`rpId`, `origin`, single-use challenge TTL) and CSRF/session-fixation defenses. |
| [`skills/auth-review-and-validate`](./skills/auth-review-and-validate/SKILL.md) | Auditing JWT/OAuth/Entra code and `.fga`/`.rego`/`.cedar` policy models via `scripts/validate_auth.py` and `scripts/check_authz_model.py`. |
| [`skills/auth-zerotrust-shared`](./skills/auth-zerotrust-shared/SKILL.md) | Shared OAuth 2.1 / Entra ID v2.0 claim tables and `AUTH-*` validator rule catalog (`../auth-zerotrust-shared/...`). Not directly user-invocable. |

## Non-Negotiable Zero-Trust Auth Invariants

1. **Strict JWT Verification (`AUTH-JWT-001`, `AUTH-JWT-002`)**: Always verify signature, `iss`, `aud`, `exp`, and `nbf` against an explicit asymmetric algorithm allowlist (`["RS256", "ES256"]`). Never pass `verify_signature: False`, `verify_aud: False`, `ValidateAudience = false`, `algorithms=["none"]`, hardcoded HMAC secrets, or unpinned dynamic `jku`/`x5u` URLs.
2. **OAuth 2.1 Compliance (`AUTH-OAUTH-001`, `AUTH-STORAGE-001`)**: Enforce Authorization Code + PKCE (`S256`); never use Implicit Flow (`response_type=token`), ROPC (`grant_type=password`), `code_challenge_method=plain`, or browser `localStorage` for sensitive bearer/refresh tokens.
3. **Singleton MSAL & Scoped Multi-Tenant Issuers (`AUTH-ENTRA-001`)**: Reuse a singleton `ConfidentialClientApplication` backed by a distributed cache for Entra OBO flows (never instantiate per request), and never disable issuer validation on `/common` without an explicit `tid` allowlist.
4. **Fail-Closed Policies & Validated ReBAC Types (`AUTH-POL-001`, `AUTH-FGA-001`)**: Every OPA Rego policy MUST declare `default allow := false`, Cedar policies must never emit unconstrained `permit(principal, action, resource);`, and every OpenFGA relation target must exist in the model.
