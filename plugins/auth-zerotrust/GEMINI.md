# GEMINI.md - Auth Zero-Trust Extension

You have access to **Auth Zero-Trust** (`auth-zerotrust` `v1.0.2`) for **OAuth 2.1 + PKCE**, **OIDC**, **Microsoft Entra ID v2.0 & OBO**, **Passkeys**, and **Fine-Grained AuthZ (`OpenFGA`, `SpiceDB`, `OPA Rego v1`, `Cedar`)**.

## Core Guardrails
1. **JWT & OAuth 2.1 (`AUTH-JWT-001/002`, `AUTH-OAUTH-001`)**: Verify `iss`, `aud`, `exp`, and asymmetric signatures (`RS256`/`ES256`); ban `alg: none`, hardcoded HMAC secrets, `response_type=token`, and `grant_type=password`.
2. **Token Storage & Entra OBO (`AUTH-STORAGE-001`, `AUTH-ENTRA-001`)**: Keep tokens out of `localStorage` (use BFF `HttpOnly; Secure` cookies) and reuse singleton distributed-cache MSAL clients for OBO.
3. **Fail-Closed AuthZ (`AUTH-POL-001`, `AUTH-FGA-001`)**: Require `default allow := false` in OPA Rego, constrain Cedar `permit` rules, and validate OpenFGA `.fga` type/relation references with `check_authz_model.py`.
