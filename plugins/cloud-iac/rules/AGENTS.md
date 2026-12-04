# Zero-Trust Bicep, OpenTofu/Terraform & Multi-Cloud Networking Rules

Follow these invariants whenever planning, writing, refactoring, or reviewing `.bicep`, `.bicepparam`, `.tf`, or CI/CD OIDC workflows.

## 1. Private Networking & DNS Completeness (`IAC-NET-001`, `IAC-NET-002`)
- **Private Endpoint + Private DNS Zone Group**: Creating an Azure Private Endpoint without `privateDnsZoneGroups` leaves clients resolving the public FQDN to a blocked public IP. Always attach `privateDnsZoneGroups` referencing the exact `privatelink.*` zone (e.g., `privatelink.vaultcore.azure.net` for Key Vault, `privatelink.postgres.database.azure.com` for PostgreSQL Flexible Server, `privatelink.blob.core.windows.net` for Blob) and link that Private DNS Zone to the VNet.
- **AWS & GCP Private Connectivity**: On AWS, use Gateway Endpoints (free) for S3 and DynamoDB and Interface Endpoints (`private_dns_enabled = true`) for ECR/Secrets Manager/SQS/KMS. On GCP, use Private Service Connect (`google_compute_forwarding_rule`) or Private Google Access.
- **No World-Open Admin/Data Ports (`IAC-SEC-003`)**: Never allow `0.0.0.0/0` or `*` inbound to `22`, `3389`, `5432`, `3306`, `6379`, or `1433`. Use Azure Bastion / AWS SSM Session Manager / GCP IAP TCP forwarding instead.

## 2. Secrets, Identity & OIDC CI/CD (`IAC-SEC-001`, `IAC-SEC-002`, `IAC-OIDC-001`)
- **Zero Plaintext Secrets**: Mark every sensitive Bicep parameter `@secure()` (never assign a default literal secret) and every sensitive Terraform variable `sensitive = true` (prefer `ephemeral = true` + write-only `password_wo` + `password_wo_version` on Terraform `1.11+` / OpenTofu `1.11.0+`). Disable shared-key / local auth (`disableLocalAuth: true`, `sharedAccessKeyEnabled: false`) where Entra ID / IAM auth is supported.
- **Least-Privilege IAM**: Scope IAM statements to explicit actions and resource ARNs/IDs; never emit `"Action": "*"` + `"Resource": "*"`. On Azure Bicep `roleAssignments`, compute deterministic names via `guid(targetResource.id, principalId, roleDefinitionId)`.
- **OIDC Subject Pinning**: Never trust `repo:<org>/*` in AWS/GCP/Azure OIDC federation policies; restrict `sub` to `repo:<org>/<repo>:environment:production` or `repo:<org>/<repo>:ref:refs/heads/main`.

## 3. State Integrity, Refactoring & Data Protection (`IAC-TF-001`, `IAC-DATA-001`)
- **Declarative State Moves**: Use `moved {}`, `import {}`, and `removed {}` blocks in `.tf` files when refactoring module paths; never instruct users to run ad-hoc `terraform state rm` in production.
- **Deletion & Purge Protection**: Enable `enablePurgeProtection: true` + `enableSoftDelete: true` on Key Vaults and `deletion_protection = true` / `lifecycle { prevent_destroy = true }` on stateful databases and encryption keys.
