# CLAUDE.md - K8s Platform Plugin

See [`AGENTS.md`](./AGENTS.md) for the skill routing table and [`rules/AGENTS.md`](./rules/AGENTS.md) for CNCF CRD, Pod Security, Gateway API, Argo CD, and KEDA invariants.

## Plugin Verification

```bash
node scripts/validate-plugin.mjs
python skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py --self-test
python skills/k8s-gateway-api-and-mesh/scripts/migrate_ingress_to_gateway.py --self-test
python -m pytest tests
```
