# GitHub Copilot Instructions - K8s Platform

Follow [`AGENTS.md`](../AGENTS.md) and [`rules/AGENTS.md`](../rules/AGENTS.md) when authoring Kubernetes, Gateway API, Argo CD, KEDA, Karpenter, External Secrets, or Kyverno YAML:
- Use `gateway.networking.k8s.io/v1` + `ReferenceGrant`, `karpenter.sh/v1` `NodePool`, drain-safe `PodDisruptionBudget`s, single-autoscaler ownership (never `HPA` + `ScaledObject` together), Restricted Pod Security (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, no `:latest`), and `kube-system` admission exclusions.
