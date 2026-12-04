---
name: auth-review-and-validate
description: "Audit authentication, JWT verification, OAuth 2.1, Entra ID/MSAL code, and OpenFGA/OPA/Cedar authorization models via validate_auth.py and check_authz_model.py."
---

# Zero-Trust Authentication & Authorization Audit

Run static security analyzers across application auth code and `.fga` / `.rego` / `.cedar` policy files.

## Reference
- **Complete `AUTH-*` rule catalog**: [claims-and-rule-catalog.md](../auth-zerotrust-shared/references/claims-and-rule-catalog.md)

```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_auth.py" <src-dir>
python "${CLAUDE_SKILL_DIR}/../auth-abac-opa-and-cedar/scripts/check_authz_model.py" <policies-dir>
```
