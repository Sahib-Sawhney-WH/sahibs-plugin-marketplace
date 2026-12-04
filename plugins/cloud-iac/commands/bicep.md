---
description: "Scaffold Azure Bicep modules with Azure Verified Modules (AVM), @secure() parameters, deterministic Managed Identity RBAC, and Private DNS"
---

# `/cloud-iac:bicep` - Author Zero-Trust Azure Bicep & `.bicepparam`

Target specification: `$ARGUMENTS`.

## Procedural Checklist

1. **Load Azure Bicep & Private DNS Standards**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-azure-bicep-and-avm/SKILL.md`, `${CLAUDE_PLUGIN_ROOT}/skills/cloud-iac-shared/references/private-dns-and-rule-catalog.md`, and `version-matrix-and-forbidden-patterns.md`.
2. **Compute VNet Subnets & Exact `privatelink.*` Zones**:
   - If networking is required, run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-private-networking-and-dns/scripts/plan_private_network.py" --cloud azure --cidr 10.40.0.0/16 --services <services>` for collision-free subnets and exact DNS zone FQDNs.
3. **Scaffold `main.bicep` (Prefer Pinned `br/public:avm/res/*` Modules)**:
   - Set `publicNetworkAccess: 'Disabled'`, `enablePurgeProtection: true`, `enableSoftDelete: true`, `enableRbacAuthorization: true`, and `disableLocalAuth: true` on data/secret stores.
   - Decorate true credential parameters with `@secure()` (zero literal defaults); leave `*PrincipalId`, `*RoleDefinitionId`, `*SecretUri`, `*SecretName`, and `*KeyName` un-decorated.
   - Generate deterministic role assignment names with `guid(target.id, principalId, roleDefinitionId)` and `principalType: 'ServicePrincipal'` using least-privilege data roles.
   - Attach `Microsoft.Network/privateEndpoints/privateDnsZoneGroups` and `virtualNetworkLinks` to every Private Endpoint.
4. **Pair Typed `.bicepparam` Overlays & Validate**:
   - Create `env/dev.bicepparam` and `env/prod.bicepparam` (`using '../main.bicep'`, `getSecret(...)` / `readEnvironmentVariable(...)`).
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" <dir>` and `az bicep build` to confirm zero security or DNS defects.
