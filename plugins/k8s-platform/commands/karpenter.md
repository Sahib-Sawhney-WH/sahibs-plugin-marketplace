---
description: "Scaffold Karpenter karpenter.sh/v1 NodePool and provider NodeClass manifests with safe consolidation and disruption budgets"
---

# `/k8s-platform:karpenter` - Karpenter `v1` Node Provisioning Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-keda-and-karpenter/SKILL.md`:

- [ ] **1. Audit Legacy Provisioners (`KPLAT-API-001`)**:
  - Detect any retired `karpenter.sh/v1alpha5` `Provisioner`, `AWSNodeTemplate`, or `v1beta1` CRDs in `$ARGUMENTS` and plan direct replacement.
- [ ] **2. Author `karpenter.sh/v1` `NodePool`**:
  - Constrain `kubernetes.io/arch` (`amd64`/`arm64`), `karpenter.sh/capacity-type` (`spot`/`on-demand`), and instance families/generations via `spec.template.spec.requirements`.
  - Set `spec.template.spec.expireAfter: 720h` (mandatory node image hygiene) and upper CPU/memory `spec.limits`.
- [ ] **3. Configure Provider-Grouped `*NodeClass`**:
  - AWS: `apiVersion: karpenter.k8s.aws/v1`, `kind: EC2NodeClass` with explicit `amiSelectorTerms`, `subnetSelectorTerms`, `securityGroupSelectorTerms`, and `role` (never `karpenter.sh/v1`).
  - Azure: `apiVersion: karpenter.azure.com/v1beta1`, `kind: AKSNodeClass`.
- [ ] **4. Tune Consolidation & Disruption Budgets**:
  - Set `disruption.consolidationPolicy: WhenEmptyOrUnderutilized`, `consolidateAfter: 1m`, and `disruption.budgets` (`nodes: "10%"`, plus optional business-hours maintenance windows).
- [ ] **5. Verify Drain Compatibility & Schema**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
