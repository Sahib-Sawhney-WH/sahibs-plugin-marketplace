---
name: cloud-iac-shared
description: "Shared Azure privatelink.* Private DNS Zone catalog, OpenTofu/Terraform/Bicep version matrix, forbidden IaC patterns, and IAC-* validator rule definitions referenced by sibling cloud-iac skills."
disable-model-invocation: true
user-invocable: false
---

# Shared Cloud IaC Reference Assets

Internal reference tables and blueprints for sibling `cloud-iac` skills (`../cloud-iac-shared/...`):

- [private-dns-and-rule-catalog.md](./references/private-dns-and-rule-catalog.md) - Exact Azure `privatelink.*` Private DNS Zone names, group IDs, subnet delegations, AWS/GCP private endpoint mappings, and `IAC-*` validator codes.
- [version-matrix-and-forbidden-patterns.md](./references/version-matrix-and-forbidden-patterns.md) - OpenTofu `1.11+` ephemeral values & client-side state encryption, Terraform `1.11+` write-only `*_wo` attributes, Azure Bicep + AVM (`br/public:avm/*`), AWS/Azure/GCP provider floors, and forbidden IaC anti-patterns.
