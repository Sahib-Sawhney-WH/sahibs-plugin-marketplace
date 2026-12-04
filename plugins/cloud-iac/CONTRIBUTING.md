# Contributing to Cloud IaC (`v1.1.0`)

## Required Pre-PR Checks

Run from `plugins/cloud-iac/`:

```bash
node scripts/validate-plugin.mjs
python skills/iac-review-and-validate/scripts/validate_iac.py --self-test
python skills/iac-private-networking-and-dns/scripts/plan_private_network.py --self-test
python -m pytest tests -q
```
