---
name: k8s-gateway-api-and-mesh
description: "Author Gateway API v1.5 (Gateway, HTTPRoute, GRPCRoute, ReferenceGrant) manifests, GAMMA service mesh routes, and migrate Ingress YAML via migrate_ingress_to_gateway.py."
---

# Kubernetes Gateway API (`v1.5`), GAMMA Service Mesh & Ingress Migration

Migrate away from retiring `ingress-nginx` annotations to portable, role-oriented `gateway.networking.k8s.io/v1` `Gateway`, `HTTPRoute`, `GRPCRoute`, and `ReferenceGrant` resources - for both North-South ingress and GAMMA East-West service mesh traffic.

## References
- **CRD matrix & `KPLAT-GW-001`**: [crd-matrix-and-rule-catalog.md](../k8s-platform-shared/references/crd-matrix-and-rule-catalog.md)
- **Version floors & retired APIs**: [version-matrix-and-forbidden-apis.md](../k8s-platform-shared/references/version-matrix-and-forbidden-apis.md)
- **GAMMA Mesh, Probes/Quotas, RBAC, Cosign & Testing**: [mesh-probes-quotas-signing-and-testing.md](./references/mesh-probes-quotas-signing-and-testing.md)

---

## 1. Safe `Ingress` -> `Gateway` + `HTTPRoute` Converter CLI

```bash
python "${CLAUDE_SKILL_DIR}/scripts/migrate_ingress_to_gateway.py" legacy-ingress.yaml --gateway-namespace infra-gateway
# Structured JSON output (rendered YAML + warnings list):
python "${CLAUDE_SKILL_DIR}/scripts/migrate_ingress_to_gateway.py" legacy-ingress.yaml --json
```

### Converter Safety Guarantees
- **Portable Translations**: Automatically maps static `rewrite-target` -> `URLRewrite` (`ReplacePrefixMatch` / `ReplaceFullPath`), `ssl-redirect: "true"` -> HTTP listener + `301` HTTPS `RequestRedirect` `HTTPRoute`, and `proxy-read-timeout` -> `timeouts.request`.
- **Zero Silent Security Drops**: Emits `# MIGRATION-WARNING:` comments, stderr diagnostics, and JSON `warnings` entries for `auth-url`, `auth-signin`, `auth-tls-*`, `whitelist-source-range`, `limit-rps`, `configuration-snippet`, `server-snippet`, and ALB/GKE/Traefik controller annotations.
- **Regex & Named Ports**: Emits `path.type: RegularExpression` (with Extended-conformance warning) on `use-regex: "true"` / regex paths instead of broken `PathPrefix`, and emits `port: null` with a `Service` lookup placeholder instead of guessing port `80` on named Service ports.

---

## 2. Cross-Namespace `ReferenceGrant` (`gateway.networking.k8s.io/v1`) (`KPLAT-GW-001`)

Gateway API `v1.5` promoted `ReferenceGrant` to `gateway.networking.k8s.io/v1` (while `validate_k8s_platform.py` accepts both `v1` and `v1beta1` for pre-`v1.5` clusters). Place the `ReferenceGrant` in the **target** `Service` or `Secret` namespace:

```yaml
apiVersion: gateway.networking.k8s.io/v1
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

---

## 3. GAMMA East-West Service Mesh (`Istio Ambient` / `Linkerd`)

For east-west traffic splitting, retries, and timeouts, point `HTTPRoute.spec.parentRefs` directly at `group: ""`, `kind: Service`, `name: <target-svc>`, `port: <port>` instead of a `Gateway`. See [mesh-probes-quotas-signing-and-testing.md](./references/mesh-probes-quotas-signing-and-testing.md) for full blueprints.
