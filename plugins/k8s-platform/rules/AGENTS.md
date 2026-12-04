# Cloud-Native Kubernetes Platform Engineering Rules

Follow these invariants whenever authoring or reviewing Kubernetes workloads, Gateway API routes, Argo CD GitOps apps, KEDA/Karpenter autoscalers, External Secrets, or admission policies.

## 1. Stable CNCF CRDs & Cross-Namespace Links (`KPLAT-API-001`, `KPLAT-GW-001`, `K8S-POL-001`)
- **Gateway API (`gateway.networking.k8s.io/v1`, v1.5+)**: Prefer `Gateway` + `HTTPRoute` / `GRPCRoute` over retiring `ingress-nginx` snippet annotations (and never drop `auth-url`, mTLS, or IP allowlists silently during migration). Configure `Gateway.spec.listeners[].allowedRoutes.namespaces` for cross-namespace `parentRefs`, create a `ReferenceGrant` (`gateway.networking.k8s.io/v1`, or `v1beta1` on pre-`v1.5` clusters) in the target namespace for cross-namespace `backendRefs`/`certificateRefs`, and attach GAMMA east-west mesh routes directly to `parentRefs` `kind: Service`.
- **Karpenter `v1`**: Use `karpenter.sh/v1` `NodePool` paired with provider-grouped NodeClasses (`karpenter.k8s.aws/v1` `EC2NodeClass` or `karpenter.azure.com/v1beta1` `AKSNodeClass`; never removed `karpenter.sh/v1alpha5` `Provisioner`).
- **External Secrets & Cert-Manager**: Use `external-secrets.io/v1` (`ExternalSecret`, `ClusterSecretStore`; `v1beta1` was removed in ESO `v0.17+`) with Workload Identity and `cert-manager.io/v1` (`Certificate`, `ClusterIssuer`).
- **Kyverno `1.17`-`1.20` & Native CEL**: Prefer `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy` (K8s `1.30+` GA) or Kyverno CEL `policies.kyverno.io/v1` (`ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy`) over legacy JMESPath `kyverno.io/v1` `ClusterPolicy` (deprecated in `1.17`, removed in `1.20`).

## 2. Autoscaling, Drain & GitOps Safety (`KPLAT-PDB-001`, `KPLAT-KEDA-001`, `KPLAT-ARGO-001`)
- **PDB Drain Safety**: Never set `maxUnavailable: 0` (`"0%"`) or `minAvailable: "100%"` (or `minAvailable >= replicas` on single-replica Deployments), which permanently blocks node upgrades and Karpenter consolidation.
- **KEDA + HPA Exclusivity**: Never attach both a `HorizontalPodAutoscaler` and a KEDA `ScaledObject` to the same workload; use `TriggerAuthentication` (`podIdentity`) instead of plaintext secrets, and configure Argo CD `ignoreDifferences` on `/spec/replicas` when autoscaling is active.
- **Argo CD Large CRDs**: Enable `ServerSideApply=true` in `syncOptions` when syncing large CRDs (kube-prometheus-stack, Gateway API, Istio, Kyverno) to avoid the 262 KB `last-applied-configuration` annotation limit.

## 3. Restricted Pod Security, Probes/Quotas & Admission Webhooks (`KPLAT-SEC-001`, `KPLAT-ADM-001`)
- **Pod Security & Resource Hygiene**: Set `runAsNonRoot: true`, `seccompProfile.type: RuntimeDefault`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, `automountServiceAccountToken: false`, separate `startupProbe`/`readinessProbe`/`livenessProbe`, CPU/memory requests & memory limits, and pinned immutable image tags/digests (never `:latest`, `privileged: true`, or `hostNetwork: true`).
- **Control-Plane Safe Admission**: Always exclude `kube-system` (and `kyverno` / `gatekeeper-system`) via `namespaceSelector` whenever `failurePolicy: Fail` is set on admission webhooks or CEL policies.
