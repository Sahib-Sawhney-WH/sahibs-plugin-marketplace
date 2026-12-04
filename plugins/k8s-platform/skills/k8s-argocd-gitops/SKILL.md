---
name: k8s-argocd-gitops
description: "Design Argo CD Application and ApplicationSet manifests with deterministic sync waves, ServerSideApply=true for large CRDs, and HPA/KEDA ignoreDifferences."
---

# Argo CD GitOps & `ApplicationSet` Engineering

Eliminate out-of-Sync loops, 262 KB annotation overflows, and CRD ordering race conditions in Argo CD.

## References
- **CRD versions & `KPLAT-ARGO-001`**: [crd-matrix-and-rule-catalog.md](../k8s-platform-shared/references/crd-matrix-and-rule-catalog.md)
- **Argo CD version floors & Kustomize/Helm validation**: [version-matrix-and-forbidden-apis.md](../k8s-platform-shared/references/version-matrix-and-forbidden-apis.md)

---

## Core GitOps Patterns

1. **Deterministic Sync Waves**:
   - `-5`: CRDs, `ClusterIssuer`, & `ClusterSecretStore`
   - `-2`: Namespaces, `ResourceQuota`, `LimitRange`, `ExternalSecret`, RBAC
   - `0`: StatefulSets / Deployments / Services
   - `2`: `HTTPRoute`, `GRPCRoute`, `PodDisruptionBudget`, `ScaledObject`
2. **`ServerSideApply=true` (`KPLAT-ARGO-001`)**:
   - Always include `ServerSideApply=true` in `syncPolicy.syncOptions` when syncing CRDs (Prometheus Operator, Gateway API, Istio, Karpenter, Kyverno) so `kubectl.kubernetes.io/last-applied-configuration` never overflows 262,144 bytes.
3. **Prevent Autoscaler Drift Wars**:
   - Omit `spec.replicas` on autoscaled `Deployment` manifests or add `ignoreDifferences` for `group: apps`, `kind: Deployment`, `jsonPointers: [/spec/replicas]` paired with `RespectIgnoreDifferences=true`.
