---
description: "Harden Kubernetes workloads to Restricted Pod Security Standards, probes, quotas, least-privilege RBAC, NetworkPolicies, and drain-safe PDBs"
---

# `/k8s-platform:harden` - Restricted Pod Security, Probes & PDB Checklist

Follow this procedural checklist using `${CLAUDE_PLUGIN_ROOT}/skills/k8s-pod-security-and-pdb/SKILL.md`:

- [ ] **1. Harden Pod & Container `securityContext` (`KPLAT-SEC-001`)**:
  - Pod level: `runAsNonRoot: true`, `runAsUser: 65532`, `seccompProfile.type: RuntimeDefault`, `automountServiceAccountToken: false` (unless calling `kube-apiserver`), and zero `hostNetwork`/`hostPID`/`hostIPC`.
  - Container level (including `initContainers` and `ephemeralContainers`): `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, and immutable version or `@sha256:` image digests.
- [ ] **2. Configure Probes & Resource Requests/Limits**:
  - Add `startupProbe` for initialization, lightweight `livenessProbe`, and dependency-safe `readinessProbe`.
  - Set explicit CPU/memory `requests` and memory `limits` (`memory request == limit`), backed by namespace `ResourceQuota` and `LimitRange`.
- [ ] **3. Enforce Zone Spread & Drain-Safe `PodDisruptionBudget` (`KPLAT-PDB-001`)**:
  - Add `topologySpreadConstraints` across `topology.kubernetes.io/zone` and `policy/v1` `PodDisruptionBudget` with `maxUnavailable: 1` (`replicas >= 2`) and `unhealthyPodEvictionPolicy: AlwaysAllow`.
- [ ] **4. Apply Least-Privilege RBAC & Default-Deny `NetworkPolicy`**:
  - Scope `Role` + `RoleBinding` without `*` wildcards and pair namespace default-deny ingress/egress with `kube-system` UDP/TCP `53` DNS egress.
- [ ] **5. Verify Compliance**:
  ```bash
  python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" ${ARGUMENTS:-.}
  ```
