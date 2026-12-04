---
name: iac-review-and-validate
description: "Audit Azure Bicep (.bicep/.bicepparam) and OpenTofu/Terraform (.tf) files for missing Private DNS Zone groups, un-secured params, 0.0.0.0/0 ports, wildcard IAM/OIDC, and deletion protection."
---

# Cloud IaC Security & Networking Audit

Run `scripts/validate_iac.py` on any Bicep, OpenTofu, or Terraform directory.

## References
- **Complete `IAC-*` rule table**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)
- **Forbidden IaC anti-patterns & `1.11+` version floors**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)
- **Layered CI scanners (`tflint`, `trivy config`, `checkov`, `conftest`, `infracost`)**: [gcp-testing-scanners-and-finops.md](../iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md)

```bash
python "${CLAUDE_SKILL_DIR}/scripts/validate_iac.py" <infra-dir>
```
