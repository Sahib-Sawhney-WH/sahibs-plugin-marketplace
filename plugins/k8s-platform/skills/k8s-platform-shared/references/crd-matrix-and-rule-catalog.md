# CNCF CRD `apiVersion` Matrix & `KPLAT-*` Rule Catalog

## 1. Current GA/Stable vs Retired `apiVersion`s

| Project | Resource Kinds | Current `apiVersion` (Use) | Retired / Avoid |
| :--- | :--- | :--- | :--- |
| **Gateway API** | `GatewayClass`, `Gateway`, `HTTPRoute`, `GRPCRoute` | `gateway.networking.k8s.io/v1` | `v1alpha2`, `v1beta1`, `ingress-nginx` snippets |
| **Gateway API** | `ReferenceGrant` | `gateway.networking.k8s.io/v1beta1` | `ReferencePolicy` (`v1alpha2`) |
| **Karpenter** | `NodePool` + `EC2NodeClass` / `AKSNodeClass` | `karpenter.sh/v1` | `karpenter.sh/v1alpha5` `Provisioner`, `AWSNodeTemplate` |
| **External Secrets** | `ExternalSecret`, `SecretStore`, `ClusterSecretStore` | `external-secrets.io/v1` (or `v1beta1`) | `external-secrets.io/v1alpha1`, `kubernetes-client.io/v1` |
| **Cert-Manager** | `Certificate`, `Issuer`, `ClusterIssuer` | `cert-manager.io/v1` | `certmanager.k8s.io/v1alpha1`, `cert-manager.io/v1alpha2` |
| **KEDA** | `ScaledObject`, `ScaledJob`, `TriggerAuthentication` | `keda.sh/v1alpha1` | Combining `HPA` + `ScaledObject` on one Deployment |
| **Argo CD** | `Application`, `ApplicationSet`, `AppProject` | `argoproj.io/v1alpha1` | Syncing >262 KB CRDs without `ServerSideApply=true` |
| **Kyverno / CEL** | `ClusterPolicy` / `ValidatingAdmissionPolicy` | `kyverno.io/v1` / `admissionregistration.k8s.io/v1` | `failurePolicy: Fail` without `kube-system` exclusion |

## 2. `KPLAT-*` Validator Codes (`validate_k8s_platform.py`)

| Code | Severity | Issue Detected | Fix |
| :--- | :--- | :--- | :--- |
| `KPLAT-API-001` | `CRITICAL` | Retired `apiVersion` or removed `kind: Provisioner` / `v1beta1 Ingress` | Upgrade to the stable `apiVersion` in the table above |
| `KPLAT-SEC-001` | `CRITICAL` | `privileged: true`, `hostNetwork: true`, `:latest` image tag, or missing `runAsNonRoot` / `allowPrivilegeEscalation: false` | Apply Restricted Pod Security (`runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, pinned tag) |
| `KPLAT-PDB-001` | `CRITICAL` | `PodDisruptionBudget` sets `maxUnavailable: 0`/`0%` or `minAvailable: 100%` | Set `maxUnavailable: 1` (or `25%`) so node drains and upgrades succeed |
| `KPLAT-GW-001` | `CRITICAL` | Cross-namespace `HTTPRoute` / `GRPCRoute` missing `ReferenceGrant` in target namespace | Create a `ReferenceGrant` (`gateway.networking.k8s.io/v1beta1`) in the target namespace |
| `KPLAT-KEDA-001` | `CRITICAL` | Both `HorizontalPodAutoscaler` and KEDA `ScaledObject` target the same workload | Remove the manual `HPA` and let KEDA manage its underlying HPA |
| `KPLAT-ARGO-001` | `WARNING` | Argo CD `Application` omits `ServerSideApply=true` when syncing CRD paths or omits `/spec/replicas` `ignoreDifferences` | Add `ServerSideApply=true` and `ignoreDifferences` on autoscaled workloads |
| `KPLAT-ESO-001` | `WARNING` | `ExternalSecret` omits `secretStoreRef` or disables rotation (`refreshInterval: "0"`) | Configure `secretStoreRef` and a non-zero `refreshInterval` (e.g. `1h`) |
| `KPLAT-ADM-001` | `WARNING` | Admission webhook / `ClusterPolicy` sets `failurePolicy: Fail` without excluding `kube-system` | Exclude `kube-system` so webhook outages never deadlock cluster recovery |
