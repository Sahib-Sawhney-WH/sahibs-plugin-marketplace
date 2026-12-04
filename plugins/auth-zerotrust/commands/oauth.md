---
description: "Implement OAuth 2.1 Authorization Code + PKCE (S256), BFF HttpOnly cookie sessions, and asymmetric JWKS JWT verification"
---

# `/auth-zerotrust:oauth` - OAuth 2.1 + PKCE & JWKS Setup

Scaffold OAuth 2.1 + PKCE (`S256`) login, BFF `HttpOnly; Secure; SameSite=Lax` sessions, and cached JWKS JWT verification (`RS256`/`ES256`) using `skills/auth-oauth21-and-oidc/SKILL.md`, then verify with `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py"`.
