# Contributing to Auth Zero-Trust (`v1.1.0`)

## Required Pre-PR Checks

Run from `plugins/auth-zerotrust/`:

```bash
node scripts/validate-plugin.mjs
python skills/auth-review-and-validate/scripts/validate_auth.py --self-test
python skills/auth-abac-opa-and-cedar/scripts/check_authz_model.py --self-test
python -m pytest tests -q
```
