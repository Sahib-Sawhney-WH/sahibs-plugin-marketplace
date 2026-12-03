---
name: k8s-keda-and-karpenter
description: "Configure KEDA ScaledObject/ScaledJob with keyless TriggerAuthentication (podIdentity) and Karpenter karpenter.sh/v1 NodePool consolidation without HPA conflicts."
---

# Event-Driven Autoscaling (KEDA) & Node Provisioning (Karpenter `v1`)

Scale pods on queue/stream lag with KEDA and right-size cluster compute nodes with Karpenter `v1`.

## Reference
- **CRD versions & `KPLAT-KEDA-001` / `KPLAT-API-001`**: [crd-matrix-and-rule-catalog.md](../k8s-platform-shared/references/crd-matrix-and-rule-catalog.md)

---

## Key Rules

1. **Never Pair Manual `HPA` With KEDA `ScaledObject` (`KPLAT-KEDA-001`)**:
   - KEDA automatically creates and owns an underlying `HorizontalPodAutoscaler`. Deploying a second `HPA` targeting the same `Deployment` causes continuous replica oscillation.
2. **Keyless `TriggerAuthentication`**:
   - Authenticate KEDA scalers (SQS, Service Bus, Kafka, Pub/Sub, Prometheus) via `podIdentity.provider` (`azure-workload` / `aws` / `gcp`) instead of plaintext connection strings.
3. **Karpenter `karpenter.sh/v1` `NodePool`**:
   - Use `apiVersion: karpenter.sh/v1` `kind: NodePool` with `disruption.consolidationPolicy: WhenEmptyOrUnderutilized` and `disruption.budgets` (`nodes: "10%"`), never removed `v1alpha5` `Provisioner`.
