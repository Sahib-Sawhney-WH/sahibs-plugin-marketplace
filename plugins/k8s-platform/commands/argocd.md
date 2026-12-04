---
description: "Scaffold Argo CD Application and ApplicationSet manifests with deterministic sync waves, ServerSideApply=true, and HPA/KEDA ignoreDifferences"
---

# `/k8s-platform:argocd` - Argo CD GitOps & `ApplicationSet` Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-argocd-gitops/SKILL.md`:

- [ ] **1. Inspect GitOps Topology**: Identify Kustomize overlays, Helm charts, CRD bundles, and target namespaces/clusters in `$ARGUMENTS`.
- [ ] **2. Assign Deterministic Sync Waves**:
  - Wave `-5`: CRDs, `ClusterIssuer`, and `ClusterSecretStore`.
  - Wave `-2`: Namespaces, `ResourceQuota`, `LimitRange`, RBAC, and `ExternalSecret`.
  - Wave `0`: `StatefulSet`, `Deployment`, and `Service` resources.
  - Wave `2`: `HTTPRoute`, `GRPCRoute`, `PodDisruptionBudget`, and KEDA `ScaledObject`.
- [ ] **3. Enable `ServerSideApply=true` for Large CRDs (`KPLAT-ARGO-001`)**:
  - Add `ServerSideApply=true` and `CreateNamespace=true` under `spec.syncPolicy.syncOptions` so >262 KB CRD schemas never fail client-side apply.
- [ ] **4. Prevent Autoscaler Drift Loops**:
  - Omit `spec.replicas` on autoscaled Deployments or configure `ignoreDifferences` (`jsonPointers: ["/spec/replicas"]`) paired with `RespectIgnoreDifferences=true`.
- [ ] **5. Scope `AppProject` Boundaries**: Restrict `sourceRepos`, `destinations`, and `clusterResourceWhitelist` to least privilege.
- [ ] **6. Validate Manifests**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
