---
description: "Audit authentication, JWT, OAuth 2.1, Entra ID/MSAL code, and OpenFGA/OPA/Cedar models for bypasses and fail-open rules"
---

# `/auth-zerotrust:audit` - Full Identity & Authorization Security Audit

Execute a comprehensive zero-trust authentication and authorization security review across `$ARGUMENTS` (default `.`):

## Audit Checklist

- [ ] **1. Run Static Auth & Policy Scanners**:
  - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-review-and-validate/scripts/validate_auth.py" . --json`.
  - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/auth-abac-opa-and-cedar/scripts/check_authz_model.py" . --json`.
- [ ] **2. Verify Asymmetric JWT & Multi-IdP Claims (`AUTH-JWT-001`, `AUTH-JWT-002`)**:
  - Confirm `iss`, `aud`, `exp`, `nbf`, and asymmetric algorithm allowlists (`RS256`/`ES256`, Go `jwt.WithValidMethods`) across Python, JS/TS, Go, and .NET; eliminate `alg: none`, `jwt.decode` without verification, `ignoreExpiration: true`, `jwt.ParseUnverified`, and hardcoded secrets.
- [ ] **3. Check OAuth 2.1, BFF Sessions & Refresh Rotation (`AUTH-OAUTH-001`, `AUTH-STORAGE-001`)**:
  - Confirm PKCE `S256`, absence of Implicit/ROPC flows, zero `localStorage`/`sessionStorage` bearer tokens, `__Host-` `HttpOnly; Secure; SameSite=Lax; Path=/` cookies, and refresh-token reuse family revocation.
- [ ] **4. Inspect Entra ID v2.0, OBO Caching & Workload Identity (`AUTH-ENTRA-001`)**:
  - Verify Microsoft Graph manifest `api.requestedAccessTokenVersion: 2`, singleton distributed-cache MSAL OBO clients, `tid` allowlists, and Kubernetes projected SA tokens (`600 <= expirationSeconds <= 3600`).
- [ ] **5. Validate Policy Models & Tenant RLS (`AUTH-POL-001`, `AUTH-FGA-001`)**:
  - Confirm Rego `default allow := false`, constrained Cedar `permit`/`forbid` rules, valid `.fga` types, and PostgreSQL `FORCE ROW LEVEL SECURITY` with transaction-scoped `SET LOCAL app.current_tenant_id`.
- [ ] **6. Deliver Ranked Remediation Report**: Output severity-ranked findings (`file:line`, `AUTH-*` code, exploit path, and verified fix), consulting `${CLAUDE_PLUGIN_ROOT}/skills/auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md`.
