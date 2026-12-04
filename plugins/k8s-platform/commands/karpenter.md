---
description: "Scaffold Karpenter karpenter.sh/v1 NodePool and provider NodeClass manifests with safe consolidation budgets"
---

# `/k8s-platform:karpenter` - Karpenter `v1` Node Provisioning

Author `karpenter.sh/v1` `NodePool` and provider NodeClass (`karpenter.k8s.aws/v1` `EC2NodeClass` or `karpenter.azure.com/v1beta1` `AKSNodeClass`) manifests using `skills/k8s-keda-and-karpenter/SKILL.md` with `WhenEmptyOrUnderutilized` consolidation and disruption budgets.
