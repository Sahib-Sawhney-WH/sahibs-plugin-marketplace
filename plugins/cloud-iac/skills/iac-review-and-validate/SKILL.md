---
name: iac-review-and-validate
description: "Audit Azure Bicep (.bicep/.bicepparam) and OpenTofu/Terraform (.tf) files for missing Private DNS Zone groups, un-secured params, 0.0.0.0/0 ports, wildcard IAM/OIDC, and deletion protection."
---

# Cloud IaC Security & Networking Audit

Run `scripts/validate_iac.py` on any Bicep, OpenTofu, or Terraform directory.

## Reference
- **Complete `IAC-*` rule table**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)

```bash
python skills/iac-review-and-validate/scripts/validate_iac.py <infra-dir>
```
