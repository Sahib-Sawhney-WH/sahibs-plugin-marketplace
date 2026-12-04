---
description: "Audit .bicep, .bicepparam, .tf, .tfvars, and OIDC workflows for Private DNS, secret, IAM, port, and state-safety violations"
---

# `/cloud-iac:audit` - Static IaC Security & Networking Audit

Target path: `$ARGUMENTS` (defaults to `.`).

## Procedural Checklist

1. **Run Built-In Zero-Trust IaC Validator**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" ${ARGUMENTS:-.} --json` to inspect `.bicep`, `.bicepparam`, `.tf`, `.tfvars`, and `.github/workflows/*.yml`.
2. **Remediate `CRITICAL` Blockers First**:
   - `IAC-SEC-001`: Remove hardcoded secret literals/defaults; add `@secure()` on secret Bicep params and `sensitive = true` (+ `ephemeral = true` / `*_wo` on `1.11+`) on secret Terraform variables without flagging `*PrincipalId` / `*SecretName` / `password_policy_*` identifiers.
   - `IAC-SEC-002`: Replace wildcard `Allow` IAM (`Action = "*"` + `Resource = "*"` including `jsonencode({...})`) and primitive roles (`Owner`, `Contributor`, `roles/owner`, `roles/editor`) with scoped permissions.
   - `IAC-SEC-003` & `IAC-NET-001`: Close `0.0.0.0/0` admin/DB ports (`22`, `3389`, `5432`, `3306`, `6379`, `1433`) and attach `privateDnsZoneGroups` / `private_dns_zone_group` to every Azure Private Endpoint.
   - `IAC-OIDC-001`: Pin GitHub Actions OIDC `sub` claims to `repo:<org>/<repo>:environment:<env>` instead of `repo:<org>/*`.
3. **Remediate `WARNING` Hardening Findings**:
   - `IAC-NET-002`, `IAC-TF-001`, `IAC-DATA-001`: Disable public network access on PaaS stores, pin `required_version` inside `terraform {}`, replace `local-exec`, and enable purge/deletion protection.
4. **Run Complementary Scanners & Re-Verify**:
   - When installed, run `tofu test` / `terraform test`, `tflint --recursive`, `trivy config`, or `checkov`, then re-run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" ${ARGUMENTS:-.}` until `PASSED` with `0` findings.
