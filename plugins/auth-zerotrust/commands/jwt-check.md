---
description: "Audit JWT verification code for alg:none, disabled aud/iss/exp checks, jwt.decode without verify, and JWKS SSRF"
---

# `/auth-zerotrust:jwt-check` - JWT Verification Hardening

Harden and verify JWT validation across Python, TypeScript/JS, Go, and .NET in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-oauth21-and-oidc/SKILL.md`:

## Verification Checklist

- [ ] **1. Run Static JWT Analyzer**:
  - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" .` to detect `AUTH-JWT-001` and `AUTH-JWT-002` violations across source files.
- [ ] **2. Pin Asymmetric JWKS Discovery & Eliminate SSRF**:
  - Load verification keys solely from a pinned configuration `jwks_uri` with caching and rate limiting (`PyJWKClient`, `jose.createRemoteJWKSet`, Go `keyfunc/v3`); never fetch untrusted `jku`/`x5u` headers or interpolate unvalidated `kid` paths.
- [ ] **3. Enforce Explicit Asymmetric Algorithms**:
  - Restrict accepted algorithms to `["RS256", "ES256"]` (or `EdDSA`); pass `jwt.WithValidMethods([]string{"RS256", "ES256"})` on Go `golang-jwt/jwt/v5` `jwt.Parse`/`jwt.ParseWithClaims`, and replace JS `jwt.decode` or Go `jwt.ParseUnverified` with full signature verification.
- [ ] **4. Validate Mandatory Claims & Token Type Separation**:
  - Require and verify `iss`, `aud`, `exp`, `nbf`, and `sub` (removing `verify_aud: False`, `ValidateAudience = false`, and `ignoreExpiration: true`), and reject OIDC `id_token` payloads on resource APIs by checking `scp`/`roles`/`scope` or `typ: "at+jwt"`.
- [ ] **5. Remove Production Symmetric Secrets & Re-Verify**:
  - Replace hardcoded `jwt.sign(..., "secret")`, `new TextEncoder().encode("secret")`, and Go `[]byte("secret")` HMAC keys with asymmetric keys or KMS-backed secrets, then re-run `validate_auth.py` until clean.
