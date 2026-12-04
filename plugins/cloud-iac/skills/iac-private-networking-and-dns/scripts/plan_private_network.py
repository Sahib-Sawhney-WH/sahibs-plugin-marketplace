#!/usr/bin/env python3
"""
Multi-Cloud VNet/VPC Subnet CIDR & Private DNS Planner (v1.1.0)
Allocates non-overlapping subnets from a base CIDR and maps requested cloud services
to exact Azure `privatelink.*` Private DNS Zones, AWS VPC Endpoints, or GCP Private Service Connect.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Sequence, Tuple

AZURE_PE_CATALOG: Dict[str, Tuple[str, str, str]] = {
    "keyvault": ("Microsoft.KeyVault/vaults", "vault", "privatelink.vaultcore.azure.net"),
    "postgres": ("Microsoft.DBforPostgreSQL/flexibleServers", "postgresqlServer", "privatelink.postgres.database.azure.com"),
    "blob": ("Microsoft.Storage/storageAccounts", "blob", "privatelink.blob.core.windows.net"),
    "queue": ("Microsoft.Storage/storageAccounts", "queue", "privatelink.queue.core.windows.net"),
    "servicebus": ("Microsoft.ServiceBus/namespaces", "namespace", "privatelink.servicebus.windows.net"),
    "cosmos": ("Microsoft.DocumentDB/databaseAccounts", "Sql", "privatelink.documents.azure.com"),
    "acr": ("Microsoft.ContainerRegistry/registries", "registry", "privatelink.azurecr.io"),
    "openai": (
        "Microsoft.CognitiveServices/accounts",
        "account",
        "privatelink.openai.azure.com, privatelink.cognitiveservices.azure.com, privatelink.services.ai.azure.com",
    ),
    "foundry": (
        "Microsoft.CognitiveServices/accounts",
        "account",
        "privatelink.openai.azure.com, privatelink.cognitiveservices.azure.com, privatelink.services.ai.azure.com",
    ),
    "redis": ("Microsoft.Cache/redis", "redisCache", "privatelink.redis.cache.windows.net"),
    "redis-enterprise": ("Microsoft.Cache/redisEnterprise", "redisEnterprise", "privatelink.redisenterprise.cache.azure.net"),
}

AWS_EP_CATALOG: Dict[str, Tuple[str, str]] = {
    "s3": ("Gateway (Free)", "com.amazonaws.<region>.s3"),
    "dynamodb": ("Gateway (Free)", "com.amazonaws.<region>.dynamodb"),
    "secretsmanager": ("Interface (PrivateLink)", "com.amazonaws.<region>.secretsmanager"),
    "ecr": ("Interface (PrivateLink)", "com.amazonaws.<region>.ecr.api + ecr.dkr"),
    "sqs": ("Interface (PrivateLink)", "com.amazonaws.<region>.sqs"),
    "kms": ("Interface (PrivateLink)", "com.amazonaws.<region>.kms"),
}

GCP_PSC_CATALOG: Dict[str, Tuple[str, str]] = {
    "cloudsql": ("Private Service Connect / PSA", "sqladmin.googleapis.com"),
    "secretmanager": ("Private Google Access / PSC", "secretmanager.googleapis.com"),
    "storage": ("Private Google Access / PSC", "storage.googleapis.com"),
    "pubsub": ("Private Google Access / PSC", "pubsub.googleapis.com"),
    "vertex": ("Private Service Connect", "aiplatform.googleapis.com"),
}


@dataclass
class SubnetSlice:
    name: str
    cidr: str
    usable_ips: int
    delegation_or_role: str


@dataclass
class EndpointSpec:
    service: str
    mechanism: str
    group_or_service_name: str
    private_dns_zone: str


@dataclass
class NetworkPlan:
    cloud: str
    base_cidr: str
    subnets: List[SubnetSlice] = field(default_factory=list)
    endpoints: List[EndpointSpec] = field(default_factory=list)


def build_network_plan(cloud: str, base_cidr: str, services: Sequence[str]) -> NetworkPlan:
    net = ipaddress.ip_network(base_cidr, strict=False)
    if net.prefixlen > 21:
        raise ValueError("Base VNet/VPC CIDR must be /21 or larger (e.g. 10.40.0.0/16) to allocate compute and endpoint subnets.")

    blocks23 = list(net.subnets(new_prefix=23))
    blocks24 = list(blocks23[2].subnets(new_prefix=24))
    plan = NetworkPlan(cloud=cloud, base_cidr=str(net))

    svc_set = {s.strip().lower() for s in services if s.strip()}
    if cloud == "azure":
        compute_delegation = (
            "Microsoft.App/environments (ACA Infrastructure)"
            if "aca" in svc_set
            else "Compute / AKS System & Workload Nodes"
        )
        plan.subnets = [
            SubnetSlice("snet-compute-primary", str(blocks23[0]), blocks23[0].num_addresses - 5, compute_delegation),
            SubnetSlice("snet-compute-workers", str(blocks23[1]), blocks23[1].num_addresses - 5, "Secondary Worker / AKS User Pool"),
            SubnetSlice("snet-private-endpoints", str(blocks24[0]), blocks24[0].num_addresses - 5, "Private Endpoints (privateEndpointNetworkPolicies: Disabled)"),
            SubnetSlice("snet-bastion-or-egress", str(blocks24[1]), blocks24[1].num_addresses - 5, "NAT Gateway / Bastion / Firewall"),
        ]
        for s in sorted(svc_set):
            if s in AZURE_PE_CATALOG:
                rtype, gid, zone = AZURE_PE_CATALOG[s]
                plan.endpoints.append(EndpointSpec(s, f"Private Endpoint ({rtype})", gid, zone))
    elif cloud == "aws":
        plan.subnets = [
            SubnetSlice("private-compute-az1", str(blocks23[0]), blocks23[0].num_addresses - 5, "EKS / ECS Fargate Private AZ-a"),
            SubnetSlice("private-compute-az2", str(blocks23[1]), blocks23[1].num_addresses - 5, "EKS / ECS Fargate Private AZ-b"),
            SubnetSlice("vpce-endpoints", str(blocks24[0]), blocks24[0].num_addresses - 5, "Interface VPC Endpoints (private_dns_enabled=true)"),
            SubnetSlice("public-ingress-nat", str(blocks24[1]), blocks24[1].num_addresses - 5, "ALB / NAT Gateway"),
        ]
        for s in sorted(svc_set | {"s3"}):
            if s in AWS_EP_CATALOG:
                kind, svc_name = AWS_EP_CATALOG[s]
                plan.endpoints.append(EndpointSpec(s, kind, svc_name, "Managed Private DNS"))
    else:
        plan.subnets = [
            SubnetSlice("gke-primary-nodes", str(blocks23[0]), blocks23[0].num_addresses - 4, "GKE Nodes / Cloud Run Direct VPC Egress (Private Google Access ON)"),
            SubnetSlice("gke-pods-secondary", str(blocks23[1]), blocks23[1].num_addresses - 4, "Secondary Alias IP Range for Pods"),
            SubnetSlice("psc-endpoints", str(blocks24[0]), blocks24[0].num_addresses - 4, "Private Service Connect Forwarding Rules"),
        ]
        for s in sorted(svc_set):
            if s in GCP_PSC_CATALOG:
                mech, api = GCP_PSC_CATALOG[s]
                plan.endpoints.append(EndpointSpec(s, mech, api, "p.googleapis.com / Cloud DNS Private Zone"))

    # Verify zero subnet overlap mathematically
    allocated = [ipaddress.ip_network(s.cidr) for s in plan.subnets]
    for i, a in enumerate(allocated):
        for b in allocated[i + 1 :]:
            assert not a.overlaps(b), f"Overlapping subnets {a} and {b}"
    return plan


def run_self_test() -> int:
    az = build_network_plan("azure", "10.40.0.0/16", ["aca", "keyvault", "postgres", "blob"])
    assert any(e.private_dns_zone == "privatelink.vaultcore.azure.net" for e in az.endpoints)
    assert any(e.private_dns_zone == "privatelink.postgres.database.azure.com" for e in az.endpoints)

    aws = build_network_plan("aws", "10.50.0.0/16", ["secretsmanager", "dynamodb"])
    assert any("Gateway (Free)" in e.mechanism for e in aws.endpoints)

    gcp = build_network_plan("gcp", "10.60.0.0/16", ["cloudsql", "vertex"])
    assert len(gcp.subnets) == 3 and len(gcp.endpoints) == 2

    print("PASS  plan_private_network.py self-test (Azure, AWS & GCP collision-free CIDRs and Private DNS verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan VNet/VPC CIDRs, Private Endpoints & Private DNS Zones.")
    parser.add_argument("--cloud", choices=["azure", "aws", "gcp"], default="azure")
    parser.add_argument("--cidr", default="10.40.0.0/16", help="Base VNet/VPC CIDR (/16-/21)")
    parser.add_argument("--services", default="keyvault,postgres,blob", help="Comma-separated backing services")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    plan = build_network_plan(args.cloud, args.cidr, args.services.split(","))
    if args.json:
        print(json.dumps(asdict(plan), indent=2))
    else:
        print(f"# Private Network & DNS Topology Plan (`{plan.cloud}` - `{plan.base_cidr}`)\n")
        print("## Subnets")
        for s in plan.subnets:
            print(f"- `{s.name}`: `{s.cidr}` ({s.usable_ips} usable IPs) - {s.delegation_or_role}")
        print("\n## Private Endpoints & DNS Zones")
        for e in plan.endpoints:
            print(f"- `{e.service}`: {e.mechanism} (`{e.group_or_service_name}`) -> `{e.private_dns_zone}`")
    return 0


if __name__ == "__main__":
    sys.exit(main())
