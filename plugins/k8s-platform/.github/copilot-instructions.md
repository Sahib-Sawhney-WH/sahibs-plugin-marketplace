# GitHub Copilot Instructions - K8s Platform

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md) when authoring Kubernetes, Gateway API, Argo CD, KEDA, Karpenter, External Secrets, or CEL/Kyverno YAML:
- Use `gateway.networking.k8s.io/v1` (`Gateway`, `HTTPRoute`, `GRPCRoute`, `ReferenceGrant`), `karpenter.sh/v1` `NodePool`, `external-secrets.io/v1`, CEL `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`) or `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy` (never deprecated `kyverno.io/v1` `ClusterPolicy`), drain-safe `PodDisruptionBudget`s, single-autoscaler ownership, Restricted Pod Security (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, no `:latest`), and `kube-system` admission exclusions.
