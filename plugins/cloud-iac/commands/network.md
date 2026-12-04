---
description: "Plan collision-free VNet/VPC subnet CIDRs, delegations, Private Endpoints, and exact privatelink.* Private DNS Zones via plan_private_network.py"
---

# `/cloud-iac:network` - VNet/VPC CIDR & Private DNS Topology Plan

Cloud, CIDR, and backing services: `$ARGUMENTS`.

## Procedural Checklist

1. **Load Private Networking Skill & DNS Zone Catalog**:
   - Read `${CLAUDE_PLUGIN_ROOT}/skills/iac-private-networking-and-dns/SKILL.md` and `${CLAUDE_PLUGIN_ROOT}/skills/cloud-iac-shared/references/private-dns-and-rule-catalog.md`.
2. **Compute Collision-Free Subnets & Endpoint Mappings**:
   - Execute `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-private-networking-and-dns/scripts/plan_private_network.py" --cloud <azure|aws|gcp> --cidr <cidr> --services <csv>` to allocate `/23` primary/worker compute subnets (plus GKE pod/service alias ranges) and `/24` Private Endpoint / PSC subnets.
3. **Scaffold Cloud-Native Private Connectivity & DNS**:
   - **Azure**: Create VNet + delegated compute subnets, set `privateEndpointNetworkPolicies: 'Disabled'` on `snet-private-endpoints`, declare exact `privatelink.*` Private DNS Zones + `virtualNetworkLinks`, and attach `privateDnsZoneGroups` to every Private Endpoint (`IAC-NET-001`).
   - **AWS**: Provision multi-AZ private compute subnets, attach free `s3`/`dynamodb` Gateway Endpoints to private route tables, and create Interface Endpoints (`private_dns_enabled = true`) restricted to compute CIDR port `443`.
   - **GCP**: Create custom-mode VPC (`private_ip_google_access = true`), PSC internal IP + forwarding rule, and private Cloud DNS zone (`googleapis.com.`).
4. **Enforce Zero World-Open Admin/DB Ports & Validate**:
   - Verify no NSG, Security Group, or Firewall rule exposes `22`, `3389`, `5432`, `3306`, `6379`, or `1433` to `0.0.0.0/0` (`IAC-SEC-003`), then run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-review-and-validate/scripts/validate_iac.py" .`.
