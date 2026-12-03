# GEMINI.md - Cloud IaC Extension

You have access to **Cloud IaC** (`cloud-iac` `v1.0.0`) for zero-trust **Azure Bicep (AVM)**, **OpenTofu**, and **Terraform** across Azure, AWS, and GCP.

## Core Guardrails
1. **Private DNS Completeness (`IAC-NET-001`, `IAC-NET-002`)**: Pair every Private Endpoint with its exact `privatelink.*` `privateDnsZoneGroups` binding and set `publicNetworkAccess: 'Disabled'` on production PaaS stores.
2. **Secret & Admin Port Safety (`IAC-SEC-001..003`)**: Decorate sensitive Bicep params with `@secure()`, avoid wildcard `*` IAM actions/resources, and never open ports `22`/`3389`/`5432`/`3306`/`6379`/`1433` to `0.0.0.0/0`.
3. **Scoped OIDC & Safe State (`IAC-OIDC-001`, `IAC-TF-001`, `IAC-DATA-001`)**: Scope OIDC `sub` claims to exact repository + environment/branch (never `repo:org/*`), pin Terraform/OpenTofu versions, use `moved`/`import` blocks instead of manual state edits, and enable purge/deletion protection on production data stores.
