# Zero-Trust Identity, OAuth 2.1, Entra ID & Fine-Grained Authorization Rules

Follow these invariants whenever implementing or reviewing authentication, JWT verification, OAuth/OIDC flows, Entra ID / MSAL code, or OpenFGA / OPA / Cedar policies.

## 1. JWT Verification & OAuth 2.1 (`AUTH-JWT-001..002`, `AUTH-OAUTH-001`, `AUTH-STORAGE-001`)
- **Full Claim & Signature Validation**: Always verify JWT cryptographic signatures, `iss`, `aud` (exact API identifier, never accepting an OIDC `id_token` as a resource API `access_token`), `exp`, and `nbf` with an explicit algorithm allowlist (`RS256`, `ES256`, `EdDSA`). Never set `verify_signature=False`, `verify_aud=False`, `ValidateAudience = false`, `ValidateIssuer = false`, or `algorithms=["none"]`.
- **JWKS Safety**: Fetch signing keys solely from a pinned OIDC discovery `jwks_uri` with caching and rate limiting; never fetch arbitrary URLs from untrusted JWT `jku` or `x5u` headers.
- **OAuth 2.1 Mandates**: Require Authorization Code + PKCE (`code_challenge_method=S256`) for all public and confidential browser/native flows. Never implement Implicit Flow (`response_type=token`) or Resource Owner Password Credentials (`grant_type=password`). Avoid storing tokens in `localStorage`/`sessionStorage`; prefer BFF `HttpOnly; Secure; SameSite=Lax` cookies.

## 2. Microsoft Entra ID v2.0 & On-Behalf-Of (`AUTH-ENTRA-001`)
- **v2.0 Endpoints & Manifest**: Set `"accessTokenAcceptedVersion": 2` on the API app registration so tokens carry `iss = https://login.microsoftonline.com/{tid}/v2.0` and `scp` / `roles` claims. Check **both** token type and `scp` (delegated) or `roles` (app-only) on protected routes.
- **Singleton OBO Client + Distributed Cache**: Instantiate MSAL `ConfidentialClientApplication` once as a singleton backed by a distributed cache keyed by user assertion hash (or `.NET AddMicrosoftIdentityWebApi` + `AddDistributedTokenCaches`), never per HTTP request.

## 3. Fine-Grained ReBAC & ABAC (`AUTH-POL-001`, `AUTH-FGA-001`)
- **Fail-Closed Policies**: Every OPA `.rego` policy MUST declare `default allow := false` (prefer `import rego.v1`), and Cedar `.cedar` policies must pair `permit` rules with explicit principal/action/resource scopes or `when` clauses (`forbid` always overrides `permit`).
- **OpenFGA / SpiceDB Integrity**: Validate every `.fga` type and relation target before deployment and write relationship tuples atomically alongside domain mutations (transactional outbox) to avoid orphaned permissions on delete.
