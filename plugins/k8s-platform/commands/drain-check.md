---
description: "Diagnose stuck kubectl drain, Karpenter node consolidation, or rolling upgrade stalls caused by PodDisruptionBudgets, probes, or webhooks"
---

# `/k8s-platform:drain-check` - Node Drain & Eviction Deadlock Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-pod-security-and-pdb/SKILL.md`:

- [ ] **1. Run Automated PDB & Admission Scan**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.} --json
  ```
- [ ] **2. Eliminate Zero-Disruption PDBs (`KPLAT-PDB-001`)**:
  - Replace `maxUnavailable: 0` / `"0%"` and `minAvailable: "100%"` with `maxUnavailable: 1` (or `"25%"`).
  - Cross-check `minAvailable` against `Deployment` / `StatefulSet` `replicas`: if `minAvailable >= replicas` (for example `minAvailable: 1` on `replicas: 1`), `disruptionsAllowed` stays `0` forever.
  - Set `unhealthyPodEvictionPolicy: AlwaysAllow` (Kubernetes `1.27+` GA) so crash-looping pods never block node drains.
- [ ] **3. Audit Karpenter Consolidation Blockers**:
  - Check pod templates for `karpenter.sh/do-not-disrupt: "true"` annotations or host-local `hostPath` volumes blocking `WhenEmptyOrUnderutilized` consolidation.
- [ ] **4. Audit Control-Plane Deadlock Webhooks (`KPLAT-ADM-001`)**:
  - Confirm all `ValidatingWebhookConfiguration`, `MutatingWebhookConfiguration`, and Kyverno policies with `failurePolicy: Fail` exclude `kube-system`.
- [ ] **5. Verify Graceful Termination & Re-Validate**: Confirm `terminationGracePeriodSeconds` covers `preStop` drain hooks, then re-run `validate_k8s_platform.py`.
