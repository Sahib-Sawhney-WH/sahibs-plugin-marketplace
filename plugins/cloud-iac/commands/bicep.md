---
description: "Scaffold Azure Bicep modules with Azure Verified Modules (AVM), @secure() parameters, deterministic Managed Identity roleAssignments, and Private DNS"
---

# `/cloud-iac:bicep` - Author Zero-Trust Azure Bicep

Author `.bicep` and `.bicepparam` files using `skills/iac-azure-bicep-and-avm/SKILL.md`, enforcing `@secure()`, `guid(...)` RBAC names, `publicNetworkAccess: 'Disabled'`, `enablePurgeProtection: true`, and `privateDnsZoneGroups`, then verify with `validate_iac.py`.
