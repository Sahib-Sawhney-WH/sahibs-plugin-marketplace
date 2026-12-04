# AGENTS.md - K8s Platform (Gateway API v1.5, Argo CD, KEDA, External Secrets & CEL/Kyverno)

This plugin equips AI coding agents with current GA/stable CNCF schemas, cross-CRD validation, and live guardrails for **Kubernetes Gateway API (`gateway.networking.k8s.io/v1` & GAMMA Service Mesh)**, **Argo CD**, **KEDA**, **Karpenter `v1`**, **External Secrets Operator `v1`**, **Cert-Manager `v1`**, **Restricted Pod Security Standards**, and **Native CEL `ValidatingAdmissionPolicy` / Kyverno `policies.kyverno.io/v1`**.

## Skill Routing Table

| Skill | When to Activate |
| :--- | :--- |
| [`skills/k8s-gateway-api-and-mesh`](./skills/k8s-gateway-api-and-mesh/SKILL.md) | Authoring `Gateway`, `HTTPRoute`, `GRPCRoute`, GAMMA east-west mesh routes (`parentRefs` `kind: Service`), and cross-namespace `ReferenceGrant` (`gateway.networking.k8s.io/v1`), or migrating `Ingress` YAML via `${CLAUDE_PLUGIN_ROOT}/skills/k8s-gateway-api-and-mesh/scripts/migrate_ingress_to_gateway.py`. |
| [`skills/k8s-argocd-gitops`](./skills/k8s-argocd-gitops/SKILL.md) | Building Argo CD `Application` and `ApplicationSet` manifests, sync waves, `ServerSideApply=true`, and HPA/KEDA `ignoreDifferences` rules. |
| [`skills/k8s-keda-and-karpenter`](./skills/k8s-keda-and-karpenter/SKILL.md) | Configuring KEDA `ScaledObject` / `ScaledJob` + keyless `TriggerAuthentication` (`podIdentity`), avoiding HPA+KEDA conflicts, and authoring Karpenter `karpenter.sh/v1` `NodePool` + provider `*NodeClass` manifests. |
| [`skills/k8s-external-secrets-and-certs`](./skills/k8s-external-secrets-and-certs/SKILL.md) | Wiring External Secrets Operator (`external-secrets.io/v1` `ExternalSecret` + `ClusterSecretStore`) and Cert-Manager (`cert-manager.io/v1` `Certificate` + `ClusterIssuer`). |
| [`skills/k8s-pod-security-and-pdb`](./skills/k8s-pod-security-and-pdb/SKILL.md) | Hardening Pod `securityContext` (Restricted PSS), probes, `ResourceQuota`/`LimitRange`, least-privilege RBAC, `TopologySpreadConstraints`, default-deny `NetworkPolicy`, and drain-safe `PodDisruptionBudget` manifests. |
| [`skills/k8s-kyverno-and-admission`](./skills/k8s-kyverno-and-admission/SKILL.md) | Authoring native CEL `ValidatingAdmissionPolicy` (`admissionregistration.k8s.io/v1`) and Kyverno CEL `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`) with safe `kube-system` exclusions. |
| [`skills/k8s-platform-review-and-validate`](./skills/k8s-platform-review-and-validate/SKILL.md) | Auditing Kubernetes & CNCF platform YAML via `${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py` and offline `kubeconform`/`kyverno test`/`kind` pipelines. |
| [`skills/k8s-platform-shared`](./skills/k8s-platform-shared/SKILL.md) | Stable CNCF CRD `apiVersion` matrix, K8s `1.30`-`1.34+` version floors, and `KPLAT-*`/`K8S-POL-001` rule catalog (`../k8s-platform-shared/...`). Not directly user-invocable. |

## Non-Negotiable Kubernetes Platform Invariants

1. **Current GA `apiVersion`s Only (`KPLAT-API-001`, `K8S-POL-001`)**: Use `gateway.networking.k8s.io/v1` (`Gateway`, `HTTPRoute`, `GRPCRoute`, `ReferenceGrant`; `v1beta1` `ReferenceGrant` also accepted on pre-`v1.5` clusters), `karpenter.sh/v1` (`NodePool`) + `karpenter.k8s.aws/v1` (`EC2NodeClass`), `external-secrets.io/v1`, and CEL `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`) or `admissionregistration.k8s.io/v1` (`ValidatingAdmissionPolicy`) instead of deprecated `kyverno.io/v1` `ClusterPolicy`.
2. **Cross-Namespace Attachment vs `ReferenceGrant` (`KPLAT-GW-001`)**: Cross-namespace `Route` -> `Gateway` (`parentRefs`) is controlled by `Gateway.spec.listeners[].allowedRoutes.namespaces`; cross-namespace `backendRefs` (`Service`) and `certificateRefs` (`Secret`) require a `ReferenceGrant` in the target namespace.
3. **Never Deadlock Node Drains (`KPLAT-PDB-001`)**: Never set `PodDisruptionBudget` `maxUnavailable: 0` / `"0%"` or `minAvailable: "100%"` (or `minAvailable >= replicas`), which blocks `kubectl drain` and Karpenter consolidation indefinitely.
4. **Never Combine `HorizontalPodAutoscaler` and KEDA `ScaledObject` on One Workload (`KPLAT-KEDA-001`)**: KEDA manages its own underlying HPA; declaring both causes replica thrashing.
5. **Restricted Pod Security & Safe Admission Policies (`KPLAT-SEC-001`, `KPLAT-ADM-001`)**: Enforce `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, pinned image tags/digests (never `:latest`), and always exclude `kube-system` on `failurePolicy: Fail` admission policies.
