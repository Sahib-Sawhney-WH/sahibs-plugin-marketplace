---
description: "Migrate SPA localStorage bearer tokens to a zero-XSS Backend-for-Frontend (BFF) with HttpOnly Secure cookies"
---

# `/auth-zerotrust:bff` - Migrate SPA `localStorage` Tokens to BFF

Refactor browser token handling in `$ARGUMENTS` into a zero-XSS Backend-for-Frontend (`BFF`) architecture:

## Implementation Checklist

- [ ] **1. Remove Browser Token Persistence (`AUTH-STORAGE-001`)**:
  - Delete all `localStorage` and `sessionStorage` reads/writes for `access_token`, `id_token`, and `refresh_token`, and remove client-side bearer header injection from SPA API calls.
- [ ] **2. Move OAuth 2.1 + PKCE (`S256`) Exchange to BFF**:
  - Generate `state`, `nonce`, and PKCE `code_verifier`/`code_challenge` (`S256`) on the BFF, store ceremony state in a short-lived server store (`<= 10m` TTL), and perform `/token` code exchange confidentially on the server.
- [ ] **3. Issue Host-Only `__Host-` Session Cookies**:
  - Set `Set-Cookie: __Host-session=<opaque-id>; HttpOnly; Secure; SameSite=Lax; Path=/` with **no `Domain` attribute** (use `__Secure-` only if cross-subdomain scoping is explicitly required) and rotate session IDs on login or step-up authentication.
- [ ] **4. Implement Server-Side Refresh Rotation & Reuse Revocation**:
  - Store tokens encrypted in Redis/PostgreSQL keyed by session ID; rotate single-use refresh tokens atomically and revoke the entire token family if a consumed refresh token is replayed.
- [ ] **5. Enforce State-Changing CSRF Defenses & Proxy Upstream Calls**:
  - Require `Sec-Fetch-Site` (`same-origin`) + custom header or synchronizer CSRF token on `POST`/`PUT`/`PATCH`/`DELETE` BFF endpoints, attach short-lived bearer/DPoP tokens only on server-to-API hops, and verify with `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" .`.
