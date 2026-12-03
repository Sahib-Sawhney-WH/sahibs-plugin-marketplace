# CLAUDE.md - Auth Zero-Trust Plugin

See [`AGENTS.md`](./AGENTS.md) for the skill routing table and [`rules/AGENTS.md`](./rules/AGENTS.md) for OAuth 2.1, Entra ID v2.0, JWT, and OpenFGA/OPA/Cedar invariants.

## Plugin Verification

```bash
node scripts/validate-plugin.mjs
python skills/auth-review-and-validate/scripts/validate_auth.py --self-test
python skills/auth-abac-opa-and-cedar/scripts/check_authz_model.py --self-test
python -m pytest tests
```
