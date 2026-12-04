---
name: auth-review-and-validate
description: "Audit Python, TypeScript/JS, Go, and .NET auth/JWT/OAuth/Entra code plus OpenFGA, OPA Rego, and Cedar models via validate_auth.py and check_authz_model.py."
---

# Zero-Trust Authentication & Authorization Audit

Run polyglot static security analyzers across Python, TypeScript/JavaScript, Go, and .NET auth code plus `.fga`, `.rego`, and `.cedar` policy files.

## References
- **Complete `AUTH-*` rule catalog**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)
- **Multi-IdP claim pitfalls & 14 Forbidden Auth Anti-Patterns**: [version-matrix-idp-comparison-and-forbidden-patterns.md](../auth-zerotrust-shared/references/version-matrix-idp-comparison-and-forbidden-patterns.md)
- **Entra OBO, WebAuthn Passkey & PostgreSQL RLS remediation blueprints**: [obo-passkeys-and-postgres-rls-blueprints.md](../auth-entra-id-and-obo/references/obo-passkeys-and-postgres-rls-blueprints.md)

---

## Polyglot Coverage & Precision Guarantees (`v1.1.0`)

- **Python (`PyJWT` / `msal`)**: AST verification of `jwt.decode`/`jwt.encode` (`verify=False`, `verify_aud`/`verify_iss`/`verify_exp` disabled, `algorithms=["none"]`, hardcoded keys), secret assignments (`jwt_secret`, `client_secret`, `signing_key`), and per-request `ConfidentialClientApplication` (`AUTH-ENTRA-001`).
- **TypeScript / JavaScript (`jsonwebtoken` / `jose`)**: Flags unverified `jwt.decode(...)`, `ignoreExpiration: true`, `algorithms: ["none"]` / `UnsecuredJWT`, hardcoded `jwt.sign(payload, "secret")` / `new TextEncoder().encode("secret")`, and `localStorage` token persistence (`AUTH-STORAGE-001`).
- **Go (`golang-jwt/jwt/v5`)**: Flags `jwt.ParseUnverified(...)`, `jwt.SigningMethodNone`, `jwt.Parse`/`jwt.ParseWithClaims` missing `jwt.WithValidMethods([]string{"RS256", ...})`, and hardcoded `[]byte("secret")` HMAC keys.
- **False-Positive Immunity**: Automatically exempts test/fixture paths (`test_*.py`, `*_test.py`, `*_test.go`, `*.test.ts`, `*.spec.ts`, `tests/`, `__tests__/`, `fixtures/`) from secret-literal / malformed-token alerts and ignores non-secret metadata variables (`password_policy_days = 90`, `token_timeout_seconds = 300`, `secret_rotation_interval = "30d"`).

```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_auth.py" <src-dir>
python "${CLAUDE_SKILL_DIR}/../auth-abac-opa-and-cedar/scripts/check_authz_model.py" <policies-dir>
```
