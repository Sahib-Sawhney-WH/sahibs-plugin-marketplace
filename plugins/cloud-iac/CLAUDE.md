# CLAUDE.md - Cloud IaC Plugin

See [`AGENTS.md`](./AGENTS.md) for the skill routing table and [`rules/AGENTS.md`](./rules/AGENTS.md) for zero-trust Bicep, OpenTofu/Terraform, Private DNS, and OIDC invariants.

## Plugin Verification

```bash
node scripts/validate-plugin.mjs
python skills/iac-review-and-validate/scripts/validate_iac.py --self-test
python skills/iac-private-networking-and-dns/scripts/plan_private_network.py --self-test
python -m pytest tests
```
