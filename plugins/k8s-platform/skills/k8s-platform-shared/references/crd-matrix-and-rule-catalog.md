# CNCF CRD `apiVersion` Matrix & `KPLAT-*` / `K8S-*` Rule Catalog

## 1. Current GA/Stable vs Retired `apiVersion`s

| Project | Resource Kinds | Current `apiVersion` (Use) | Retired / Avoid |
| :--- | :--- | :--- | :--- |
| **Gateway API (`v1.5+`)** | `GatewayClass`, `Gateway`, `HTTPRoute`, `GRPCRoute`, `ReferenceGrant`, `BackendTLSPolicy` | `gateway.networking.k8s.io/v1` (`v1beta1` also accepted on `ReferenceGrant` for pre-`v1.5` clusters) | `v1alpha2`, `ReferencePolicy`, `v1beta1` (`Gateway`/`HTTPRoute`), `ingress-nginx` snippets |
| **Karpenter (`v1`)** | `NodePool`, `NodeClaim` | `karpenter.sh/v1` | `karpenter.sh/v1alpha5` `Provisioner`, `v1beta1` |
| **Karpenter Cloud** | `EC2NodeClass` / `AKSNodeClass` | `karpenter.k8s.aws/v1` / `karpenter.azure.com/v1beta1` | `AWSNodeTemplate`, `karpenter.sh/v1` on NodeClass |
| **External Secrets** | `ExternalSecret`, `SecretStore`, `ClusterSecretStore` | `external-secrets.io/v1` (`PushSecret` on `v1alpha1`) | `external-secrets.io/v1alpha1`, `v1beta1` (removed in ESO `v0.17+`), `kubernetes-client.io/v1` |
| **Cert-Manager** | `Certificate`, `Issuer`, `ClusterIssuer` | `cert-manager.io/v1` | `certmanager.k8s.io/v1alpha1`, `cert-manager.io/v1alpha2` |
| **KEDA** | `ScaledObject`, `ScaledJob`, `TriggerAuthentication` | `keda.sh/v1alpha1` | Combining `HPA` + `ScaledObject` on one workload |
| **Argo CD** | `Application`, `ApplicationSet`, `AppProject` | `argoproj.io/v1alpha1` | Syncing >262 KB CRDs without `ServerSideApply=true` |
| **Native CEL (`K8s 1.30+`)** | `ValidatingAdmissionPolicy`, `ValidatingAdmissionPolicyBinding` | `admissionregistration.k8s.io/v1` | Webhook-only checks where in-process CEL suffices |
| **Kyverno (`1.17` - `1.20+`)** | `ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy` | `policies.kyverno.io/v1` | Legacy JMESPath `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy` (deprecated in `1.17`, removed in `1.20`) |

## 2. Validator Rule Codes (`validate_k8s_platform.py`)

| Code | Severity | Issue Detected | Fix |
| :--- | :--- | :--- | :--- |
| `KPLAT-API-001` | `CRITICAL` | Retired/wrong `apiVersion` or removed `kind: Provisioner` / `ReferencePolicy` / `v1beta1 Ingress` | Upgrade to the stable `apiVersion` in the table above |
| `KPLAT-SEC-001` | `CRITICAL` | `privileged: true`, `hostNetwork`/`hostPID`/`hostIPC: true`, `:latest`/untagged image, or missing `runAsNonRoot` / `allowPrivilegeEscalation: false` (across `Pod`, `CronJob`, `Deployment`, `initContainers`, `ephemeralContainers`) | Apply Restricted Pod Security (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, pinned tag/digest) |
| `KPLAT-PDB-001` | `CRITICAL` | `PodDisruptionBudget` sets `maxUnavailable: 0`/`0%`, `minAvailable: 100%`, both fields, or `minAvailable >= replicas` | Set `maxUnavailable: 1` (or `25%`) with `replicas >= 2` so node drains succeed |
| `KPLAT-GW-001` | `CRITICAL` | Cross-namespace `HTTPRoute`/`GRPCRoute` `backendRefs` or `Gateway` `certificateRefs` missing `ReferenceGrant`, or unresolved `port: null` `backendRef` | Create a `ReferenceGrant` (`gateway.networking.k8s.io/v1`, or `v1beta1` on pre-`v1.5` clusters) in the target `Service`/`Secret` namespace and set numeric Service ports |
| `KPLAT-KEDA-001` | `CRITICAL` | Both `HorizontalPodAutoscaler` and KEDA `ScaledObject` target the same workload | Remove the manual `HPA` and let KEDA manage its underlying HPA |
| `KPLAT-ARGO-001` | `WARNING` | Argo CD `Application` / `ApplicationSet` omits `ServerSideApply=true` when syncing CRD sources | Add `ServerSideApply=true` and `ignoreDifferences` on autoscaled workloads |
| `KPLAT-ESO-001` | `WARNING` | `ExternalSecret` omits `secretStoreRef.name` or disables rotation (`refreshInterval: "0"`) | Configure `secretStoreRef` and a non-zero `refreshInterval` (for example `1h`) |
| `KPLAT-ADM-001` | `WARNING` | Admission webhook / Kyverno policy sets `failurePolicy: Fail` without excluding `kube-system` | Exclude `kube-system` so webhook outages never deadlock cluster recovery |
| `K8S-POL-001` | `WARNING` | Legacy JMESPath `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy` used | Migrate to CEL-based `policies.kyverno.io/v1` (`ValidatingPolicy`, `ImageValidatingPolicy`, etc.) or `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy` |
