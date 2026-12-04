# GEMINI.md - K8s Platform Extension

You have access to **K8s Platform** (`k8s-platform` `v1.0.1`) for **Gateway API (`v1`)**, **Argo CD**, **KEDA**, **Karpenter (`v1`)**, **External Secrets Operator**, **Cert-Manager**, **Restricted Pod Security**, and **Kyverno / CEL**.

## Core Guardrails
1. **Modern CRDs (`KPLAT-API-001`)**: Use `gateway.networking.k8s.io/v1` (`Gateway`/`HTTPRoute`) and `karpenter.sh/v1` (`NodePool`) - never retired `v1alpha2` or `karpenter.sh/v1alpha5` `Provisioner`.
2. **Drain & Autoscaler Safety (`KPLAT-PDB-001`, `KPLAT-KEDA-001`)**: Never set `maxUnavailable: 0` / `minAvailable: 100%` on a `PodDisruptionBudget`, and never target the same Deployment with both an `HPA` and a KEDA `ScaledObject`.
3. **Cross-Namespace & Pod Security (`KPLAT-GW-001`, `KPLAT-SEC-001`, `KPLAT-ADM-001`)**: Require `ReferenceGrant` on cross-namespace Gateway API links, enforce Restricted Pod Security (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, no `:latest`), and exclude `kube-system` from `failurePolicy: Fail` webhooks.
