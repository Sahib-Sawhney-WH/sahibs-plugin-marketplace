# GEMINI.md - Cloud IaC Extension

You have access to **Cloud IaC** (`cloud-iac` `v1.1.0`) for zero-trust **Azure Bicep (AVM)**, **OpenTofu (`1.11+`)**, and **Terraform (`1.11+`)** across Azure, AWS, and GCP.

## Core Guardrails
1. **Private DNS & PSC Completeness (`IAC-NET-001`, `IAC-NET-002`)**: Pair every Azure Private Endpoint with its exact `privatelink.*` `privateDnsZoneGroups` binding, use AWS Gateway/Interface Endpoints or GCP Private Service Connect, and set `publicNetworkAccess: 'Disabled'` / `publicly_accessible = false` on production PaaS stores.
2. **Secret, IAM & Admin Port Safety (`IAC-SEC-001..003`)**: Decorate secret Bicep params with `@secure()` and Terraform secret variables with `sensitive = true` (plus `ephemeral = true` + `*_wo` on `1.11+`, with zero literal defaults), never flag `*PrincipalId` / `*SecretName` / `password_policy_*` identifiers as secrets, forbid wildcard `*` Allow IAM (including `jsonencode({...})`) and `Owner` / `roles/owner` roles, and never open ports `22`/`3389`/`5432`/`3306`/`6379`/`1433` to `0.0.0.0/0`.
3. **Scoped OIDC, `.tftest.hcl` & Safe State (`IAC-OIDC-001`, `IAC-TF-001`, `IAC-DATA-001`)**: Scope OIDC `sub` claims to exact repository + environment/branch (never `repo:org/*`), pin `required_version` inside `terraform {}`, validate modules with `tofu test` / `terraform test` (`mock_provider`) + `infracost diff`, use `moved`/`import`/`removed` blocks instead of manual state edits, and enable purge/deletion protection on production data stores.
