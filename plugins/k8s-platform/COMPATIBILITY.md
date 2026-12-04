# K8s Platform Plugin Compatibility (`v1.1.0`)

Targets **Kubernetes `1.30`-`1.34+`** and current GA/stable CNCF platform CRDs.

| Component | Supported `apiVersion` | Retired / Warned / Blocked |
| :--- | :--- | :--- |
| **Gateway API (`v1.5+`)** | `gateway.networking.k8s.io/v1` (`Gateway`, `HTTPRoute`, `GRPCRoute`, `ReferenceGrant`, `BackendTLSPolicy`; `v1beta1` `ReferenceGrant` also accepted for pre-`v1.5` clusters) | `v1alpha2`, `ReferencePolicy`, `v1beta1` `Gateway`/`HTTPRoute`, `ingress-nginx` snippets |
| **Karpenter (`v1`)** | `karpenter.sh/v1` (`NodePool`) + `karpenter.k8s.aws/v1` (`EC2NodeClass`) / `karpenter.azure.com/v1beta1` (`AKSNodeClass`) | `karpenter.sh/v1alpha5` (`Provisioner`), `AWSNodeTemplate` |
| **External Secrets (`v0.17+`)** | `external-secrets.io/v1` (`ExternalSecret`, `SecretStore`, `ClusterSecretStore`; `PushSecret` on `v1alpha1`) | `external-secrets.io/v1alpha1`, `v1beta1` (removed in ESO `v0.17+`) |
| **Cert-Manager** | `cert-manager.io/v1` (`Certificate`, `Issuer`, `ClusterIssuer`) | `certmanager.k8s.io/v1alpha1`, `v1alpha2` |
| **Admission / Kyverno (`1.17`-`1.20+`)** | `admissionregistration.k8s.io/v1` (`ValidatingAdmissionPolicy`) & `policies.kyverno.io/v1` (`ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy`) | `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy` (`K8S-POL-001`: deprecated `1.17`, removed `1.20`) |
| **Argo CD / KEDA** | `argoproj.io/v1alpha1`, `keda.sh/v1alpha1` | Dual `HPA` + `ScaledObject` on one workload (`KPLAT-KEDA-001`) |
