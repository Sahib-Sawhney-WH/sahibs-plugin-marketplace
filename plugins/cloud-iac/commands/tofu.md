---
description: "Author OpenTofu (1.11+) or Terraform (1.11+) modules with encrypted state locking, ephemeral write-only secrets, and .tftest.hcl tests"
---

# `/cloud-iac:tofu` - Author Production OpenTofu / Terraform Module

Module specification: `$ARGUMENTS`.

## Procedural Checklist

1. **Load OpenTofu/Terraform `1.11+` Standards & Blueprints**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-opentofu-and-terraform/SKILL.md`, `${CLAUDE_PLUGIN_ROOT}/skills/cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md`, and `${CLAUDE_PLUGIN_ROOT}/skills/iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md`.
2. **Pin Versions, Remote State Lockfiles & Encryption (`IAC-TF-001`)**:
   - Set `required_version = ">= 1.11.0"` and pessimistic `~>` provider constraints (`aws ~> 5.80`, `azurerm ~> 4.18`, `google ~> 6.18`) inside `terraform {}`.
   - Configure encrypted remote backends (`use_lockfile = true` on S3, `use_azuread_auth = true` on Azure Storage, KMS on GCS) and OpenTofu `encryption {}` blocks where supported; never use `provisioner "local-exec"`.
3. **Author Zero-Secret-State Resources & Private Networking**:
   - Declare credential variables with `sensitive = true` and `ephemeral = true` (zero hardcoded `default`), feeding write-only arguments (`password_wo`, `secret_string_wo`, `secret_data_wo` + `*_wo_version`).
   - Enforce `publicly_accessible = false` / `ipv4_enabled = false`, `deletion_protection = true`, scoped IAM policies (never `Action = "*"` + `Resource = "*"` or `Owner`/`roles/owner`), and mandatory FinOps tags/labels.
4. **Add `.tftest.hcl` Unit Tests & Validate**:
   - Create `tests/module.tftest.hcl` using `mock_provider` + `command = plan` assertions, then run `tofu test` / `terraform test` and `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .` until `0` findings remain.
