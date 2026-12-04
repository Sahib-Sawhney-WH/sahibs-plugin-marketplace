---
name: iac-opentofu-and-terraform
description: "Author production OpenTofu (1.8+/1.11+) and Terraform (1.9+/1.11+) modules across AWS, GCP, and Azure with encrypted state locking, version pinning, check assertions, and ephemeral write-only secrets."
---

# OpenTofu & Terraform Production Module Engineering

Build deterministic, state-locked `.tf` configurations across AWS, GCP, and Azure.

## References
- **OpenTofu `1.11+` / Terraform `1.11+` version matrix, `ephemeral` + `*_wo` secrets, state encryption & forbidden patterns**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)
- **GCP blueprint, native `.tftest.hcl` `mock_provider` unit tests & scanner pipeline**: [gcp-testing-scanners-and-finops.md](../iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md)
- **Validator rules (`IAC-TF-001`, `IAC-SEC-*`, `IAC-DATA-001`)**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)

---

## Core Standards

1. **Encrypted Remote State + Native Locking (`IAC-TF-001`)**:
   - Pin `required_version = ">= 1.11.0"` when using write-only (`_wo`) attributes or GA S3 `use_lockfile = true` (`>= 1.8.0` / `>= 1.9.0` minimum baseline when using DynamoDB state lock + `moved`/`import`/`removed`/`check` blocks), and pin pessimistic provider bounds (`~> 5.0` / `~> 4.0`).
   - Enable encrypted remote state (`encrypt = true` + S3 `use_lockfile = true` on OpenTofu `1.10+` / Terraform `1.11+`, or DynamoDB lock table on `1.8`/`1.9`; Azure Blob with Entra `use_azuread_auth = true`; GCS bucket versioning + KMS on GCP).
2. **Never Persist Secrets in State When Avoidable**:
   - Mark sensitive inputs `sensitive = true`.
   - On **Terraform `1.11+`** (`ephemeral` added in `1.10`, `_wo` write-only arguments in `1.11`) and **OpenTofu `1.11.0+`** (both `ephemeral` and write-only attributes added in `1.11.0`), use `ephemeral = true` variables/resources paired with write-only resource arguments (`password_wo` + `password_wo_version = 1` rotation counter), or cloud-managed secrets (`aws_rds_cluster` `manage_master_user_password = true`).
3. **Post-Deploy `check` Blocks**:
   - Add non-destructive `check` assertions verifying private DNS resolution or endpoint health immediately after `apply`.
