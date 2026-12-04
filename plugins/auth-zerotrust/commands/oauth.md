---
description: "Implement OAuth 2.1 Authorization Code + PKCE (S256), BFF HttpOnly cookie sessions, and asymmetric JWKS JWT verification"
---

# `/auth-zerotrust:oauth` - OAuth 2.1 + PKCE, DPoP & JWKS Setup

Scaffold an OAuth 2.1 + OIDC authentication flow in `$ARGUMENTS` using `${CLAUDE_PLUGIN_ROOT}/skills/auth-oauth21-and-oidc/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md`:

## Implementation Checklist

- [ ] **1. Enforce Authorization Code + PKCE (`S256`) & RFC 9700 Protections**:
  - Generate cryptographic `code_verifier` (`>= 43` URL-safe chars) + `code_challenge_method=S256`, exact redirect URI matching, `state`, OIDC `nonce`, and `iss` response validation; remove any `response_type=token` or `grant_type=password` code (`AUTH-OAUTH-001`).
- [ ] **2. Keep Tokens Server-Side or Sender-Constrained**:
  - Issue BFF `__Host-` `HttpOnly; Secure; SameSite=Lax; Path=/` session cookies (`AUTH-STORAGE-001`), and bind high-privilege tokens via RFC 9449 `DPoP` (`typ: "dpop+jwt"`, `htm`, `htu`, `ath`, `cnf.jkt`, `jti` replay cache) where supported.
- [ ] **3. Implement Refresh-Token Rotation + Reuse Detection**:
  - Persist only `SHA-256` refresh-token hashes grouped by `family_id`; consume each refresh token atomically and revoke the entire family immediately if a previously consumed token is presented again.
- [ ] **4. Configure Cached Asymmetric JWKS Resource Verification**:
  - Verify resource API access tokens against a pinned `jwks_uri` (`RS256`/`ES256`), checking `iss`, `aud`, `exp`, `nbf`, and API scope/role claims (`scp`/`roles`/`scope`).
- [ ] **5. Run Static Auth Validation**:
  - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" .` and confirm zero findings.
