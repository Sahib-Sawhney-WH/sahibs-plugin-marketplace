---
description: "Diagnose and repair Private Endpoint DNS resolution failures across Azure Private DNS Zones, AWS PrivateLink, and GCP PSC"
---

# `/cloud-iac:dns-debug` - Private Endpoint & Split-Horizon DNS Troubleshooting

Symptom or target module: `$ARGUMENTS`.

## Procedural Checklist

1. **Scan IaC for Missing DNS Zone Bindings (`IAC-NET-001`)**:
   - Run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .` to detect orphan Azure Private Endpoints omitting `privateDnsZoneGroups` / `private_dns_zone_group`.
2. **Verify Exact FQDN & Subresource `groupId` Against Catalog**:
   - Cross-check every Private Endpoint against `${CLAUDE_PLUGIN_ROOT}/skills/cloud-iac-shared/references/private-dns-and-rule-catalog.md` (for example `privatelink.vaultcore.azure.net` for Key Vault, `privatelink.postgres.database.azure.com` for PostgreSQL Flexible, and all 3 zones for Azure OpenAI / Foundry).
3. **Inspect VNet / VPC Link & Hub-Spoke Forwarding Chain**:
   - **Azure**: Confirm `virtualNetworkLinks` connects the `privatelink.*` zone to every spoke VNet (and hub DNS Resolver VNet if hybrid), and `privateEndpointNetworkPolicies: 'Disabled'` is set on the PE subnet.
   - **AWS**: Confirm `enable_dns_support = true` and `enable_dns_hostnames = true` on the VPC, `private_dns_enabled = true` on Interface Endpoints, and port `443` ingress from compute security groups.
   - **GCP**: Confirm private Cloud DNS zone (`googleapis.com.` / `p.googleapis.com.`) has `private_visibility_config` attached to the workload VPC and routes to the PSC internal forwarding IP.
4. **Emit Verification Commands & Patch IaC**:
   - Patch the missing DNS zone / link / SG resources, re-run `validate_iac.py`, and provide `nslookup` / `dig` assertions verifying resolution to the `10.x` / `172.x` / `192.168.x` private IP instead of a blocked public IP.
