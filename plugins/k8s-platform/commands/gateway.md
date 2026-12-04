---
description: "Scaffold Gateway API v1.5 (Gateway, HTTPRoute, GRPCRoute, ReferenceGrant) manifests, GAMMA mesh routes, or migrate Ingress YAML via migrate_ingress_to_gateway.py"
---

# `/k8s-platform:gateway` - Gateway API `v1` & Ingress Migration Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-gateway-api-and-mesh/SKILL.md`:

- [ ] **1. Discover Routing Targets**: Locate legacy `networking.k8s.io/v1` `Ingress`, `Service`, and existing Gateway API manifests in `$ARGUMENTS` (or current workspace).
- [ ] **2. Run Safe Converter CLI (For Ingress Migration)**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-gateway-api-and-mesh/scripts/migrate_ingress_to_gateway.py" <ingress.yaml> --json
  ```
- [ ] **3. Remediate Every `MIGRATION-WARNING`**:
  - Map `auth-url`, `auth-signin`, `auth-tls-*`, `whitelist-source-range`, `limit-rps`, and retired `*-snippet` annotations to `SecurityPolicy` / `BackendTrafficPolicy` / `AuthorizationPolicy` CRDs.
  - Replace `port: null` placeholders by looking up numeric `spec.ports[].port` on the target `Service`.
  - Confirm `GatewayClass` Extended conformance whenever `path.type: RegularExpression` is emitted.
- [ ] **4. Author `Gateway`, Routes & Cross-Namespace `ReferenceGrant` (`KPLAT-GW-001`)**:
  - Use `gateway.networking.k8s.io/v1` for `Gateway`, `HTTPRoute`, `GRPCRoute`, and `ReferenceGrant` (or `v1beta1` `ReferenceGrant` on pre-v1.5 clusters).
  - For GAMMA east-west mesh routing (Istio Ambient / Linkerd), set `parentRefs` to `group: ""`, `kind: Service`, `name: <svc>`, `port: <port>`.
- [ ] **5. Validate Output**: Run `python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" <output-path>` and resolve all findings.
