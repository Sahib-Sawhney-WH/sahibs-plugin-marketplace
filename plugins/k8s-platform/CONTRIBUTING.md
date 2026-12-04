# Contributing to K8s Platform (`v1.1.0`)

## Required Pre-PR Checks

Run from `plugins/k8s-platform/`:

```bash
node scripts/validate-plugin.mjs
python skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py --self-test
python skills/k8s-gateway-api-and-mesh/scripts/migrate_ingress_to_gateway.py --self-test
python -m pytest tests -q
```
