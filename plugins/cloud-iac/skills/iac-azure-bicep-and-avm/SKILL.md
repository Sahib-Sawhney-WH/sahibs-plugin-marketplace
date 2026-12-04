---
name: iac-azure-bicep-and-avm
description: "Author zero-trust Azure Bicep and .bicepparam deployments using Azure Verified Modules (AVM), @secure() parameters, deterministic Managed Identity roleAssignments, and disableLocalAuth."
---

# Azure Bicep, `.bicepparam` & Azure Verified Modules (AVM)

Write clean, idempotent Azure Bicep templates that pass `what-if` and zero-trust security gates on the first deployment.

## References
- **Exact Azure `privatelink.*` DNS zones & `IAC-*` rules**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)
- **Azure Bicep CLI & Azure Verified Modules (`br/public:avm/*`) version matrix + forbidden patterns**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)

---

## Core Bicep Patterns

1. **Typed `.bicepparam` + `@secure()` Discipline (`IAC-SEC-001`)**:
   - Pair `main.bicep` with `using './main.bicep'` `.bicepparam` files (`readEnvironmentVariable('...')` for CI values) instead of legacy ARM JSON parameters.
   - Decorate every secret/token/connection-string parameter with `@secure()` and never assign a default value.

2. **Deterministic Role Assignment `guid(...)`**:
   - Always compute `name: guid(targetResource.id, uami.properties.principalId, roleDefinitionId)` and set `principalType: 'ServicePrincipal'` (prevents Entra replication race failures during CI deployments!).

3. **Keyless Managed Identity + Private Endpoint + `privateDnsZoneGroups` (`IAC-NET-001`)**:

```bicep
param location string = resourceGroup().location
param vnetId string
param peSubnetId string
param keyVaultName string

resource kvZone 'Microsoft.Network/privateDnsZones@2020-06-01' = {
  name: 'privatelink.vaultcore.azure.net'
  location: 'global'
}

resource kvZoneLink 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2020-06-01' = {
  parent: kvZone
  name: '${last(split(vnetId, '/'))}-link'
  location: 'global'
  properties: {
    registrationEnabled: false
    virtualNetwork: { id: vnetId }
  }
}

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: keyVaultName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    enablePurgeProtection: true
    publicNetworkAccess: 'Disabled'
  }
}

resource kvPe 'Microsoft.Network/privateEndpoints@2023-11-01' = {
  name: '${keyVaultName}-pe'
  location: location
  properties: {
    subnet: { id: peSubnetId }
    privateLinkServiceConnections: [
      {
        name: '${keyVaultName}-plsc'
        properties: {
          privateLinkServiceId: kv.id
          groupIds: ['vault']
        }
      }
    ]
  }
}

resource kvDnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2023-11-01' = {
  parent: kvPe
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: 'vaultcore'
        properties: { privateDnsZoneId: kvZone.id }
      }
    ]
  }
}
```
