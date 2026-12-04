# K8s Platform Plugin Compatibility (`v1.0.1`)

Targets **Kubernetes `1.29`-`1.32+`** and current GA/stable CNCF platform CRDs.

| Component | Supported `apiVersion` | Retired / Blocked |
| :--- | :--- | :--- |
| **Gateway API** | `gateway.networking.k8s.io/v1` (`v1beta1` for `ReferenceGrant`) | `v1alpha2`, `ingress-nginx` custom snippets |
| **Karpenter** | `karpenter.sh/v1` (`NodePool`) | `karpenter.sh/v1alpha5` (`Provisioner`) |
| **External Secrets** | `external-secrets.io/v1` & `v1beta1` | `external-secrets.io/v1alpha1` |
| **Cert-Manager** | `cert-manager.io/v1` | `certmanager.k8s.io/v1alpha1`, `v1alpha2` |
| **Argo CD / KEDA / Kyverno** | `argoproj.io/v1alpha1`, `keda.sh/v1alpha1`, `kyverno.io/v1` | Dual `HPA` + `ScaledObject` on one workload |
