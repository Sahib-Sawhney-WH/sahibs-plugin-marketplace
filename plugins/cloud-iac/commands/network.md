---
description: "Plan collision-free VNet/VPC subnet CIDRs, delegations, Private Endpoints, and exact privatelink.* Private DNS Zones via plan_private_network.py"
---

# `/cloud-iac:network` - VNet/VPC CIDR & Private DNS Topology Plan

Run `python "${CLAUDE_PLUGIN_ROOT}/skills/iac-private-networking-and-dns/scripts/plan_private_network.py" --cloud <azure|aws|gcp> --cidr <cidr> --services <list>` and scaffold the matching VNet/VPC subnets, Private Endpoints, and `privateDnsZoneGroups` / VPC Endpoints.
