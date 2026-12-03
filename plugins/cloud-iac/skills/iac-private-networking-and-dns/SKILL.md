---
name: iac-private-networking-and-dns
description: "Plan collision-free VNet/VPC CIDR subnets, delegations, Azure Private Endpoints + Private DNS Zones, AWS VPC Interface/Gateway Endpoints, and GCP Private Service Connect using plan_private_network.py."
---

# VNet/VPC CIDR Allocation, Private Endpoints & Private DNS

Prevent overlapping CIDRs, undersized AKS/EKS/ACA subnets, and broken Private Endpoint DNS resolution before writing a single line of IaC.

## Reference
- **Exact Azure `privatelink.*` DNS zones**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)

## Automated CIDR & Private DNS Planner CLI

```bash
python skills/iac-private-networking-and-dns/scripts/plan_private_network.py \
  --cloud azure --cidr 10.40.0.0/16 --services aca,postgres,keyvault,blob,servicebus
```

Outputs non-overlapping subnets (respecting `/23` minimum sizing for Container Apps / Kubernetes node pools, subnet delegations, and dedicated Private Endpoint subnets) plus the exact Private DNS Zone / VPC Endpoint table.
