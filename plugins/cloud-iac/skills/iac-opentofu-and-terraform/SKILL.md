---
name: iac-opentofu-and-terraform
description: "Author production OpenTofu (1.8+) and Terraform (1.9+) modules across AWS, GCP, and Azure with encrypted state locking, version pinning, check assertions, and ephemeral write-only secrets."
---

# OpenTofu & Terraform Production Module Engineering

Build deterministic, state-locked `.tf` configurations across AWS, GCP, and Azure.

## Reference
- **Validator rules (`IAC-TF-001`, `IAC-SEC-*`, `IAC-DATA-001`)**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)

---

## Core Standards

1. **Encrypted Remote State + Native Locking (`IAC-TF-001`)**:
   - Pin `required_version = ">= 1.8.0"` and pessimistic provider bounds (`~> 5.0` / `~> 4.0`).
   - Enable encrypted remote state (`encrypt = true` + S3 `use_lockfile = true` or DynamoDB lock table on AWS; Azure Blob with Entra `use_azuread_auth = true`; GCS bucket versioning + KMS on GCP).
2. **Never Persist Secrets in State When Avoidable**:
   - Mark sensitive inputs `sensitive = true` and use `ephemeral = true` + write-only attributes (`password_wo` on supported providers in OpenTofu `1.9+` / Terraform `1.10+`) or cloud-generated secrets (`aws_rds_cluster` `manage_master_user_password = true`).
3. **Post-Deploy `check` Blocks**:
   - Add non-destructive `check` assertions verifying private DNS resolution or endpoint health immediately after `apply`.
