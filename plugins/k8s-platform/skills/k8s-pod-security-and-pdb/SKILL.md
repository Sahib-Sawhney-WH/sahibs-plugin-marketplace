---
name: k8s-pod-security-and-pdb
description: "Harden Kubernetes workloads to Restricted Pod Security Standards, configure zone TopologySpreadConstraints, default-deny NetworkPolicies, and drain-safe PodDisruptionBudgets."
---

# Restricted Pod Security, Network Policies, Topology Spread & Drain-Safe PDBs

Harden workloads to pass Kubernetes `pod-security.kubernetes.io/enforce: restricted` without breaking rolling upgrades, DNS resolution, or node drains.

---

## 1. Restricted Container `securityContext` & Zone `TopologySpreadConstraints` (`KPLAT-SEC-001`)

```yaml
securityContext:
  runAsNonRoot: true
  runAsUser: 65532
  seccompProfile:
    type: RuntimeDefault
topologySpreadConstraints:
  - maxSkew: 1
    topologyKey: topology.kubernetes.io/zone
    whenUnsatisfiable: ScheduleAnyway
    labelSelector:
      matchLabels:
        app.kubernetes.io/name: orders-api
containers:
  - name: app
    image: ghcr.io/acme/orders-api:v1.4.2
    securityContext:
      allowPrivilegeEscalation: false
      readOnlyRootFilesystem: true
      capabilities:
        drop: ["ALL"]
```

## 2. Drain-Safe `PodDisruptionBudget` (`KPLAT-PDB-001`)

- **Never** set `maxUnavailable: 0` / `"0%"`, `minAvailable: "100%"`, or `minAvailable >= replicas` (for example `minAvailable: 1` when `replicas: 1`). Kubernetes eviction API refuses to evict the pod, stalling `kubectl drain`, managed node upgrades, and Karpenter consolidation forever.
- Prefer `maxUnavailable: 1` (or `"25%"`) with `replicas >= 2` and `unhealthyPodEvictionPolicy: AlwaysAllow`.

## 3. Zero-Trust Default-Deny `NetworkPolicy` + CoreDNS Egress (`UDP/TCP 53`)

Always pair namespace default-deny egress with explicit CoreDNS (`kube-dns`) port `53` allowance so service discovery continues to work:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-with-dns
  namespace: orders
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system
      ports:
        - protocol: UDP
          port: 53
        - protocol: TCP
          port: 53
```
