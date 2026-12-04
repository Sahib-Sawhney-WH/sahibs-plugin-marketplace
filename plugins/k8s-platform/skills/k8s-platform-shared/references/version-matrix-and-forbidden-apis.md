# Kubernetes & CNCF Platform Version Matrix and Forbidden APIs

## 1. Kubernetes Core Feature Floors (`1.30` - `1.34+`)

| K8s Floor | Feature / Capability | API Group / Field | Platform Engineering Guidance |
| :--- | :--- | :--- | :--- |
| **`1.29+` GA** | Native Sidecar Containers | `initContainers[].restartPolicy: Always` | Prefer native sidecars over `containers[]` lifecycle wrapper hacks for mesh/log/Dapr proxies so `Job` completions terminate cleanly. |
| **`1.30+` GA** | CEL `ValidatingAdmissionPolicy` | `admissionregistration.k8s.io/v1` | Default choice for stateless schema/security validations; runs in-process inside `kube-apiserver` with zero webhook network latency or SPOF risk. |
| **`1.30` - `1.33+`** | Pod User Namespaces | `spec.hostUsers: false` | Maps container root/UIDs to unprivileged host UIDs, mitigating container-breakout CVEs for workloads requiring capabilities inside the container namespace. |
| **`1.31` - `1.34+`** | Service `trafficDistribution` | `Service.spec.trafficDistribution: PreferClose` (or `PreferSameZone` in `1.34+`) | Simpler, overload-safe replacement for brittle Topology Aware Hints (`service.kubernetes.io/topology-mode: Auto`) to minimize cross-AZ data transfer charges. |
| **`1.31+` GA** | `kube-proxy` `nftables` Backend | `KubeProxyConfiguration.mode: nftables` | Replaces legacy `iptables` linear rule chains on modern Linux kernels (`>= 5.13`) for lower CPU and faster Service endpoint programming. |
| **`1.32` - `1.34+`** | CEL `MutatingAdmissionPolicy` & Pod-Level Resources | `admissionregistration.k8s.io/v1alpha1` / `v1beta1`, `spec.resources` | In-process CEL mutation and pod-level CPU/memory resource envelopes shared across app + sidecar containers. |

---

## 2. CNCF Ecosystem Version Floors & Current `apiVersion`s

| Project | Version Floor | Current GA / Stable `apiVersion` & Kinds | Critical Version Notes |
| :--- | :--- | :--- | :--- |
| **Gateway API** | **`v1.5+`** (compat `v1.1` - `v1.4`) | `gateway.networking.k8s.io/v1`: `GatewayClass`, `Gateway`, `HTTPRoute`, `GRPCRoute`, **`ReferenceGrant`**, `BackendTLSPolicy` (`v1.4+`) | Gateway API `v1.5` promoted `ReferenceGrant` to `gateway.networking.k8s.io/v1`! Accept **both** `v1` (standard in `v1.5+`) and `v1beta1` (clusters on `v1.0` - `v1.4`), and lead new manifests with `v1`. |
| **Kyverno** | **`1.17` - `1.20+`** | `policies.kyverno.io/v1`: `ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy` | Kyverno `1.17` **deprecated** legacy JMESPath `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy`, and Kyverno **`1.20` removes them**. Author CEL `policies.kyverno.io/v1` or native `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy`. |
| **Karpenter** | **`v1.0+`** | `karpenter.sh/v1`: `NodePool`, `NodeClaim`<br>`karpenter.k8s.aws/v1`: `EC2NodeClass`<br>`karpenter.azure.com/v1beta1`: `AKSNodeClass` | `v1.0` removed `karpenter.sh/v1alpha5` `Provisioner` and `AWSNodeTemplate`. `spec.template.spec.expireAfter` moved under `template.spec`, and consolidation uses `WhenEmpty` or `WhenEmptyOrUnderutilized`. |
| **External Secrets (ESO)** | **`v0.17+` / `v1.x`** | `external-secrets.io/v1`: `ExternalSecret`, `SecretStore`, `ClusterSecretStore`<br>(`external-secrets.io/v1alpha1`: `PushSecret`) | ESO `v0.17.0+` stopped serving `external-secrets.io/v1beta1` on `ExternalSecret` and `*SecretStore`. Always author `external-secrets.io/v1`. |
| **Cert-Manager** | **`v1.15+`** | `cert-manager.io/v1`: `Certificate`, `Issuer`, `ClusterIssuer` | Supports native Gateway API HTTP-01 ACME solver (`solvers[].http01.gatewayHTTPRoute`) and `privateKey.rotationPolicy: Always` (default in `v1.18+`). |
| **Argo CD** | **`v2.12+` / `v3.x`** | `argoproj.io/v1alpha1`: `Application`, `ApplicationSet`, `AppProject` | Multi-source `spec.sources` (Helm chart + Git values) is stable; Argo CD `v3.0` defaults annotation tracking and drops legacy `argocd-cm` repository credentials in favor of labeled Secrets. |
| **KEDA** | **`v2.15+` / `v2.17+`** | `keda.sh/v1alpha1`: `ScaledObject`, `ScaledJob`, `TriggerAuthentication`, `ClusterTriggerAuthentication` | Use `podIdentity.provider` (`aws`, `azure-workload`, `gcp`) for keyless auth; never attach a manual `HorizontalPodAutoscaler` alongside `ScaledObject`. |

---

## 3. Retired & Forbidden CRDs / APIs (`KPLAT-API-001` & `K8S-POL-001`)

| Retired `apiVersion` / Kind | Status | Validator Code | Required Replacement |
| :--- | :--- | :--- | :--- |
| `networking.k8s.io/v1beta1` / `extensions/v1beta1` `Ingress` | Removed in K8s `1.22` | `KPLAT-API-001` (`CRITICAL`) | `gateway.networking.k8s.io/v1` `Gateway` + `HTTPRoute` |
| `ingress-nginx` (`nginx.ingress.kubernetes.io/*-snippet`) | Retiring (CVE-prone) | `MIGRATION-WARNING` | `gateway.networking.k8s.io/v1` `HTTPRoute` filters + controller `SecurityPolicy` / `BackendTrafficPolicy` |
| `gateway.networking.k8s.io/v1alpha2` (`HTTPRoute`, `TCPRoute`, `ReferencePolicy`) | Removed | `KPLAT-API-001` (`CRITICAL`) | `gateway.networking.k8s.io/v1` (`HTTPRoute`, `ReferenceGrant`) |
| `gateway.networking.k8s.io/v1beta1` (`Gateway`, `GatewayClass`, `HTTPRoute`) | Superseded by `v1` GA | `KPLAT-API-001` (`CRITICAL`) | `gateway.networking.k8s.io/v1` (`ReferenceGrant` accepts both `v1` and `v1beta1`) |
| `karpenter.sh/v1alpha5` `Provisioner` & `karpenter.k8s.aws/v1alpha1` `AWSNodeTemplate` | Removed in Karpenter `v1.0` | `KPLAT-API-001` (`CRITICAL`) | `karpenter.sh/v1` `NodePool` + `karpenter.k8s.aws/v1` `EC2NodeClass` |
| `karpenter.sh/v1` `EC2NodeClass` / `AKSNodeClass` | Invalid API group | `KPLAT-API-001` (`CRITICAL`) | `karpenter.k8s.aws/v1` `EC2NodeClass` / `karpenter.azure.com/v1beta1` `AKSNodeClass` |
| `external-secrets.io/v1alpha1` & `v1beta1` (`ExternalSecret`, `SecretStore`) | Removed in ESO `v0.17+` | `KPLAT-API-001` (`CRITICAL`/`WARNING`) | `external-secrets.io/v1` (`ExternalSecret`, `SecretStore`, `ClusterSecretStore`) |
| `kubernetes-client.io/v1` `ExternalSecret` | Archived project | `KPLAT-API-001` (`CRITICAL`) | `external-secrets.io/v1` `ExternalSecret` |
| `kyverno.io/v1` `ClusterPolicy` / `Policy` / `CleanupPolicy` | Deprecated `1.17`, removed `1.20` | `K8S-POL-001` (`WARNING`) | `policies.kyverno.io/v1` (`ValidatingPolicy`, `MutatingPolicy`, `GeneratingPolicy`, `ImageValidatingPolicy`, `DeletingPolicy`) or `admissionregistration.k8s.io/v1` `ValidatingAdmissionPolicy` |
| `policy/v1beta1` `PodSecurityPolicy` / `PodDisruptionBudget` | Removed in K8s `1.25` | `KPLAT-API-001` (`CRITICAL`) | Namespace Pod Security Admission (`pod-security.kubernetes.io/enforce: restricted`) + `policy/v1` `PodDisruptionBudget` |
| `autoscaling/v2beta1` & `autoscaling/v2beta2` `HorizontalPodAutoscaler` | Removed in K8s `1.25`/`1.26` | `KPLAT-API-001` (`CRITICAL`) | `autoscaling/v2` `HorizontalPodAutoscaler` (or `keda.sh/v1alpha1` `ScaledObject`) |
| `certmanager.k8s.io/v1alpha1` / `cert-manager.io/v1alpha2` | Removed | `KPLAT-API-001` (`CRITICAL`) | `cert-manager.io/v1` |
