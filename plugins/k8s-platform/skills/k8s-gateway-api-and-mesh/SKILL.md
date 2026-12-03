---
name: k8s-gateway-api-and-mesh
description: "Author Kubernetes Gateway API v1 (Gateway, HTTPRoute, GRPCRoute, ReferenceGrant) manifests, canary traffic splits, and migrate legacy Ingress YAML via migrate_ingress_to_gateway.py."
---

# Kubernetes Gateway API (`v1`) & Ingress Migration

Migrate away from retiring `ingress-nginx` annotations to portable, role-oriented `gateway.networking.k8s.io/v1` `Gateway`, `HTTPRoute`, `GRPCRoute`, and `ReferenceGrant` resources.

## Reference
- **CRD matrix & `KPLAT-GW-001`**: [crd-matrix-and-rule-catalog.md](../k8s-platform-shared/references/crd-matrix-and-rule-catalog.md)

## Automated `Ingress` -> `Gateway` + `HTTPRoute` Converter CLI

```bash
python skills/k8s-gateway-api-and-mesh/scripts/migrate_ingress_to_gateway.py legacy-ingress.yaml --gateway-namespace infra-gateway
```

## Cross-Namespace `ReferenceGrant` Pattern (`KPLAT-GW-001`)

When a shared `Gateway` lives in `infra-gateway` (with `allowedRoutes.namespaces.from: All` or `Selector`) and an app `HTTPRoute` in `orders` routes to a backend or attaches across namespaces, ensure cross-namespace `backendRefs` are explicitly permitted via `ReferenceGrant` in the target namespace:

```yaml
apiVersion: gateway.networking.k8s.io/v1beta1
kind: ReferenceGrant
metadata:
  name: allow-orders-routes
  namespace: shared-services
spec:
  from:
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      namespace: orders
  to:
    - group: ""
      kind: Service
```
