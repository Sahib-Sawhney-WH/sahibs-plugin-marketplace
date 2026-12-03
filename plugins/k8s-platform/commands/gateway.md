---
description: "Scaffold Gateway API v1 (Gateway, HTTPRoute, GRPCRoute, ReferenceGrant) manifests or migrate retiring ingress-nginx YAML via migrate_ingress_to_gateway.py"
---

# `/k8s-platform:gateway` - Gateway API `v1` & Ingress Migration

Convert legacy `Ingress` manifests or scaffold `gateway.networking.k8s.io/v1` `Gateway`, `HTTPRoute`, `GRPCRoute`, and cross-namespace `ReferenceGrant` resources using `skills/k8s-gateway-api-and-mesh/SKILL.md`, then verify with `validate_k8s_platform.py`.
