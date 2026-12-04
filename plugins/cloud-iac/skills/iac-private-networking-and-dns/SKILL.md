---
name: iac-private-networking-and-dns
description: "Plan collision-free VNet/VPC CIDR subnets, delegations, Azure Private Endpoints + Private DNS Zones, AWS VPC Interface/Gateway Endpoints, and GCP Private Service Connect using plan_private_network.py."
---

# VNet/VPC CIDR Allocation, Private Endpoints & Private DNS

Prevent overlapping CIDRs, undersized AKS/EKS/GKE/ACA subnets, and broken Private Endpoint DNS resolution before writing a single line of IaC.

## References
- **Exact Azure `privatelink.*` DNS zones & `groupIds`**: [private-dns-and-rule-catalog.md](../cloud-iac-shared/references/private-dns-and-rule-catalog.md)
- **GCP Private Service Connect (`all-apis` + Cloud DNS + Cloud SQL PSC + Cloud Run/GKE) blueprint**: [gcp-testing-scanners-and-finops.md](../iac-state-and-cicd-governance/references/gcp-testing-scanners-and-finops.md)
- **Provider floors & forbidden networking patterns (`IAC-NET-001`, `IAC-NET-002`, `IAC-SEC-003`)**: [version-matrix-and-forbidden-patterns.md](../cloud-iac-shared/references/version-matrix-and-forbidden-patterns.md)

## Automated CIDR & Private DNS Planner CLI

```bash
python "${CLAUDE_SKILL_DIR}/scripts/plan_private_network.py" \
  --cloud azure --cidr 10.40.0.0/16 --services aca,postgres,keyvault,blob,servicebus
```

Outputs non-overlapping subnets (respecting `/23` minimum sizing for Container Apps / Kubernetes node pools, secondary pod/service ranges on GKE, subnet delegations, and dedicated Private Endpoint / PSC subnets) plus the exact Private DNS Zone / VPC Endpoint / Private Service Connect routing table.
