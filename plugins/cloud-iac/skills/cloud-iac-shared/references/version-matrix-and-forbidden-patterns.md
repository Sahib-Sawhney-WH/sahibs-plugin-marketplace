# Multi-Cloud IaC Version Matrix & Forbidden Anti-Patterns (`v1.1.0`)

Authoritative CLI, module registry, and provider version floors across **OpenTofu**, **HashiCorp Terraform**, and **Azure Bicep (AVM)**, paired with zero-state-secret primitives and hard-banned IaC anti-patterns.

---

## 1. CLI, Module & Provider Version Floor Matrix

| Layer / Ecosystem | Production Baseline | Minimum Floor | Key Primitives Unlocked |
| :--- | :--- | :--- | :--- |
| **OpenTofu CLI** | `>= 1.11.0` | `>= 1.8.0` | `ephemeral` variables/resources/outputs + write-only (`*_wo`) provider arguments (`1.11`), native client-side state & plan encryption (`encryption {}`), S3 `use_lockfile = true` (`1.10+`), `tofu test` `mock_provider`, declarative `moved` / `import` / `removed` / `check` |
| **Terraform CLI** | `>= 1.11.0` | `>= 1.9.0` | Write-only resource attributes (`password_wo`, `secret_string_wo`, `secret_data_wo`) + `*_wo_version` rotation counters (`1.11`), `ephemeral = true` (`1.10`), GA S3 native `use_lockfile = true` (`1.11`), `terraform test` `mock_provider` |
| **Azure Bicep CLI** | `>= 0.32.0` | `>= 0.29.0` | Typed `.bicepparam` (`using './main.bicep'`, `getSecret()`, `readEnvironmentVariable()`), `@secure()` string/object decorators, `@export()` user-defined types, compile-time `what-if` safety |
| **Azure Verified Modules (`avm/*`)** | `br/public:avm/res/*` & `br/public:avm/ptn/*` | Explicit pinned semver | Microsoft-maintained zero-trust Bicep & Terraform modules with built-in `privateEndpoints`, `privateDnsZoneGroup`, `roleAssignments`, `lock`, and `diagnosticSettings` interfaces |
| **AWS Provider (`hashicorp/aws`)** | `~> 5.80` (or `~> 6.0`) | `>= 5.60.0` | `password_wo` / `secret_string_wo` write-only arguments, standalone `aws_vpc_security_group_ingress_rule` / `egress_rule`, EKS Pod Identity (`aws_eks_pod_identity_association`), RDS `manage_master_user_password` |
| **Azure Providers (`azurerm` + `azapi`)** | `azurerm ~> 4.18`, `azapi ~> 2.2` | `azurerm >= 4.0.0` | Explicit `resource_provider_registrations = "none"` for least-privilege CI principals, Entra-default storage auth, write-only secret fields, day-zero ARM API coverage via `azapi` |
| **Google Cloud Provider (`google`)** | `~> 6.18` | `>= 6.0.0` | Safe `deletion_protection = true` defaults on stateful resources, Cloud Run v2 Direct VPC egress, Private Service Connect (`psc_config`), Secret Manager `secret_data_wo` |

---

## 2. Zero-State-Secret Primitives (`1.11+` Ephemeral, Write-Only `*_wo` & State Encryption)

### A. Ephemeral Values + Write-Only (`*_wo`) Attributes (OpenTofu `1.11+` & Terraform `1.11+`)

Traditional `random_password` or `sensitive = true` attributes still write plaintext credentials into `terraform.tfstate`. Combine `ephemeral` blocks/variables with write-only `*_wo` resource arguments and an integer `*_wo_version` counter so secret bytes **never enter state or plan artifacts**:

```hcl
terraform {
  required_version = ">= 1.11.0"
  required_providers {
    aws       = { source = "hashicorp/aws", version = "~> 5.80" }
    ephemeral = { source = "hashicorp/random", version = "~> 3.7" }
  }
}

variable "db_password_rotation_version" {
  description = "Increment this integer to rotate the write-only RDS password without state storage."
  type        = number
  default     = 1
}

ephemeral "random_password" "rds_admin" {
  length           = 32
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

resource "aws_db_instance" "orders" {
  identifier                  = "orders-prod-pg"
  engine                      = "postgres"
  engine_version              = "16.4"
  instance_class              = "db.t4g.medium"
  username                    = "pgadmin"
  password_wo                 = ephemeral.random_password.rds_admin.result
  password_wo_version         = var.db_password_rotation_version
  storage_encrypted           = true
  publicly_accessible         = false
  deletion_protection         = true
  db_subnet_group_name        = aws_db_subnet_group.private.name
  vpc_security_group_ids      = [aws_security_group.rds_private.id]
  skip_final_snapshot         = false
  final_snapshot_identifier   = "orders-prod-pg-final"
}
```

### B. OpenTofu `1.11+` Client-Side State & Plan Encryption (`encryption {}`)

On OpenTofu `1.11+`, encrypt state and binary plan files client-side with KMS before bytes ever leave the CI runner, paired with native S3 lockfiles (`use_lockfile = true`):

```hcl
terraform {
  required_version = ">= 1.11.0"

  backend "s3" {
    bucket       = "acme-prod-tfstate"
    key          = "platform/orders/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }

  encryption {
    key_provider "aws_kms" "tfstate" {
      kms_key_id = "arn:aws:kms:us-east-1:123456789012:key/mrk-0123456789abcdef"
      region     = "us-east-1"
      key_spec   = "AES_256"
    }
    method "aes_gcm" "enforced_gcm" {
      keys = key_provider.aws_kms.tfstate
    }
    state {
      method   = method.aes_gcm.enforced_gcm
      enforced = true
    }
    plan {
      method   = method.aes_gcm.enforced_gcm
      enforced = true
    }
  }
}
```

### C. Azure Verified Modules (`br/public:avm/res/*`) Private-By-Default Bicep Call

Prefer pinned `br/public:avm/res/*` modules over hand-rolled boilerplate when scaffolding standard Azure PaaS resources:

```bicep
param location string = resourceGroup().location
param keyVaultName string
param peSubnetResourceId string
param kvPrivateDnsZoneResourceId string
param secretsOfficerPrincipalId string // Principal GUID - never mark @secure()!

module keyVault 'br/public:avm/res/key-vault/vault:0.11.0' = {
  name: 'deploy-${keyVaultName}'
  params: {
    name: keyVaultName
    location: location
    enableRbacAuthorization: true
    enablePurgeProtection: true
    enableSoftDelete: true
    publicNetworkAccess: 'Disabled'
    roleAssignments: [
      {
        principalId: secretsOfficerPrincipalId
        principalType: 'ServicePrincipal'
        roleDefinitionIdOrName: 'Key Vault Secrets User'
      }
    ]
    privateEndpoints: [
      {
        subnetResourceId: peSubnetResourceId
        service: 'vault'
        privateDnsZoneGroup: {
          privateDnsZoneGroupConfigs: [
            { privateDnsZoneResourceId: kvPrivateDnsZoneResourceId }
          ]
        }
      }
    ]
  }
}
```

---

## 3. Forbidden IaC Anti-Patterns (Hard Bans)

| Rule / Category | Forbidden Pattern (Hard Ban) | Required Zero-Trust Replacement |
| :--- | :--- | :--- |
| **`IAC-SEC-001` Secrets** | Hardcoded credentials in `.tf`, `.tfvars`, `.bicep`, or `.bicepparam`; `variable "db_password" { default = "..." }`; missing `sensitive = true` or `@secure()` on secret values | Use `@secure()` (no default) + `.bicepparam` `getSecret()`, or `sensitive = true` + `ephemeral = true` + `*_wo` attributes / cloud-managed secrets |
| **`IAC-SEC-001` False-Positive Discipline** | Marking identifier/policy params `@secure()` (such as `*PrincipalId`, `*RoleDefinitionId`, `*SecretUri`, `*SecretArn`, `*KeyName`, `*SecretName`, `password_policy_*`) | Keep ARNs, resource IDs, principal GUIDs, secret names, and numeric rotation/policy settings typed and un-masked so ARM/`plan` diffs remain auditable |
| **`IAC-SEC-002` Wildcard IAM** | `Action = "*"` / `["*"]` + `Resource = "*"` inside `aws_iam_policy_document`, `jsonencode({...})`, or heredoc JSON (`Effect = "Allow"`) | Scope every IAM statement to explicit service actions (`s3:GetObject`, `kms:Decrypt`) and exact resource ARNs; reserve `*` strictly for `Effect = "Deny"` SCPs |
| **`IAC-SEC-002` Primitive Roles** | Assigning `role_definition_name = "Owner"` / `"Contributor"` (`8e3af657-...` / `b24988ac-...`), GCP `roles/owner` / `roles/editor`, or AWS `AdministratorAccess` to workloads | Assign narrow data-plane roles (`Key Vault Secrets User`, `Storage Blob Data Contributor`, `roles/secretmanager.secretAccessor`, `roles/cloudsql.client`) |
| **`IAC-SEC-003` World-Open Admin/DB** | Inbound `0.0.0.0/0`, `::/0`, or `*` on ports `22`, `3389`, `5432`, `3306`, `6379`, `1433`, or mixing inline `ingress {}` with standalone SG rule resources | Restrict ingress to private compute subnet CIDRs/SGs; use Azure Bastion, AWS SSM Session Manager, or GCP IAP TCP forwarding for operator access |
| **`IAC-NET-001` Orphan Private Link** | `Microsoft.Network/privateEndpoints` or `azurerm_private_endpoint` without `privateDnsZoneGroups` / `private_dns_zone_group`, or hallucinated `privatelink.*` zone FQDNs | Always attach `privateDnsZoneGroups` bound to the exact zone from [private-dns-and-rule-catalog.md](./private-dns-and-rule-catalog.md) and link VNet |
| **`IAC-NET-002` Public PaaS Stores** | `publicNetworkAccess: 'Enabled'`, `publicly_accessible = true`, or Cloud SQL `ipv4_enabled = true` on production data/secret stores | Set `publicNetworkAccess: 'Disabled'` / `publicly_accessible = false` / `ipv4_enabled = false` and route over Private Link / VPC Endpoints / GCP PSC |
| **`IAC-OIDC-001` Org-Wide OIDC** | GitHub Actions trust policy matching `repo:my-org/*` or omitting `aud` condition | Pin `aud` (`sts.amazonaws.com` / `api://AzureADTokenExchange`) and exact `sub` (`repo:<org>/<repo>:environment:production`), separating PR `plan` from `apply` roles |
| **`IAC-TF-001` Drift & Provisioners** | `terraform {}` missing `required_version`, floating provider versions, `provisioner "local-exec"` / `"remote-exec"`, or manual `terraform state rm` CLI commands | Pin `required_version` + `~>` provider constraints, use native resources, and perform refactors via Git-reviewed `moved {}`, `import {}`, and `removed {}` blocks |
| **`IAC-DATA-001` Unprotected Data** | `deletion_protection = false`, `enablePurgeProtection: false`, `skip_final_snapshot = true`, or static `aws_iam_access_key` / `google_service_account_key` resources | Enable purge/deletion protection + `lifecycle { prevent_destroy = true }` in prod, and use Workload Identity / Managed Identity / Pod Identity exclusively |
