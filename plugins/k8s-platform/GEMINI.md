# GEMINI.md - K8s Platform Extension

You have access to **K8s Platform** (`k8s-platform` `v1.1.0`) for **Gateway API (`v1.5` & GAMMA Service Mesh)**, **Argo CD**, **KEDA**, **Karpenter (`v1`)**, **External Secrets Operator (`v1`)**, **Cert-Manager (`v1`)**, **Restricted Pod Security**, and **Native CEL `ValidatingAdmissionPolicy` / Kyverno `policies.kyverno.io/v1`**.

## Core Guardrails
1. **Modern CRDs (`KPLAT-API-001`, `K8S-POL-001`)**: Use `gateway.networking.k8s.io/v1` (`Gateway`, `HTTPRoute`, `GRPCRoute`, `ReferenceGrant`; `v1beta1` `ReferenceGrant` also accepted on pre-`v1.5` clusters), `karpenter.sh/v1` (`NodePool`), `external-secrets.io/v1`, and CEL `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`) or `admissionregistration.k8s.io/v1` (`ValidatingAdmissionPolicy`) instead of deprecated `kyverno.io/v1` `ClusterPolicy`.
2. **Drain & Autoscaler Safety (`KPLAT-PDB-001`, `KPLAT-KEDA-001`)**: Never set `maxUnavailable: 0` / `minAvailable: 100%` on a `PodDisruptionBudget`, and never target the same Deployment with both an `HPA` and a KEDA `ScaledObject`.
3. **Cross-Namespace, Ingress Migration & Pod Security (`KPLAT-GW-001`, `KPLAT-SEC-001`, `KPLAT-ADM-001`)**: Require `ReferenceGrant` on cross-namespace Gateway API links, never drop `auth-url`/mTLS/IP-allowlist annotations during Ingress migration, enforce Restricted Pod Security (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, no `:latest`), and exclude `kube-system` from `failurePolicy: Fail` webhooks/policies.
