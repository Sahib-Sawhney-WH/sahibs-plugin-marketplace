---
description: "Configure KEDA ScaledObject/ScaledJob with keyless podIdentity TriggerAuthentication without HorizontalPodAutoscaler conflicts"
---

# `/k8s-platform:keda` - Event-Driven KEDA Autoscaling Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-keda-and-karpenter/SKILL.md`:

- [ ] **1. Check for Conflicting HPAs (`KPLAT-KEDA-001`)**:
  - Search the target namespace/directory for standalone `autoscaling/v2` `HorizontalPodAutoscaler` manifests targeting the same `Deployment`/`StatefulSet` and remove or merge them into KEDA.
- [ ] **2. Choose `ScaledObject` vs `ScaledJob`**:
  - Use `keda.sh/v1alpha1` `ScaledObject` for long-lived HTTP/gRPC/consumer Deployments and StatefulSets.
  - Use `keda.sh/v1alpha1` `ScaledJob` for batch/long-running queue items where evicting mid-flight pods loses progress.
- [ ] **3. Configure Keyless `TriggerAuthentication`**:
  - Bind cloud identity (`podIdentity.provider: aws | azure-workload | gcp`) on `TriggerAuthentication` or `ClusterTriggerAuthentication` instead of hardcoded secrets.
- [ ] **4. Add Production Resilience Controls**:
  - Set `minReplicaCount` (`>= 2` for zero-downtime HA services; `0` only for async queue workers), `maxReplicaCount`, `cooldownPeriod`, `fallback`, and `advanced.horizontalPodAutoscalerConfig.behavior`.
- [ ] **5. Align GitOps & Validate**:
  - Omit static `spec.replicas` (or add Argo CD `/spec/replicas` `ignoreDifferences`), then run:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
