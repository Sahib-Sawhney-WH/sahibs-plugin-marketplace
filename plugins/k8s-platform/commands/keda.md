---
description: "Configure KEDA ScaledObject/ScaledJob with keyless podIdentity TriggerAuthentication without HPA conflicts"
---

# `/k8s-platform:keda` - Event-Driven KEDA Autoscaling

Scaffold `keda.sh/v1alpha1` `ScaledObject` / `ScaledJob` and Workload Identity `TriggerAuthentication` using `skills/k8s-keda-and-karpenter/SKILL.md`, ensuring zero conflicting manual `HorizontalPodAutoscaler` manifests (`KPLAT-KEDA-001`).
