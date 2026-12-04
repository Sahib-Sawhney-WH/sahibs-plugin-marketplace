---
description: "Audit .bicep, .bicepparam, and .tf files for missing Private DNS Zone groups, un-secured params, 0.0.0.0/0 ports, wildcard IAM, and OIDC scope bugs"
---

# `/cloud-iac:audit` - Static IaC Security & Networking Audit

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .` and remediate all `IAC-SEC-*`, `IAC-NET-*`, `IAC-OIDC-*`, `IAC-TF-*`, and `IAC-DATA-*` findings.
