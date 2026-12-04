# AGENTS.md - Cloud IaC (Zero-Trust Bicep, OpenTofu/Terraform & Private Networking)

This plugin equips AI coding agents to plan, author, refactor, and audit **Azure Bicep (Azure Verified Modules)**, **OpenTofu (`1.8+`)**, and **Terraform (`1.9+`)** across **Azure, AWS, and Google Cloud** with zero static secrets, airtight Private Endpoint / DNS wiring, and safe declarative state refactoring.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/iac-azure-bicep-and-avm`](./skills/iac-azure-bicep-and-avm/SKILL.md) | Authoring Azure `.bicep` and `.bicepparam` files, Azure Verified Modules (`br/public:avm/...`), `@secure()` parameters, deterministic `guid(...)` Managed Identity RBAC assignments, and `disableLocalAuth: true`. |
| [`skills/iac-opentofu-and-terraform`](./skills/iac-opentofu-and-terraform/SKILL.md) | Authoring AWS, GCP, or Azure `.tf` modules, encrypted remote backends with state locking, version pinning, `check` assertions, and `ephemeral` write-only secrets. |
| [`skills/iac-private-networking-and-dns`](./skills/iac-private-networking-and-dns/SKILL.md) | Planning VNet/VPC CIDR subnets, delegations, Azure Private Endpoints + `privateDnsZoneGroups`, AWS VPC Interface/Gateway Endpoints, or GCP Private Service Connect (`skills/iac-private-networking-and-dns/scripts/plan_private_network.py`). |
| [`skills/iac-iam-and-oidc-cicd`](./skills/iac-iam-and-oidc-cicd/SKILL.md) | Configuring GitHub Actions or Azure DevOps OIDC federation to Azure Entra ID, AWS IAM, or GCP Workload Identity Pool, and writing least-privilege workload IAM policies. |
| [`skills/iac-state-refactoring-and-drift`](./skills/iac-state-refactoring-and-drift/SKILL.md) | Renaming or splitting Terraform/OpenTofu modules without resource destruction (`moved`, `import`, `removed` blocks) and protecting stateful stores (`prevent_destroy`, purge protection). |
| [`skills/iac-finops-and-tagging`](./skills/iac-finops-and-tagging/SKILL.md) | Enforcing cost-allocation tags, right-sizing dev/prod SKUs, avoiding NAT Gateway / cross-AZ data-transfer traps, and configuring log/backup TTLs. |
| [`skills/iac-review-and-validate`](./skills/iac-review-and-validate/SKILL.md) | Auditing `.bicep`, `.bicepparam`, `.tf`, and GitHub Actions OIDC YAML via `skills/iac-review-and-validate/scripts/validate_iac.py`. |
| [`skills/cloud-iac-shared`](./skills/cloud-iac-shared/SKILL.md) | Exact Azure `privatelink.*` DNS zone table, AWS/GCP endpoint catalog, and `IAC-*` validator codes (`../cloud-iac-shared/...`). Not directly user-invocable. |

## Non-Negotiable IaC Invariants

1. **Private Endpoints Always Pair With Private DNS (`IAC-NET-001`)**: Every Azure `privateEndpoints` / `azurerm_private_endpoint` resource MUST include `privateDnsZoneGroups` / `private_dns_zone_group` pointing to the exact `privatelink.*` Private DNS Zone linked to the VNet.
2. **Zero Static Credentials & `@secure()` Everywhere (`IAC-SEC-001`)**: Never default passwords/keys in `.bicep` or `.tf`, always mark sensitive Bicep parameters `@secure()` and Terraform variables `sensitive = true`, and prefer Entra/IAM keyless auth (`disableLocalAuth: true`).
3. **Least-Privilege IAM & Scoped OIDC Subjects (`IAC-SEC-002`, `IAC-OIDC-001`)**: Never grant `Action: "*"` on `Resource: "*"` or workload-level `Owner` roles, and always scope GitHub Actions OIDC `sub` claims to an exact `repo:<org>/<repo>:environment:<env>` or protected `ref:refs/heads/main` (never `repo:<org>/*`).
4. **Zero World-Open Admin/DB Ports & Deletion Protection (`IAC-SEC-003`, `IAC-DATA-001`)**: Never expose `22`, `3389`, `5432`, `3306`, `6379`, or `1433` to `0.0.0.0/0`, disable public network access on PaaS stores in production, and enable deletion/purge protection on stateful databases and Key Vaults.
