# Multi-Cloud Private DNS Zones, Subnet Delegations & `IAC-*` Rule Catalog

## 1. Exact Azure Private Endpoint `groupIds` & `privatelink.*` DNS Zones

Base LLMs routinely hallucinate Azure Private DNS zone FQDNs (e.g. writing `privatelink.keyvault.azure.net` instead of `privatelink.vaultcore.azure.net`). Use the exact values below:

| Azure Service | Resource Type | Subresource `groupId` | Exact Private DNS Zone |
| :--- | :--- | :--- | :--- |
| **Key Vault** | `Microsoft.KeyVault/vaults` | `vault` | `privatelink.vaultcore.azure.net` |
| **PostgreSQL Flexible** | `Microsoft.DBforPostgreSQL/flexibleServers` | `postgresqlServer` | `privatelink.postgres.database.azure.com` |
| **Storage Blob** | `Microsoft.Storage/storageAccounts` | `blob` | `privatelink.blob.core.windows.net` |
| **Storage Queue** | `Microsoft.Storage/storageAccounts` | `queue` | `privatelink.queue.core.windows.net` |
| **Service Bus** | `Microsoft.ServiceBus/namespaces` | `namespace` | `privatelink.servicebus.windows.net` |
| **Cosmos DB (NoSQL)** | `Microsoft.DocumentDB/databaseAccounts` | `Sql` | `privatelink.documents.azure.com` |
| **Container Registry** | `Microsoft.ContainerRegistry/registries` | `registry` | `privatelink.azurecr.io` |
| **Azure OpenAI / Foundry** | `Microsoft.CognitiveServices/accounts` | `account` | `privatelink.openai.azure.com`, `privatelink.cognitiveservices.azure.com`, **and** `privatelink.services.ai.azure.com` |
| **Redis Cache / Managed Redis** | `Microsoft.Cache/redis` / `redisEnterprise` | `redisCache` / `redisEnterprise` | `privatelink.redis.cache.windows.net` / `privatelink.redisenterprise.cache.azure.net` |

## 2. `IAC-*` Validator Rule Catalog (`validate_iac.py`)

| Code | Severity | Anti-Pattern Detected | Fix |
| :--- | :--- | :--- | :--- |
| `IAC-SEC-001` | `CRITICAL` | Sensitive Bicep `param` missing `@secure()` or hardcoded password/key default in `.bicep`/`.tf` | Add `@secure()` / `sensitive = true` and remove literal secret defaults |
| `IAC-SEC-002` | `CRITICAL` | Wildcard IAM (`Action = "*"` + `Resource = "*"`) or workload `Owner` (`8e3af657-...`) role | Scope to least-privilege actions and resource ARNs/IDs |
| `IAC-SEC-003` | `CRITICAL` | World-open (`0.0.0.0/0` or `*`) ingress on port `22`, `3389`, `5432`, `3306`, `6379`, or `1433` | Restrict source CIDR or use Bastion / SSM Session Manager / IAP |
| `IAC-NET-001` | `CRITICAL` | Azure `privateEndpoints` / `azurerm_private_endpoint` missing `privateDnsZoneGroups` / `private_dns_zone_group` | Attach `privateDnsZoneGroups` pointing to the matching `privatelink.*` zone |
| `IAC-NET-002` | `WARNING` | PaaS store explicitly sets `publicNetworkAccess: 'Enabled'` or `publicly_accessible = true` | Set `publicNetworkAccess: 'Disabled'` / `publicly_accessible = false` |
| `IAC-OIDC-001` | `CRITICAL` | GitHub Actions OIDC trust condition uses wildcard `repo:<org>/*` | Scope `sub` to `repo:<org>/<repo>:environment:<env>` or `ref:refs/heads/main` |
| `IAC-TF-001` | `WARNING` | `terraform {}` block omits `required_version` or invokes `provisioner "local-exec"` | Pin `required_version` + provider versions and prefer native resources |
| `IAC-DATA-001` | `WARNING` | Stateful DB or Key Vault disables purge/deletion protection (`deletion_protection = false` / `enablePurgeProtection: false`) | Enable `deletion_protection = true` / `enablePurgeProtection: true` |
