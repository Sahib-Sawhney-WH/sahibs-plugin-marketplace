---
description: "Audit JWT verification code for alg:none, disabled aud/iss/exp checks, jwt.decode without verify, and JWKS SSRF"
---

# `/auth-zerotrust:jwt-check` - JWT Verification Hardening

Inspect JWT validation logic across Python, .NET, TypeScript, and Go against `skills/auth-oauth21-and-oidc/SKILL.md` and `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py"` (`AUTH-JWT-001`, `AUTH-JWT-002`).
