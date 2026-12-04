# GAMMA Service Mesh, Workload Probes/Quotas, RBAC, Image Signing & Testing Guide

## 1. GAMMA East-West Service Mesh Routing (`Istio Ambient` & `Linkerd`)

Under the Gateway API for Mesh Management and Administration (**GAMMA**) standard (Gateway API `v1.1` - `v1.5+`), east-west service-to-service `HTTPRoute` and `GRPCRoute` manifests attach **`parentRefs` directly to the destination Kubernetes `Service`** (`group: ""`, `kind: Service`) rather than a North-South `Gateway`!

- **Istio Ambient Mode**: Label the namespace `istio.io/dataplane-mode: ambient` (enables node-level `ztunnel` L4 mTLS) and `istio.io/use-waypoint: waypoint` when L7 `HTTPRoute` / `AuthorizationPolicy` rules are required.
- **Linkerd (`2.14+` / `2.16+`)**: Supports GAMMA `gateway.networking.k8s.io/v1` `HTTPRoute` and `GRPCRoute` natively against `kind: Service` `parentRefs`.

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: payments-east-west-canary
  namespace: payments
spec:
  parentRefs:
    - group: ""
      kind: Service
      name: payments-api
      port: 8080
  rules:
    - timeouts:
        request: 3s
        backendRequest: 1s
      backendRefs:
        - name: payments-api-stable
          port: 8080
          weight: 90
        - name: payments-api-canary
          port: 8080
          weight: 10
```

---

## 2. Startup, Readiness & Liveness Probes + Resource Quotas

### Probe & Resource Sizing Rules
1. **`startupProbe` Protects Cold Starts**: Use `startupProbe` (`failureThreshold * periodSeconds` >= worst-case boot time) so `livenessProbe` can stay responsive (`failureThreshold: 3`, `periodSeconds: 10`) without killing slow-starting pods in a crash loop.
2. **`readinessProbe` Must Not Check Shared Upstream Dependencies**: Checking external APIs or shared caches inside `/readyz` causes every pod to drop out of `EndpointSlice` simultaneously during transient upstream blips (cascading outage). Check local listener/pool readiness only.
3. **CPU & Memory Sizing**: Always set CPU `requests` and set `memory.requests == memory.limits` to prevent unpredictable OOM eviction shuffling; avoid overly tight CPU `limits` on latency-sensitive services that suffer CFS throttling.

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: orders-compute-quota
  namespace: orders
spec:
  hard:
    requests.cpu: "16"
    requests.memory: 32Gi
    limits.memory: 32Gi
    pods: "60"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: orders-container-defaults
  namespace: orders
spec:
  limits:
    - type: Container
      defaultRequest:
        cpu: 100m
        memory: 256Mi
      default:
        memory: 256Mi
      max:
        cpu: "4"
        memory: 8Gi
```

### Workload Probe Snippet (`Deployment` Container)
```yaml
resources:
  requests:
    cpu: 250m
    memory: 512Mi
  limits:
    memory: 512Mi
startupProbe:
  httpGet:
    path: /healthz/startup
    port: 8080
  periodSeconds: 5
  failureThreshold: 24 # Up to 120s cold start
readinessProbe:
  httpGet:
    path: /healthz/ready
    port: 8080
  periodSeconds: 5
  timeoutSeconds: 2
  failureThreshold: 3
livenessProbe:
  httpGet:
    path: /healthz/live
    port: 8080
  periodSeconds: 10
  timeoutSeconds: 2
  failureThreshold: 3
```

---

## 3. Least-Privilege RBAC (`ServiceAccount`, `Role`, `RoleBinding`)

- Set `automountServiceAccountToken: false` on every `ServiceAccount` and `PodSpec` unless the pod directly queries `kube-apiserver`.
- Scope permissions with namespace `Role` + `RoleBinding` and `resourceNames` - never grant `*` verbs/resources or bind apps to `cluster-admin`.

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: orders-api
  namespace: orders
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: orders-config-reader
  namespace: orders
rules:
  - apiGroups: [""]
    resources: ["configmaps"]
    resourceNames: ["orders-feature-flags"]
    verbs: ["get", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: orders-config-reader
  namespace: orders
subjects:
  - kind: ServiceAccount
    name: orders-api
    namespace: orders
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: orders-config-reader
```

---

## 4. Cosign Supply-Chain Signing (`policies.kyverno.io/v1` `ImageValidatingPolicy`)

Kyverno `1.17+` / `1.20` replaces JMESPath `verifyImages` rules on legacy `ClusterPolicy` with CEL-based **`policies.kyverno.io/v1` `ImageValidatingPolicy`**:

```yaml
apiVersion: policies.kyverno.io/v1
kind: ImageValidatingPolicy
metadata:
  name: verify-ghcr-cosign-keyless
spec:
  failurePolicy: Fail
  validationActions: [Deny]
  matchConstraints:
    namespaceSelector:
      matchExpressions:
        - key: kubernetes.io/metadata.name
          operator: NotIn
          values: ["kube-system", "kyverno"]
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: ["CREATE", "UPDATE"]
        resources: ["pods"]
  matchImageReferences:
    - glob: "ghcr.io/acme/*"
  attestors:
    - name: github-actions-oidc
      cosign:
        keyless:
          identities:
            - issuer: "https://token.actions.githubusercontent.com"
              subjectRegExp: "^https://github\\.com/acme/.*$"
          rekor:
            url: "https://rekor.sigstore.dev"
  validations:
    - expression: "images.containers.map(image, verifyImageSignatures(image, [attestors.github_actions_oidc])).all(e, e > 0)"
      message: "All ghcr.io/acme/* container images must carry a valid GitHub Actions Sigstore Cosign signature."
```

---

## 5. Kustomize, Helm & Offline Testing (`kubeconform` + `kyverno test` + `kind`)

### Render Kustomize & Helm Before Validation
```bash
# Render Kustomize production overlay and run multi-CRD validator
kubectl kustomize overlays/production > /tmp/rendered-prod.yaml
python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" /tmp/rendered-prod.yaml

# Render Helm chart with target Kubernetes version and validate
helm template orders ./charts/orders -f ./charts/orders/values-prod.yaml --kube-version 1.32.0 > /tmp/rendered-helm.yaml
python "${CLAUDE_PLUGIN_ROOT}/skills/k8s-platform-review-and-validate/scripts/validate_k8s_platform.py" /tmp/rendered-helm.yaml
```

### Schema Validation with `kubeconform` + Datree CRD Catalog
```bash
kubeconform -strict -summary \
  -schema-location default \
  -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
  /tmp/rendered-prod.yaml
```

### Offline Policy Unit Testing (`kyverno test`)
Create `policy-tests/kyverno-test.yaml` to verify `ValidatingPolicy` / `ImageValidatingPolicy` rules in CI without a cluster:
```yaml
apiVersion: cli.kyverno.io/v1alpha1
kind: Test
metadata:
  name: disallow-latest-tag-test
policies:
  - ../policies/disallow-latest-tag.yaml
resources:
  - ./resources.yaml
results:
  - policy: disallow-latest-tag
    isValidatingPolicy: true
    kind: Pod
    resources: [good-pinned-pod]
    result: pass
  - policy: disallow-latest-tag
    isValidatingPolicy: true
    kind: Pod
    resources: [bad-latest-pod]
    result: fail
```
Run offline:
```bash
kyverno test ./policy-tests
```

### Ephemeral `kind` Dry-Run Smoke Test
```bash
kind create cluster --name k8s-platform-smoke
kubectl apply -f https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.5.0/standard-install.yaml
kubectl apply --dry-run=server -f /tmp/rendered-prod.yaml
kind delete cluster --name k8s-platform-smoke
```
